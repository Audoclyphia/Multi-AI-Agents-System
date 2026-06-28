"""Artifact loaders and derivation helpers for deterministic evaluation.

This module discovers repository artifact folders and loads normalized payloads
for README/API/UML/orchestrator/KG/retrieval inputs consumed by eval metrics.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Set

from .kg_coverage import (
    EntityRecord,
    RelationRecord,
    extract_entity_records_from_payload,
    extract_relations_from_payload,
)

_JSON_FENCE_PATTERN = re.compile(
    r"```(?:json|yaml|yml)?\s*(\{.*\})\s*```",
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

_DOCUMENT_TYPES = ("readme", "api", "uml")
_ENTITY_VALUE_KEYS = {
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
    "file_path",
    "module",
    "kind",
    "cluster_name",
    "operationid",
    "tags",
}
_GENERIC_ENTITY_STOPWORDS = _URI_ENTITY_STOPWORDS | {
    "source",
    "query",
    "data",
    "rows",
    "row",
    "purpose",
    "feature",
    "domain",
    "language",
    "relevant",
    "sections",
    "repo_id",
    "json",
    "true",
    "false",
    "null",
    "http",
    "https",
}


@dataclass
class RepoArtifacts:
    """Container for generated artifacts for one repository run."""

    repo_name: str
    repo_dir: Path
    readme_text: str
    api_document: Optional[Dict[str, Any]]
    diagram_sources: Dict[str, str]
    diagram_renders: Dict[str, str]
    orchestrator_result: Optional[Dict[str, Any]]
    knowledge_graph_entities: Optional[Set[str]]
    knowledge_graph_entities_by_document_type: Optional[Dict[str, Set[str]]]
    knowledge_graph_entity_records: List[EntityRecord] = field(default_factory=list)
    knowledge_graph_relations: List[RelationRecord] = field(default_factory=list)
    knowledge_graph_relations_by_document_type: Optional[Dict[str, List[RelationRecord]]] = None
    retrieval_context_quality: Optional[Dict[str, Any]] = None
    comments_result: Optional[Dict[str, Any]] = None
    changelog_text: Optional[str] = None
    knowledge_graph_source: Optional[str] = None
    knowledge_graph_document_type_source: Optional[str] = None
    retrieval_context_source: Optional[str] = None
    lifecycle_stage: str = "unknown"
    experiment_batch: Optional[str] = None
    # Real list of source files touched in this update run (from upstream git
    # diff). Used as the denominator for comment file_coverage_ratio so the
    # metric reflects coverage of actually-changed files, not whatever the
    # agent happened to report. None when no manifest is available.
    touched_files: Optional[List[str]] = None

    @property
    def has_any_payload(self) -> bool:
        """Return True when at least one artifact payload is available."""
        return bool(
            self.readme_text
            or self.api_document
            or self.diagram_sources
            or self.diagram_renders
            or self.orchestrator_result
            or self.knowledge_graph_entities
            or self.knowledge_graph_entities_by_document_type
            or self.retrieval_context_quality
            or self.comments_result
            or self.changelog_text
        )

    @property
    def content_fingerprint(self) -> str:
        """Compute a content-based fingerprint for duplicate detection.

        Uses SHA-256 of concatenated README text, API document JSON, and
        diagram source content. Two artifact folders with identical generated
        content will produce the same fingerprint regardless of folder name.
        """
        hasher = hashlib.sha256()
        hasher.update((self.readme_text or "").encode("utf-8"))
        if self.api_document:
            hasher.update(json.dumps(self.api_document, sort_keys=True).encode("utf-8"))
        for name in sorted(self.diagram_sources.keys()):
            hasher.update(name.encode("utf-8"))
            hasher.update(self.diagram_sources[name].encode("utf-8"))
        return hasher.hexdigest()


def default_artifacts_root(project_root: Path) -> Path:
    """Return the default location for orchestrator smoke artifacts."""
    return project_root / "tests" / "artifacts" / "orchestrator"


def discover_artifact_repositories(
    artifacts_root: Path,
    repo_name_filter: Optional[str] = None,
    max_repos: Optional[int] = None,
    include_experiments: bool = True,
) -> List[RepoArtifacts]:
    """Discover repository folders and load known artifact types.

    Duplicate detection: if two artifact folders produce the same content
    fingerprint (identical README + API + UML), only the first one is included.
    This prevents inflating repo_count when init and update folders contain
    identical generated artifacts.
    """
    results: List[RepoArtifacts] = []
    seen_fingerprints: Dict[str, str] = {}  # fingerprint -> first repo_name
    if not artifacts_root.exists() or not artifacts_root.is_dir():
        return results

    normalized_filter = (repo_name_filter or "").strip().lower()

    for repo_dir in _iter_candidate_repo_dirs(
        artifacts_root,
        include_experiments=include_experiments,
    ):
        repo_name = repo_dir.name
        if normalized_filter and normalized_filter not in repo_name.lower():
            continue

        artifacts = load_repo_artifacts(repo_dir)
        if not artifacts.has_any_payload:
            continue

        # Duplicate detection: skip artifacts with identical content to a
        # previously seen folder. This catches the common case where an
        # _update folder is a copy of the _init folder with no real changes.
        fingerprint = artifacts.content_fingerprint
        if fingerprint in seen_fingerprints:
            first_name = seen_fingerprints[fingerprint]
            # Keep both if lifecycle stages differ
            first_artifact = next((a for a in results if a.repo_name == first_name), None)
            if first_artifact and artifacts.lifecycle_stage != first_artifact.lifecycle_stage:
                seen_fingerprints[fingerprint] = repo_name  # update to latest
                results.append(artifacts)
                continue
            print(
                f"  [dedup] Skipping '{repo_name}': identical content to "
                f"'{first_name}' (fingerprint match)"
            )
            continue
        seen_fingerprints[fingerprint] = repo_name

        results.append(artifacts)
        if max_repos is not None and len(results) >= max_repos:
            break

    return results


def _iter_candidate_repo_dirs(
    artifacts_root: Path,
    include_experiments: bool,
) -> List[Path]:
    """Enumerate direct repo dirs plus optional experiments/* nested repos.

    Only audoclyphia-evals_* folders (and genuine update-run folders) pass the
    allowlist below. This excludes the experiment/personal/mock pollution that
    was inflating repo_count and corrupting aggregates (AbanobEssam19*,
    Daniel-Sameh_*, test_*, OLD*, NEW*, owner_repo, empty dirs).
    """
    candidates: List[Path] = []
    for path in sorted(p for p in artifacts_root.iterdir() if p.is_dir()):
        if path.name.lower() != "experiments":
            if _is_eval_repo_dir(path):
                candidates.append(path)
            continue

        if not include_experiments:
            continue

        for batch_dir in sorted(p for p in path.iterdir() if p.is_dir()):
            nested = [p for p in sorted(batch_dir.iterdir()) if p.is_dir() and _is_eval_repo_dir(p)]
            if nested:
                candidates.extend(nested)

    return candidates


# Org prefix for the canonical eval repos. Non-matching folders are only kept
# when they provably ran the update workflow (CHANGELOG + valid orchestrator).
EVAL_ORG_PREFIX = "audoclyphia-evals_"

# Known experiment / personal / fixture org prefixes that must NEVER be
# evaluated, even if they happen to contain a genuine update-run result.
# These were the pollution source inflating repo_count from ~13 to ~67.
_EXCLUDED_ORG_PREFIXES = (
    "abanobessam19",     # experiment batches (both __ and _ spellings)
    "daniel-sameh_",     # personal repos
    "test_comments",     # mock fixtures
    "test_",             # generic test fixtures
    "owner_repo",        # placeholder run
)


def _is_eval_repo_dir(repo_dir: Path) -> bool:
    """Allowlist: audoclyphia-evals_* OR a genuine update-run folder.

    A genuine update-run folder must have BOTH a CHANGELOG.md and a valid
    orchestrator result with task_type=='update'. This keeps real update
    outputs from other orgs while excluding experiments/personal/mock dirs.
    """
    name = repo_dir.name
    lowered = name.lower()

    # Hard exclusion for known experiment/personal/mock orgs regardless of
    # their contents.
    if any(lowered.startswith(prefix) for prefix in _EXCLUDED_ORG_PREFIXES):
        return False

    if name.startswith(EVAL_ORG_PREFIX):
        # Still drop OLD*/NEW* prefixed variants even inside the org prefix.
        if lowered.startswith("old" + EVAL_ORG_PREFIX) or lowered.startswith("new" + EVAL_ORG_PREFIX):
            return False
        return True

    # Non-org folder: only accept if it is a real update run.
    has_changelog = any(
        f for f in repo_dir.glob("*.md") if "changelog" in f.name.lower()
    )
    if not has_changelog:
        return False
    orch: Any = None
    for candidate in ("orch_init_full_result.json", "orchestrator_output.json"):
        path = repo_dir / candidate
        if path.exists():
            orch = _read_json_like_document(path)
            if orch is not None:
                break
    if not isinstance(orch, dict):
        return False
    task_type = str(orch.get("task_type", "")).strip().lower()
    return task_type in {"update", "regenerate", "refix"}


def discover_eval_repos(
    artifacts_root: Optional[Path] = None,
    repo_name_filter: Optional[str] = None,
    max_repos: Optional[int] = None,
    require_stage: Optional[str] = None,
) -> List[RepoArtifacts]:
    """Shared discovery used by BOTH the deterministic evaluator and the RAGAS lanes.

    Applies the same audoclyphia-evals allowlist + genuine-update inclusion +
    payload guard everywhere, so lanes and the deterministic track can never
    diverge on which repos count. ``require_stage`` filters by lifecycle
    ('initialize'/'update'); ``repo_name_filter`` is a case-insensitive
    substring.
    """
    if artifacts_root is None:
        artifacts_root = default_artifacts_root(_project_root_loaders())
    normalized_filter = (repo_name_filter or "").strip().lower()
    artifacts = discover_artifact_repositories(
        artifacts_root=artifacts_root,
        repo_name_filter=repo_name_filter,
        max_repos=max_repos,
        include_experiments=False,
    )
    out: List[RepoArtifacts] = []
    for art in artifacts:
        if require_stage and art.lifecycle_stage != require_stage:
            continue
        if normalized_filter and normalized_filter not in art.repo_name.lower():
            continue
        out.append(art)
    return out


def _project_root_loaders() -> Path:
    """Return project-root directory (parent of evals package)."""
    return Path(__file__).resolve().parents[1]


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
    # 1. Standalone .mmd files at repo root
    for path in sorted(repo_dir.glob("*.mmd")):
        diagram_sources[path.name] = _read_text(path)
    # 2. Standalone .mmd files inside docs/ subdirectory (where the system writes them)
    docs_dir = repo_dir / "docs"
    if docs_dir.is_dir():
        for path in sorted(docs_dir.glob("*.mmd")):
            diagram_sources[f"docs/{path.name}"] = _read_text(path)

    # 3. Mermaid fenced blocks embedded inside root-level markdown files
    for path in sorted(repo_dir.glob("*.md")):
        text = _read_text(path)
        blocks = re.findall(r"```mermaid\s*\n(.*?)\n```", text, re.IGNORECASE | re.DOTALL)
        for i, block in enumerate(blocks):
            diagram_sources[f"{path.name}_mermaid_{i}.mmd"] = block
    # 4. Mermaid fenced blocks inside docs/**/*.md
    if docs_dir.is_dir():
        for path in sorted(docs_dir.rglob("*.md")):
            text = _read_text(path)
            blocks = re.findall(r"```mermaid\s*\n(.*?)\n```", text, re.IGNORECASE | re.DOTALL)
            for i, block in enumerate(blocks):
                diagram_sources[f"docs/{path.name}_mermaid_{i}.mmd"] = block

    diagram_renders: Dict[str, str] = {}
    for path in sorted(repo_dir.glob("*.svg")):
        diagram_renders[path.name] = _read_text(path)

    # Deduplicate diagram sources by content hash. The same diagram frequently
    # appears both as a standalone docs/*.mmd file AND as a ```mermaid block
    # embedded in ARCHITECTURE.md. Counting both inflates diagram_count and
    # dilutes per-diagram metrics. When two sources share a normalized content
    # hash, keep the standalone (.mmd) entry and drop the embedded duplicate.
    diagram_sources = _dedupe_diagram_sources(diagram_sources)

    orchestrator_result = None
    for candidate in ("orch_init_full_result.json", "orchestrator_output.json"):
        path = repo_dir / candidate
        if path.exists():
            orchestrator_result = _read_json_like_document(path)
            if orchestrator_result is not None:
                break

    if orchestrator_result is None:
        orchestrator_result = _synthesize_orchestrator_result_from_clear_metrics(
            repo_dir, readme_text, api_document, diagram_sources
        )

    lifecycle_stage = _infer_lifecycle_stage(repo_dir.name, orchestrator_result)
    experiment_batch = _infer_experiment_batch(repo_dir)

    knowledge_graph_entities: Optional[Set[str]] = None
    knowledge_graph_entities_by_document_type: Optional[Dict[str, Set[str]]] = None
    knowledge_graph_entity_records: List[EntityRecord] = []
    knowledge_graph_relations: List[RelationRecord] = []
    knowledge_graph_relations_by_document_type: Optional[Dict[str, List[RelationRecord]]] = None
    knowledge_graph_source: Optional[str] = None
    knowledge_graph_document_type_source: Optional[str] = None
    for candidate in (
        "kg_entities.json",
        "knowledge_graph_entities.json",
        "graph_entities.json",
    ):
        path = repo_dir / candidate
        if path.exists():
            entity_payload = _read_json_document(path)
            extracted = _extract_entity_inventory(entity_payload)
            entities_by_document_type = _extract_document_type_entity_inventory(entity_payload)
            entity_records = extract_entity_records_from_payload(entity_payload)
            relations = extract_relations_from_payload(entity_payload)
            relations_by_doc_type = _extract_document_type_relation_inventory(entity_payload)
            if extracted:
                knowledge_graph_entities = extracted
                knowledge_graph_source = f"file:{candidate}"
            if entities_by_document_type:
                knowledge_graph_entities_by_document_type = entities_by_document_type
                knowledge_graph_document_type_source = f"file:{candidate}:document-type"
            if entity_records:
                knowledge_graph_entity_records = entity_records
            if relations:
                knowledge_graph_relations = relations
            if relations_by_doc_type:
                knowledge_graph_relations_by_document_type = relations_by_doc_type
            if knowledge_graph_entities is not None or knowledge_graph_entities_by_document_type is not None:
                break

    # NOTE: The previous fallback that derived KG entities from repo:// URIs inside
    # the orchestrator output has been removed. That approach was circular — the
    # output being evaluated became its own ground truth, making truthfulness
    # checks tautological. Truthfulness can only be validated when an external
    # kg_entities.json (produced by the indexing pipeline from source code) is
    # present. Without it, truthfulness_validated=0.0 and score uses base_score
    # only, which is the correct behavior.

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

    # Extract comments result from orchestrator
    comments_result: Optional[Dict[str, Any]] = None
    if isinstance(orchestrator_result, dict):
        agent_results = orchestrator_result.get("agent_results")
        if isinstance(agent_results, dict):
            doc_synth = agent_results.get("doc_synthesizer")
            if isinstance(doc_synth, dict):
                metadata = doc_synth.get("metadata")
                if isinstance(metadata, dict):
                    sub_agent_results = metadata.get("sub_agent_results")
                    if isinstance(sub_agent_results, dict):
                        comments_result = sub_agent_results.get("comments")

    # Normalize the comments payload so the evaluator works regardless of which
    # agent version produced it. The current agent emits
    #   file_results[].{file_path, updated_content, patches[].comment_text}
    # while the evaluator historically read
    #   file_results[].patches[].new_content.
    comments_result = _normalize_comments_result(comments_result)

    # Extract changelog text
    changelog_text: Optional[str] = None
    # First try standalone CHANGELOG.md file
    for candidate in ("CHANGELOG.md", "changelog.md", "CHANGELOG"):
        path = repo_dir / candidate
        if path.exists():
            changelog_text = _read_text(path)
            break
    
    # If not found as file, try from orchestrator result
    if not changelog_text and isinstance(orchestrator_result, dict):
        raw_changelog = orchestrator_result.get("changelog")
        if isinstance(raw_changelog, str):
            changelog_text = raw_changelog
        elif isinstance(raw_changelog, dict):
            content = raw_changelog.get("content") or raw_changelog.get("changelog_content")
            if isinstance(content, str):
                changelog_text = content

    return RepoArtifacts(
        repo_name=repo_dir.name,
        repo_dir=repo_dir,
        readme_text=readme_text,
        api_document=api_document,
        diagram_sources=diagram_sources,
        diagram_renders=diagram_renders,
        orchestrator_result=orchestrator_result,
        knowledge_graph_entities=knowledge_graph_entities,
        knowledge_graph_entities_by_document_type=knowledge_graph_entities_by_document_type,
        knowledge_graph_entity_records=knowledge_graph_entity_records,
        knowledge_graph_relations=knowledge_graph_relations,
        knowledge_graph_relations_by_document_type=knowledge_graph_relations_by_document_type,
        retrieval_context_quality=retrieval_context_quality,
        comments_result=comments_result,
        changelog_text=changelog_text,
        knowledge_graph_source=knowledge_graph_source,
        knowledge_graph_document_type_source=knowledge_graph_document_type_source,
        retrieval_context_source=retrieval_context_source,
        lifecycle_stage=lifecycle_stage,
        experiment_batch=experiment_batch,
        touched_files=_load_touched_files_manifest(repo_dir),
    )


def _derive_knowledge_graph_entities_from_orchestrator(payload: Mapping[str, Any]) -> Set[str]:
    """DEPRECATED: Was deriving KG entities from orchestrator output URIs.

    This function previously extracted entities from repo:// URIs found inside
    orchestrator output payloads and used them as ground truth for truthfulness
    validation. This created a circular evaluation where the output validated
    itself. The function is preserved for backward compatibility but now
    always returns an empty set.
    """
    # Intentionally returns empty to prevent circular truthfulness evaluation.
    # KG entities must come from an external source (kg_entities.json) produced
    # by the indexing pipeline from the actual source code.
    return set()


def _infer_lifecycle_stage(repo_name: str, orchestrator_result: Optional[Mapping[str, Any]]) -> str:
    """Infer lifecycle stage (initialize/update/unknown) from name and payload."""
    name = str(repo_name or "").strip().lower()

    if isinstance(orchestrator_result, Mapping):
        task_type = str(orchestrator_result.get("task_type", "")).strip().lower()
        if task_type in {"initialize", "update"}:
            return task_type
        if task_type in {"regenerate", "refix"}:
            return "update"

    if "_update" in name or name.endswith("update"):
        return "update"
    if "_regen" in name or "regenerate" in name:
        return "update"
    if "_refix" in name or "refix" in name:
        return "update"
    if "_init" in name or "initialize" in name:
        return "initialize"
    
    # Audoclyphia evals without _update suffix are initialize-mode workflows
    if "audoclyphia-evals" in name and "_update" not in name:
        return "initialize"

    return "unknown"


def _synthesize_orchestrator_result_from_clear_metrics(
    repo_dir: Path,
    readme_text: str,
    api_document: Optional[Dict[str, Any]],
    diagram_sources: Dict[str, str],
) -> Optional[Dict[str, Any]]:
    """Synthesize orchestrator result if clear_metrics.json exists but orchestrator json is missing."""
    clear_metrics_path = repo_dir / "clear_metrics.json"
    if not clear_metrics_path.exists():
        return None
    try:
        metrics = json.loads(clear_metrics_path.read_text(encoding="utf-8"))
    except Exception:
        return None

    # Inferred agents ran
    agents_ran = []
    if readme_text:
        agents_ran.append("readme")
    if api_document:
        agents_ran.append("api")
    if diagram_sources:
        agents_ran.append("uml")

    # Add changelog if CHANGELOG.md exists
    changelog_path = next(
        (repo_dir / name for name in ("CHANGELOG.md", "changelog.md", "CHANGELOG")
         if (repo_dir / name).exists()),
        None,
    )
    if changelog_path is not None:
        agents_ran.append("changelog")

    # Add comments if source files matching fallback patterns exist
    from evals.lanes.test_comments_quality import FALLBACK_FILE_PATTERNS
    repo_name = repo_dir.name
    fallback_patterns = FALLBACK_FILE_PATTERNS.get(repo_name, [])
    found_files = []
    for pattern in fallback_patterns:
        fpath = repo_dir / pattern
        if fpath.exists():
            try:
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except Exception:
                content = ""
            found_files.append({
                "file": pattern,
                "patches": [{"new_content": content[:3000]}],
            })

    if found_files:
        agents_ran.append("comments")

    # Inferred sub_agent_results
    sub_agent_results = {}
    for agent in agents_ran:
        if agent == "changelog":
            sub_agent_results[agent] = {
                "status": "success",
                "message": "Synthesized from CHANGELOG.md file existence"
            }
        elif agent == "comments":
            sub_agent_results[agent] = {
                "status": "success",
                "message": "Synthesized from fallback source file existence",
                "file_results": found_files,
            }
        else:
            sub_agent_results[agent] = {
                "status": "success",
                "message": "Synthesized from clear_metrics and file existence"
            }

    # Inferred doc_synthesizer status
    doc_synth_status = "success"
    reliability = metrics.get("reliability", {})
    if reliability.get("doc_generation_success_rate", 1.0) < 1.0:
        doc_synth_status = "failed"

    # Build agent_results
    agent_results = {
        "doc_synthesizer": {
            "status": doc_synth_status,
            "metadata": {
                "sub_agent_results": sub_agent_results
            }
        }
    }

    # Determine task_type
    task_type = "initialize"
    name = repo_dir.name.lower()
    if "_update" in name or name.endswith("update") or "_regen" in name or "regenerate" in name:
        task_type = "update"

    return {
        "task_id": metrics.get("run_id", "synthesized-run-id"),
        "repository_id": metrics.get("repo_name", repo_dir.name),
        "task_type": task_type,
        "agents_ran": agents_ran,
        "agent_results": agent_results,
        "documentation": readme_text,
    }


def _infer_experiment_batch(repo_dir: Path) -> Optional[str]:
    """Infer experiment batch identifier from repository directory path."""
    parts = list(repo_dir.parts)
    lower_parts = [p.lower() for p in parts]
    for idx, part in enumerate(lower_parts):
        if part == "experiments" and idx + 1 < len(parts):
            return parts[idx + 1]
    return None


def _normalize_comments_result(
    comments_result: Optional[Dict[str, Any]],
) -> Optional[Dict[str, Any]]:
    """Normalize a comments-agent payload so evaluate_comments_quality can read it.

    Handles three known shapes:
      1. Current agent: file_results[].{file_path, updated_content,
         patches[].comment_text}
      2. Legacy / synthesized: file_results[].patches[].new_content
      3. Flat: top-level patches[].{comment_text, file_path}

    Produces a single shape where each ``file_results[].patches[].new_content``
    is populated, so the deterministic evaluator does not silently see zero
    patches (which was the root cause of the always-unavailable comments
    category). Top-level ``status`` is preserved.
    """
    if not isinstance(comments_result, dict):
        return comments_result

    file_results = comments_result.get("file_results")
    if not isinstance(file_results, list):
        # Some payloads keep a flat patches[] at the top level; regroup by
        # file_path so the evaluator's per-file loop has something to walk.
        flat_patches = comments_result.get("patches")
        if isinstance(flat_patches, list) and flat_patches:
            by_file: Dict[str, List[Dict[str, Any]]] = {}
            for patch in flat_patches:
                if not isinstance(patch, dict):
                    continue
                fp = patch.get("file_path") or "unknown"
                by_file.setdefault(fp, []).append(patch)
            file_results = [
                {"file_path": fp, "patches": patches} for fp, patches in by_file.items()
            ]
            normalized = dict(comments_result)
            normalized["file_results"] = file_results
            return normalized
        return comments_result

    normalized_file_results: List[Dict[str, Any]] = []
    for fr in file_results:
        if not isinstance(fr, dict):
            continue
        patches = fr.get("patches")
        if not isinstance(patches, list):
            patches = []
        normalized_patches: List[Dict[str, Any]] = []
        for patch in patches:
            if not isinstance(patch, dict):
                continue
            new_patch = dict(patch)
            # Backfill new_content from comment_text / updated_content so the
            # evaluator's new_content-based logic works on current payloads.
            if "new_content" not in new_patch:
                new_patch["new_content"] = (
                    patch.get("comment_text")
                    or fr.get("updated_content")
                    or ""
                )
            normalized_patches.append(new_patch)
        new_fr = dict(fr)
        new_fr["patches"] = normalized_patches
        normalized_file_results.append(new_fr)

    normalized = dict(comments_result)
    normalized["file_results"] = normalized_file_results
    return normalized


def _dedupe_diagram_sources(diagram_sources: Dict[str, str]) -> Dict[str, str]:
    """Collapse diagrams that appear as both standalone .mmd and markdown-embedded.

    The loader discovers the same diagram twice when a repo stores
    ``docs/foo.mmd`` AND embeds an identical ```` ```mermaid ```` block inside
    ``ARCHITECTURE.md``. Counting both inflates diagram_count and dilutes
    per-diagram metrics (syntax_ratio, relation_ratio, etc.). This dedupes by a
    normalized content hash, preferring the standalone ``.mmd`` entry (cleaner
    name, the canonical artifact) when a collision occurs.
    """
    def _content_key(text: str) -> str:
        # Normalize whitespace so trivial formatting differences don't defeat dedup.
        normalized = re.sub(r"\s+", " ", str(text or "")).strip().lower()
        return hashlib.sha256(normalized.encode("utf-8", errors="ignore")).hexdigest()

    keys_by_hash: Dict[str, str] = {}
    deduped: Dict[str, str] = {}
    for name, content in diagram_sources.items():
        h = _content_key(content)
        if h in keys_by_hash:
            existing_name = keys_by_hash[h]
            # Prefer the standalone .mmd file name over the embedded _mermaid_ name.
            is_standalone = "_mermaid_" not in str(name)
            existing_is_standalone = "_mermaid_" not in str(existing_name)
            if is_standalone and not existing_is_standalone:
                # Replace the embedded duplicate with the standalone entry.
                deduped.pop(existing_name, None)
                deduped[name] = content
                keys_by_hash[h] = name
            # else: keep the existing entry, drop this duplicate.
            continue
        keys_by_hash[h] = name
        deduped[name] = content
    return deduped


def _load_touched_files_manifest(repo_dir: Path) -> Optional[List[str]]:
    """Load the real touched-file list for an update repo, if a manifest exists.

    Reads ``touched_files.json`` (written by evals.diff_source from an upstream
    git diff). Returns the ``changed_files`` (or ``touched_files``) list, or
    None when no manifest is present.
    """
    manifest = repo_dir / "touched_files.json"
    if not manifest.exists():
        return None
    try:
        data = json.loads(manifest.read_text(encoding="utf-8", errors="ignore"))
    except Exception:
        return None
    if not isinstance(data, dict):
        return None
    raw = data.get("touched_files") or data.get("changed_files")
    if isinstance(raw, list):
        return [str(p) for p in raw if isinstance(p, str) and p]
    return None


def _derive_retrieval_context_quality_from_orchestrator(
    payload: Mapping[str, Any],
) -> Optional[Dict[str, Any]]:
    """Derive retrieval-quality proxy metrics from readme-agent metadata traces.

    IMPORTANT: These are heuristic density proxies, NOT true retrieval hit rates.
    True hit rates require ground-truth annotations of relevant files/symbols
    for each query. These proxies estimate retrieval quality from chunk counts
    and section coverage — they are useful for trend analysis but should not be
    reported as precision/recall in a research paper.
    """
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
        "_is_heuristic_proxy": True,
        "_limitations": (
            "These are chunk-density heuristic proxies, not true retrieval hit rates. "
            "file_hit_rate=clamp(chunks/10), span_hit_rate=coverage_ratio, "
            "symbol_hit_rate=avg(file,span). True evaluation requires ground-truth "
            "relevant-file annotations per query."
        ),
        "_derived_from": "orchestrator.agent_results.doc_synthesizer.metadata.sub_agent_results.readme.metadata",
        "_derivation_inputs": {
            "retrieval_rounds": round(retrieval_rounds, 4),
            "context_chunks": round(context_chunks, 4),
            "planned_sections": round(planned_sections, 4),
            "readme_outputs": round(readme_outputs, 4),
        },
    }


def _extract_repo_uris(value: Any) -> Set[str]:
    """Extract all repo:// URI strings from nested payload structures."""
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
    """Extract normalized identifier tokens from repo:// URI strings."""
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
    """Resolve nested mapping path and return dict value when present."""
    current: Any = payload
    for part in path:
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]

    if isinstance(current, dict):
        return current
    return None


def _coerce_non_negative_number(value: Any) -> float:
    """Coerce value into non-negative float (including bool/string inputs)."""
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
    """Return count-like float from list length or numeric scalar payload."""
    if isinstance(value, list):
        return float(len(value))

    numeric = _coerce_non_negative_number(value)
    return float(int(numeric)) if numeric > 0.0 else 0.0


def _clamp01(value: float) -> float:
    """Clamp numeric value to [0, 1] range."""
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _read_text(path: Path) -> str:
    """Read UTF-8 text file with permissive fallback on decode errors."""
    try:
        return path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return path.read_text(encoding="utf-8", errors="ignore")


def _read_json_like_document(path: Path) -> Optional[Dict[str, Any]]:
    """Read JSON or YAML document and enforce object root type."""
    if path.suffix.lower() in {".yaml", ".yml"}:
        try:
            import yaml
            parsed = yaml.safe_load(_read_text(path))
            if isinstance(parsed, dict):
                return parsed
            return None
        except Exception:
            return None

    parsed = _read_json_document(path)
    if isinstance(parsed, dict):
        return parsed
    return None


def _read_json_document(path: Path) -> Any:
    """Read and parse a JSON object embedded in plain or fenced text files."""
    raw = _read_text(path)
    candidate = _extract_json_candidate(raw)
    if not candidate:
        return None

    try:
        parsed = json.loads(candidate)
    except json.JSONDecodeError:
        return None

    return parsed

def _filter_public_entities(entities: Set[str]) -> Set[str]:
    """Remove implementation-detail symbols that high-level docs should not cover.

    Strips:
    - Dunder names  (``__init__``, ``__str__``, etc.)
    - Single-underscore private names  (``_format_str_once``, etc.)
    - Very short tokens (≤ 2 chars) that are too ambiguous to recall

    This prevents the recall metric from penalising excellent abstract
    documentation for legitimately omitting low-level implementation symbols.
    """
    filtered: Set[str] = set()
    for name in entities:
        stripped = name.strip()
        # Drop dunders
        if stripped.startswith("__"):
            continue
        # Drop leading-underscore private helpers
        if stripped.startswith("_"):
            continue
        # Drop very short tokens (single letters, two-char abbreviations)
        if len(stripped) <= 2:
            continue
        filtered.add(stripped)
    return filtered


def _extract_entity_inventory(payload: Any) -> Set[str]:
    """Extract normalized entity inventory tokens from arbitrary JSON payloads."""
    entities: Set[str] = set()


    def walk(value: Any, parent_key: str = "") -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                key_norm = str(key).strip().lower()
                if isinstance(item, (dict, list, str)):
                    walk(item, key_norm)
                elif key_norm in _ENTITY_VALUE_KEYS:
                    normalized = _normalize_entity_token(str(item))
                    if normalized:
                        entities.add(normalized)
        elif isinstance(value, list):
            for item in value:
                walk(item, parent_key)
        elif isinstance(value, str):
            text = value.strip()
            if not text:
                return

            json_candidate = _extract_json_candidate(text)
            if json_candidate:
                try:
                    parsed = json.loads(json_candidate)
                except json.JSONDecodeError:
                    parsed = None
                if parsed is not None:
                    walk(parsed, parent_key)
                    return

            for uri in _REPO_URI_PATTERN.findall(text):
                entities.update(_extract_entities_from_repo_uri(uri))

            for raw in _IDENTIFIER_PATTERN.findall(text):
                normalized = _normalize_entity_token(raw)
                if not normalized:
                    continue
                if parent_key and parent_key not in _ENTITY_VALUE_KEYS and normalized in _GENERIC_ENTITY_STOPWORDS:
                    continue
                entities.add(normalized)

    walk(payload)
    return entities


def _extract_document_type_relation_inventory(
    payload: Any,
) -> Optional[Dict[str, List[RelationRecord]]]:
    """Build per-document-type relation inventories from payload structure."""
    if not isinstance(payload, Mapping):
        return None

    explicit = payload.get("relations_by_document_type")
    if not isinstance(explicit, Mapping):
        return None

    output: Dict[str, List[RelationRecord]] = {}
    for document_type in _DOCUMENT_TYPES:
        if document_type not in explicit:
            continue
        rel_list = explicit.get(document_type)
        if not isinstance(rel_list, list):
            continue
        parsed: List[RelationRecord] = []
        for rel in rel_list:
            if not isinstance(rel, Mapping):
                continue
            src = str(rel.get("src") or "").strip()
            dst = str(rel.get("dst") or "").strip()
            rel_type = str(rel.get("type") or "USES").strip().upper()
            if src and dst:
                parsed.append(RelationRecord(src=src, dst=dst, rel_type=rel_type))
        if parsed:
            output[document_type] = parsed
    return output or None


def _extract_document_type_entity_inventory(payload: Any) -> Optional[Dict[str, Set[str]]]:
    """Build per-document-type KG entity inventories from payload structure."""
    if not isinstance(payload, Mapping):
        return None

    explicit_by_document_type = payload.get("entities_by_document_type")
    if not isinstance(explicit_by_document_type, Mapping):
        # Backward compatibility with older artifact format.
        explicit_by_document_type = payload.get("entities_by_doc")

    if isinstance(explicit_by_document_type, Mapping):
        explicit_entities_by_document_type: Dict[str, Set[str]] = {}
        for document_type in _DOCUMENT_TYPES:
            if document_type not in explicit_by_document_type:
                continue
            extracted = _extract_entity_inventory(explicit_by_document_type.get(document_type))
            # Apply public-entity filter so recall is not penalised for private/dunder symbols
            extracted = _filter_public_entities(extracted)
            if extracted:
                explicit_entities_by_document_type[document_type] = extracted
        if explicit_entities_by_document_type:
            return explicit_entities_by_document_type

    entries = payload.get("entities")
    if not isinstance(entries, list):
        return None

    entities_by_document_type: Dict[str, Set[str]] = {
        document_type: set() for document_type in _DOCUMENT_TYPES
    }
    for entry in entries:
        if not isinstance(entry, Mapping):
            continue

        document_types = _infer_document_types(entry)
        entry_entities = _extract_entity_inventory(entry.get("data"))
        if not entry_entities:
            entry_entities = _extract_entity_inventory(entry)

        for document_type in document_types:
            entities_by_document_type[document_type].update(entry_entities)

    compact_entities = {
        document_type: values
        for document_type, values in entities_by_document_type.items()
        if values
    }
    return compact_entities or None


def _infer_document_types(entry: Mapping[str, Any]) -> Set[str]:
    """Infer document type tags (api/readme/uml) from KG chunk metadata."""
    document_types: Set[str] = set()

    source = str(entry.get("source", "")).strip().lower()
    query = str(entry.get("query", "")).strip().lower()
    joined = f"{source} {query}"

    sections = entry.get("relevant_sections")
    if isinstance(sections, list):
        for section in sections:
            section_text = str(section).strip().lower()
            if not section_text:
                continue
            if any(tok in section_text for tok in ("architecture", "diagram", "sequence", "class")):
                document_types.add("uml")
            if any(tok in section_text for tok in ("api", "endpoint", "route", "openapi")):
                document_types.add("api")
            if any(
                tok in section_text
                for tok in (
                    "title",
                    "description",
                    "features",
                    "requirements",
                    "installation",
                    "quickstart",
                    "usage",
                    "project_structure",
                    "contributing",
                    "license",
                )
            ):
                document_types.add("readme")

    if any(tok in joined for tok in ("openapi", "endpoint", "route", "http", "/api")):
        document_types.add("api")
    if any(tok in joined for tok in ("class", "sequence", "diagram", "cluster", "module_hierarchy")):
        document_types.add("uml")
    if any(tok in joined for tok in ("repository_overview", "semantic_search", "readme", "cluster_summaries")):
        document_types.add("readme")

    if not document_types:
        document_types.update(_DOCUMENT_TYPES)

    return document_types


def _normalize_entity_token(value: str) -> Optional[str]:
    """Normalize candidate entity token and drop low-signal stopwords."""
    token = re.sub(r"[^a-z0-9_]+", "", str(value or "").strip().lower())
    if len(token) < 2:
        return None
    if token in _GENERIC_ENTITY_STOPWORDS:
        return None
    return token


def _extract_json_candidate(raw: str) -> Optional[str]:
    """Extract JSON object substring from raw/fenced text payload."""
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
