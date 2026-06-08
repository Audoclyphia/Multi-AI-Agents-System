"""
Base agent  compile-once pattern with BaseChatModel.

Subclasses implement _build_workflow and _get_system_prompt.
The compiled graph is reused across invocations.
"""

from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, TypeVar, Generic
from dataclasses import dataclass, field
import asyncio
import logging

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langgraph.graph import StateGraph

from ...domain.enums.agent_type import AgentType

logger = logging.getLogger(__name__)

S = TypeVar("S")


@dataclass
class AgentResult:
    """Standardised result from agent execution."""

    content: str
    metadata: Dict[str, Any] = field(default_factory=dict)
    status: str = "success"  # success | partial | failed
    error_message: Optional[str] = None
    intermediate_steps: List[Dict[str, Any]] = field(default_factory=list)

    def is_successful(self) -> bool:
        return self.status == "success"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "content": self.content,
            "metadata": self.metadata,
            "status": self.status,
            "error_message": self.error_message,
            "intermediate_steps": self.intermediate_steps,
        }


class BaseAgent(ABC, Generic[S]):
    """Abstract base class for all documentation agents.

    Key changes vs. the legacy version:
    - Accepts a BaseChatModel directly.
    - Compiles the workflow once in __init__, not per invocation.
    - Still uses Template Method (create_initial_state -> pre -> execute -> post).
    """

    def __init__(
        self,
        agent_type: AgentType,
        llm: BaseChatModel,
        max_retries: int = 3,
        checkpointer=None,
        store=None,
    ):
        self.agent_type = agent_type
        self.llm = llm
        self.max_retries = max_retries
        self.store = store
        self.checkpointer = checkpointer

        self.tools: List[Any] = self._initialize_tools()
        self._compiled_graph = self._build_workflow().compile(
            checkpointer=checkpointer,
            store=store,
        )

    # ------------------------------------------------------------------
    # Abstract hooks
    # ------------------------------------------------------------------

    @abstractmethod
    def _initialize_tools(self) -> List[Any]:
        """Return agent-specific tools."""
        ...

    @abstractmethod
    def _build_workflow(self) -> StateGraph:
        """Return an **uncompiled** ``StateGraph``."""
        ...

    @abstractmethod
    def _get_system_prompt(self) -> str:
        """Return agent-specific system prompt."""
        ...

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    @abstractmethod
    def create_initial_state(self, **kwargs) -> S:
        """Create initial ``GraphState`` with sensible defaults."""
        ...

    async def execute(self, **kwargs) -> AgentResult:
        """Run the compiled graph with retry logic.

        Accepts either an ``initial_state`` keyword (pre-built by a
        public helper such as ``generate`` / ``update``) **or** arbitrary
        kwargs forwarded to ``create_initial_state``.
        """
        provided_initial_state = kwargs.pop("initial_state", None)
        initial_state = provided_initial_state or self.create_initial_state(**kwargs)

        for attempt in range(self.max_retries):
            try:
                # Copy state dynamically to avoid mutating lists (e.g. messages) across retries
                state_to_run = dict(initial_state)
                for k, v in state_to_run.items():
                    if isinstance(v, list):
                        state_to_run[k] = list(v)
                    elif isinstance(v, dict):
                        state_to_run[k] = dict(v)
                if "messages" in state_to_run:
                    state_to_run["messages"] = list(state_to_run["messages"])

                processed_state = await self._pre_process(state_to_run)
                final_state = await self._compiled_graph.ainvoke(dict(processed_state), config=self._get_run_config(processed_state))

                if final_state.get("error"):
                    raise RuntimeError(final_state["error"])

                result = await self._post_process(final_state)
                return AgentResult(
                    content=result.get("content", ""),
                    metadata=result.get("metadata", {}),
                    status="success",
                    intermediate_steps=result.get("intermediate_steps", []),
                )
            except Exception as e:
                logger.warning(
                    "[%s] Attempt %d/%d failed: %s",
                    self.agent_type.value,
                    attempt + 1,
                    self.max_retries,
                    e,
                )
                if attempt == self.max_retries - 1:
                    return AgentResult(
                        content="",
                        metadata={"error": str(e), "attempts": attempt + 1},
                        status="failed",
                        error_message=str(e),
                    )
                await asyncio.sleep(1.0 * (attempt + 1))

    # ------------------------------------------------------------------
    # Pre / post hooks (overridable)
    # ------------------------------------------------------------------

    def _get_run_config(self, state: Any = None) -> dict:
        """Return the config dict passed to ``ainvoke``.

        Override in subclasses that need to inject tools or other values
        via the LangGraph ``configurable`` dict.
        """
        return {}

    async def _pre_process(self, state: S) -> S:
        """Prepend system prompt to messages."""
        state["messages"] = [
            SystemMessage(content=self._get_system_prompt()),
            *state.get("messages", []),
        ]
        return state

    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:  # noqa: D401
        """Extract content from final state."""
        return {
            "content": final_state.get("final_result", ""),
            "metadata": final_state.get("metadata", {}),
            "intermediate_steps": final_state.get("intermediate_results", []),
        }

    # ------------------------------------------------------------------
    # Introspection
    # ------------------------------------------------------------------

    def get_agent_info(self) -> Dict[str, Any]:
        return {
            "type": self.agent_type.value,
            "tools": [getattr(t, "name", str(t)) for t in self.tools] if self.tools else [],
            "max_retries": self.max_retries,
        }
