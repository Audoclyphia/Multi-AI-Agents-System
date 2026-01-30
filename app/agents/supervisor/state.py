# class ReadmeAgentState(TypedDict):
#     """State for the README agent."""
#     task_id: str
#     repository_name: str
    
#     # Context
#     file_structure: Dict[str, Any]
#     key_files: Dict[str, str]  # package.json, requirements.txt, etc.
#     existing_readme: Optional[str]
    
#     # Generation
#     sections: List[Dict[str, str]]
#     draft_content: str
#     final_content: str
    
#     # Metadata
#     model_used: str
#     tokens_used: int
from typing import List, Dict, Any, Optional, Annotated
from pydantic import BaseModel, Field
from langchain_core.messages import BaseMessage
from typing_extensions import TypedDict

from ...domain.enums.agent_type import AgentType


class AgentToolCall(BaseModel):
    """Represents a single agent tool invocation."""
    agent_name: str
    arguments: Dict[str, Any] = Field(default_factory=dict)
    result: Optional[Dict[str, Any]] = None
    status: str = "pending"  # pending, success, failed
    error: Optional[str] = None


class SupervisorState(TypedDict, total=False):
    """
    State for the Supervisor Agent (Supervisor-as-Tools pattern).
    
    The supervisor:
    - Does NOT store knowledge graph data in state
    - Queries the KG when needed via tools
    - Tracks agent tool calls and results
    """
    
    # Core conversation state
    messages: Annotated[List[BaseMessage], "Conversation messages with LLM"]
    
    # Task info (minimal - KG has the details)
    task_id: str
    repository_id: str
    task_description: str
    
    # Agent tool execution tracking
    agent_calls: List[Dict[str, Any]]
    current_agent_call: Optional[Dict[str, Any]]
    
    # Results
    agent_results: Dict[str, Any]
    final_output: Optional[str]
    
    # Control flow
    next_action: str  # "call_agent", "finish", "error"
    selected_agent: Optional[str]
    
    # Iteration control
    iteration_count: int
    max_iterations: int
    
    # Error handling
    error: Optional[str]


def create_initial_supervisor_state(
    task_id: str,
    repository_id: str,
    task_description: str = "Generate documentation",
    max_iterations: int = 10
) -> SupervisorState:
    """Create initial state for supervisor workflow."""
    return SupervisorState(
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
        error=None
    )