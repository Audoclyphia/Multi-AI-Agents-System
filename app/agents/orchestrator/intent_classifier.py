from enum import Enum
from typing import Any, Dict, TYPE_CHECKING

if TYPE_CHECKING:
    from .state import OrchestratorState

class IntentType(str, Enum):
    DATA_QUERY = "data_query"       # Generate or update documentation
    SYSTEM_QUERY = "system_query"   # Config, status, metadata queries
    FEEDBACK = "feedback"           # QA re-run or user PR review comments

def _extract_targeted_agents(state: "OrchestratorState") -> list[str]:
    """Extract which agents are targeted by the feedback."""
    targeted = []
    if state.get("agent_feedback") and isinstance(state["agent_feedback"], dict):
        targeted.extend(state["agent_feedback"].keys())
    return targeted

def classify_intent(state: "OrchestratorState") -> Dict[str, Any]:
    """Classify the incoming request intent from state metadata only.
    
    Deterministic rules (no LLM, no KG):
    1. agent_feedback is non-empty OR pr_comments present -> FEEDBACK
    2. task_type in ("initialize", "update", "regenerate") -> DATA_QUERY
    3. task_type in ("status", "config", "health") -> SYSTEM_QUERY
    4. Ambiguous -> default to DATA_QUERY (safe fallback)
    """
    task_type = state.get("task_type", "initialize")
    has_feedback = bool(state.get("agent_feedback"))
    has_pr_comments = bool(state.get("pr_review_comments"))
    
    if task_type == "feedback" or has_feedback or has_pr_comments:
        return {
            "intent_type": IntentType.FEEDBACK,
            "intent_metadata": {
                "qa_feedback": has_feedback,
                "pr_comments": has_pr_comments,
            },
            "targeted_agents": _extract_targeted_agents(state),
        }
    
    if task_type in ("status", "config", "health"):
        return {
            "intent_type": IntentType.SYSTEM_QUERY,
            "intent_metadata": {},
            "targeted_agents": []
        }
    
    return {
        "intent_type": IntentType.DATA_QUERY,
        "intent_metadata": {},
        "targeted_agents": []
    }
