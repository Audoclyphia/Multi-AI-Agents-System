from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Type
from dataclasses import dataclass, field
import asyncio
import logging

from langchain_core.messages import BaseMessage, SystemMessage
from langgraph.graph import StateGraph

from .state import AgentState, GraphState
from ...config.settings import get_settings
from ...infrastructure.llm.provider import LLMProvider
from ...domain.enums.agent_type import AgentType


logger = logging.getLogger(__name__)


@dataclass
class AgentResult:
    """Standardized result from agent execution."""
    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    status: str = "success"  # "success", "partial", "failed"
    error_message: Optional[str] = None
    intermediate_steps: List[Dict[str, Any]] = field(default_factory=list)
    
    def is_successful(self) -> bool:
        """Check if execution was successful."""
        return self.status == "success"
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "content": self.content,
            "metadata": self.metadata,
            "status": self.status,
            "error_message": self.error_message,
            "intermediate_steps": self.intermediate_steps,
        }


class BaseAgent(ABC):
    """Abstract base class for all documentation agents."""
    
    def __init__(
        self, 
        agent_type: AgentType, 
        llm_provider: LLMProvider,
        max_retries: int = 3
    ):
        self.agent_type = agent_type
        self.llm_provider = llm_provider
        self.max_retries = max_retries
        self.settings = get_settings()
        
        self.tools = self._initialize_tools()
        self.workflow = self._build_workflow()
        self._compiled_graph = None
        
        self._validate_agent()
    
    def _validate_agent(self) -> None:
        """Validate agent configuration."""
        if not isinstance(self.agent_type, AgentType):
            raise ValueError(
                f"agent_type must be AgentType enum, got {type(self.agent_type)}"
            )
        if self.llm_provider is None:
            raise ValueError(f"{self.__class__.__name__} requires an LLM provider")
    
    @abstractmethod
    def _initialize_tools(self) -> List[Any]:
        """Initialize agent-specific tools."""
        pass
    
    @abstractmethod
    def _build_workflow(self) -> StateGraph:
        """Build LangGraph workflow for the agent."""
        pass
    
    @abstractmethod
    def _get_system_prompt(self) -> str:
        """Get agent-specific system prompt."""
        pass
    
    def create_initial_state(self, **kwargs) -> GraphState:
        """Create initial agent state with common fields."""
        return GraphState(
            messages=[],
            agent_type=self.agent_type,
            current_task=kwargs.get('task'),
            repository_context=kwargs.get('repository_context', {}),
            file_changes=kwargs.get('file_changes', []),
            intermediate_results=[],
            final_result=None,
            metadata={
                **kwargs.get('metadata', {}), 
                'agent_type': self.agent_type.value
            },
            next_agent=None,
            error=None,
        )
    
    async def execute(self, **kwargs) -> AgentResult:
        """
        Execute agent workflow with error handling and logging.
        Template method pattern: defines skeleton of execution.
        """
        for attempt in range(self.max_retries):
            try:
                # 1. Initialize state
                initial_state = self.create_initial_state(**kwargs)
                
                # 2. Pre-process inputs
                processed_state = await self._pre_process(initial_state)
                
                # 3. Execute workflow
                final_state = await self._execute_workflow(processed_state)
                
                # 4. Check for errors in state
                if final_state.get('error'):
                    raise RuntimeError(final_state['error'])
                
                # 5. Post-process results
                result = await self._post_process(final_state)
                
                return AgentResult(
                    content=result.get('content', ''),
                    metadata=result.get('metadata', {}),
                    status='success',
                    intermediate_steps=result.get('intermediate_steps', [])
                )
                
            except Exception as e:
                logger.warning(
                    f"[{self.agent_type.value}] Attempt {attempt + 1}/{self.max_retries} failed: {e}"
                )
                if attempt == self.max_retries - 1:
                    self._log_error(e, kwargs)
                    return AgentResult(
                        content='',
                        metadata={'error': str(e), 'attempts': attempt + 1},
                        status='failed',
                        error_message=str(e)
                    )
                await asyncio.sleep(1.0 * (attempt + 1))  # Exponential backoff
    
    async def _pre_process(self, state: GraphState) -> GraphState:
        """Pre-process input state (can be overridden by subclasses)."""
        system_prompt = self._get_system_prompt()
        state['messages'] = [SystemMessage(content=system_prompt)] + state.get('messages', [])
        
        if self.settings.debug:
            logger.debug(
                f"[{self.agent_type.value}] Starting processing with "
                f"{len(state.get('messages', []))} messages"
            )
        
        return state
    
    async def _execute_workflow(self, state: GraphState) -> Dict[str, Any]:
        """Execute the built workflow."""
        if self._compiled_graph is None:
            self._compiled_graph = self.workflow.compile()
        
        result = await self._compiled_graph.ainvoke(dict(state))
        return result
    
    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:
        """Post-process the final state (can be overridden by subclasses)."""
        return {
            'content': final_state.get('final_result', ''),
            'metadata': final_state.get('metadata', {}),
            'intermediate_steps': final_state.get('intermediate_results', [])
        }
    
    def _log_error(self, error: Exception, context: Dict[str, Any]) -> None:
        """Log error with context."""
        logger.error(
            f"[{self.agent_type.value}] Execution failed",
            extra={
                'agent_type': self.agent_type.value,
                'error': str(error),
                'error_type': type(error).__name__,
                'context_keys': list(context.keys())
            },
            exc_info=True
        )
    
    def get_agent_info(self) -> Dict[str, Any]:
        """Get agent metadata and capabilities."""
        return {
            'type': self.agent_type.value,
            'tools': [getattr(tool, 'name', str(tool)) for tool in self.tools] if self.tools else [],
            'supports_async': True,
            'max_retries': self.max_retries,
            'version': '1.0.0'
        }
    
    def add_tool(self, tool: Any) -> None:
        """Dynamically add tool to agent."""
        if self.tools is None:
            self.tools = []
        self.tools.append(tool)
        # Invalidate compiled graph
        self._compiled_graph = None