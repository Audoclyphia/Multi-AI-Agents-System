"""
QA Verifier Agent - Validates the requesting Agent results according to the source of truth (request's files + KG)
Returns the feedback for a retry iteration at the requesting agent
"""

from typing import Optional, Any, Dict, List
from langgraph.graph import StateGraph, END
from langchain_core.language_models import BaseChatModel

from ...domain.enums.agent_type import AgentType
from ..base.agent import BaseAgent, AgentResult
from .state import QAVerifierState

class QAVerifierAgent(BaseAgent[QAVerifierState]):
    """
    Agent for verifying the quality and accuracy of generated documentation
    of a requesting agent and returning a feedback
    """
    def __init__(
            self,
            llm: BaseChatModel,
            requesting_agent: AgentType,
            knowledge_graph: Optional[Any] = None,
            checkpointer: Optional[Any] = None,
            store: Optional[Any] = None,
            verbose: bool = False,
    ):
        self.requesting_agent_type = requesting_agent
        self._knowledge_graph = knowledge_graph
        super().__init__(
            agent_type=AgentType.QA_VERIFIER,
            llm=llm,
            checkpointer=checkpointer,
            store=store,
        )
    
    # ------------------------------------------------------------------
    # BaseAgent abstract method implementations
    # ------------------------------------------------------------------

    def _initialize_tools(self) -> List[Any]:
        # TODO: Implement QA verification tools (KG lookup, diff checker, etc.)
        raise NotImplementedError("QAVerifierAgent tools not yet implemented")

    def _build_workflow(self) -> StateGraph:
        # TODO: Build verification workflow graph
        raise NotImplementedError("QAVerifierAgent workflow not yet implemented")

    def _get_system_prompt(self) -> str:
        # TODO: Define QA verification system prompt
        raise NotImplementedError("QAVerifierAgent system prompt not yet implemented")

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def create_initial_state(self, **kwargs) -> QAVerifierState:
        # TODO: Define initial state for QA verification
        raise NotImplementedError("QAVerifierAgent initial state not yet implemented")
    