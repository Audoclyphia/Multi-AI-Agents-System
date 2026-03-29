"""
Orchestrator workflow nodes.

Graph: route -> execute -> assemble -> END

- route_node    — deterministic: decides which agents to run.
- execute_node  — fans out to all planned agents concurrently.
- assemble_node — collects results into the final output dict.

The two private helpers (_run_doc_synthesizer, _run_changelog) are the
only places that know each sub-agent's specific invocation API.  Adding
or changing a sub-agent means editing only the corresponding helper.
"""

from __future__ import annotations

import asyncio
import logging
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

# ---------------------------------------------------------------------------
# planner_node
# ---------------------------------------------------------------------------
async def planner_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    """
    Plan the execution of the agents based on the task type and available data.
    """
    import json
    llm = config["configurable"]["llm"]
    store = config.get("configurable", {}).get("store")

    # 1. Fetch Repository Metadata
    repo_id = state.get("repository_id")
    task_data = state.get("task_data", {})
    repo_context = task_data.get("repository_context", {})
    
    # 2. Determine Task Type
    task_type = state.get("task_type", "initialize")
    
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
    response = await llm.ainvoke(messages)
    plan_json = json.loads(response.content)
    
    return {"plan": plan_json}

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

async def route_node(state: OrchestratorState) -> Dict[str, Any]:
    """Decide which agents to run based on task type and available data.

    Rules:
    - Always run ``doc_synthesizer`` (both initialize and update tasks).
    - Run ``changelog`` only on ``update`` tasks that carry commit data.
    """
    task_type = state.get("task_type", "initialize")
    task_data = state.get("task_data") or {}
    repository_id = state.get("repository_id")
    
    # Fetch DB configuration
    documentation_config = state.get("documentation_config", {})
    if not documentation_config and repository_id:
        try:
            documentation_config = RepositoryStore.get_repository_config(repository_id)
        except Exception as e:
            logger.warning(f"Failed to fetch repository config for {repository_id}: {e}")
            documentation_config = {
                "format": "MARKDOWN",
                "include_uml": True,
                "doc_types": ["README", "API_REFERENCE"]
            }

    agents_to_run: List[str] = ["doc_synthesizer"]

    if task_type == "update" and task_data.get("commits"):
        agents_to_run.append("changelog")

    logger.info(
        "Orchestrator: task_type=%s → agents_to_run=%s",
        task_type, agents_to_run,
    )
    return {"agents_to_run": agents_to_run, "documentation_config": documentation_config}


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
    
    if "qa_verifier" in agents_to_run:
         pass # tasks["qa_verifier"] = ... 

    if not tasks:
        logger.warning("ExecuteNode: No agents registered to run (available: %s)", agents_to_run)
        return {"agent_results": {}, "error": "No agents registered to run"}

    # 4. Run concurrently
    logger.info("ExecuteNode: Running %d tasks concurrently", len(tasks))
    keys = list(tasks.keys())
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
    """Build the final output dict from all agent results and persist to Relational DB."""
    logger.info("Orchestrator: assembling final output")
    results = state.get("agent_results") or {}
    repository_id = state.get("repository_id")
    config = state.get("documentation_config", {})
    output_format = config.get("format", "MARKDOWN")

    documentation_content = results.get("doc_synthesizer", {}).get("content", "")
    changelog_content = results.get("changelog", {}).get("changelog_content", "")

    # Save to Supabase (Mock)
    if repository_id:
        try:
            if documentation_content:
                content_hash = hashlib.sha256(documentation_content.encode('utf-8')).hexdigest()
                DocumentStore.save_generated_document(
                    repository_id=repository_id,
                    doc_type="README",  # Or could be generalized
                    output_format=output_format,
                    file_path="README.md",
                    content_hash=content_hash
                )
            
            if changelog_content:
                content_hash = hashlib.sha256(changelog_content.encode('utf-8')).hexdigest()
                DocumentStore.save_generated_document(
                    repository_id=repository_id,
                    doc_type="CHANGELOG",
                    output_format=output_format,
                    file_path="CHANGELOG.md",
                    content_hash=content_hash
                )
        except Exception as e:
            logger.error(f"Failed to persist documents to DB: {e}")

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
    repository_context: Optional[Dict[str, Any]] = (
        task_data.get("repository_context")
        or _proto_repo_to_context(task_data.get("repository"))
    )

    # Extract db configs passed down via route_node
    config = state.get("documentation_config", {}).copy()
    diagram_specs_data = config.pop("uml", [])
    agent_configs = config

    # Assuming diagram_specs_data is a list of Dict. It might ideally be converted to list of DiagramSpec TypedDict.
    # DocSynthesizerAgent can often handle dicts directly if typeddicts are not strict at runtime.
    diagram_specs = diagram_specs_data

    try:
        if task_type == "update":
            existing_docs = _extract_existing_docs(task_data)
            file_changes = task_data.get("changed_files") or []
            agent_result = await agent.execute(
                repository_id=repo_id,
                task_id=task_id,
                user_id=state.get("user_id"),
                task_type="update",
                existing_docs=existing_docs,
                file_changes=file_changes,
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

    try:
        result = await agent.execute(
            task_data=task_data,
            repository_id=state["repository_id"],
            task_id=state["task_id"],
            user_id=state.get("user_id"),
            format_style=changelog_config.get("format_style", "keepachangelog"),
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
    # README files extraction
    readme_files = task_data.get("current_readme_files") or []
    if readme_files:
        parts = [f.get("content", "") for f in readme_files if f.get("content")]
        if parts:
            existing["readme"] = "\n\n".join(parts)

    # Diagrams Extraction
    diagram_files = task_data.get("current_diagram_files") or []
    for diagram in diagram_files:
        filename = diagram.get("file_path", "unknown_diagram")
        content = diagram.get("content", "")
        if content:
            existing[filename] = content
    
    # API Docs (yaml or json file)
    api_doc_files = task_data.get("current_api_doc_files") or []
    for api_doc in api_doc_files:
        filename = api_doc.get("file_path", "unknown_api_doc")
        content = api_doc.get("content", "")
        if content:
            existing[filename] = content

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
        "has_api": repo.get("has_api", True),
        "has_cli": repo.get("has_cli", False),
        "has_tests": repo.get("has_tests", False),
        "project_types": repo.get("project_types") or [],
    }
