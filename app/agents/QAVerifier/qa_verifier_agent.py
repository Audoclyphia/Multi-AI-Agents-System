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
        pass

    def _build_workflow(self) -> StateGraph:
        pass

    def _get_system_prompt(self) -> str:
        pass

    # ------------------------------------------------------------------
    # Execution
    # ------------------------------------------------------------------

    def create_initial_state(self, **kwargs) -> QAVerifierState:
        pass
    