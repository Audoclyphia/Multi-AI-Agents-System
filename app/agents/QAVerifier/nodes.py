"""Nodes for the QA Verifier Agent workflow."""

import logging
from typing import Any, Dict

from .state import QAVerifierState
from .verifier_config import OVERALL_WEIGHTS

logger = logging.getLogger(__name__)

def assemble_verdict_node(state: QAVerifierState) -> Dict[str, Any]:
    """Final node that merges all tier results into a single verdict."""
    t1 = state.get("tier1_result")
    t2 = state.get("tier2_result")
    t3 = state.get("tier3_result")

    # Tier results are TierResult objects
    s1 = t1.score if t1 else 1.0
    s2 = t2.score if t2 else 1.0
    s3 = t3.score if t3 else 1.0

    w1 = OVERALL_WEIGHTS.get(1, 0.2)
    w2 = OVERALL_WEIGHTS.get(2, 0.45)
    w3 = OVERALL_WEIGHTS.get(3, 0.35)

    overall_score = (s1 * w1) + (s2 * w2) + (s3 * w3)
    passed = overall_score >= 0.7

    issues = []
    if t1 and not t1.passed: issues.extend(t1.issues)
    if t2 and not t2.passed: issues.extend(t2.issues)
    if t3 and not t3.passed: issues.extend(t3.issues)

    feedback = "\n".join(issues) if issues else "Documentation quality meets standards."

    return {
        "verification_passed": passed,
        "overall_score": overall_score,
        "feedback": feedback
    }
