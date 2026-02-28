"""Data-processing utilities for README context assembly.

These are pure (or near-pure) functions that transform raw KG context
chunks into the structured ``RepositoryContext`` used by generation
prompts.  Extracted from ``nodes.py`` for SRP / maintainability.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

from .state import ContextChunk, RepositoryContext

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------- #
# Directory-tree builder                                                  #
# ---------------------------------------------------------------------- #

def build_directory_tree(
    file_paths: List[str], max_depth: int = 5, max_files: int = 200
) -> str:
    """Build an ASCII directory tree from a flat list of file paths."""
    if not file_paths:
        return "Not available"

    tree: Dict[str, Any] = {}
    for fp in sorted(file_paths)[:max_files]:
        if not fp:
            continue
        parts = fp.replace("\\", "/").strip("/").split("/")
        node = tree
        for part in parts[:max_depth]:
            node = node.setdefault(part, {})

    lines: List[str] = []

    def _render(subtree: Dict[str, Any], prefix: str = "") -> None:
        entries = sorted(subtree.keys(), key=lambda k: (not bool(subtree[k]), k))
        for i, name in enumerate(entries):
            connector = "├── " if i < len(entries) - 1 else "└── "
            if subtree[name]:
                lines.append(f"{prefix}{connector}{name}/")
                extension = "│   " if i < len(entries) - 1 else "    "
                _render(subtree[name], prefix + extension)
            else:
                lines.append(f"{prefix}{connector}{name}")

    _render(tree)
    return "\n".join(lines) if lines else "Not available"


# ---------------------------------------------------------------------- #
# Context-chunks → RepositoryContext                                      #
# ---------------------------------------------------------------------- #

def context_chunks_to_repository_context(
    context_chunks: List[ContextChunk],
) -> RepositoryContext:
    """Synthesise a ``RepositoryContext`` from raw context chunks.

    Best-effort: scans through context data looking for recognisable
    fields (name, description, languages, files, deps, etc.) and
    assembles them into the ``RepositoryContext`` TypedDict so that
    the generation prompts have a structured view.
    """
    ctx: RepositoryContext = {
        "name": "Unknown",
        "description": None,
        "tech_stack": [],
        "main_languages": [],
        "entry_points": [],
        "files": [],
        "directory_structure": "",
        "dependencies": [],
        "core_components": [],
        "key_features": [],
        "has_cli": False,
        "has_api": False,
        "has_tests": False,
        "license_type": None,
        "package_manager": None,
        "scripts": {},
        "config_files": [],
        "project_types": [],
        "detected_badges": [],
    }

    all_files: List[str] = []
    all_deps: List[str] = []
    all_langs: List[str] = []
    all_features: List[str] = []
    core_components: List[Dict[str, Any]] = []

    for chunk in context_chunks:
        data = chunk.get("data")
        if data is None:
            continue

        # data might be a JSON string — try to parse it
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                continue

        # Handle list of records
        records = data if isinstance(data, list) else [data]

        for rec in records:
            if not isinstance(rec, dict):
                continue

            # Repository-level metadata
            if rec.get("name") and ctx["name"] == "Unknown":
                ctx["name"] = rec["name"]
            if rec.get("description") and not ctx["description"]:
                ctx["description"] = rec["description"]
            if rec.get("license"):
                ctx["license_type"] = rec["license"]

            # Files
            if rec.get("files"):
                all_files.extend(
                    f for f in rec["files"] if f and f not in all_files
                )
            if rec.get("file_path"):
                fp = rec["file_path"]
                if fp not in all_files:
                    all_files.append(fp)
            if rec.get("path"):
                fp = rec["path"]
                if fp not in all_files:
                    all_files.append(fp)

            # Languages
            if rec.get("languages"):
                for lang in rec["languages"]:
                    if lang and lang not in all_langs:
                        all_langs.append(lang)
            if rec.get("language"):
                lang = rec["language"]
                if lang and lang not in all_langs:
                    all_langs.append(lang)

            # Dependencies
            if rec.get("deps"):
                all_deps.extend(
                    d for d in rec["deps"] if d and d not in all_deps
                )
            if rec.get("dependencies"):
                dep_list = rec["dependencies"]
                if isinstance(dep_list, list):
                    all_deps.extend(
                        d for d in dep_list if d and d not in all_deps
                    )

            # Core components
            if rec.get("references") and rec.get("path"):
                core_components.append({
                    "name": rec.get("name", ""),
                    "path": rec["path"],
                    "references": rec["references"],
                })

            # Entry points
            if rec.get("entry_points"):
                for ep in rec["entry_points"]:
                    if ep and ep not in ctx["entry_points"]:
                        ctx["entry_points"].append(ep)

            # Feature / purpose summaries
            purpose = rec.get("summary_purpose") or rec.get("purpose")
            if purpose and isinstance(purpose, str):
                all_features.append(purpose)
            feature_domain = rec.get("feature_domain") or rec.get(
                "summary_feature_domain"
            )
            if feature_domain and isinstance(feature_domain, str):
                all_features.append(feature_domain)

            # Cluster metadata often has a "purpose" key
            cluster_name = rec.get("cluster_name")
            if cluster_name and purpose:
                all_features.append(f"{cluster_name}: {purpose}")

            # API / CLI / Test signals
            fp_lower = (rec.get("file_path") or rec.get("path") or "").lower()
            if "/api/" in fp_lower or "/routes/" in fp_lower:
                ctx["has_api"] = True
            if "/cli/" in fp_lower or "/__main__" in fp_lower:
                ctx["has_cli"] = True
            if "/test/" in fp_lower or "/tests/" in fp_lower:
                ctx["has_tests"] = True

    # Deduplicate
    ctx["files"] = list(dict.fromkeys(all_files))
    ctx["main_languages"] = list(dict.fromkeys(all_langs))
    ctx["dependencies"] = list(dict.fromkeys(all_deps))
    ctx["tech_stack"] = list(dict.fromkeys(all_deps))  # alias
    ctx["key_features"] = list(dict.fromkeys(all_features))[:20]
    ctx["core_components"] = core_components[:10]
    ctx["directory_structure"] = build_directory_tree(ctx["files"])

    # Simple package-manager heuristic
    file_names = [f.rsplit("/", 1)[-1] if "/" in f else f for f in all_files]
    if "requirements.txt" in file_names or "setup.py" in file_names:
        ctx["package_manager"] = "pip"
    elif "pyproject.toml" in file_names:
        ctx["package_manager"] = "poetry"
    elif "package.json" in file_names:
        ctx["package_manager"] = "npm"
    elif "Cargo.toml" in file_names:
        ctx["package_manager"] = "cargo"
    elif "go.mod" in file_names:
        ctx["package_manager"] = "go"
    elif "pom.xml" in file_names:
        ctx["package_manager"] = "maven"
    else:
        ctx["package_manager"] = "unknown"

    # Detect project types
    deps_lower = {d.lower() for d in all_deps}
    if ctx["has_api"]:
        ctx["project_types"].append("api")
    if ctx["has_cli"]:
        ctx["project_types"].append("cli")
    if deps_lower & {"react", "vue", "angular", "next", "svelte"}:
        ctx["project_types"].append("frontend")
    if any(
        kw in f.lower()
        for f in all_files
        for kw in ("dockerfile", "terraform", ".tf", "helm")
    ):
        ctx["project_types"].append("infrastructure")
    if not ctx["project_types"]:
        ctx["project_types"].append("library")

    return ctx


# ---------------------------------------------------------------------- #
# Context digest (compact summary for LLM gap-fill)                       #
# ---------------------------------------------------------------------- #

def build_context_digest(
    context_chunks: List[ContextChunk], max_chars: int = 3000
) -> str:
    """Build a compact text digest of collected context for the gap-fill LLM.

    Instead of dumping raw JSON, produces a short summary per chunk
    so the LLM can quickly identify what's covered vs. missing.
    """
    lines: List[str] = []
    used = 0
    for i, e in enumerate(context_chunks, 1):
        source = e.get("source", "?")
        query = e.get("query", "?")[:120]
        data_str = str(e.get("data", ""))

        # Try to extract a useful preview
        try:
            data = json.loads(data_str) if isinstance(data_str, str) else data_str
        except (json.JSONDecodeError, TypeError):
            data = data_str

        if isinstance(data, list):
            preview = f"{len(data)} records"
            if data and isinstance(data[0], dict):
                keys = list(data[0].keys())[:4]
                preview += f" (keys: {', '.join(keys)})"
        elif isinstance(data, dict):
            if "error" in data:
                preview = f"ERROR: {data['error'][:80]}"
            else:
                keys = list(data.keys())[:5]
                preview = f"dict with keys: {', '.join(keys)}"
        else:
            preview = str(data)[:150]

        line = f"  {i}. [{source}] {query} → {preview}"
        if used + len(line) > max_chars:
            lines.append(f"  ... ({len(context_chunks) - i + 1} more chunks)")
            break
        lines.append(line)
        used += len(line)

    return "\n".join(lines) if lines else "(no context yet)"


# ---------------------------------------------------------------------- #
# Project-scope enrichment                                                #
# ---------------------------------------------------------------------- #

async def enrich_with_project_scope(
    context: RepositoryContext,
    repository_id: str,
) -> RepositoryContext:
    """Fetch sibling repos & project metadata from the relational DB
    and merge into *context*."""
    try:
        from ....infrastructure.persistence.relational_db.database_service import (
            get_project_for_repository,
            get_sibling_repositories,
        )

        project = await get_project_for_repository(repository_id)
        if project:
            context["project_name"] = project.get("name")
            context["project_description"] = project.get("description")
            siblings = await get_sibling_repositories(
                repository_id, include_self=False
            )
            context["sibling_repositories"] = siblings or []
            logger.info(
                "Project-scope enrichment: project=%s, siblings=%d",
                context.get("project_name"),
                len(context.get("sibling_repositories", [])),
            )
        else:
            logger.warning(
                "project_scope=True but no project found for repo %s",
                repository_id,
            )
    except Exception:
        logger.exception("Failed to enrich context with project scope")
    return context
