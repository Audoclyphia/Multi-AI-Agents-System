"""
Base agent state - single canonical TypedDict used throughout the system.

LangChain 1.0 / LangGraph require TypedDict states (Pydantic is no longer
supported for graph state).  The `add_messages` reducer ensures messages are
appended correctly across nodes.
"""

from typing import List, Dict, Any, Optional, Annotated
from typing_extensions import TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from ...domain.enums.agent_type import AgentType


class GraphState(TypedDict, total=False):
    """
    Shared base state for every agent graph in the system.

    All fields are optional (total=False) so individual agents can
    populate only what they need.  The `messages` key uses the LangGraph
    `add_messages` reducer so successive node returns are merged properly.
    """

    # Core conversation
    messages: Annotated[list[AnyMessage], add_messages]

    # Agent identification
    agent_type: AgentType

    # Task information  (domain entity, passed from the intake layer)
    current_task: Optional[Dict[str, Any]]

    # Repository context from KG / protobuf
    repository_context: Dict[str, Any]

    # File changes (list of dicts matching FileChange shape)
    file_changes: List[Dict[str, Any]]

    # Processing bookkeeping
    intermediate_results: List[Dict[str, Any]]
    final_result: Optional[str]
    metadata: Dict[str, Any]

    # Multi-agent routing
    next_agent: Optional[str]

    # Error propagation
    error: Optional[str]