"""
Orchestrator Agent — top-level workflow coordinator.

Graph:

    route -> execute -> assemble -> END

- ``route``   — decides which agents to run (no LLM, purely deterministic).
- ``execute`` — fans out to DocSynthesizer and/or ChangelogComposer in parallel.
- ``assemble``— collects results into the final output dict.

Why not the old LLM-as-router pattern?
The decision of "run documentation + changelog" is fully determined by the
task type and whether commit data is present.  An LLM loop just adds latency
and token cost without adding value.  New agents can be added in ``nodes.py``
by editing ``route_node`` and writing a ``_run_<name>`` helper.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, StateGraph

from .state import OrchestratorState
from .nodes import route_node, execute_node, assemble_node

logger = logging.getLogger(__name__)


class OrchestratorAgent:
    """
    Top-level orchestrator.

    Runs DocSynthesizer and ChangelogComposer in parallel when a task
    arrives, then aggregates their results.

    Parameters
    ----------
    llm:
        Language model.  Not used for routing (routing is deterministic)
        but kept for forward compatibility (e.g. future summarisation step).
    doc_synthesizer:
        Wired ``DocSynthesizerAgent`` instance.
    changelog_agent:
        Wired ``ChangelogComposerAgent`` instance.
    checkpointer:
        LangGraph checkpointer for state persistence.
    store:
        LangGraph BaseStore for long-term memory.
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
        self._graph = self._build_graph(checkpointer, store)

    def register_doc_synthesizer(self, agent: Any) -> None:
        """Attach the DocSynthesizer after construction."""
        self._doc_synthesizer = agent
        logger.info("Orchestrator: registered doc_synthesizer")

    def register_changelog_agent(self, agent: Any) -> None:
        """Attach the ChangelogComposer after construction."""
        self._changelog_agent = agent
        logger.info("Orchestrator: registered changelog_agent")

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_graph(self, checkpointer: Any, store: Any):
        """Build and compile the 3-node deterministic workflow."""
        wf = StateGraph(OrchestratorState)

        wf.add_node("route", route_node)
        wf.add_node("execute", execute_node)
        wf.add_node("assemble", assemble_node)

        wf.set_entry_point("route")
        wf.add_edge("route", "execute")
        wf.add_edge("execute", "assemble")
        wf.add_edge("assemble", END)

        return wf.compile(checkpointer=checkpointer, store=store)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(
        self,
        task_id: str,
        repository_id: str,
        task_type: str = "initialize",
        task_data: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        """Run the orchestrator and return the aggregated result.

        Parameters
        ----------
        task_id:
            Unique identifier for this task run.
        repository_id:
            Repository identifier in the knowledge graph.
        task_type:
            ``"initialize"`` for first-time documentation generation,
            ``"update"`` for incremental updates triggered by a push event.
        task_data:
            Proto task payload decoded to a plain dict.  For update tasks
            this should include ``commits``, ``changed_files``,
            ``current_readme_files``, and optionally ``repository``.

        Returns
        -------
        Dict[str, Any]
            Final output with keys: ``task_id``, ``repository_id``,
            ``task_type``, ``agents_ran``, ``agents_succeeded``,
            ``agents_failed``, ``documentation``, ``changelog``,
            ``agent_results``.
        """
        # TODO: Handle updates correctly
        # and get from the request the modified/deleted/added (changed) files, 
        # Existing docs files contents either from request or the relational DB

        if task_type.lower() not in {"initialize", "update"}:
            raise ValueError(f"Unsupported task_type: {task_type}")
        
        if task_type.lower() == "update":
            # Update tasks need at least commits OR changed_files
            # commits → triggers changelog agent
            # changed_files → needed for DocSynthesizer to know what changed
            if not task_data:
                raise ValueError("task_data is required for update tasks")
            has_commits = bool(task_data.get("commits"))
            has_changes = bool(task_data.get("changed_files"))
            if not has_commits and not has_changes:
                raise ValueError(
                    "Update tasks require at least 'commits' or 'changed_files' in task_data"
                )
            

        initial = OrchestratorState(
            messages=[],
            task_id=task_id,
            repository_id=repository_id,
            task_type=task_type,
            task_data=task_data or {},
            agents_to_run=[],
            agent_results={},
            final_output=None,
            error=None,
        )

        result = await self._graph.ainvoke(
            initial,
            config={
                "configurable": {
                    "doc_synthesizer": self._doc_synthesizer,
                    "changelog_agent": self._changelog_agent,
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
