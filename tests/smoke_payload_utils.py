"""Utilities for smoke tests that simulate indexing-pipeline initialize payloads.

These helpers bridge local repository snapshots under tests/artifacts/inputCode
with KG-backed smoke runs so the test input resembles real queue messages.
"""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_CODE_ROOT = PROJECT_ROOT / "tests" / "artifacts" / "inputCode"

_KEY_FILE_PRIORITY = [
    "pom.xml",
    "build.gradle",
    "build.gradle.kts",
    "settings.gradle",
    "settings.gradle.kts",
    "package.json",
    "requirements.txt",
    "pyproject.toml",
    "setup.py",
    "go.mod",
    "Cargo.toml",
    "README.md",
    "Dockerfile",
]

_SOURCE_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".tsx",
    ".java",
    ".kt",
    ".go",
    ".rs",
    ".cs",
    ".cpp",
    ".c",
    ".hpp",
    ".h",
    ".swift",
    ".php",
    ".rb",
    ".scala",
}

_TEXT_EXTENSIONS = _SOURCE_EXTENSIONS | {
    ".md",
    ".txt",
    ".json",
    ".yaml",
    ".yml",
    ".xml",
    ".toml",
    ".ini",
    ".cfg",
    ".env",
    ".properties",
    ".gradle",
    ".lock",
}

_BINARY_EXTENSIONS = {
    ".class",
    ".pyc",
    ".jar",
    ".zip",
    ".gz",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".pdf",
    ".ico",
    ".dll",
    ".exe",
    ".so",
}

_COMMENTABLE_KINDS = ["FUNCTION", "METHOD", "CLASS", "INTERFACE", "ENDPOINT"]

_MAX_FILE_TEXT_CHARS = 12_000
_MAX_STRUCTURE_ENTRIES = 250
_MAX_KEY_FILES = 10
_MAX_SAMPLE_FILES = 30
_MAX_URI_LOOKUP_PATHS = 80
_MAX_COMMENT_URIS = 120


def prioritize_repos_with_input_code(repo_uris: Sequence[str], max_repos: int) -> List[str]:
    """Prefer KG repos that have a matching folder in tests/artifacts/inputCode."""
    normalized = [uri for uri in repo_uris if isinstance(uri, str) and uri.strip()]
    if not normalized:
        return []

    folder_names = {
        d.name.lower()
        for d in INPUT_CODE_ROOT.iterdir()
        if d.is_dir()
    } if INPUT_CODE_ROOT.exists() else set()

    preferred: List[str] = []
    fallback: List[str] = []

    for uri in normalized:
        repo_leaf = uri.rsplit("/", 1)[-1].lower()
        if repo_leaf in folder_names:
            preferred.append(uri)
        else:
            fallback.append(uri)

    selected = preferred + fallback
    return selected[: max(1, max_repos)]


def resolve_input_repo_dir(repo_uri: str) -> Optional[Path]:
    """Resolve repo://owner/name to tests/artifacts/inputCode/name if present."""
    if not INPUT_CODE_ROOT.exists():
        return None

    repo_name = repo_uri.rsplit("/", 1)[-1]
    exact = INPUT_CODE_ROOT / repo_name
    if exact.exists() and exact.is_dir():
        return exact

    lowered = repo_name.lower()
    for child in INPUT_CODE_ROOT.iterdir():
        if child.is_dir() and child.name.lower() == lowered:
            return child
    return None


def _is_text_file(path: Path) -> bool:
    suffix = path.suffix.lower()
    if suffix in _BINARY_EXTENSIONS:
        return False
    if suffix in _TEXT_EXTENSIONS:
        return True
    if not suffix:
        return path.name.lower() in {"dockerfile", "makefile"}
    return False


def _read_text(path: Path, max_chars: int = _MAX_FILE_TEXT_CHARS) -> str:
    """Read a text file with fallback encoding and bounded size."""
    if not _is_text_file(path):
        return ""

    data = path.read_bytes()
    if not data:
        return ""

    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1", errors="ignore")

    if len(text) > max_chars:
        text = text[:max_chars]
    return text


def _relative_posix(path: Path, root: Path) -> str:
    return path.relative_to(root).as_posix()


def _collect_text_files(repo_dir: Path) -> List[Path]:
    files: List[Path] = []
    for file_path in repo_dir.rglob("*"):
        if not file_path.is_file():
            continue
        if ".git" in file_path.parts:
            continue
        if _is_text_file(file_path):
            files.append(file_path)
    files.sort(key=lambda p: p.as_posix())
    return files


def _collect_source_files(text_files: List[Path]) -> List[Path]:
    source_files = [p for p in text_files if p.suffix.lower() in _SOURCE_EXTENSIONS]
    source_files.sort(key=lambda p: p.as_posix())
    return source_files


def _detect_language(source_files: List[Path]) -> str:
    if not source_files:
        return "unknown"

    counts: Dict[str, int] = {}
    mapping = {
        ".py": "python",
        ".js": "javascript",
        ".ts": "typescript",
        ".tsx": "typescript",
        ".java": "java",
        ".kt": "kotlin",
        ".go": "go",
        ".rs": "rust",
        ".cs": "csharp",
        ".cpp": "cpp",
        ".c": "c",
        ".swift": "swift",
        ".php": "php",
        ".rb": "ruby",
        ".scala": "scala",
    }

    for file_path in source_files:
        lang = mapping.get(file_path.suffix.lower())
        if not lang:
            continue
        counts[lang] = counts.get(lang, 0) + 1

    if not counts:
        return "unknown"
    return max(counts.items(), key=lambda item: item[1])[0]


def _parse_package_json(path: Path) -> Dict[str, Any]:
    data = json.loads(_read_text(path, max_chars=200_000) or "{}")
    dependencies = data.get("dependencies") or {}
    dev_dependencies = data.get("devDependencies") or {}
    scripts = list((data.get("scripts") or {}).keys())
    return {
        "dependencies": dict(dependencies),
        "dev_dependencies": dict(dev_dependencies),
        "scripts": scripts,
        "name": data.get("name") or "",
        "version": data.get("version") or "",
        "description": data.get("description") or "",
        "main": data.get("main") or "",
        "license": data.get("license") or "",
        "keywords": list(data.get("keywords") or []),
    }


def _parse_requirements(path: Path) -> Dict[str, Any]:
    deps: Dict[str, str] = {}
    for raw in _read_text(path, max_chars=80_000).splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        token = re.split(r"[<>=!~]", line, maxsplit=1)[0].strip()
        if token:
            deps[token] = line
    return {
        "dependencies": deps,
        "dev_dependencies": {},
        "scripts": [],
        "name": "",
        "version": "",
        "description": "",
        "main": "",
        "license": "",
        "keywords": [],
    }


def _parse_pom_xml(path: Path) -> Dict[str, Any]:
    text = _read_text(path, max_chars=200_000)
    if not text:
        return {
            "dependencies": {},
            "dev_dependencies": {},
            "scripts": [],
            "name": "",
            "version": "",
            "description": "",
            "main": "",
            "license": "",
            "keywords": [],
        }

    root = ET.fromstring(text)

    def _find_text(tag_name: str) -> str:
        for elem in root.iter():
            if elem.tag.endswith(tag_name) and elem.text:
                return elem.text.strip()
        return ""

    deps: Dict[str, str] = {}
    for dep in root.iter():
        if not dep.tag.endswith("dependency"):
            continue
        artifact_id = ""
        version = ""
        for child in list(dep):
            if child.tag.endswith("artifactId") and child.text:
                artifact_id = child.text.strip()
            elif child.tag.endswith("version") and child.text:
                version = child.text.strip()
        if artifact_id:
            deps[artifact_id] = version or "unknown"

    return {
        "dependencies": deps,
        "dev_dependencies": {},
        "scripts": ["mvn test", "mvn package"],
        "name": _find_text("artifactId"),
        "version": _find_text("version"),
        "description": _find_text("description"),
        "main": "",
        "license": "",
        "keywords": [],
    }


def _build_package_info(repo_dir: Path) -> Dict[str, Any]:
    package_json = repo_dir / "package.json"
    requirements = repo_dir / "requirements.txt"
    pom_xml = repo_dir / "pom.xml"

    try:
        if package_json.exists():
            return _parse_package_json(package_json)
        if requirements.exists():
            return _parse_requirements(requirements)
        if pom_xml.exists():
            return _parse_pom_xml(pom_xml)
    except Exception:
        pass

    return {
        "dependencies": {},
        "dev_dependencies": {},
        "scripts": [],
        "name": "",
        "version": "",
        "description": "",
        "main": "",
        "license": "",
        "keywords": [],
    }


def _select_key_files(repo_dir: Path, text_files: List[Path]) -> List[Path]:
    by_name = {p.name.lower(): p for p in text_files}
    selected: List[Path] = []

    for key_name in _KEY_FILE_PRIORITY:
        picked = by_name.get(key_name.lower())
        if picked and picked not in selected:
            selected.append(picked)
        if len(selected) >= _MAX_KEY_FILES:
            return selected

    root_files = [p for p in text_files if p.parent == repo_dir]
    for root_file in root_files:
        if root_file not in selected:
            selected.append(root_file)
        if len(selected) >= _MAX_KEY_FILES:
            return selected

    return selected[:_MAX_KEY_FILES]


def _to_file_content_entry(file_path: Path, repo_dir: Path) -> Dict[str, Any]:
    rel_path = _relative_posix(file_path, repo_dir)
    content = _read_text(file_path)
    digest = hashlib.sha256(content.encode("utf-8", errors="ignore")).hexdigest() if content else ""
    return {
        "path": rel_path,
        "name": file_path.name,
        "content": content,
        "encoding": "utf-8",
        "size": file_path.stat().st_size,
        "sha": digest,
    }


def _build_structure(repo_dir: Path, text_files: List[Path]) -> List[Dict[str, Any]]:
    entries: List[Dict[str, Any]] = []

    directories = sorted(
        [p for p in repo_dir.rglob("*") if p.is_dir() and ".git" not in p.parts],
        key=lambda p: p.as_posix(),
    )

    for directory in directories:
        entries.append({
            "path": _relative_posix(directory, repo_dir),
            "type": "DIRECTORY",
        })
        if len(entries) >= _MAX_STRUCTURE_ENTRIES:
            return entries

    for file_path in text_files:
        entries.append(
            {
                "path": _relative_posix(file_path, repo_dir),
                "type": "FILE",
                "size": file_path.stat().st_size,
                "language": _detect_language([file_path]),
            }
        )
        if len(entries) >= _MAX_STRUCTURE_ENTRIES:
            break

    return entries


def _derive_repository_context(
    repo_uri: str,
    repo_dir: Path,
    source_files: List[Path],
    package_info: Dict[str, Any],
) -> Dict[str, Any]:
    full_name = repo_uri.removeprefix("repo://")
    owner, _, name = full_name.partition("/")
    language = _detect_language(source_files)

    dep_tokens = {
        str(k).lower()
        for k in (package_info.get("dependencies") or {}).keys()
    }

    has_api = any(
        token in dep_tokens
        for token in (
            "fastapi",
            "flask",
            "django",
            "spring-boot-starter-web",
            "spring-web",
            "express",
            "nestjs",
        )
    ) or any(
        "controller" in p.name.lower()
        or "route" in p.name.lower()
        or "api" in p.name.lower()
        for p in source_files
    )

    has_cli = any(
        p.name.lower() in {"main.py", "cli.py", "__main__.py", "index.js"}
        for p in source_files
    )

    has_tests = any(
        "test" in part.lower()
        for p in source_files
        for part in p.parts
    )

    tech_stack = list((package_info.get("dependencies") or {}).keys())[:15]
    if language != "unknown" and language not in tech_stack:
        tech_stack.insert(0, language)

    project_types: List[str] = ["library"]
    if has_api:
        project_types.append("api")
    if has_cli:
        project_types.append("cli")
    if has_tests:
        project_types.append("tested")

    return {
        "name": name or repo_dir.name,
        "owner": owner,
        "full_name": full_name,
        "description": f"Smoke input snapshot for {full_name}",
        "language": language,
        "tech_stack": tech_stack,
        "has_api": has_api,
        "has_cli": has_cli,
        "has_tests": has_tests,
        "project_types": project_types,
    }


async def _resolve_input_node_uris(
    repo_uri: str,
    file_paths: List[str],
    knowledge_graph: Optional[Any] = None,
    max_uris: int = _MAX_COMMENT_URIS,
) -> List[str]:
    """Resolve commentable KG node URIs for this repo, preferring inputCode files."""
    kg = knowledge_graph
    if kg is None:
        try:
            from app.infrastructure.knowledge_graph.neo4j import Neo4jKG

            kg = Neo4jKG(repo_uri.removeprefix("repo://"))
        except Exception:
            return []

    repo_prefix = repo_uri if repo_uri.startswith("repo://") else f"repo://{repo_uri}"
    candidate_paths = [p.replace("\\", "/") for p in file_paths][: _MAX_URI_LOOKUP_PATHS]

    uris: List[str] = []

    if candidate_paths:
        query_exact = """
        MATCH (n:KGNode)
        WHERE n.uri STARTS WITH $repo_prefix
          AND n.kind IN $kinds
          AND n.file_path IN $file_paths
        RETURN n.uri AS uri
        LIMIT $limit
        """
        rows = await kg.execute_query(
            query_exact,
            {
                "repo_prefix": repo_prefix,
                "kinds": _COMMENTABLE_KINDS,
                "file_paths": candidate_paths,
                "limit": max_uris,
            },
        )
        uris.extend([r.get("uri") for r in rows if isinstance(r, dict) and r.get("uri")])

    if len(uris) < 20 and candidate_paths:
        basenames = sorted({Path(p).name for p in candidate_paths if Path(p).name})
        if basenames:
            query_suffix = """
            MATCH (n:KGNode)
            WHERE n.uri STARTS WITH $repo_prefix
              AND n.kind IN $kinds
              AND any(name IN $file_names WHERE n.file_path = name OR n.file_path ENDS WITH ('/' + name))
            RETURN n.uri AS uri
            LIMIT $limit
            """
            rows = await kg.execute_query(
                query_suffix,
                {
                    "repo_prefix": repo_prefix,
                    "kinds": _COMMENTABLE_KINDS,
                    "file_names": basenames,
                    "limit": max_uris,
                },
            )
            uris.extend([r.get("uri") for r in rows if isinstance(r, dict) and r.get("uri")])

    if len(uris) < 20:
        query_fallback = """
        MATCH (n:KGNode)
        WHERE n.uri STARTS WITH $repo_prefix
          AND n.kind IN $kinds
        RETURN n.uri AS uri
        LIMIT $limit
        """
        rows = await kg.execute_query(
            query_fallback,
            {
                "repo_prefix": repo_prefix,
                "kinds": _COMMENTABLE_KINDS,
                "limit": max_uris,
            },
        )
        uris.extend([r.get("uri") for r in rows if isinstance(r, dict) and r.get("uri")])

    deduped: List[str] = []
    seen = set()
    for uri in uris:
        if not isinstance(uri, str) or not uri.strip():
            continue
        if uri in seen:
            continue
        seen.add(uri)
        deduped.append(uri)
        if len(deduped) >= max_uris:
            break

    return deduped


async def build_indexing_initialize_payload(
    repo_uri: str,
    knowledge_graph: Optional[Any] = None,
) -> Dict[str, Any]:
    """Build a smoke payload that resembles indexing-pipeline initialize data."""
    repo_dir = resolve_input_repo_dir(repo_uri)
    if repo_dir is None:
        return {
            "repo_dir": None,
            "repository_context": {},
            "agent_configs": {},
            "task_data": {},
            "initialize_task": {},
            "input_node_uris": [],
        }

    text_files = _collect_text_files(repo_dir)
    source_files = _collect_source_files(text_files)

    key_files_paths = _select_key_files(repo_dir, text_files)
    sample_files_paths = source_files[:_MAX_SAMPLE_FILES]

    key_files = [_to_file_content_entry(p, repo_dir) for p in key_files_paths]
    sample_files = [_to_file_content_entry(p, repo_dir) for p in sample_files_paths]

    file_contents = {
        item["path"]: item
        for item in (key_files + sample_files)
        if item.get("path")
    }

    package_info = _build_package_info(repo_dir)
    repository_context = _derive_repository_context(
        repo_uri=repo_uri,
        repo_dir=repo_dir,
        source_files=source_files,
        package_info=package_info,
    )

    full_name = repo_uri.removeprefix("repo://")
    owner, _, name = full_name.partition("/")
    repository_proto_like = {
        "name": name or repo_dir.name,
        "owner": owner,
        "full_name": full_name,
        "description": repository_context.get("description", ""),
        "language": repository_context.get("language", "unknown"),
        "topics": repository_context.get("project_types", []),
        "default_branch": "main",
        "clone_url": "",
        "html_url": "",
        "is_private": False,
        "size": sum(f.get("size", 0) for f in file_contents.values()),
        "forks_count": 0,
        "stargazers_count": 0,
        "watchers_count": 0,
        "open_issues_count": 0,
    }

    structure = _build_structure(repo_dir, text_files)

    initialize_task = {
        "repository": repository_proto_like,
        "structure": structure,
        "key_files": key_files,
        "sample_files": sample_files,
        "package_info": package_info,
    }

    node_lookup_paths = [
        _relative_posix(p, repo_dir)
        for p in sample_files_paths
    ]
    input_node_uris = await _resolve_input_node_uris(
        repo_uri=repo_uri,
        file_paths=node_lookup_paths,
        knowledge_graph=knowledge_graph,
        max_uris=_MAX_COMMENT_URIS,
    )

    comment_language = str(repository_context.get("language") or "python").lower()
    agent_configs: Dict[str, Any] = {
        "comments": {
            "input_node_uris": input_node_uris,
            "config": {
                "language": comment_language,
                "comment_public_only": False,
                "max_retries": 2,
                "check_grammar": False,
                "relevance_threshold": 0.4,
                "batch_size": 20,
            },
        }
    }

    task_data = {
        "repository": repository_proto_like,
        "repository_context": repository_context,
        "initialize_task": initialize_task,
        "structure": structure,
        "key_files": key_files,
        "sample_files": sample_files,
        "file_contents": file_contents,
        "package_info": package_info,
        "agent_configs": agent_configs,
    }

    return {
        "repo_dir": str(repo_dir),
        "repository_context": repository_context,
        "agent_configs": agent_configs,
        "task_data": task_data,
        "initialize_task": initialize_task,
        "input_node_uris": input_node_uris,
    }
