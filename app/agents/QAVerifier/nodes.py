"""Nodes for the QA Verifier Agent workflow."""

import logging
from typing import Any, Dict

from .state import QAVerifierState
from .verifier_config import OVERALL_WEIGHTS

logger = logging.getLogger(__name__)


def _tier_result_value(result: Any, key: str, default: Any) -> Any:
    if not result:
        return default
    if isinstance(result, dict):
        return result.get(key, default)
    return getattr(result, key, default)

def assemble_verdict_node(state: QAVerifierState) -> Dict[str, Any]:
    """Final node that merges all tier results into a single verdict."""
    logger.info("assemble_verdict_node: START - assembling verdict")
    t1 = state.get("tier1_result")
    t2 = state.get("tier2_result")
    t3 = state.get("tier3_result")
    logger.info("assemble_verdict_node: tier1_result=%s, tier2_result=%s, tier3_result=%s", 
                bool(t1), bool(t2), bool(t3))

    present_tiers = {
        1: t1,
        2: t2,
        3: t3,
    }

    tier_scores = {}
    weighted_total = 0.0
    weight_sum = 0.0
    issues = []
    passed = True

    for tier_num, tier_result in present_tiers.items():
        if not tier_result:
            continue
        score = float(_tier_result_value(tier_result, "score", 1.0))
        tier_scores[f"tier{tier_num}"] = round(score, 3)
        weight = float(OVERALL_WEIGHTS.get(tier_num, 0.0))
        weighted_total += score * weight
        weight_sum += weight
        tier_passed = bool(_tier_result_value(tier_result, "passed", True))
        
        # All tiers must pass for overall to pass
        passed = passed and tier_passed

        tier_issues = _tier_result_value(tier_result, "issues", []) or []
        if isinstance(tier_issues, list):
            issues.extend(str(item) for item in tier_issues)
        else:
            issues.append(str(tier_issues))

    overall_score = weighted_total / weight_sum if weight_sum else 1.0

    feedback = {
        "verification_passed": passed,
        "overall_score": round(overall_score, 3),
        "tier_scores": tier_scores,
        "issues": issues,
    }

    return {
        "verification_passed": passed,
        "overall_score": round(overall_score, 3),
        "feedback": feedback
    }
