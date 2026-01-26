from typing import List, Dict, Any, Optional, Annotated
from pydantic import BaseModel, Field, ConfigDict
from langchain_core.messages import BaseMessage

from ...domain.entities.task import DocumentationTask, FileChange
from ...domain.enums.agent_type import AgentType


class AgentState(BaseModel):
    """
    Common state for all agents in the system.
    Uses Pydantic for runtime validation and serialization.
    """
    
    model_config = ConfigDict(
        arbitrary_types_allowed=True,  # Allow BaseMessage
        use_enum_values=False,  # Keep enums as enums
        validate_assignment=True,  # Validate on attribute assignment
    )
    
    # Core conversation state
    messages: List[BaseMessage] = Field(
        default_factory=list,
        description="List of messages in the conversation"
    )
    
    # Agent identification
    agent_type: AgentType = Field(
        description="Type of agent processing this state"
    )
    
    # Task information
    current_task: Optional[DocumentationTask] = Field(
        default=None,
        description="Current documentation task being processed"
    )
    
    # Repository context
    repository_context: Dict[str, Any] = Field(
        default_factory=dict,
        description="Repository metadata and context"
    )
    
    # File changes to process
    file_changes: List[FileChange] = Field(
        default_factory=list,
        description="List of files added/modified/deleted"
    )
    
    # Processing state
    intermediate_results: List[Dict[str, Any]] = Field(
        default_factory=list,
        description="Intermediate results from processing steps"
    )
    
    final_result: Optional[str] = Field(
        default=None,
        description="Final result from agent processing"
    )
    
    # Metadata and tracking
    metadata: Dict[str, Any] = Field(
        default_factory=dict,
        description="Additional metadata for tracking and debugging"
    )
    
    # Navigation for multi-agent workflows
    next_agent: Optional[AgentType] = Field(
        default=None,
        description="Next agent to hand off to"
    )
    
    def validate_state(self) -> bool:
        """Validate state integrity."""
        if self.agent_type is None:
            return False
        
        if self.messages and not all(isinstance(msg, BaseMessage) for msg in self.messages):
            return False
            
        return True
    
    def add_intermediate_result(self, result: Dict[str, Any]) -> None:
        """Add an intermediate result with timestamp."""
        from datetime import datetime, timezone
        result_with_meta = {
            **result,
            "_timestamp": datetime.now(timezone.utc).isoformat(),
            "_agent": self.agent_type.value if self.agent_type else "unknown"
        }
        self.intermediate_results.append(result_with_meta)
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert state to dictionary for serialization."""
        data = self.model_dump()
        # Convert messages to serializable format
        data['messages'] = [
            {"type": msg.__class__.__name__, "content": msg.content}
            for msg in self.messages
        ]
        return data
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'AgentState':
        """Create state from dictionary."""
        # Handle message deserialization
        from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
        
        message_types = {
            "HumanMessage": HumanMessage,
            "AIMessage": AIMessage,
            "SystemMessage": SystemMessage,
        }
        
        if 'messages' in data and data['messages']:
            data['messages'] = [
                message_types.get(msg['type'], HumanMessage)(content=msg['content'])
                for msg in data['messages']
            ]
        
        return cls(**data)


# LangGraph-compatible state type
from typing import TypedDict


class GraphState(TypedDict, total=False):
    """TypedDict for LangGraph state machine compatibility."""
    messages: Annotated[List[BaseMessage], "Conversation messages"]
    current_task: Optional[DocumentationTask]
    repository_context: Dict[str, Any]
    file_changes: List[FileChange]
    agent_type: AgentType
    intermediate_results: List[Dict[str, Any]]
    final_result: Optional[str]
    metadata: Dict[str, Any]
    next_agent: Optional[AgentType]
    error: Optional[str]