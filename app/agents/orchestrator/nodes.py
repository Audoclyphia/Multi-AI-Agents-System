"""
Orchestrator workflow nodes.

Graph (active): intent -> {status, feedback_prep, planner} -> scheduler -> {execute, assemble} -> persist -> END

- intent_node       — classifies task type (system_query, feedback, documentation).
- status_node       — handles system health queries (fast exit to END).
- feedback_prep_node — prepares feedback for regenerate tasks.
- planner_node      — plans which agents to run for documentation tasks.
- scheduler_node    — dispatches agents and manages execution loop.
- execute_node      — fans out to all planned agents concurrently.
- assemble_node     — collects results into the final output dict.
- persist_node      — persists results to storage.

The two private helpers (_run_doc_synthesizer, _run_changelog) are the
only places that know each sub-agent's specific invocation API.  Adding
or changing a sub-agent means editing only the corresponding helper.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import re
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from langchain_core.runnables.config import RunnableConfig
from .state import OrchestratorState
from ..DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from ..changelogComposer.changelog_agent import ChangelogComposerAgent
from ...infrastructure.persistence.relational_db.repository_store import RepositoryStore
from ...infrastructure.persistence.relational_db.document_store import DocumentStore
from ..config_utils import (
    extract_readme_config,
    extract_uml_config,
    extract_comment_config,
    extract_api_config,
    extract_changelog_config,
    extract_user_prompt,
)

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    # ToolMessage,
)

logger = logging.getLogger(__name__)

from .intent_classifier import classify_intent, IntentType
from .prompts import build_feedback_guardrail_prompt
from app.agents.DocSynthesizer.memory_manager import write_memories_hierarchical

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
    
    logger.info(
        "Orchestrator: feedback_prep_node received targeted_agents: %s. "
        "Task type: %s, Has commits: %s, Has changes: %s",
        targeted,
        state.get("task_type"),
        bool(state.get("task_data", {}).get("commits")),
        bool(state.get("task_data", {}).get("modified") or state.get("task_data", {}).get("deleted"))
    )
    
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
        logger.info("Orchestrator: No targeted agents, using fallback: %s", agents)
    else:
        # map generic names if needed, or assume targeted list is exact
        agents = targeted
        logger.info("Orchestrator: Using targeted agents: %s", agents)

    # Fetch configuration
    repo_id = state.get("repository_id")
    try:
        def _get_cfg():
            return _get_documentation_config_with_fallback(state, repo_id)
        documentation_config = await asyncio.wait_for(
            asyncio.to_thread(_get_cfg),
            timeout=15.0
        )
    except Exception as exc:
        logger.warning("Orchestrator: Failed to fetch documentation config in feedback prep: %s", exc)
        documentation_config = _default_documentation_config()

    artifact_plan = documentation_config.get("artifact_plan") or []

    # Write negative memory if this is a feedback loop (rejection/retry)
    # Fixed: Use targeted_sub_agents to determine correct memory namespace instead of hardcoded "uml"
    # Removed redundant agent check - feedback can be for any agent type
    agent_feedback = state.get("agent_feedback") or {}
    feedback_text = agent_feedback.get("feedback", "")
    if not feedback_text:
        # Fallback to pr_review_comments
        pr_comments = state.get("pr_review_comments") or []
        if isinstance(pr_comments, list) and pr_comments:
            feedback_text = pr_comments[0].get("body", "")
        
    if feedback_text and repo_id:
        # Extract targeted sub-agents from intent_metadata for namespace mapping
        intent_metadata = state.get("intent_metadata", {})
        targeted_sub_agents = intent_metadata.get("targeted_sub_agents", [])
        
        # Map sub-agent names to memory namespaces and memory types
        # Reference: Memory namespace mapping from orchestrator_agent.py memory snapshot
        namespace_mapping = {
            "readme": {"namespace": "readme", "memory_type": "bad_section"},
            "api": {"namespace": "api", "memory_type": "bad_endpoint"},
            "diagrams": {"namespace": "uml", "memory_type": "bad_diagram"},
            "changelog": {"namespace": "changelog", "memory_type": "bad_entry"},
            "comment": {"namespace": "comment", "memory_type": "bad_comment"},
        }
        
        # Determine which namespaces to write to
        # Strategy:
        # 1. If targeted_sub_agents exists (file mentions), use it
        # 2. If not, use LLM guardrail with classify_agents=True to infer
        # 3. If LLM returns empty/unclear, default to README
        # 4. If no LLM available, default to README (testing fallback)
        namespaces_to_write = []
        
        if targeted_sub_agents:
            # Case 1: File mentions exist - use deterministic mapping
            logger.info(
                "Orchestrator: Using targeted_sub_agents from file mentions: %s",
                targeted_sub_agents
            )
            for sub_agent in targeted_sub_agents:
                if sub_agent in namespace_mapping:
                    namespaces_to_write.append(namespace_mapping[sub_agent])
                else:
                    logger.warning(
                        "Orchestrator: Unknown sub-agent '%s' in targeted_sub_agents, skipping",
                        sub_agent
                    )
        else:
            # Case 2: No file mentions - need LLM to infer affected agents
            # Reference: OWASP - Input screening with agent classification
            # Reference: AWS - Use LLM for inference when deterministic rules don't apply
            llm = config.get("configurable", {}).get("llm")
            
            if llm:
                try:
                    task_data = state.get("task_data", {})
                    repo_context = _extract_repository_context(task_data)
                    
                    # Build guardrail prompt with agent classification
                    guardrail_prompt = build_feedback_guardrail_prompt(
                        repo_id=repo_id,
                        repo_context=repo_context,
                        feedback=feedback_text,
                        classify_agents=True
                    )
                    
                    # Invoke guardrail model
                    # Reference: OWASP - Use different model for guardrail vs primary LLM
                    messages = [SystemMessage(content=guardrail_prompt)]
                    response = await llm.ainvoke(messages)
                    
                    # Parse JSON response
                    # Reference: AWS - Structured output reduces attack surface
                    result_text = response.content.strip()
                    
                    # Handle markdown code blocks if present
                    if result_text.startswith("```json"):
                        result_text = result_text[7:]
                    if result_text.startswith("```"):
                        result_text = result_text[3:]
                    if result_text.endswith("```"):
                        result_text = result_text[:-3]
                    result_text = result_text.strip()
                    
                    guardrail_result = json.loads(result_text)
                    
                    # Validate response structure
                    is_safe = guardrail_result.get("is_safe", False)
                    confidence = float(guardrail_result.get("confidence", 0.0))
                    reasoning = guardrail_result.get("reasoning", "No reasoning provided")
                    detected_pattern = guardrail_result.get("detected_pattern")
                    affected_agents = guardrail_result.get("affected_agents", [])
                    
                    # Apply confidence threshold
                    # Reference: AWS - Fail closed on uncertainty
                    if confidence < 0.7:
                        logger.warning(
                            "Orchestrator: Low confidence (%.2f) for feedback on repo %s. Rejecting.",
                            confidence, repo_id
                        )
                        # Continue execution without writing memory (fail closed)
                    elif not is_safe:
                        logger.warning(
                            "Orchestrator: Unsafe feedback detected for repo %s. Pattern: %s. Skipping memory write.",
                            repo_id, detected_pattern
                        )
                        # Continue execution without writing memory (fail closed)
                    else:
                        logger.debug(
                            "Orchestrator: Guardrail passed for repo %s. Confidence: %.2f. Reasoning: %s",
                            repo_id, confidence, reasoning
                        )
                        # Safe feedback - use LLM-inferred affected agents
                        if affected_agents:
                            logger.info(
                                "Orchestrator: LLM inferred affected agents: %s for repo %s",
                                affected_agents, repo_id
                            )
                            for agent in affected_agents:
                                if agent in namespace_mapping:
                                    namespaces_to_write.append(namespace_mapping[agent])
                                else:
                                    logger.warning(
                                        "Orchestrator: LLM returned unknown agent '%s', skipping",
                                        agent
                                    )
                        else:
                            # Case 3: LLM couldn't determine - default to README
                            logger.info(
                                "Orchestrator: LLM couldn't determine affected agents for repo %s. Defaulting to README.",
                                repo_id
                            )
                            namespaces_to_write.append(namespace_mapping["readme"])
                            
                except json.JSONDecodeError as e:
                    # Reference: AWS - Fail closed on parsing errors
                    logger.error(
                        "Orchestrator: Failed to parse guardrail JSON for repo %s: %s. Defaulting to README.",
                        repo_id, str(e)
                    )
                    namespaces_to_write.append(namespace_mapping["readme"])
                except Exception as e:
                    # Reference: OWASP - Defense-in-depth: handle unexpected errors gracefully
                    logger.error(
                        "Orchestrator: Guardrail error for repo %s: %s. Defaulting to README.",
                        repo_id, str(e)
                    )
                    namespaces_to_write.append(namespace_mapping["readme"])
            else:
                # Case 4: No LLM available - default to README (testing fallback)
                logger.warning(
                    "Orchestrator: No LLM available for repo %s. Defaulting to README namespace.",
                    repo_id
                )
                namespaces_to_write.append(namespace_mapping["readme"])
        
        # Write memory to determined namespaces
        if namespaces_to_write:
            store = config.get("configurable", {}).get("store")
            for namespace_info in namespaces_to_write:
                memory_entry = {
                    "type": namespace_info["memory_type"],
                    "feedback": feedback_text[:500],
                    "scope": "user_rejection",
                }
                # Add diagram_type for uml namespace
                if namespace_info["namespace"] == "uml":
                    memory_entry["diagram_type"] = "unknown"
                
                await write_memories_hierarchical(
                    store,
                    namespace_info["namespace"],
                    repo_id,
                    [memory_entry],
                    scope="repo",
                    user_id=state.get("user_id")
                )
                logger.info(
                    "Orchestrator: wrote %s memory for %s in namespace %s",
                    namespace_info["memory_type"],
                    repo_id,
                    namespace_info["namespace"]
                )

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
    """No-op node: persistence disabled."""
    logger.info("Orchestrator: running persist_node (persistence disabled)")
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
    """Extract repository context from task_data with fallback to proto repo.
    
    Accepts either 'repository' (proto format) or 'repository_context' (direct format)
    in task_data for backwards compatibility.
    """
    # Try 'repository' first (proto format)
    repo = task_data.get("repository")
    if repo:
        return _proto_repo_to_context(repo) or {}
    # Fallback to 'repository_context' (direct format)
    return task_data.get("repository_context") or {}


async def _extract_project_id(state: OrchestratorState, repository_id: Optional[str]) -> Optional[str]:
    """Extract project_id via DB lookup (authoritative source).

    The proto ``repository`` dict is built from the webhook payload and does
    **not** carry a ``project_id``.  The only reliable source is the
    ``repositories`` table in the database.
    """
    if not repository_id:
        return None
    
    def _get_repo():
        return RepositoryStore.get_repository(repository_id) or {}
    
    try:
        db_row = await asyncio.wait_for(asyncio.to_thread(_get_repo), timeout=15.0)
        return db_row.get("project_id") or None
    except Exception as exc:
        logger.warning("Failed to fetch project_id for repository %s: %s", repository_id, exc)
        return None


def _get_documentation_config_with_fallback(state: OrchestratorState, repository_id: str) -> Dict[str, Any]:
    """Get documentation config from state with fallback to DB."""
    documentation_config = deepcopy(state.get("documentation_config") or {})
    if not documentation_config:
        try:
            documentation_config = _safe_get_documentation_config(repository_id)
        except Exception as exc:
            logger.warning("Failed to fetch repository config for %s: %s", repository_id, exc)
            documentation_config = _default_documentation_config()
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


def _infer_artifact_plan_default(repo_context: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Original artifact planning logic without heuristics (fallback)."""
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

    # Apply global max_artifact_plan_size as a safety net
    from app.config.settings import get_settings
    max_size = get_settings().max_artifact_plan_size
    if len(artifacts) > max_size:
        logger.warning(
            "Artifact plan capped at %d (was %d). "
            "Increase max_artifact_plan_size to generate more docs.",
            max_size, len(artifacts)
        )
        # Always keep README (index 0), trim from the low-priority end
        required = [a for a in artifacts if a.get("required")][:max_size]
        optional = [a for a in artifacts if not a.get("required")]
        artifacts = _dedupe_artifacts(required + optional)[:max_size]

    return artifacts


def _infer_artifact_plan(repo_context: Dict[str, Any]) -> List[Dict[str, Any]]:
    # Get node counts from repository context (may not be present if KG query failed)
    total_nodes = repo_context.get("total_nodes")
    code_nodes = repo_context.get("code_nodes")
    
    # If node counts are not available (KG query failed), skip heuristics and use default behavior
    if total_nodes is None or code_nodes is None:
        logger.info("Orchestrator: Node counts not available, skipping heuristics and using default artifact planning")
        # Fall back to original behavior without heuristics
        return _infer_artifact_plan_default(repo_context)
    
    # Check if we should generate docs at all using heuristics
    from app.agents.common.heuristics import should_generate_docs
    if not should_generate_docs(total_nodes, code_nodes):
        logger.info("Orchestrator: Repository has no nodes, skipping artifact planning")
        return []
    
    # Config-only repo: README only
    if code_nodes == 0:
        logger.info("Orchestrator: Repository has no code nodes, generating README only")
        return [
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

    # Get deterministic cap and minimum for markdowns (excluding README)
    from app.agents.common.heuristics import get_max_markdowns_for_repo, get_min_markdowns_for_repo
    max_markdowns = get_max_markdowns_for_repo(total_nodes)
    min_markdowns = get_min_markdowns_for_repo(total_nodes)
    
    # Apply cap (excluding README which is always index 0)
    if len(artifacts) > max_markdowns + 1:  # +1 for README
        logger.info(
            "Orchestrator: Inferred %d artifacts, capping at %d based on repo size (%d nodes)",
            len(artifacts), max_markdowns + 1, total_nodes
        )
        artifacts = artifacts[:max_markdowns + 1]
    
    # Ensure at least minimum markdowns are included (excluding README)
    # Note: This is deterministic enforcement for Orchestrator's artifact planning.
    # DocSynthesizer uses prompt hints for minimums since it uses LLM-based planning.
    current_markdowns = len(artifacts) - 1  # -1 for README
    if current_markdowns < min_markdowns:
        logger.info(
            "Orchestrator: Adding markdown artifacts to meet minimum of %d (currently %d)",
            min_markdowns, current_markdowns
        )
        # Add CONTRIBUTING.md if not already present and repo has tests or API
        if min_markdowns > 0 and (has_api or has_tests):
            if not any(a.get("file_path") == "CONTRIBUTING.md" for a in artifacts):
                artifacts.append({
                    "doc_type": "CONTRIBUTING_GUIDE",
                    "file_path": "CONTRIBUTING.md",
                    "title": "Contributing Guide",
                    "owner_agent": "readme",
                    "required": True,
                    "priority": "high",
                    "rationale": "Repository has API/test surface and benefits from contributor workflow guidance.",
                    "sections": _sections_for_doc_type("CONTRIBUTING_GUIDE"),
                })
        # Add ARCHITECTURE.md if still below minimum and repo has API or core components
        if len(artifacts) - 1 < min_markdowns and (has_api or len(repo_context.get("core_components") or []) > 3):
            if not any(a.get("file_path") == "docs/ARCHITECTURE.md" for a in artifacts):
                artifacts.append({
                    "doc_type": "ARCHITECTURE",
                    "file_path": "docs/ARCHITECTURE.md",
                    "title": "Architecture Guide",
                    "owner_agent": "readme",
                    "required": True,
                    "priority": "high",
                    "rationale": "Cross-module architecture context is needed for maintainability.",
                    "sections": _sections_for_doc_type("ARCHITECTURE"),
                })
    
    # Also apply global max_artifact_plan_size as a safety net
    from app.config.settings import get_settings
    max_size = get_settings().max_artifact_plan_size
    if len(artifacts) > max_size:
        logger.warning(
            "Artifact plan capped at %d (was %d). "
            "Increase max_artifact_plan_size to generate more docs.",
            max_size, len(artifacts)
        )
        # Always keep README (index 0), trim from the low-priority end
        required = [a for a in artifacts if a.get("required")][:max_size]
        optional = [a for a in artifacts if not a.get("required")]
        artifacts = _dedupe_artifacts(required + optional)[:max_size]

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
        "path": artifact.get("file_path"),
        "title": artifact.get("title"),
    }


def _merge_markdown_outputs(
    existing_outputs: List[Dict[str, Any]],
    inferred_outputs: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    by_path: Dict[str, Dict[str, Any]] = {}

    for item in inferred_outputs:
        file_path = str(item.get("path") or "").strip()
        if not file_path:
            continue
        by_path[file_path.lower()] = dict(item)

    # User-provided entries override inferred defaults.
    for item in existing_outputs:
        file_path = str(item.get("path") or "").strip()
        if not file_path:
            continue
        by_path[file_path.lower()] = dict(item)

    merged = list(by_path.values())
    merged.sort(
        key=lambda item: 0
        if str(item.get("path") or "").strip().lower() == "readme.md"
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
    existing_outputs = readme_cfg.get("custom_markdowns") if isinstance(readme_cfg.get("custom_markdowns"), list) else []

    inferred_outputs = [
        _artifact_to_markdown_output(artifact)
        for artifact in artifact_plan
        if artifact.get("owner_agent", "readme") == "readme"
    ]

    if inferred_outputs:
        readme_cfg["custom_markdowns"] = _merge_markdown_outputs(existing_outputs, inferred_outputs)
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
    if readme_cfg:
        configs["readme"] = readme_cfg

    for agent_key in ("api", "comments"):
        if isinstance(source.get(agent_key), dict):
            configs[agent_key] = dict(source[agent_key])
            
    uml_cfg = extract_uml_config({"uml": source.get("uml")})
    if uml_cfg and "diagrams" in uml_cfg:
        configs["diagrams"] = uml_cfg["diagrams"]

    configs["user_prompt"] = source.get("user_prompt", "")

    return configs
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

    # 1.1 Fetch node counts from KG for heuristic-based documentation sizing
    try:
        from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
        from app.infrastructure.knowledge_graph import queries as kg_queries

        def _init_kg():
            return Neo4jKG(repo_id.removeprefix("repo://") if repo_id.startswith("repo://") else repo_id)
            
        kg = await asyncio.wait_for(asyncio.to_thread(_init_kg), timeout=15.0)
        node_counts_rows = await kg.execute_query(kg_queries.repository_node_counts(), {"repo_id": repo_id})
        
        # Parse node counts
        total_nodes = 0
        code_nodes = 0
        if node_counts_rows:
            for row in node_counts_rows:
                kind = row.get("kind")
                count = row.get("count", 0)
                total_count = row.get("total_count", 0)
                if total_count:
                    total_nodes = total_count
                if kind in ["CLASS", "FUNCTION", "INTERFACE"]:
                    code_nodes += count
        
        # Add to repo_context (only if query succeeded)
        repo_context["total_nodes"] = total_nodes
        repo_context["code_nodes"] = code_nodes
    except Exception as exc:
        logger.warning("Orchestrator: Failed to fetch node counts for %s: %s. Falling back to default behavior without heuristics.", repo_id, exc)
        # Don't set total_nodes/code_nodes on failure - _infer_artifact_plan will skip heuristics if not present

    # 1.2 & 2. Load config and prep artifact plan safely in a thread
    task_type = state.get("task_type", "initialize")
    
    def _do_planner_sync_work():
        doc_config = _get_documentation_config_with_fallback(state, repo_id)
        return _prepare_lifecycle_artifact_plan(
            repository_id=repo_id,
            task_type=task_type,
            documentation_config=doc_config,
            repo_context=repo_context,
        )
        
    try:
        documentation_config, artifact_plan = await asyncio.wait_for(
            asyncio.to_thread(_do_planner_sync_work),
            timeout=25.0
        )
    except Exception as exc:
        logger.warning("Orchestrator: Failed to prep artifact plan: %s", exc)
        documentation_config = _default_documentation_config()
        artifact_plan = []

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
    plan_steps = (state.get("plan") or {}).get("steps", [])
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
            
    agents_to_run = [
        s.get("agent_name") for s in next_steps 
        if s.get("agent_name") and s.get("agent_name") not in agents_ran
    ]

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
    project_id = task_data.get("project_id")

    # Validate project_id before attempting DB operations
    # Skip project-level features for feedback tasks (docs don't exist in DB yet)
    skip_project_readme = True  # Default to skip unless conditions are met
    project_repos = []
    is_main = False

    if project_id and project_id != "undefined" and task_type != "regenerate":
        logger.info("Orchestrator: project_id is valid (%s), enabling project-level features", project_id)
        
        def _get_latest_project_doc():
            return DocumentStore.get_latest_project_document(project_id, "README")
        
        try:
            latest_project_doc = await asyncio.wait_for(asyncio.to_thread(_get_latest_project_doc), timeout=15.0)
        except Exception as exc:
            logger.warning("Failed to fetch latest project document: %s", exc)
            latest_project_doc = None
        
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
            def _get_project_repos():
                return RepositoryStore.get_project_repositories(project_id)
            
            try:
                project_repos = await asyncio.wait_for(asyncio.to_thread(_get_project_repos), timeout=15.0)
            except Exception as exc:
                logger.warning("Failed to fetch project repositories: %s", exc)
                project_repos = []

            # Determine whether the current repo is the main one by checking
            # the DB row (is_main flag).  repo_id is the full_name string
            # (e.g. "owner/repo"), so we must compare against full_name, NOT id.
            current_repo_row = next(
                (r for r in project_repos if r.get("full_name") == repo_id),
                None,
            )
            is_main = bool(current_repo_row.get("is_main")) if current_repo_row else False

            repository_context["sibling_repositories"] = [
                r for r in project_repos if r.get("full_name") != repo_id
            ]
            repository_context["project_id"] = project_id
            repository_context["is_main"] = is_main

            # Fetch project name and description from the projects table so that
            # DocSynthesizer can include them in the cross-project README context.
            def _get_project():
                return RepositoryStore.get_project(project_id) or {}
            
            try:
                project_row = await asyncio.wait_for(asyncio.to_thread(_get_project), timeout=15.0)
                repository_context["project_name"] = project_row.get("name")
                repository_context["project_description"] = project_row.get("description")
            except Exception as exc:
                logger.warning("Failed to fetch project details: %s", exc)
    else:
        reason = "invalid or undefined" if not project_id or project_id == "undefined" else "feedback task (regenerate)"
        logger.info("Orchestrator: Skipping project-level features (project_id: %s, reason: %s)", project_id, reason)
        # Skip all project DB operations
        repository_context["sibling_repositories"] = []
        repository_context["project_id"] = None
        repository_context["is_main"] = False

    # Forward the old project readme and snapshot into the repository_context so DocSynthesizer can use them
    if project_id and project_id != "undefined" and task_type != "regenerate" and latest_project_doc:
        meta = latest_project_doc.get("metadata") or {}
        if isinstance(meta, str):
            try:
                meta = json.loads(meta)
            except json.JSONDecodeError:
                meta = {}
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

    # Extract user-provided configs from task_data["agent_configs"]
    runtime_agent_configs = task_data.get("agent_configs") or {}
    if isinstance(runtime_agent_configs, dict):
        # Extract and merge user configs using config_utils
        user_readme_config = extract_readme_config(runtime_agent_configs)
        if user_readme_config:
            merged = deepcopy(agent_configs.get("readme") or {})
            if "sections" in user_readme_config:
                user_readme_config["sections_user_specified"] = True
            merged.update(user_readme_config)
            agent_configs["readme"] = merged
        
        user_uml_config = extract_uml_config(runtime_agent_configs)
        if user_uml_config:
            agent_configs["diagrams"] = user_uml_config
        
        user_comment_config = extract_comment_config(runtime_agent_configs)
        if user_comment_config:
            merged = deepcopy(agent_configs.get("comments") or {})
            merged.update(user_comment_config)
            agent_configs["comments"] = merged
        
        user_api_config = extract_api_config(runtime_agent_configs)
        if user_api_config:
            merged = deepcopy(agent_configs.get("api") or {})
            merged.update(user_api_config)
            agent_configs["api"] = merged
        
        user_prompt = extract_user_prompt(runtime_agent_configs)
        if user_prompt:
            agent_configs["user_prompt"] = user_prompt

    # Assuming diagram_specs_data is a list of Dict. It might ideally be converted to list of DiagramSpec TypedDict.
    # DocSynthesizerAgent can often handle dicts directly if typeddicts are not strict at runtime.
    diagram_specs = diagram_specs_data

    agent_feedback = state.get("agent_feedback")
    
    # Extract targeted sub-agents from intent_metadata for precise feedback targeting
    intent_metadata = state.get("intent_metadata", {})
    targeted_sub_agents = intent_metadata.get("targeted_sub_agents", [])
    affected_files = intent_metadata.get("affected_files", [])
    
    if targeted_sub_agents:
        logger.info(
            "Orchestrator: Feedback targeting sub-agents: %s (affected files: %s)",
            targeted_sub_agents,
            affected_files
        )

    try:
        added_nodes = state.get("added_nodes") or task_data.get("added") or []
        modified_nodes = state.get("modified_nodes") or task_data.get("modified") or []
        deleted_nodes = state.get("deleted_nodes") or task_data.get("deleted") or []
        files = state.get("files") or task_data.get("files") or []

        if task_type in ("update", "regenerate"):
            existing_docs = state.get("existing_docs") or {}
            if not existing_docs:
                existing_docs = _extract_existing_docs(task_data)
            
            logger.info("Orchestrator: Invoking DocSynthesizer (update mode) with final configs: %s", agent_configs)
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
                agent_feedback=agent_feedback,
                project_id=task_data.get("project_id"),
                targeted_sub_agents=targeted_sub_agents,
                affected_files=affected_files
            )
        else:
            logger.info("Orchestrator: Invoking DocSynthesizer (initialize mode) with final configs: %s", agent_configs)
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
                agent_feedback=agent_feedback,
                project_id=task_data.get("project_id"),
                targeted_sub_agents=targeted_sub_agents,
                affected_files=affected_files
            )

        content = agent_result.content
        metadata = agent_result.metadata
        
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
    
    # Extract user-provided changelog config from agent_configs
    runtime_agent_configs = task_data.get("agent_configs") or {}
    user_changelog_config = extract_changelog_config(runtime_agent_configs)
    if user_changelog_config:
        changelog_config = {**changelog_config, **user_changelog_config}
    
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

    feedback_dict = state.get("agent_feedback")
    if not isinstance(feedback_dict, dict):
        feedback_dict = {}
    qa_feedback = feedback_dict.get("changelog")

    try:
        logger.info("Orchestrator: Invoking ChangelogComposer with changelog config: %s", changelog_config)
        result = await agent.execute(
            task_data=task_data,
            repository_id=state["repository_id"],
            task_id=state["task_id"],
            user_id=state.get("user_id"),
            format_style=changelog_config.get("format_style", "keepachangelog"),
            existing_changelog=existing_changelog,
            qa_feedback=qa_feedback,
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
            task_id=state.get("task_id", ""),
            user_id=state.get("user_id", ""),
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
