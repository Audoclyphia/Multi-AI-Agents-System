from typing import List, Dict, Any, Optional, Annotated
from pydantic import BaseModel, Field, ConfigDict
from langchain_core.messages import BaseMessage

from ...domain.entities.task import DocumentationTask, FileChange
from ...domain.enums.agent_type import AgentType
from ...domain.enums.task_type import TaskType, DocumentationSection


class SubAgentResult(BaseModel):
    """Result from a sub-agent execution."""
    agent_type: AgentType
    status: str  # "success", "partial", "failed"
    content: str = ""
    sections_generated: List[DocumentationSection] = Field(default_factory=list)
    error: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)


class DocSynthesizerState(BaseModel):
    """
    State for the DocSynthesizer orchestrator agent.
    Manages coordination between sub-agents (README, Diagrams, OpenAPI, Comments).
    """
    
    model_config = ConfigDict(
        arbitrary_types_allowed=True,
        use_enum_values=False,
    )
    
    # Core state
    messages: List[BaseMessage] = Field(default_factory=list)
    agent_type: AgentType = Field(default=AgentType.DOC_SYNTHESIZER)
    
    # Task information
    current_task: Optional[DocumentationTask] = Field(default=None)
    task_type: TaskType = Field(default=TaskType.UNKNOWN)
    
    # Repository context
    repository_context: Dict[str, Any] = Field(default_factory=dict)
    file_changes: List[FileChange] = Field(default_factory=list)
    
    # Sub-agent coordination
    pending_agents: List[AgentType] = Field(default_factory=list)
    completed_agents: List[AgentType] = Field(default_factory=list)
    current_sub_agent: Optional[AgentType] = Field(default=None)
    sub_agent_results: List[SubAgentResult] = Field(default_factory=list)
    
    # Output assembly
    documentation_sections: Dict[str, str] = Field(default_factory=dict)
    final_documentation: Optional[str] = Field(default=None)
    
    # Processing state
    intermediate_results: List[Dict[str, Any]] = Field(default_factory=list)
    error: Optional[str] = Field(default=None)
    metadata: Dict[str, Any] = Field(default_factory=dict)
    
    def add_sub_agent_result(self, result: SubAgentResult) -> None:
        """Add a sub-agent result and update tracking."""
        self.sub_agent_results.append(result)
        if result.agent_type not in self.completed_agents:
            self.completed_agents.append(result.agent_type)
        if result.agent_type in self.pending_agents:
            self.pending_agents.remove(result.agent_type)
    
    def get_next_pending_agent(self) -> Optional[AgentType]:
        """Get the next pending sub-agent."""
        return self.pending_agents[0] if self.pending_agents else None
    
    def all_agents_completed(self) -> bool:
        """Check if all sub-agents have completed."""
        return len(self.pending_agents) == 0
    
    def get_successful_results(self) -> List[SubAgentResult]:
        """Get all successful sub-agent results."""
        return [r for r in self.sub_agent_results if r.status == "success"]


# TypedDict for LangGraph compatibility
from typing import TypedDict


class DocSynthesizerGraphState(TypedDict, total=False):
    """TypedDict version for LangGraph."""
    messages: List[BaseMessage]
    agent_type: AgentType
    current_task: Optional[DocumentationTask]
    task_type: TaskType
    repository_context: Dict[str, Any]
    file_changes: List[FileChange]
    pending_agents: List[AgentType]
    completed_agents: List[AgentType]
    current_sub_agent: Optional[AgentType]
    sub_agent_results: List[Dict[str, Any]]
    documentation_sections: Dict[str, str]
    final_documentation: Optional[str]
    intermediate_results: List[Dict[str, Any]]
    error: Optional[str]
    metadata: Dict[str, Any]