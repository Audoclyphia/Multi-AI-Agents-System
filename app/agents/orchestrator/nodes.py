"""
Orchestrator workflow nodes.

Graph (active): planner -> scheduler -> execute -> scheduler -> ... -> assemble -> END

- route_node    — deterministic: decides which agents to run.
- execute_node  — fans out to all planned agents concurrently.
- assemble_node — collects results into the final output dict.

The two private helpers (_run_doc_synthesizer, _run_changelog) are the
only places that know each sub-agent's specific invocation API.  Adding
or changing a sub-agent means editing only the corresponding helper.
"""

from __future__ import annotations

import asyncio
import os
from copy import deepcopy
from datetime import datetime, timezone
import json
import logging
import re
from typing import Any, Dict, List, Optional

from langchain_core.runnables.config import RunnableConfig
from .state import OrchestratorState
from ..DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from ..changelogComposer.changelog_agent import ChangelogComposerAgent
from ...infrastructure.persistence.relational_db.repository_store import RepositoryStore
from ...infrastructure.persistence.relational_db.document_store import DocumentStore
import hashlib

from langchain_core.messages import (
    # AIMessage,
    HumanMessage,
    SystemMessage,
    # ToolMessage,
)

logger = logging.getLogger(__name__)

from .intent_classifier import classify_intent, IntentType

async def intent_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    """Classifies the intent of the orchestrator request."""
    logger.info("Orchestrator: running intent_node")
    intent_data = classify_intent(state)
    logger.info("Orchestrator: classified intent as %s", intent_data.get("intent_type"))
    return intent_data

async def feedback_prep_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    """Prepares the execution plan based on targeted feedback, skipping the standard planner."""
    logger.info("Orchestrator: running feedback_prep_node")
    targeted = state.get("targeted_agents", [])
    
    # If we have targeted agents, schedule them. 
    # If empty but we are in FEEDBACK mode, we fallback to all agents that previously ran 
    # (for simplicity, we run doc_synthesizer and changelog if applicable).
    if not targeted:
        agents = []
        task_data = state.get("task_data", {})
        has_commits = bool(task_data.get("commits"))
        has_changes = bool( # we are not considering `added` or `files` because they are always sent even in init tasks
            task_data.get("modified")
            or task_data.get("deleted")
        )
        if state.get("task_type") == "update" or has_commits or has_changes:
            agents = ["doc_synthesizer", "changelog"]
        else:
            agents = ["doc_synthesizer"]
    else:
        # map generic names if needed, or assume targeted list is exact
        agents = targeted

    # Fetch configuration
    repo_id = state.get("repository_id")
    documentation_config = _get_documentation_config_with_fallback(state, repo_id)

    artifact_plan = documentation_config.get("artifact_plan") or []

    return {
        "agents_to_run": agents,
        "plan": {"steps": [{"agent_name": a} for a in agents]},
        "documentation_config": documentation_config,
        "artifact_plan": artifact_plan
    }

async def status_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    """Fast-exit node for system queries without triggering document generation."""
    logger.info("Orchestrator: running status_node")
    # For now, simply return an empty result or status message.
    # The actual status can be populated based on the task_type in task_data if needed.
    return {
        "final_output": {"status": "ok", "message": "System query processed."}
    }


async def persist_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    """Side-effect node: persists generated documents and project artifacts to DB."""
    logger.info("Orchestrator: running persist_node")
    results = state.get("agent_results") or {}
    repository_id = state.get("repository_id")
    documentation_config = state.get("documentation_config", {})
    output_format = documentation_config.get("format", "MARKDOWN")

    # 1. Persist individual documents (README, API, etc.)
    documents_to_persist = _collect_documents_for_persistence(state)
    if documents_to_persist:
        _persist_documents(
            repository_id=repository_id,
            output_format=output_format,
            documents=documents_to_persist,
        )

    # 2. Persist project-level artifacts (moved from DocSynthesizerAgent)
    doc_synth_meta = results.get("doc_synthesizer", {}).get("metadata", {})
    project_readme = doc_synth_meta.get("project_readme")
    topology_edge_snapshot = doc_synth_meta.get("topology_edge_snapshot")

    if project_readme:
        project_id = _extract_project_id(state, repository_id)

        if project_id:
            try:
                content_hash = hashlib.sha256(project_readme.encode()).hexdigest()
                DocumentStore.save_project_document(
                    project_id=project_id,
                    doc_type="PROJECT_README",
                    output_format="MARKDOWN",
                    content_hash=content_hash,
                    metadata={"topology_edge_snapshot": topology_edge_snapshot or []},
                )
                logger.info("PersistNode: saved project README for project_id=%s", project_id)
            except Exception as exc:
                logger.warning("PersistNode: failed to save project README: %s", exc)

    return {}

_README_TOP_LEVEL_KEYS = {
    "audience",
    "goal",
    "verbosity",
    "tone",
    "include_badges",
    "custom_badges",
    "sections",
    "project_scope",
    "mode",
    "markdown",
}

_DOC_TYPE_BY_BASENAME = {
    "readme.md": "README",
    "contributing.md": "CONTRIBUTING_GUIDE",
    "architecture.md": "ARCHITECTURE",
    "security.md": "SECURITY",
    "deployment.md": "DEPLOYMENT_GUIDE",
    "troubleshooting.md": "TROUBLESHOOTING",
    "changelog.md": "CHANGELOG",
}


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _boolish(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "enabled"}
    return bool(value)


def _default_documentation_config() -> Dict[str, Any]:
    return {
        "format": "MARKDOWN",
        "doc_types": ["README", "API_REFERENCE"],
        "artifact_policy": {
            "full_project_mode": False,
            "initialize_infer_baseline": True,
            "update_allow_additive_inference": True,
        },
        "artifact_plan": [],
        "inference_metadata": {
            "baseline_initialized": False,
            "inference_version": 1,
        },
    }


def _safe_get_documentation_config(repository_id: Optional[str]) -> Dict[str, Any]:
    if not repository_id:
        return _default_documentation_config()
    try:
        return RepositoryStore.get_repository_config(repository_id)
    except Exception as exc:
        logger.warning("Failed to load repository config for %s: %s", repository_id, exc)
        return _default_documentation_config()


def _extract_repository_context(task_data: Dict[str, Any]) -> Dict[str, Any]:
    """Extract repository context from task_data with fallback to proto repo."""
    return (
        task_data.get("repository_context")
        or _proto_repo_to_context(task_data.get("repository"))
        or {}
    )


def _extract_project_id(state: OrchestratorState, repository_id: Optional[str]) -> Optional[str]:
    """Extract project_id from task_data with fallback to DB lookup."""
    task_data = state.get("task_data") or {}
    proto_repo = task_data.get("repository") or {}
    project_id = proto_repo.get("project_id")
    if not project_id:
        if not repository_id:
            return None
        db_config = RepositoryStore.get_repository(repository_id) or {}
        project_id = db_config.get("project_id")
    return project_id


def _get_documentation_config_with_fallback(state: OrchestratorState, repository_id: str) -> Dict[str, Any]:
    """Get documentation config from state with fallback to DB."""
    documentation_config = deepcopy(state.get("documentation_config") or {})
    if not documentation_config:
        documentation_config = _safe_get_documentation_config(repository_id)
    return documentation_config


def _is_full_project_mode(documentation_config: Dict[str, Any]) -> bool:
    policy = documentation_config.get("artifact_policy") or {}
    if _boolish(policy.get("full_project_mode")):
        return True
    if _boolish(documentation_config.get("full_project_documentation")):
        return True

    mode = str(documentation_config.get("documentation_mode", "")).strip().lower()
    return mode in {"full_project", "full-project", "full"}


def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug or "module"


def _sections_for_doc_type(doc_type: str) -> List[str]:
    defaults: Dict[str, List[str]] = {
        "README": [
            "title_description",
            "features",
            "requirements",
            "installation",
            "usage",
            "license",
        ],
        "CONTRIBUTING_GUIDE": [
            "contributing",
            "development",
            "testing",
            "requirements",
        ],
        "ARCHITECTURE": [
            "project_overview",
            "architecture",
            "project_structure",
            "development",
        ],
        "SECURITY": [
            "configuration",
            "development",
            "testing",
        ],
        "DEPLOYMENT_GUIDE": [
            "requirements",
            "installation",
            "configuration",
            "usage",
        ],
        "TROUBLESHOOTING": [
            "usage",
            "configuration",
            "testing",
        ],
        "MODULE_GUIDE": [
            "project_overview",
            "features",
            "usage",
            "development",
            "testing",
        ],
    }
    return defaults.get(doc_type, defaults["README"])


def _infer_feature_modules(repo_context: Dict[str, Any]) -> List[str]:
    names: List[str] = []

    for feature in repo_context.get("key_features") or []:
        if not isinstance(feature, str):
            continue
        raw = feature.split(":", 1)[0].strip()
        if len(raw) < 3:
            continue
        if raw.lower() in {"unknown", "general", "misc", "cluster"}:
            continue
        names.append(raw)

    for comp in repo_context.get("core_components") or []:
        if not isinstance(comp, dict):
            continue
        raw = str(comp.get("name") or "").strip()
        if len(raw) >= 3:
            names.append(raw)

    deduped: List[str] = []
    seen = set()
    for name in names:
        key = name.lower()
        if key in seen:
            continue
        seen.add(key)
        deduped.append(name)
        if len(deduped) >= 5:
            break
    return deduped


def _infer_artifact_plan(repo_context: Dict[str, Any]) -> List[Dict[str, Any]]:
    project_types = {str(x).lower() for x in (repo_context.get("project_types") or [])}
    tech_stack = [str(x).lower() for x in (repo_context.get("tech_stack") or [])]
    has_api = _boolish(repo_context.get("has_api")) or "api" in project_types
    has_tests = _boolish(repo_context.get("has_tests"))
    has_infra = "infrastructure" in project_types or any(
        marker in " ".join(tech_stack)
        for marker in ("docker", "kubernetes", "helm", "terraform")
    )
    has_security_signal = any(
        marker in " ".join(tech_stack)
        for marker in ("auth", "oauth", "jwt", "security", "keycloak")
    )

    artifacts: List[Dict[str, Any]] = [
        {
            "doc_type": "README",
            "file_path": "README.md",
            "title": "README",
            "owner_agent": "readme",
            "required": True,
            "priority": "high",
            "rationale": "Primary entry-point documentation.",
            "sections": _sections_for_doc_type("README"),
        }
    ]

    if has_api or has_tests:
        artifacts.append(
            {
                "doc_type": "CONTRIBUTING_GUIDE",
                "file_path": "CONTRIBUTING.md",
                "title": "Contributing Guide",
                "owner_agent": "readme",
                "required": True,
                "priority": "high",
                "rationale": "Repository has API/test surface and benefits from contributor workflow guidance.",
                "sections": _sections_for_doc_type("CONTRIBUTING_GUIDE"),
            }
        )

    if has_api or len(repo_context.get("core_components") or []) > 3:
        artifacts.append(
            {
                "doc_type": "ARCHITECTURE",
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture Guide",
                "owner_agent": "readme",
                "required": True,
                "priority": "high",
                "rationale": "Cross-module architecture context is needed for maintainability.",
                "sections": _sections_for_doc_type("ARCHITECTURE"),
            }
        )

    if has_security_signal:
        artifacts.append(
            {
                "doc_type": "SECURITY",
                "file_path": "docs/SECURITY.md",
                "title": "Security Guide",
                "owner_agent": "readme",
                "required": False,
                "priority": "medium",
                "rationale": "Security/auth signals were detected in the stack.",
                "sections": _sections_for_doc_type("SECURITY"),
            }
        )

    if has_infra:
        artifacts.append(
            {
                "doc_type": "DEPLOYMENT_GUIDE",
                "file_path": "docs/DEPLOYMENT.md",
                "title": "Deployment Guide",
                "owner_agent": "readme",
                "required": False,
                "priority": "medium",
                "rationale": "Infrastructure/deployment tech was detected.",
                "sections": _sections_for_doc_type("DEPLOYMENT_GUIDE"),
            }
        )

    if has_tests or has_api or has_infra:
        artifacts.append(
            {
                "doc_type": "TROUBLESHOOTING",
                "file_path": "docs/TROUBLESHOOTING.md",
                "title": "Troubleshooting",
                "owner_agent": "readme",
                "required": False,
                "priority": "medium",
                "rationale": "Operational complexity indicates need for troubleshooting guidance.",
                "sections": _sections_for_doc_type("TROUBLESHOOTING"),
            }
        )

    for module_name in _infer_feature_modules(repo_context):
        slug = _slugify(module_name)
        artifacts.append(
            {
                "doc_type": "MODULE_GUIDE",
                "file_path": f"docs/modules/{slug}.md",
                "title": f"{module_name} Module Guide",
                "owner_agent": "readme",
                "required": False,
                "priority": "low",
                "rationale": "Feature/module signal detected in repository context.",
                "sections": _sections_for_doc_type("MODULE_GUIDE"),
            }
        )

    return artifacts


def _dedupe_artifacts(artifacts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    deduped: List[Dict[str, Any]] = []
    seen_paths = set()
    for artifact in artifacts:
        path = str(artifact.get("file_path") or "").strip().lower()
        if not path or path in seen_paths:
            continue
        seen_paths.add(path)
        deduped.append(artifact)

    # Keep README first when present.
    deduped.sort(key=lambda a: 0 if str(a.get("file_path", "")).lower() == "readme.md" else 1)
    return deduped


def _artifact_to_markdown_output(artifact: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "filePath": artifact.get("file_path"),
        "title": artifact.get("title"),
        "sections": artifact.get("sections") or _sections_for_doc_type(str(artifact.get("doc_type", "README"))),
    }


def _merge_markdown_outputs(
    existing_outputs: List[Dict[str, Any]],
    inferred_outputs: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    by_path: Dict[str, Dict[str, Any]] = {}

    for item in inferred_outputs:
        file_path = str(item.get("filePath") or item.get("file_path") or "").strip()
        if not file_path:
            continue
        by_path[file_path.lower()] = dict(item)

    # User-provided entries override inferred defaults.
    for item in existing_outputs:
        file_path = str(item.get("filePath") or item.get("file_path") or "").strip()
        if not file_path:
            continue
        by_path[file_path.lower()] = dict(item)

    merged = list(by_path.values())
    merged.sort(
        key=lambda item: 0
        if str(item.get("filePath") or item.get("file_path") or "").strip().lower() == "readme.md"
        else 1
    )
    return merged


def _apply_artifact_plan_to_config(
    documentation_config: Dict[str, Any],
    artifact_plan: List[Dict[str, Any]],
) -> Dict[str, Any]:
    if not artifact_plan:
        return documentation_config

    updated = deepcopy(documentation_config)
    readme_cfg = dict(updated.get("readme") or {})
    existing_outputs = readme_cfg.get("markdown") if isinstance(readme_cfg.get("markdown"), list) else []

    inferred_outputs = [
        _artifact_to_markdown_output(artifact)
        for artifact in artifact_plan
        if artifact.get("owner_agent", "readme") == "readme"
    ]

    if inferred_outputs:
        readme_cfg["markdown"] = _merge_markdown_outputs(existing_outputs, inferred_outputs)
        updated["readme"] = readme_cfg

    configured_doc_types = [str(x) for x in (updated.get("doc_types") or [])]
    inferred_doc_types = [str(a.get("doc_type")) for a in artifact_plan if a.get("doc_type")]
    merged_doc_types = []
    seen = set()
    for doc_type in [*configured_doc_types, *inferred_doc_types]:
        if doc_type in seen:
            continue
        seen.add(doc_type)
        merged_doc_types.append(doc_type)
    updated["doc_types"] = merged_doc_types
    return updated


def _prepare_lifecycle_artifact_plan(
    repository_id: Optional[str],
    task_type: str,
    documentation_config: Dict[str, Any],
    repo_context: Dict[str, Any],
) -> tuple[Dict[str, Any], List[Dict[str, Any]]]:
    updated_config = deepcopy(documentation_config)
    updated_config.setdefault("artifact_policy", {})
    updated_config.setdefault("artifact_plan", [])
    updated_config.setdefault("inference_metadata", {})

    artifact_policy = updated_config["artifact_policy"]
    metadata = updated_config["inference_metadata"]
    artifact_plan = _dedupe_artifacts(list(updated_config.get("artifact_plan") or []))

    full_project_mode = _is_full_project_mode(updated_config)
    config_changed = False

    if full_project_mode:
        infer_on_initialize = _boolish(
            artifact_policy.get("initialize_infer_baseline", True)
        )
        allow_additive = _boolish(
            artifact_policy.get("update_allow_additive_inference", True)
        )

        baseline_initialized = _boolish(metadata.get("baseline_initialized")) and bool(artifact_plan)
        inferred_now = _infer_artifact_plan(repo_context)

        if task_type == "initialize" and infer_on_initialize and not baseline_initialized:
            artifact_plan = _dedupe_artifacts(inferred_now)
            metadata.update(
                {
                    "baseline_initialized": True,
                    "baseline_inferred_at": _now_iso(),
                    "inference_version": int(metadata.get("inference_version") or 1),
                    "artifact_count": len(artifact_plan),
                }
            )
            config_changed = True

        if task_type == "update" and allow_additive:
            existing_paths = {
                str(a.get("file_path") or "").strip().lower()
                for a in artifact_plan
                if a.get("file_path")
            }
            additions = [
                a for a in inferred_now
                if str(a.get("file_path") or "").strip().lower() not in existing_paths
            ]
            if additions:
                artifact_plan = _dedupe_artifacts([*artifact_plan, *additions])
                metadata.update(
                    {
                        "last_additive_update_at": _now_iso(),
                        "last_additive_artifacts": [a.get("file_path") for a in additions],
                        "artifact_count": len(artifact_plan),
                    }
                )
                config_changed = True

    if artifact_plan:
        updated_config["artifact_plan"] = artifact_plan
        updated_config["inference_metadata"] = metadata
        updated_config = _apply_artifact_plan_to_config(updated_config, artifact_plan)

    if config_changed and repository_id:
        try:
            RepositoryStore.upsert_repository_config(repository_id, updated_config)
        except Exception as exc:
            logger.warning(
                "Failed to persist inferred artifact plan for %s: %s",
                repository_id,
                exc,
            )

    return updated_config, artifact_plan


def _fallback_plan(task_type: str, task_data: Dict[str, Any]) -> Dict[str, Any]:
    steps = [{"agent_name": "doc_synthesizer", "dependencies": [], "parameters": {}}]
    if task_type == "update" and task_data.get("commits"):
        steps.append(
            {
                "agent_name": "changelog",
                "dependencies": ["doc_synthesizer"],
                "parameters": {},
            }
        )
        steps.append(
            {
                "agent_name": "qa_verifier",
                "dependencies": ["changelog"],
                "parameters": {},
            }
        )
    return {"steps": steps}


def _extract_agent_configs(documentation_config: Dict[str, Any]) -> Dict[str, Any]:
    """Extract only sub-agent-specific config slices for DocSynthesizer."""
    source = deepcopy(documentation_config)
    configs: Dict[str, Any] = {}

    readme_cfg = dict(source.get("readme") or {})
    for key in _README_TOP_LEVEL_KEYS:
        if key in source and key not in readme_cfg:
            readme_cfg[key] = source[key]
    if readme_cfg:
        configs["readme"] = readme_cfg

    for agent_key in ("api", "comments", "diagrams"):
        if isinstance(source.get(agent_key), dict):
            configs[agent_key] = dict(source[agent_key])

    return configs


def _infer_doc_type_for_path(file_path: str) -> str:
    normalized = file_path.replace("\\", "/").strip().lower()
    basename = normalized.rsplit("/", 1)[-1]
    if normalized.startswith("docs/modules/") and normalized.endswith(".md"):
        return "MODULE_GUIDE"
    return _DOC_TYPE_BY_BASENAME.get(basename, "README")


def _extract_readme_outputs_by_path(doc_metadata: Dict[str, Any]) -> Dict[str, str]:
    by_path: Dict[str, str] = {}

    if not isinstance(doc_metadata, dict):
        return by_path

    sub_results = doc_metadata.get("sub_agent_results") or {}
    readme_result = sub_results.get("readme") if isinstance(sub_results, dict) else {}

    outputs = None
    if isinstance(readme_result, dict):
        outputs = readme_result.get("readme_outputs")
        if not isinstance(outputs, list):
            nested_meta = readme_result.get("metadata")
            if isinstance(nested_meta, dict):
                outputs = nested_meta.get("readme_outputs")

    if not isinstance(outputs, list):
        outputs = doc_metadata.get("readme_outputs")

    if not isinstance(outputs, list):
        return by_path

    for output in outputs:
        if not isinstance(output, dict):
            continue
        file_path = str(output.get("file_path") or output.get("filePath") or "").strip()
        content = output.get("content")
        if not file_path or not isinstance(content, str) or not content.strip():
            continue
        by_path[file_path.replace("\\", "/").lower()] = content

    return by_path


def _collect_documents_for_persistence(state: OrchestratorState) -> List[Dict[str, str]]:
    documents: List[Dict[str, str]] = []
    seen = set()

    results = state.get("agent_results") or {}
    artifact_plan = state.get("artifact_plan") or []

    doc_synth_result = results.get("doc_synthesizer") or {}
    doc_metadata = doc_synth_result.get("metadata") if isinstance(doc_synth_result, dict) else {}
    doc_metadata = doc_metadata if isinstance(doc_metadata, dict) else {}

    sections = doc_metadata.get("documentation_sections") or {}
    sections = sections if isinstance(sections, dict) else {}

    readme_main = sections.get("readme")
    if not isinstance(readme_main, str) or not readme_main.strip():
        readme_main = doc_synth_result.get("content", "") if isinstance(doc_synth_result, dict) else ""

    readme_outputs = _extract_readme_outputs_by_path(doc_metadata)
    if isinstance(readme_main, str) and readme_main.strip() and "readme.md" not in readme_outputs:
        readme_outputs["readme.md"] = readme_main

    def _append_document(doc_type: str, file_path: str, content: str, specific_format: Optional[str] = None, metadata: Optional[Dict[str, Any]] = None) -> None:
        normalized_path = file_path.replace("\\", "/").strip()
        if not normalized_path or not isinstance(content, str) or not content.strip():
            return
        key = (doc_type, normalized_path.lower())
        if key in seen:
            return
        seen.add(key)
        doc_entry = {
            "doc_type": doc_type,
            "file_path": normalized_path,
            "content": content,
        }
        if specific_format:
            doc_entry["output_format"] = specific_format
        if metadata:
            doc_entry["metadata"] = metadata
        documents.append(doc_entry)

    for artifact in artifact_plan:
        if not isinstance(artifact, dict):
            continue
        file_path = str(artifact.get("file_path") or "").strip()
        if not file_path:
            continue
        content = readme_outputs.get(file_path.replace("\\", "/").lower())
        if not isinstance(content, str) or not content.strip():
            continue
        doc_type = str(artifact.get("doc_type") or _infer_doc_type_for_path(file_path))
        _append_document(doc_type, file_path, content)

    for normalized_path, content in readme_outputs.items():
        _append_document(_infer_doc_type_for_path(normalized_path), normalized_path, content)

    # Handle API documentation separately (save to its own file)
    api_content = ""
    if isinstance(doc_metadata, dict):
        api_content = str(doc_metadata.get("api_documentation") or "")
    if api_content.strip():
        _append_document("API", "api_documentation.yaml", api_content)

    changelog_result = results.get("changelog") or {}
    changelog_content = ""
    if isinstance(changelog_result, dict):
        changelog_content = str(
            changelog_result.get("changelog_content") or changelog_result.get("content") or ""
        )
    if changelog_content.strip():
        _append_document("CHANGELOG", "CHANGELOG.md", changelog_content)

    # Handle diagrams
    sub_agent_results = doc_metadata.get("sub_agent_results") or {}
    diagrams_result = sub_agent_results.get("diagrams") or {}
    if diagrams_result.get("status") == "success":
        diagrams_content_str = diagrams_result.get("content")
        if diagrams_content_str:
            try:
                diagrams_content = json.loads(diagrams_content_str)
                if isinstance(diagrams_content, dict):
                    for key, mermaid_source in diagrams_content.items():
                        if isinstance(mermaid_source, str) and mermaid_source.strip():
                            # Extract syntax/type from sub-agent metadata if available
                            diagram_meta = diagrams_result.get("metadata", {}).get("diagram_specs", {}).get(key, {})
                            _append_document("DIAGRAM", f"docs/{key}.mermaid", mermaid_source, "MERMAID", metadata=diagram_meta)
            except Exception as e:
                logger.warning("Failed to parse diagrams content for persistence: %s", e)

    return documents


def _persist_documents(
    repository_id: Optional[str],
    output_format: str,
    documents: List[Dict[str, str]],
) -> None:
    if not repository_id:
        return

    for document in documents:
        doc_type = document.get("doc_type")
        file_path = document.get("file_path")
        content = document.get("content")
        if not doc_type or not file_path or not isinstance(content, str) or not content:
            continue

        try:
            content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
            latest = DocumentStore.get_latest_generated_document(
                repository_id=repository_id,
                doc_type=doc_type,
                file_path=file_path,
            )
            if isinstance(latest, dict) and latest.get("content_hash") == content_hash:
                continue

            doc_format = document.get("output_format") or output_format
            doc_metadata = document.get("metadata")

            DocumentStore.save_generated_document(
                repository_id=repository_id,
                doc_type=doc_type,
                output_format=doc_format,
                file_path=file_path,
                content_hash=content_hash,
                content=content,
                metadata=doc_metadata,
            )
        except Exception as exc:
            logger.warning(
                "Failed to persist generated document (%s:%s): %s",
                doc_type,
                file_path,
                exc,
            )

# ---------------------------------------------------------------------------
# planner_node
# ---------------------------------------------------------------------------
async def planner_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    """
    Plan the execution of the agents based on the task type and available data.
    """
    llm = config["configurable"]["llm"]

    # 1. Fetch Repository Metadata
    repo_id = state.get("repository_id")
    task_data = state.get("task_data", {})
    repo_context = _extract_repository_context(task_data)

    # 1.1 Load persisted documentation configuration in the active planner path
    documentation_config = _get_documentation_config_with_fallback(state, repo_id)
    
    # 2. Determine Task Type
    task_type = state.get("task_type", "initialize")

    documentation_config, artifact_plan = _prepare_lifecycle_artifact_plan(
        repository_id=repo_id,
        task_type=task_type,
        documentation_config=documentation_config,
        repo_context=repo_context,
    )

    # Extract existing docs if update
    existing_docs = _extract_existing_docs(task_data) if task_type == "update" else {}

    # 3. Build Prompt
    from .prompts import build_plan_prompt, PLAN_SYSTEM_PROMPT
    task_id = state.get("task_id", "")
    user_prompt = build_plan_prompt(task_type, task_id, repo_id, repo_context, existing_docs, task_data)

    # 4. Call LLM
    messages = [
        SystemMessage(content=PLAN_SYSTEM_PROMPT),
        HumanMessage(content=user_prompt)
    ]
    try:
        response = await llm.ainvoke(messages)
        content_str = str(response.content)
        json_match = re.search(r'(\{.*\})', content_str, flags=re.DOTALL)
        if json_match:
            plan_json = json.loads(json_match.group(1))
        else:
            plan_json = json.loads(content_str)
            
        if not isinstance(plan_json, dict) or not isinstance(plan_json.get("steps"), list):
            raise ValueError("Planner LLM returned an invalid plan shape")
    except Exception as exc:
        logger.warning("Planner fallback activated for %s: %s", repo_id, exc)
        plan_json = _fallback_plan(task_type, task_data)

    return {
        "plan": plan_json,
        "documentation_config": documentation_config,
        "artifact_plan": artifact_plan,
        "existing_docs": existing_docs,
    }

# ---------------------------------------------------------------------------
# scheduler_node
# ---------------------------------------------------------------------------

async def scheduler_node(state: OrchestratorState) -> Dict[str, Any]:
    """
    Evaluate the plan and current results to determine which agents to execute next.
    Pops steps from the plan whose dependencies have been completed.
    """
    plan_steps = state.get("plan", {}).get("steps", [])
    if not plan_steps:
        return {"agents_to_run": [], "plan": {"steps": []}}

    # Determine which agents have already successfully run or failed
    agents_ran = set(state.get("agent_results", {}).keys())
    next_steps = []
    remaining_steps = []

    for step in plan_steps:
        deps = step.get("dependencies", [])
        if all(d in agents_ran for d in deps):
            next_steps.append(step)
        else:
            remaining_steps.append(step)
            
    agents_to_run = [s.get("agent_name") for s in next_steps if s.get("agent_name")]

    logger.info(
        "Scheduler: remaining_steps=%d, agents_ran=%s -> agents_to_run=%s",
        len(remaining_steps), agents_ran, agents_to_run
    )

    return {
        "agents_to_run": agents_to_run,
        "plan": {"steps": remaining_steps}
    }
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# execute_node  (fan-out)
# ---------------------------------------------------------------------------

async def execute_node(
    state: OrchestratorState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Fan-out: run all planned agents concurrently and collect results."""
    agents_to_run = state.get("agents_to_run") or []
    doc_agent = config["configurable"].get("doc_synthesizer")
    changelog_agent = config["configurable"].get("changelog_agent")

    logger.info("ExecuteNode: agents_to_run=%s", agents_to_run)
    # Collect tasks
    tasks: Dict[str, Any] = {}
    if "doc_synthesizer" in agents_to_run and doc_agent:
        logger.info("ExecuteNode: Scheduling doc_synthesizer")
        tasks["doc_synthesizer"] = _run_doc_synthesizer(doc_agent, state)
    
    if "changelog" in agents_to_run and changelog_agent:
        logger.info("ExecuteNode: Scheduling changelog")
        tasks["changelog"] = _run_changelog(changelog_agent, state)
    
    if "qa_verifier" in agents_to_run and config["configurable"].get("qa_verifier"):
        logger.info("ExecuteNode: Scheduling qa_verifier")
        tasks["qa_verifier"] = _run_qa_verifier(config["configurable"]["qa_verifier"], state)

    if not tasks:
        logger.warning("ExecuteNode: No agents registered to run (available: %s)", agents_to_run)
        return {"agent_results": {}, "error": "No agents registered to run"}

    # 4. Run concurrently
    logger.info("ExecuteNode: Running %d tasks concurrently", len(tasks))
    raw_results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    logger.info("ExecuteNode: All tasks completed")

    agent_results: Dict[str, Any] = {}
    for name, raw in zip(tasks.keys(), raw_results):
        if isinstance(raw, BaseException):
            logger.error("Orchestrator: agent '%s' raised: %s", name, raw, exc_info=raw)
            agent_results[name] = {"status": "failed", "error": str(raw), "content": ""}
        else:
            agent_results[name] = raw

    return {"agent_results": agent_results}


# ---------------------------------------------------------------------------
# assemble_node
# ---------------------------------------------------------------------------

async def assemble_node(state: OrchestratorState) -> Dict[str, Any]:
    """Build the final output dict from all agent results."""
    logger.info("Orchestrator: assembling final output")
    results = state.get("agent_results") or {}
    repository_id = state.get("repository_id")

    documentation_content = results.get("doc_synthesizer", {}).get("content", "")
    changelog_content = results.get("changelog", {}).get("changelog_content", "")
    qa_result = results.get("qa_verifier", {})

    final: Dict[str, Any] = {
        "task_id": state.get("task_id"),
        "repository_id": repository_id,
        "task_type": state.get("task_type"),
        "agents_ran": list(results.keys()),
        "agents_succeeded": [
            n for n, r in results.items()
            if r.get("status") in ("success", "skipped", "complete")
        ],
        "agents_failed": [
            n for n, r in results.items()
            if r.get("status") in ("failed", "error")
        ],
        # Primary doc output (README, diagrams, API docs, comments)
        "documentation": documentation_content,
        # Changelog text (key depends on agent output schema)
        "changelog": changelog_content,
        # QA verification gate results
        "verification_passed": qa_result.get("verification_passed"),
        "overall_score": qa_result.get("overall_score"),
        "qa_feedback": qa_result.get("feedback"),
        # Pass through full per-agent dicts for callers that need details
        "agent_results": results,
    }

    return {"final_output": final}


# ---------------------------------------------------------------------------
# Private helpers — one per sub-agent
# ---------------------------------------------------------------------------

async def _run_doc_synthesizer(agent: DocSynthesizerAgent, state: OrchestratorState) -> Dict[str, Any]:
    """Invoke the DocSynthesizer for either initialize or update mode."""
    task_type = state.get("task_type", "initialize")
    repo_id = state["repository_id"]
    task_id = state["task_id"]
    task_data = state.get("task_data") or {}

    # Extract repo context so DocSynthesizer can plan diagrams without LLM
    repository_context: Optional[Dict[str, Any]] = _extract_repository_context(task_data)

    # Setup project documentation debounce and cross-repo context
    project_id = _extract_project_id(state, repo_id)

    skip_project_readme = False
    if project_id:
        latest_project_doc = DocumentStore.get_latest_project_document(project_id, "PROJECT_README")
        
        try:
            debounce_minutes = int(os.environ.get("PROJECT_README_DEBOUNCE_MINUTES", "10"))
        except ValueError:
            debounce_minutes = 10
            
        if latest_project_doc and latest_project_doc.get("generated_at"):
            generated_at_str = latest_project_doc["generated_at"]
            try:
                if generated_at_str.endswith("Z"):
                    generated_at_str = generated_at_str[:-1] + "+00:00"
                generated_at = datetime.fromisoformat(generated_at_str)
                # handle naive datetimes if needed
                if generated_at.tzinfo is None:
                    generated_at = generated_at.replace(tzinfo=timezone.utc)
                now = datetime.now(timezone.utc)
                diff = now - generated_at
                if diff.total_seconds() < (debounce_minutes * 60):
                    logger.info("Orchestrator: Skipping project README (debounced). Last generated at %s", generated_at_str)
                    skip_project_readme = True
            except Exception as e:
                logger.error("Error parsing generated_at in project DB: %s", e)

        if not skip_project_readme:
            project_repos = RepositoryStore.get_project_repositories(project_id)
            repository_context["sibling_repositories"] = [r for r in project_repos if str(r.get("id")) != str(repo_id)]
            repository_context["project_id"] = project_id
            
            # Forward the old project readme and snapshot into the repository_context so DocSynthesizer can use them
            if latest_project_doc:
                meta = latest_project_doc.get("metadata") or {}
                if isinstance(meta, str):
                    try:
                        meta = json.loads(meta)
                    except json.JSONDecodeError:
                        meta = {}
                repository_context["project_readme"] = meta.get("content", "")
                repository_context["topology_edge_snapshot"] = meta.get("topology_edge_snapshot", [])

    # Extract db configs passed down via planner/route path.
    config = deepcopy(state.get("documentation_config", {}) or {})
    diagram_specs_data = config.get("uml", [])
    if not isinstance(diagram_specs_data, list):
        diagram_specs_data = []
    agent_configs = _extract_agent_configs(config)

    # Overwrite readme agent config if skipping project level
    if skip_project_readme:
        readme_config = agent_configs.get("readme") or {}
        if "config" not in readme_config:
            readme_config["config"] = {}
        readme_config["config"]["skip_project_readme"] = True
        agent_configs["readme"] = readme_config

    # Allow runtime task payload to override/extend per-agent settings.
    runtime_agent_configs = task_data.get("agent_configs")
    if isinstance(runtime_agent_configs, dict):
        for agent_name, override in runtime_agent_configs.items():
            if not isinstance(override, dict):
                continue
            merged = deepcopy(agent_configs.get(agent_name) or {})
            nested_override = override.get("config")
            if isinstance(merged.get("config"), dict) and isinstance(nested_override, dict):
                nested = dict(merged.get("config") or {})
                nested.update(nested_override)
                merged["config"] = nested
                shallow_override = dict(override)
                shallow_override.pop("config", None)
                merged.update(shallow_override)
            else:
                merged.update(override)
            agent_configs[agent_name] = merged

    # Assuming diagram_specs_data is a list of Dict. It might ideally be converted to list of DiagramSpec TypedDict.
    # DocSynthesizerAgent can often handle dicts directly if typeddicts are not strict at runtime.
    diagram_specs = diagram_specs_data

    try:
        added_nodes = state.get("added_nodes") or task_data.get("added") or []
        modified_nodes = state.get("modified_nodes") or task_data.get("modified") or []
        deleted_nodes = state.get("deleted_nodes") or task_data.get("deleted") or []
        files = state.get("files") or task_data.get("files") or []

        if task_type == "update":
            existing_docs = state.get("existing_docs") or {}
            agent_result = await agent.execute(
                repository_id=repo_id,
                task_id=task_id,
                user_id=state.get("user_id"),
                task_type="update",
                existing_docs=existing_docs,
                added_nodes=added_nodes,
                modified_nodes=modified_nodes,
                deleted_nodes=deleted_nodes,
                files=files,
                repository_context=repository_context,
                agent_configs=agent_configs,
                diagram_specs=diagram_specs,
            )
        else:
            agent_result = await agent.execute(
                repository_id=repo_id,
                task_id=task_id,
                user_id=state.get("user_id"),
                task_type="initialize",
                repository_context=repository_context,
                agent_configs=agent_configs,
                diagram_specs=diagram_specs,
                added_nodes=added_nodes,
                modified_nodes=modified_nodes,
                deleted_nodes=deleted_nodes,
                files=files,
            )

        content = agent_result.content
        metadata = agent_result.metadata
        
        # Cross-repo Feature: Persistence
        if not skip_project_readme and project_id:
            project_readme = metadata.get("project_readme")
            if project_readme:
                topology_snap = metadata.get("topology_edge_snapshot", [])
                meta_dict = {
                    "content": project_readme,
                    "topology_edge_snapshot": topology_snap
                }
                try:
                    DocumentStore.save_project_document(
                        project_id=project_id,
                        doc_type="PROJECT_README",
                        output_format="md",
                        content_hash=hashlib.sha256(project_readme.encode('utf-8')).hexdigest(),
                        metadata=meta_dict
                    )
                    logger.info("Orchestrator: successfully saved PROJECT_README to DocumentStore.")
                except Exception as save_exc:
                    logger.error("Orchestrator: failed to save PROJECT_README: %s", save_exc)

        logger.info("Orchestrator: doc_synthesizer succeeded (%d chars)", len(content or ""))
        return {"status": "success", "content": content or "", "metadata": metadata}

    except Exception as exc:
        logger.error("Orchestrator: doc_synthesizer failed: %s", exc, exc_info=True)
        return {"status": "failed", "content": "", "metadata": {}, "error": str(exc)}


async def _run_changelog(agent: ChangelogComposerAgent, state: OrchestratorState) -> Dict[str, Any]:
    """Invoke the ChangelogComposer for an update task."""
    task_data = state.get("task_data") or {}
    config = state.get("documentation_config", {})
    changelog_config = config.get("changelog", {})
    current_change_log_file = task_data.get("current_change_log_file")

    def _is_changelog_path(path: Any) -> bool:
        if not isinstance(path, str) or not path:
            return False
        basename = os.path.basename(path.strip().lower())
        normalized = re.sub(r"[\W_]+", "", basename)
        return normalized.startswith("changelog")

    # Read existing changelog from state (planner path) and fallback to task_data (feedback path).
    existing_docs = state.get("existing_docs") or {}
    if not existing_docs:
        existing_docs = _extract_existing_docs(task_data)

    existing_changelog = ""
    for path, content in existing_docs.items():
        if isinstance(content, str) and _is_changelog_path(path):
            existing_changelog = content
            break

    if not existing_changelog:
        if isinstance(current_change_log_file, dict):
            existing_changelog = current_change_log_file.get("content", "")
        elif isinstance(current_change_log_file, str):
            existing_changelog = current_change_log_file

    try:
        result = await agent.execute(
            task_data=task_data,
            repository_id=state["repository_id"],
            task_id=state["task_id"],
            user_id=state.get("user_id"),
            format_style=changelog_config.get("format_style", "keepachangelog"),
            existing_changelog=existing_changelog,
        )

        # result is an AgentOutput TypedDict from the changelog agent
        if isinstance(result, dict):
            status = result.get("status", "success")
            changelog_text = result.get("changelog_content", "")
            logger.info("Orchestrator: changelog finished with status=%s", status)
            return {
                "status": status,
                "content": changelog_text,
                "changelog_content": changelog_text,
                "entries_added": result.get("entries_added", 0),
                "entries_skipped": result.get("entries_skipped", 0),
            }

        return {"status": "success", "content": str(result), "changelog_content": str(result)}

    except Exception as exc:
        logger.error("Orchestrator: changelog failed: %s", exc, exc_info=True)
        return {"status": "failed", "content": "", "updated_changelog": "", "error": str(exc)}


async def _run_qa_verifier(agent: Any, state: OrchestratorState) -> Dict[str, Any]:
    """Invoke the QAVerifier on the Changelog output."""
    results = state.get("agent_results") or {}
    changelog_result = results.get("changelog", {})
    content = changelog_result.get("content") or changelog_result.get("changelog_content", "")
    repo_id = state.get("repository_id", "")

    if not content:
        logger.info("Orchestrator: no changelog content to verify, skipping QA")
        return {"status": "skipped", "content": "", "verification_passed": True, "overall_score": 1.0}

    try:
        result = await agent.execute(
            document_content=content,
            doc_type="changelog",
            repository_id=repo_id,
        )
        metadata = result.metadata if hasattr(result, "metadata") else {}
        passed = metadata.get("verification_passed", False)
        score = metadata.get("overall_score", 0.0)
        feedback = metadata.get("feedback", {})
        logger.info("Orchestrator: QA verification for changelog passed=%s score=%.2f", passed, score)
        return {
            "status": "success",
            "content": content,
            "verification_passed": passed,
            "overall_score": score,
            "feedback": feedback,
            "metadata": metadata,
        }
    except Exception as exc:
        logger.error("Orchestrator: QA verification failed: %s", exc, exc_info=True)
        return {"status": "failed", "content": "", "verification_passed": False, "overall_score": 0.0, "error": str(exc)}


# ---------------------------------------------------------------------------
# Extraction helpers
# ---------------------------------------------------------------------------

def _extract_existing_docs(task_data: Dict[str, Any]) -> Dict[str, str]:
    """Pull the current doc content from the task payload for update mode.

    Proto message ``UpdateTask`` contains ``current_readme_files`` — a list
    of ``{file_path: str, content: str}`` dicts.  We join them into a single
    string under the ``"readme"`` key.
    """
    existing: Dict[str, str] = {}

    # TODO: Make sure the diagrams, & api docs are correct
    # README files extraction - preserve per-file structure
    readme_files = task_data.get("current_readme_files") or []
    if readme_files:
        readme_dict = {}
        for f in readme_files:
            file_path = f.get("file_path", "")
            content = f.get("content", "")
            if file_path and content:
                readme_dict[file_path] = content
        if readme_dict:
            existing["readme"] = readme_dict

    # Diagrams Extraction — keyed by diagram_key (from stored record) or
    # inferred from the file stem so the UML agent's fan_out_node can look
    # up existing content by the same key as DiagramsConfig.diagrams.
    diagram_files = task_data.get("current_diagram_files") or []
    diagrams_dict = {}
    for diagram in diagram_files:
        # Prefer an explicit diagram_key stored alongside the file
        key = diagram.get("diagram_key", "")
        if not key:
            # Fall back: derive from file stem, e.g.
            # "docs/architecture_overview.svg" -> "architecture_overview"
            raw_path = diagram.get("file_path", "") or ""
            stem = os.path.splitext(os.path.basename(raw_path))[0]
            key = stem.lower().replace("-", "_").replace(" ", "_") if stem else "unknown_diagram"
        content = diagram.get("content", "")
        if content:
            diagrams_dict[key] = content
    if diagrams_dict:
        existing["diagrams"] = diagrams_dict
    
    # API Docs (yaml or json file)
    api_doc_files = task_data.get("current_api_doc_files") or []
    for api_doc in api_doc_files:
        filename = api_doc.get("file_path", "unknown_api_doc")
        content = api_doc.get("content", "")
        if content:
            existing[filename] = content
            
    # Change Log
    changelog_file = task_data.get("current_change_log_file", {})
    path = changelog_file.get("file_path", "")
    if path:
        existing[path] = changelog_file.get("content", "")

    return existing


def _proto_repo_to_context(repo: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Convert a proto ``Repository`` dict to a ``RepositoryContext``-shaped dict.

    The DocSynthesizer accepts ``repository_context`` for diagram planning.
    If no repository dict is in the task payload this returns None and
    the DocSynthesizer's LLM fallback handles it.
    """
    if not repo:
        return None
    return {
        "name": repo.get("name", ""),
        "full_name": repo.get("full_name", repo.get("name", "")),
        "description": repo.get("description", ""),
        "language": repo.get("language", ""),
        "tech_stack": repo.get("tech_stack") or [],
        "has_api": repo.get("has_api", False),
        "has_cli": repo.get("has_cli", False),
        "has_tests": repo.get("has_tests", False),
        "project_types": repo.get("project_types") or [],
    }
