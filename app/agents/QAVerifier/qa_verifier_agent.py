"""
QA Verifier Agent - Validates the requesting Agent results according to the source of truth (request's files + KG)
Returns the feedback for a retry iteration at the requesting agent
"""

import logging
from typing import Optional, Any, Dict, List

from langchain_core.language_models import BaseChatModel
from langgraph.graph import StateGraph, END

from ...domain.enums.agent_type import AgentType
from ..base.agent import BaseAgent, AgentResult
from .state import QAVerifierState, ClaimVerdict, TierResult
from .nodes_tier1 import entity_check_node, structural_rules_node
from .nodes_tier2 import tier2_verify_node
from .nodes_tier3 import llm_judge_node
from .nodes import assemble_verdict_node
from .verifier_config import (
    TIER2_HIGH_CONFIDENCE,
)

logger = logging.getLogger(__name__)


# ------------------------------------------------------------------
# Conditional edge helpers
# ------------------------------------------------------------------

def _route_after_tier1(state: QAVerifierState) -> str:
    tier1 = state.get("tier1_result") or {}
    score = tier1.get("score", 1.0)
    # Only short-circuit on a catastrophic structural failure.
    # Soft failures (minor structural issues) should still reach Tier 2 + 3
    # so the overall score reflects the full verification picture.
    if not tier1.get("passed", True) and score < 0.40:
        return "assemble"
    return "tier2"


def _route_after_tier2(state: QAVerifierState) -> str:
    tier2 = state.get("tier2_result") or {}
    if state.get("skip_tier3"):
        return "assemble"   # high confidence pass from strategy
    if not tier2.get("passed", True):
        return "assemble"   # tier 2 failed hard
    return "tier3"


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
            judge_llm: Optional[BaseChatModel] = None,
            checkpointer: Optional[Any] = None,
            store: Optional[Any] = None,
            verbose: bool = False,
    ):
        self.requesting_agent_type = requesting_agent
        self._knowledge_graph = knowledge_graph
        self._judge_llm = judge_llm or llm
        logger.info("QAVerifierAgent.__init__: kg=%s, judge_llm=%s", bool(knowledge_graph), bool(judge_llm))
        super().__init__(
            agent_type=AgentType.QA_VERIFIER,
            llm=llm,
            max_retries=1,  # Must be at least 1 to execute the workflow (for loop needs range(max_retries) to be non-empty)
            checkpointer=checkpointer,
            store=store,
        )

    # ------------------------------------------------------------------
    # BaseAgent abstract method implementations
    # ------------------------------------------------------------------

    def _initialize_tools(self) -> List[Any]:
        """QA verifier uses deterministic functions inside nodes, not LangChain tools."""
        return []

    def _get_system_prompt(self) -> str:
        return (
            "You are a QA verifier for software documentation. "
            "Your job is to validate generated documentation against the source of truth "
            "(knowledge graph + repository files) and produce structured feedback."
        )

    def create_initial_state(self, **kwargs) -> QAVerifierState:
        return {
            "requesting_agent": self.requesting_agent_type,
            "doc_type": kwargs.get("doc_type", "readme"),
            "repository_id": kwargs.get("repository_id", ""),
            "task_id": kwargs.get("task_id", ""),
            "user_id": kwargs.get("user_id", ""),
            "document_content": kwargs.get("document_content", ""),
            "generated_node_uris": list(kwargs.get("generated_node_uris") or []),
            "modified_nodes": list(kwargs.get("modified_nodes") or []),
            "added_nodes": list(kwargs.get("added_nodes") or []),
            "deleted_nodes": list(kwargs.get("deleted_nodes") or []),
            "tier1_result": None,
            "tier2_result": None,
            "tier3_result": None,
            "verification_passed": False,
            "overall_score": 0.0,
            "feedback": None,
            "active_tier": 1,
            "skip_tier2": False,
            "skip_tier3": False,
            "messages": [],
        }

    def _build_workflow(self) -> StateGraph:
        logger.info("QAVerifierAgent._build_workflow: building workflow")
        wf = StateGraph(QAVerifierState)

        wf.add_node("tier1_entity", entity_check_node)
        wf.add_node("tier1", structural_rules_node)
        wf.add_node("tier2", tier2_verify_node)
        wf.add_node("tier3", llm_judge_node)
        wf.add_node("assemble_verdict", assemble_verdict_node)

        wf.set_entry_point("tier1_entity")
        wf.add_edge("tier1_entity", "tier1")
        wf.add_edge("tier1", "tier2")
        wf.add_edge("tier2", "tier3")
        # wf.add_conditional_edges("tier1", _route_after_tier1, {
        #     "tier2": "tier2",
        #     "assemble": "assemble_verdict",
        # })
        # wf.add_conditional_edges("tier2", _route_after_tier2, {
        #     "tier3": "tier3",
        #     "assemble": "assemble_verdict",
        # })
        wf.add_edge("tier3", "assemble_verdict")
        wf.add_edge("assemble_verdict", END)

        logger.info("QAVerifierAgent._build_workflow: workflow built with nodes: %s", ["tier1_entity", "tier1", "tier2", "tier3", "assemble_verdict"])
        return wf

    # ------------------------------------------------------------------
    # Run config — inject KG so nodes can access it
    # ------------------------------------------------------------------

    def _get_run_config(self, state: Any = None) -> dict:
        if state is None:
            state = {}
        repo_id = state.get("repository_id") if hasattr(state, "get") else getattr(state, "repository_id", "")
        task_id = state.get("task_id") if hasattr(state, "get") else getattr(state, "task_id", "")
        user_id = state.get("user_id") if hasattr(state, "get") else getattr(state, "user_id", "")

        return {
            "run_name": "QAVerifierAgent",
            "tags": ["qa-verifier-agent", "doc-synthesizer"],
            "metadata": {
                "repository_id": repo_id or "",
                "task_id": task_id or "",
                "user_id": user_id or "",
            },
            "configurable": {
                "llm": self.llm,
                "judge_llm": self._judge_llm,
                "kg": self._knowledge_graph,
            }
        }

    # ------------------------------------------------------------------
    # Post-process
    # ------------------------------------------------------------------

    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:
        logger.info("QAVerifierAgent._post_process: final_state keys=%s", list(final_state.keys()))
        logger.info("QAVerifierAgent._post_process: tier1_result=%s, tier2_result=%s, tier3_result=%s",
                    bool(final_state.get("tier1_result")),
                    bool(final_state.get("tier2_result")),
                    bool(final_state.get("tier3_result")))
        return {
            "content": final_state.get("document_content", ""),
            "metadata": {
                "verification_passed": final_state.get("verification_passed", False),
                "overall_score": final_state.get("overall_score", 0.0),
                "feedback": final_state.get("feedback"),
                "tier1_result": final_state.get("tier1_result"),
                "tier2_result": final_state.get("tier2_result"),
                "tier3_result": final_state.get("tier3_result"),
            },
            "intermediate_steps": [],
        }
