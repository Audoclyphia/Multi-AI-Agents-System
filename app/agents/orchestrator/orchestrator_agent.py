"""
Orchestrator Agent — top-level workflow coordinator.

Graph:

    intent → {status, feedback_prep, planner} → scheduler → {execute, assemble} → persist → END

- ``intent``        — classifies task type (system_query, feedback, or documentation task).
- ``status``        — handles system health queries (END).
- ``feedback_prep``  — prepares feedback for regenerate tasks.
- ``planner``       — plans which agents to run for documentation tasks.
- ``scheduler``     — dispatches agents and manages execution loop.
- ``execute``       — fans out to DocSynthesizer and/or ChangelogComposer in parallel.
- ``assemble``      — collects results into the final output dict.
- ``persist``       — persists results to storage (END).

Memory:
    A single shared ``store`` (plain dict by default, swappable for any
    persistent backend) is created here and passed to every sub-agent.
    All agents share namespace isolation via ("agent_name", "repo_id") keys
    managed by ``DocSynthesizer.memory_manager``.
"""

from __future__ import annotations

import inspect
import logging
from typing import Any, Dict, List, Optional

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, StateGraph

from .state import OrchestratorState
from .nodes import (
    planner_node, 
    scheduler_node, 
    execute_node, 
    assemble_node, 
    intent_node, 
    feedback_prep_node, 
    status_node,
    persist_node
)

logger = logging.getLogger(__name__)


class OrchestratorAgent:
    """
    Top-level orchestrator.

    Runs DocSynthesizer and ChangelogComposer in parallel when a task
    arrives, then aggregates their results.

    Parameters
    ----------
    llm:
        Language model.
    doc_synthesizer:
        Wired ``DocSynthesizerAgent`` instance.
    changelog_agent:
        Wired ``ChangelogComposerAgent`` instance.
    store:
        Shared memory store passed to all sub-agents.  Defaults to a
        plain dict (in-process only).  Swap for a persistent backend
        (e.g. ``SqliteStore``) to retain memories across restarts:

            from langgraph.store.sqlite import AsyncSqliteStore
            store = AsyncSqliteStore("doc_agent_memory.db")
            orchestrator = OrchestratorAgent(llm=llm, store=store)

    checkpointer:
        LangGraph checkpointer for state persistence.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        *,
        doc_synthesizer: Any = None,
        changelog_agent: Any = None,
        checkpointer: Any = None,
        store: Any = None,
    ):
        self.llm = llm
        self._doc_synthesizer = doc_synthesizer
        self._changelog_agent = changelog_agent
        self._qa_verifier: Any = None

        # Shared memory store — one instance, shared across ALL sub-agents.
        # Plain dict works for single-process deployments.
        # Replace with a persistent store for production.
        self._store: Any = store if store is not None else {}

        from app.infrastructure.persistence.store_wiring import wire_orchestrator_agents

        wire_orchestrator_agents(self)

        self._graph = self._build_graph(checkpointer)

    def register_doc_synthesizer(self, agent: Any) -> None:
        """Attach the DocSynthesizer after construction."""
        from app.infrastructure.persistence.store_wiring import wire_store_to_agent

        self._doc_synthesizer = agent
        wire_store_to_agent(agent, self._store)
        logger.info("Orchestrator: registered doc_synthesizer")

    def register_changelog_agent(self, agent: Any) -> None:
        """Attach the ChangelogComposer after construction."""
        from app.infrastructure.persistence.store_wiring import wire_store_to_agent

        self._changelog_agent = agent
        wire_store_to_agent(agent, self._store)
        logger.info("Orchestrator: registered changelog_agent")

    def register_qa_verifier(self, agent: Any) -> None:
        """Attach the QAVerifier after construction."""
        from app.infrastructure.persistence.store_wiring import wire_store_to_agent

        self._qa_verifier = agent
        wire_store_to_agent(agent, self._store)
        logger.info("Orchestrator: registered qa_verifier")

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_graph(self, checkpointer: Any):
        """Build and compile the orchestrator workflow loop."""
        wf = StateGraph(OrchestratorState)

        wf.add_node("intent", intent_node)
        wf.add_node("feedback_prep", feedback_prep_node)
        wf.add_node("status", status_node)
        wf.add_node("planner", planner_node)
        wf.add_node("scheduler", scheduler_node)
        wf.add_node("execute", execute_node)
        wf.add_node("assemble", assemble_node)
        wf.add_node("persist", persist_node)

        def should_continue(state: OrchestratorState) -> str:
            if state.get("agents_to_run"):
                return "execute"
            return "assemble"

        def route_intent(state: OrchestratorState) -> str:
            intent = state.get("intent_type")
            if intent == "system_query":
                return "status"
            if intent == "feedback":
                return "feedback_prep"
            return "planner"

        wf.set_entry_point("intent")
        wf.add_conditional_edges("intent", route_intent, {
            "status": "status",
            "feedback_prep": "feedback_prep",
            "planner": "planner"
        })
        
        wf.add_edge("status", END)
        wf.add_edge("feedback_prep", "scheduler")
        wf.add_edge("planner", "scheduler")
        wf.add_conditional_edges("scheduler", should_continue, {
            "execute": "execute",
            "assemble": "assemble"
        })
        wf.add_edge("execute", "scheduler")
        wf.add_edge("assemble", "persist")
        wf.add_edge("persist", END)

        # Note: store is NOT passed to compile() here — it lives in
        # configurable so every node can access it via config["configurable"]["store"].
        return wf.compile(checkpointer=checkpointer)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(
        self,
        task_id: str,
        repository_id: str,
        task_type: str = "initialize",
        task_data: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
        agent_feedback: Optional[Dict[str, Any]] = None,
        pr_review_comments: Optional[List[Dict[str, Any]]] = None,
    ) -> Dict[str, Any]:
        """Run the orchestrator and return the aggregated result."""
        if task_type.lower() not in {"initialize", "update", "feedback", "status", "health", "config"}:
            raise ValueError(f"Unsupported task_type: {task_type}")

        if task_type.lower() == "update":
            if not task_data:
                raise ValueError("task_data is required for update tasks")
            has_commits = bool(task_data.get("commits"))
            has_changes = bool(
                task_data.get("added")
                or task_data.get("modified")
                or task_data.get("deleted")
                or task_data.get("files")
            )
            if not has_commits and not has_changes:
                raise ValueError(
                    "Update tasks require at least 'commits', 'added', 'modified', 'deleted', or 'files' in task_data"
                )

        normalized_task_data = task_data or {}
        added_nodes = normalized_task_data.get("added") or []
        modified_nodes = normalized_task_data.get("modified") or []
        deleted_nodes = normalized_task_data.get("deleted") or []
        files = normalized_task_data.get("files") or []

        initial = OrchestratorState(
            messages=[],
            task_id=task_id,
            repository_id=repository_id,
            user_id=user_id,
            task_type=task_type,
            agent_feedback=agent_feedback,
            pr_review_comments=pr_review_comments,
            task_data=normalized_task_data,
            added_nodes=added_nodes,
            modified_nodes=modified_nodes,
            deleted_nodes=deleted_nodes,
            files=files,
            documentation_config={},
            artifact_plan=[],
            agents_to_run=[],
            agent_results={},
            final_output=None,
            error=None,
        )

        from app.config.settings import get_settings
        result = await self._graph.ainvoke(
            initial,
            config={
                "run_name": "OrchestratorAgent",
                "recursion_limit": get_settings().graph_recursion_limit,
                "tags": ["orchestrator", "multi-agent-system"],
                "metadata": {
                    "repository_id": repository_id,
                    "task_id": task_id,
                    "task_type": task_type,
                    "user_id": user_id or "",
                },
                "configurable": {
                    "llm": self.llm,
                    "doc_synthesizer": self._doc_synthesizer,
                    "changelog_agent": self._changelog_agent,
                    "qa_verifier": self._qa_verifier,
                    # ── Shared memory store ────────────────────────
                    # All nodes and sub-agents access memory via:
                    #   store = config["configurable"]["store"]
                    "store": self._store,
                }
            },
        )

        final = result.get("final_output") or {}
        logger.info(
            "Orchestrator: done | task_id=%s | succeeded=%s | failed=%s",
            task_id,
            final.get("agents_succeeded", []),
            final.get("agents_failed", []),
        )
        return final

    # ------------------------------------------------------------------
    # Memory inspection (for debugging / monitoring)
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_entries(item: Any) -> List[Dict[str, Any]]:
        if item is None:
            return []
        value = getattr(item, "value", item)
        if isinstance(value, dict):
            entries = value.get("entries")
            return entries if isinstance(entries, list) else []
        return value if isinstance(value, list) else []

    def _load_namespace_entries(self, namespace: tuple[str, str]) -> List[Dict[str, Any]]:
        if isinstance(self._store, dict):
            data = self._store.get(namespace, [])
            return data if isinstance(data, list) else []

        try:
            item = self._store.get(namespace, "_entries")
            if inspect.isawaitable(item):
                logger.warning("Orchestrator: async store.get not supported in sync snapshot path")
                return []
            return self._extract_entries(item)
        except Exception:
            return []

    def _clear_namespace_entries(self, namespace: tuple[str, str]) -> bool:
        if isinstance(self._store, dict):
            self._store[namespace] = []
            return True

        if hasattr(self._store, "put"):
            result = self._store.put(namespace, "_entries", {"entries": []})
            if inspect.isawaitable(result):
                logger.warning("Orchestrator: async store.put not supported in sync clear path")
                return False
            return True

        return False

    def get_memory_snapshot(self, repository_id: str) -> Dict[str, Any]:
        """Return all stored memories for a repository, grouped by agent.

        Useful for debugging and monitoring what the agents have learned.
        """
        snapshot: Dict[str, Any] = {}
        for agent_name in ("readme", "uml", "changelog", "api", "comment"):
            namespace: tuple[str, str] = (agent_name, repository_id)
            try:
                entries = self._load_namespace_entries(namespace)
                snapshot[agent_name] = {
                    "total": len(entries),
                    "good": [e for e in entries if "good" in e.get("type", "")],
                    "bad":  [e for e in entries if "good" not in e.get("type", "")],
                }
            except Exception:
                snapshot[agent_name] = {"total": 0, "good": [], "bad": []}
        return snapshot

    def clear_memory(self, repository_id: str, agent_name: Optional[str] = None) -> None:
        """Clear memory for a repository, optionally scoped to one agent."""
        agents = [agent_name] if agent_name else ["readme", "uml", "changelog", "api", "comment"]
        for name in agents:
            namespace: tuple[str, str] = (name, repository_id)
            try:
                ok = self._clear_namespace_entries(namespace)
                if ok:
                    logger.info("Orchestrator: cleared memory for %s/%s", name, repository_id)
                else:
                    logger.warning("Orchestrator: could not clear memory for %s/%s", name, repository_id)
            except Exception as exc:
                logger.warning("Orchestrator: failed to clear memory for %s: %s", name, exc)