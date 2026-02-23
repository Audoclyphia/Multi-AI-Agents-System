"""
Orchestrator Agent  orchestrates documentation sub-agents.

Uses a StateGraph with the orchestrator-as-Tools pattern:
  orchestrator (LLM + bind_tools) <-> execute_tool -> aggregate -> END
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, StateGraph

from .state import OrchestratorState, create_initial_orchestrator_state
from .nodes import (
    orchestrator_node,
    execute_agent_tool_node,
    aggregate_results_node,
    should_continue,
)
from .tools import create_orchestrator_tools

logger = logging.getLogger(__name__)


class OrchestratorAgent:
    """
    Top-level orchestrator.

    Builds a LangGraph StateGraph that loops:
      orchestrator -> execute_tool -> orchestrator -> ... -> aggregate -> END

    The LLM is bound to the orchestrator tools at construction time and the
    compiled graph is reused across invocations.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        *,
        doc_synthesizer_agent: Any = None,
        changelog_agent: Any = None,
        checkpointer: Any = None,
        store: Any = None,
    ):
        self.llm = llm
        self.tools = create_orchestrator_tools(
            doc_synthesizer_agent=doc_synthesizer_agent,
            changelog_agent=changelog_agent,
        )
        self.llm_with_tools = llm.bind_tools(
            [t for t in self.tools]
        )
        self._graph = self._build_graph(checkpointer, store)

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_graph(self, checkpointer, store):
        wf = StateGraph(OrchestratorState)

        wf.add_node("orchestrator", orchestrator_node)
        wf.add_node("execute_tool", execute_agent_tool_node)
        wf.add_node("aggregate", aggregate_results_node)

        wf.set_entry_point("orchestrator")

        wf.add_conditional_edges(
            "orchestrator",
            should_continue,
            {
                "execute_tool": "execute_tool",
                "aggregate": "aggregate",
                "orchestrator": "orchestrator",
            },
        )
        wf.add_edge("execute_tool", "orchestrator")
        wf.add_edge("aggregate", END)

        return wf.compile(checkpointer=checkpointer, store=store)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def run(
        self,
        task_id: str,
        repository_id: str,
        task_description: str = "Generate documentation",
        max_iterations: int = 10,
    ) -> Dict[str, Any]:
        """Execute the orchestrator workflow and return the final state."""
        initial = create_initial_orchestrator_state(
            task_id=task_id,
            repository_id=repository_id,
            task_description=task_description,
            max_iterations=max_iterations,
        )
        result = await self._graph.ainvoke(
            initial,
            config={
                "configurable": {
                    "llm_with_tools": self.llm_with_tools,
                    "tools": self.tools,
                }
            },
        )
        return result
