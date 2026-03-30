from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Set

_JSON_FENCE_PATTERN = re.compile(
    r"```(?:json|yaml|yml)?\\s*(\{.*\})\\s*```",
    re.IGNORECASE | re.DOTALL,
)
_REPO_URI_PATTERN = re.compile(r"repo://[A-Za-z0-9_./:#-]+", re.IGNORECASE)
_IDENTIFIER_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{1,}")
_CAMEL_CASE_PATTERN = re.compile(r"[A-Z]+(?=[A-Z][a-z]|[0-9]|$)|[A-Z]?[a-z]+|[0-9]+")

_URI_ENTITY_STOPWORDS = {
    "repo",
    "src",
    "main",
    "line",
    "anonymous",
    "callback",
    "arg",
    "class",
    "function",
    "endpoint",
    "java",
    "js",
    "ts",
    "py",
    "git",
}


@dataclass
class RepoArtifacts:
    """Container for generated artifacts for one repository run."""

    repo_name: str
    repo_dir: Path
    readme_text: str
    api_document: Optional[Dict[str, Any]]
    diagram_sources: Dict[str, str]
    orchestrator_result: Optional[Dict[str, Any]]
    knowledge_graph_entities: Optional[Set[str]]
    retrieval_context_quality: Optional[Dict[str, Any]]
    knowledge_graph_source: Optional[str] = None
    retrieval_context_source: Optional[str] = None

    @property
    def has_any_payload(self) -> bool:
        return bool(
            self.readme_text
            or self.api_document
            or self.diagram_sources
            or self.orchestrator_result
            or self.knowledge_graph_entities
            or self.retrieval_context_quality
        )


def default_artifacts_root(project_root: Path) -> Path:
    """Return the default location for orchestrator smoke artifacts."""
    return project_root / "tests" / "artifacts" / "orchestrator"


def discover_artifact_repositories(
    artifacts_root: Path,
    repo_name_filter: Optional[str] = None,
    max_repos: Optional[int] = None,
) -> List[RepoArtifacts]:
    """Discover repository folders and load known artifact types."""
    results: List[RepoArtifacts] = []
    if not artifacts_root.exists() or not artifacts_root.is_dir():
        return results

    normalized_filter = (repo_name_filter or "").strip().lower()

    for repo_dir in sorted(p for p in artifacts_root.iterdir() if p.is_dir()):
        repo_name = repo_dir.name
        if normalized_filter and normalized_filter not in repo_name.lower():
            continue

        artifacts = load_repo_artifacts(repo_dir)
        if not artifacts.has_any_payload:
            continue

        results.append(artifacts)
        if max_repos is not None and len(results) >= max_repos:
            break

    return results


def load_repo_artifacts(repo_dir: Path) -> RepoArtifacts:
    """Load README, API docs, UML diagrams, and orchestration result if present."""
    readme_text = ""
    for candidate in ("README.md", "readme.md"):
        path = repo_dir / candidate
        if path.exists():
            readme_text = _read_text(path)
            break

    api_document = None
    for candidate in (
        "api_documentation.json",
        "api_documentation.yaml",
        "openapi.json",
        "openapi.yaml",
    ):
        path = repo_dir / candidate
        if path.exists():
            api_document = _read_json_like_document(path)
            if api_document is not None:
                break

    diagram_sources: Dict[str, str] = {}
    for path in sorted(repo_dir.glob("*.mmd")):
        diagram_sources[path.name] = _read_text(path)

    orchestrator_result = None
    for candidate in ("orch_init_full_result.json", "orchestrator_output.json"):
        path = repo_dir / candidate
        if path.exists():
            orchestrator_result = _read_json_like_document(path)
            if orchestrator_result is not None:
                break

    knowledge_graph_entities: Optional[Set[str]] = None
    knowledge_graph_source: Optional[str] = None
    for candidate in (
        "kg_entities.json",
        "knowledge_graph_entities.json",
        "graph_entities.json",
    ):
        path = repo_dir / candidate
        if path.exists():
            entity_payload = _read_json_document(path)
            extracted = _extract_entity_inventory(entity_payload)
            if extracted:
                knowledge_graph_entities = extracted
                knowledge_graph_source = f"file:{candidate}"
                break

    if not knowledge_graph_entities and isinstance(orchestrator_result, dict):
        derived_entities = _derive_knowledge_graph_entities_from_orchestrator(orchestrator_result)
        if derived_entities:
            knowledge_graph_entities = derived_entities
            knowledge_graph_source = "derived:orchestrator_repo_uris"

    retrieval_context_quality = None
    retrieval_context_source: Optional[str] = None
    for candidate in (
        "context_quality.json",
        "retrieval_quality.json",
        "context_retrieval_quality.json",
    ):
        path = repo_dir / candidate
        if path.exists():
            retrieval_context_quality = _read_json_like_document(path)
            if retrieval_context_quality is not None:
                retrieval_context_source = f"file:{candidate}"
                break

    if retrieval_context_quality is None and isinstance(orchestrator_result, dict):
        derived_retrieval_quality = _derive_retrieval_context_quality_from_orchestrator(orchestrator_result)
        if derived_retrieval_quality is not None:
            retrieval_context_quality = derived_retrieval_quality
            retrieval_context_source = "derived:orchestrator_readme_metadata"

    return RepoArtifacts(
        repo_name=repo_dir.name,
        repo_dir=repo_dir,
        readme_text=readme_text,
        api_document=api_document,
        diagram_sources=diagram_sources,
        orchestrator_result=orchestrator_result,
        knowledge_graph_entities=knowledge_graph_entities,
        retrieval_context_quality=retrieval_context_quality,
        knowledge_graph_source=knowledge_graph_source,
        retrieval_context_source=retrieval_context_source,
    )


def _derive_knowledge_graph_entities_from_orchestrator(payload: Mapping[str, Any]) -> Set[str]:
    entities: Set[str] = set()
    repo_uris = _extract_repo_uris(payload)

    for uri in repo_uris:
        entities.update(_extract_entities_from_repo_uri(uri))

    return entities


def _derive_retrieval_context_quality_from_orchestrator(
    payload: Mapping[str, Any],
) -> Optional[Dict[str, Any]]:
    metadata = _lookup_nested_mapping(
        payload,
        (
            "agent_results",
            "doc_synthesizer",
            "metadata",
            "sub_agent_results",
            "readme",
            "metadata",
        ),
    )
    if metadata is None:
        return None

    retrieval_rounds = _coerce_non_negative_number(metadata.get("retrieval_rounds"))
    context_chunks = _coerce_non_negative_number(metadata.get("context_chunks"))
    planned_sections = _count_collection_items(metadata.get("planned_sections"))
    readme_outputs = _count_collection_items(metadata.get("readme_outputs"))

    if (
        retrieval_rounds == 0.0
        and context_chunks == 0.0
        and planned_sections == 0.0
        and readme_outputs == 0.0
    ):
        return None

    if planned_sections > 0.0:
        coverage_ratio = _clamp01(context_chunks / planned_sections)
    else:
        coverage_ratio = _clamp01(context_chunks / 10.0)

    file_hit_rate = _clamp01(context_chunks / 10.0)
    span_hit_rate = coverage_ratio
    symbol_hit_rate = _clamp01(0.5 * file_hit_rate + 0.5 * span_hit_rate)

    if context_chunks > 0.0 and retrieval_rounds > 0.0:
        precision_ratio = 1.0
    elif context_chunks > 0.0:
        precision_ratio = 0.5
    else:
        precision_ratio = 0.0

    return {
        "file_hit_rate": round(file_hit_rate, 4),
        "symbol_hit_rate": round(symbol_hit_rate, 4),
        "span_hit_rate": round(span_hit_rate, 4),
        "coverage_ratio": round(coverage_ratio, 4),
        "precision_ratio": round(precision_ratio, 4),
        "_derived_from": "orchestrator.agent_results.doc_synthesizer.metadata.sub_agent_results.readme.metadata",
        "_derivation_inputs": {
            "retrieval_rounds": round(retrieval_rounds, 4),
            "context_chunks": round(context_chunks, 4),
            "planned_sections": round(planned_sections, 4),
            "readme_outputs": round(readme_outputs, 4),
        },
    }


def _extract_repo_uris(value: Any) -> Set[str]:
    uris: Set[str] = set()

    def walk(node: Any) -> None:
        if isinstance(node, Mapping):
            for item in node.values():
                walk(item)
            return

        if isinstance(node, list):
            for item in node:
                walk(item)
            return

        if isinstance(node, str):
            for match in _REPO_URI_PATTERN.findall(node):
                uris.add(match)

    walk(value)
    return uris


def _extract_entities_from_repo_uri(uri: str) -> Set[str]:
    entities: Set[str] = set()

    for raw in _IDENTIFIER_PATTERN.findall(uri):
        normalized = raw.strip().lower()
        if len(normalized) >= 2 and normalized not in _URI_ENTITY_STOPWORDS:
            entities.add(normalized)

        for part in _CAMEL_CASE_PATTERN.findall(raw):
            candidate = part.strip().lower()
            if len(candidate) >= 2 and candidate not in _URI_ENTITY_STOPWORDS:
                entities.add(candidate)

    return entities


def _lookup_nested_mapping(payload: Mapping[str, Any], path: tuple[str, ...]) -> Optional[Dict[str, Any]]:
    current: Any = payload
    for part in path:
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]

    if isinstance(current, dict):
        return current
    return None


def _coerce_non_negative_number(value: Any) -> float:
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        return max(0.0, float(value))
    if isinstance(value, str):
        try:
            return max(0.0, float(value.strip()))
        except ValueError:
            return 0.0
    return 0.0


def _count_collection_items(value: Any) -> float:
    if isinstance(value, list):
        return float(len(value))

    numeric = _coerce_non_negative_number(value)
    return float(int(numeric)) if numeric > 0.0 else 0.0


def _clamp01(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="ignore")


def _read_json_like_document(path: Path) -> Optional[Dict[str, Any]]:
    parsed = _read_json_document(path)
    if isinstance(parsed, dict):
        return parsed
    return None


def _read_json_document(path: Path) -> Any:
    raw = _read_text(path)
    candidate = _extract_json_candidate(raw)
    if not candidate:
        return None

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        return None

    return parsed


def _extract_entity_inventory(payload: Any) -> Set[str]:
    entities: Set[str] = set()

    def add_entity(value: Any) -> None:
        if not isinstance(value, str):
            return

        text = value.strip()
        if not text:
            return

        candidate = text.split("::")[-1]
        candidate = candidate.split(".")[-1]
        candidate = candidate.strip().lower()
        if len(candidate) >= 2:
            entities.add(candidate)

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                key_norm = str(key).strip().lower()
                if key_norm in {
                    "entity",
                    "entities",
                    "name",
                    "names",
                    "node",
                    "nodes",
                    "symbol",
                    "symbols",
                    "label",
                    "labels",
                    "id",
                    "ids",
                    "qualified_name",
                    "qualified_names",
                    "items",
                    "records",
                }:
                    walk(item)
                elif isinstance(item, (dict, list, str)):
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
        else:
            add_entity(value)

    walk(payload)
    return entities


def _extract_json_candidate(raw: str) -> Optional[str]:
    text = raw.strip()
    if not text:
        return None

    fenced = _JSON_FENCE_PATTERN.search(text)
    if fenced:
        return fenced.group(1).strip()

    if text.startswith("{") and text.endswith("}"):
        return text

    start = text.find("{")
    end = text.rfind("}")
    if start >= 0 and end > start:
        return text[start : end + 1]

    return None
