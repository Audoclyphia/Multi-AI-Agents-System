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
import time

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import SystemMessage
from langgraph.graph import StateGraph

from ...domain.enums.agent_type import AgentType
from ...infrastructure.llm.provider import _estimate_tokens

# Cost estimation: $0.14 / $0.28 per 1M tokens for input/output
_COST_PER_1M_INPUT_TOKENS = 0.14
_COST_PER_1M_OUTPUT_TOKENS = 0.28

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
        logger.info("[%s] BaseAgent.__init__: building and compiling workflow", self.agent_type.value)
        workflow = self._build_workflow()
        logger.info("[%s] BaseAgent.__init__: workflow built, now compiling", self.agent_type.value)
        self._compiled_graph = workflow.compile(
            checkpointer=checkpointer,
            store=store,
        )
        logger.info("[%s] BaseAgent.__init__: workflow compiled successfully", self.agent_type.value)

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
        logger.info("[%s] execute() called with kwargs keys: %s", self.agent_type.value, list(kwargs.keys()))
        provided_initial_state = kwargs.pop("initial_state", None)
        initial_state = provided_initial_state or self.create_initial_state(**kwargs)
        logger.info("[%s] execute() initial_state keys: %s", self.agent_type.value, list(initial_state.keys()))

        # Track execution metrics
        start_time = time.time()
        retry_count = 0  # Explicitly count retries (not attempts)
        total_input_tokens = 0
        total_output_tokens = 0

        for attempt in range(self.max_retries):
            try:
                logger.info("[%s] execute() attempt %d/%d", self.agent_type.value, attempt + 1, self.max_retries)
                # Copy state dynamically to avoid mutating lists (e.g. messages) across retries
                state_to_run = dict(initial_state)
                for k, v in state_to_run.items():
                    if isinstance(v, list):
                        state_to_run[k] = list(v)
                    elif isinstance(v, dict):
                        state_to_run[k] = dict(v)
                if "messages" in state_to_run:
                    state_to_run["messages"] = list(state_to_run["messages"])

                # Estimate input tokens before processing (with error handling)
                try:
                    messages = state_to_run.get("messages", [])
                    input_tokens = _estimate_tokens(str(messages))
                    total_input_tokens += input_tokens
                except Exception as e:
                    logger.warning("[%s] Failed to estimate input tokens: %s", self.agent_type.value, e)
                    input_tokens = 0

                processed_state = await self._pre_process(state_to_run)
                logger.info("[%s] execute() invoking compiled graph", self.agent_type.value)
                logger.info("[%s] execute() processed_state keys before invoke: %s", self.agent_type.value, list(processed_state.keys()))
                run_config = self._get_run_config(processed_state)
                logger.info("[%s] execute() run_config keys: %s", self.agent_type.value, list(run_config.keys()))
                if "configurable" in run_config:
                    logger.info("[%s] execute() run_config.configurable keys: %s", self.agent_type.value, list(run_config["configurable"].keys()))
                    logger.info("[%s] execute() run_config.configurable.kg=%s", self.agent_type.value, bool(run_config["configurable"].get("kg")))
                try:
                    final_state = await self._compiled_graph.ainvoke(dict(processed_state), config=run_config)
                    logger.info("[%s] execute() graph invocation complete, final_state keys: %s", self.agent_type.value, list(final_state.keys()))
                except Exception as e:
                    logger.error("[%s] execute() graph invocation failed with exception: %s", self.agent_type.value, e, exc_info=True)
                    raise

                if final_state.get("error"):
                    raise RuntimeError(final_state["error"])

                result = await self._post_process(final_state)
                
                # Estimate output tokens (with error handling)
                try:
                    output_content = result.get("content", "")
                    output_tokens = _estimate_tokens(str(output_content))
                    total_output_tokens += output_tokens
                except Exception as e:
                    logger.warning("[%s] Failed to estimate output tokens: %s", self.agent_type.value, e)
                    output_tokens = 0
                
                # Add execution metrics to metadata
                execution_time = time.time() - start_time
                total_tokens = total_input_tokens + total_output_tokens
                # Calculate cost using separate input/output pricing
                input_cost_usd = (total_input_tokens / 1_000_000) * _COST_PER_1M_INPUT_TOKENS
                output_cost_usd = (total_output_tokens / 1_000_000) * _COST_PER_1M_OUTPUT_TOKENS
                estimated_cost_usd = input_cost_usd + output_cost_usd
                
                metadata = result.get("metadata", {})
                metadata["execution_time_seconds"] = execution_time
                metadata["retry_count"] = retry_count  # Number of retries that occurred
                metadata["input_tokens"] = total_input_tokens
                metadata["output_tokens"] = total_output_tokens
                metadata["total_tokens"] = total_tokens
                metadata["input_cost_usd"] = input_cost_usd
                metadata["output_cost_usd"] = output_cost_usd
                metadata["estimated_cost_usd"] = estimated_cost_usd
                
                return AgentResult(
                    content=result.get("content", ""),
                    metadata=metadata,
                    status="success",
                    intermediate_steps=result.get("intermediate_steps", []),
                )
            except asyncio.TimeoutError as e:
                err_msg = "Agent execution timed out."
                logger.warning("[%s] Attempt %d/%d failed: %s", self.agent_type.value, attempt + 1, self.max_retries, err_msg)
                e = Exception(err_msg)
                retry_count += 1
            except asyncio.CancelledError as e:
                err_msg = "Agent execution was cancelled."
                logger.warning("[%s] Attempt %d/%d failed: %s", self.agent_type.value, attempt + 1, self.max_retries, err_msg)
                e = Exception(err_msg)
                retry_count += 1
                raise  # CancelledError should generally be re-raised to allow task cancellation
            except Exception as e:
                err_msg = str(e) or repr(e)
                logger.warning(
                    "[%s] Attempt %d/%d failed: %s",
                    self.agent_type.value,
                    attempt + 1,
                    self.max_retries,
                    err_msg,
                )
                retry_count += 1  # Increment retry count on failure
            
            # This block handles max retries reached (now outside the except block but for the current attempt)
            if attempt == self.max_retries - 1:
                execution_time = time.time() - start_time
                total_tokens = total_input_tokens + total_output_tokens
                # Calculate cost using separate input/output pricing
                input_cost_usd = (total_input_tokens / 1_000_000) * _COST_PER_1M_INPUT_TOKENS
                output_cost_usd = (total_output_tokens / 1_000_000) * _COST_PER_1M_OUTPUT_TOKENS
                estimated_cost_usd = input_cost_usd + output_cost_usd
                return AgentResult(
                    content="",
                    metadata={
                        "error": err_msg,
                        "attempts": attempt + 1,
                        "execution_time_seconds": execution_time,
                        "retry_count": retry_count,
                        "input_tokens": total_input_tokens,
                        "output_tokens": total_output_tokens,
                        "total_tokens": total_tokens,
                        "input_cost_usd": input_cost_usd,
                        "output_cost_usd": output_cost_usd,
                        "estimated_cost_usd": estimated_cost_usd,
                    },
                    status="failed",
                    error_message=err_msg,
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
