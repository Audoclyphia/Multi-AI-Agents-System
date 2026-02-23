"""orchestrator agent state."""

from typing import List, Dict, Any, Optional, Annotated
from typing_extensions import TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class OrchestratorState(TypedDict, total=False):
    """
    State for the orchestrator graph.

    Uses the ``add_messages`` reducer so every node can simply return
    ``{"messages": [...]}`` and messages accumulate correctly.
    """

    # Core conversation
    messages: Annotated[list[AnyMessage], add_messages]

    # Task identifiers (passed from intake layer)
    task_id: str
    repository_id: str
    task_description: str

    # Agent tool execution tracking
    agent_calls: List[Dict[str, Any]]
    current_agent_call: Optional[Dict[str, Any]]

    # Results per-agent
    agent_results: Dict[str, Any]
    final_output: Optional[str]

    # Control flow
    next_action: str  # call_agent | finish | error
    selected_agent: Optional[str]

    # Iteration guard
    iteration_count: int
    max_iterations: int

    # Error propagation
    error: Optional[str]


def create_initial_orchestrator_state(
    task_id: str,
    repository_id: str,
    task_description: str = "Generate documentation",
    max_iterations: int = 10,
) -> OrchestratorState:
    """Create a fresh orchestrator state dict."""
    return OrchestratorState(
        messages=[],
        task_id=task_id,
        repository_id=repository_id,
        task_description=task_description,
        agent_calls=[],
        current_agent_call=None,
        agent_results={},
        final_output=None,
        next_action="call_agent",
        selected_agent=None,
        iteration_count=0,
        max_iterations=max_iterations,
        error=None,
    )
