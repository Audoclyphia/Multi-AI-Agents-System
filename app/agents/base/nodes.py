from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Callable, TypeVar
from dataclasses import dataclass, field
from langchain_core.messages import BaseMessage, AIMessage, HumanMessage
import logging

logger = logging.getLogger(__name__)

StateT = TypeVar('StateT', bound=Dict[str, Any])

@dataclass
class NodeResult:
    """Result from a workflow node execution."""
    success: bool
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None
    next_node: Optional[str] = None

class BaseNode(ABC):
    """Abstract base class for agent workflow nodes"""
    
    def __init__(self, name: str, llm_provider=None, tools: Optional[List[Any]] = None):
        self.name = name
        self.llm_provider = llm_provider
        self.tools = tools or []
    
    @abstractmethod
    async def execute(self, state: Any) -> Dict[str, Any]:
        """Execute the node's logic."""
        pass

    def _log_execution(self, state: StateT, message: str) -> None:
        """Log node execution details."""
        logger.info(f"[{self.name}] {message}")
    
    async def _call_llm(
        self, 
        messages: List[BaseMessage],
        **kwargs
    ) -> str:
        """Helper to call LLM with error handling."""
        if not self.llm_provider:
            raise RuntimeError(f"Node {self.name} requires LLM provider but none provided")
        
        try:
            response = await self.llm_provider.acomplete(messages, **kwargs)
            return response.content if hasattr(response, 'content') else str(response)
        except Exception as e:
            logger.error(f"[{self.name}] LLM call failed: {e}")
            raise

    def get_tool(self, index: int) -> Any:
        """Get a tool by index with safety check."""
        if index < len(self.tools):
            return self.tools[index]
        return None
    
    def add_to_intermediate_results(self, state: Any, step_name: str, data: Dict[str, Any]) -> None:
        """Helper to add intermediate results with timestamp."""
        from datetime import datetime, timezone
        result = {
            "step": step_name,
            **data,
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        state.intermediate_results.append(result)


class ConditionalNode(ABC):
    """Abstract base class for conditional routing nodes"""
    
    def __init__(self, name: str):
        self.name = name
    
    @abstractmethod
    def evaluate(self, state: Any) -> str:
        """Evaluate condition and return next node name."""
        pass


class WorkflowNodeBuilder:
    """Helper class to build workflow with nodes"""
    
    def __init__(self):
        self.nodes: Dict[str, BaseNode] = {}
        self.conditional_nodes: Dict[str, ConditionalNode] = {}
    
    def register_node(self, node: BaseNode) -> "WorkflowNodeBuilder":
        """Register a workflow node."""
        self.nodes[node.name] = node
        logger.debug(f"Registered node: {node.name}")
        return self
    
    def register_conditional_node(self, node: ConditionalNode) -> "WorkflowNodeBuilder":
        """Register a conditional routing node."""
        self.conditional_nodes[node.name] = node
        logger.debug(f"Registered conditional node: {node.name}")
        return self
    
    def get_node(self, name: str) -> Optional[BaseNode]:
        """Get a node by name."""
        return self.nodes.get(name)
    
    def get_conditional_node(self, name: str) -> Optional[ConditionalNode]:
        """Get a conditional node by name."""
        return self.conditional_nodes.get(name)
    
    def create_node_handler(self, node: BaseNode) -> Callable:
        """Create an async handler function for a node."""
        async def handler(state: StateT) -> StateT:
            try:
                return await node.execute(state)
            except Exception as e:
                logger.error(f"Node {node.name} failed: {e}")
                state['error'] = str(e)
                state['metadata'] = state.get('metadata', {})
                state['metadata']['failed_node'] = node.name
                return state
        return handler
    
    def get_all_node_names(self) -> List[str]:
        """Get all registered node names."""
        return list(self.nodes.keys())