"""Tier 1: deterministic checks — entity existence + doc-type structural rules."""

import logging
from typing import Any, Dict, List, Set
from langchain_core.runnables.config import RunnableConfig
from .state import QAVerifierState, TierResult
from .tools import extract_entity_tokens, check_entity_existence
from .verifier_config import (
    TIER1_ENTITY_HALLUCINATION_THRESHOLD,
    TIER1_STRUCTURAL_RULES_ENABLED,
)

logger = logging.getLogger(__name__)

# ---- Per-doc-type structural rules ----------------------------------------
# Each rule is a (description, callable(doc_text) -> bool) pair.
# callable returns True when the rule PASSES.

_STRUCTURAL_RULES: Dict[str, List[tuple]] = {
    "readme": [
        ("Has at least one H1 heading", lambda t: "# " in t),
        ("Word count > 20", lambda t: len(t.split()) > 20),
    ],
    "api": [
        ("Contains openapi or swagger version field", lambda t: "openapi" in t.lower() or "swagger" in t.lower()),
        ("Has at least one path defined", lambda t: "paths:" in t or '"paths"' in t),
    ],
    "uml": [
        ("Is non-empty", lambda t: len(t.strip()) > 10),
        ("No syntax error markers", lambda t: "Error" not in t and "error" not in t[:50]),
    ],
    "comments": [
        ("Is non-empty", lambda t: len(t.strip()) > 5),
    ],
    "changelog": [
        ("Has at least one H1 heading", lambda t: "# " in t),
        ("Contains 'changelog' in heading", lambda t: "changelog" in t.lower()[:100]),
        ("Is non-empty", lambda t: len(t.strip()) > 50),
    ],
}


async def entity_check_node(
    state: QAVerifierState, config: RunnableConfig
) -> Dict[str, Any]:
    """
    Extract entity tokens from the generated doc and cross-check against
    the KG entity inventory fetched fresh by the verifier (not from the
    generator's kg_context).
    """
    kg = config["configurable"].get("kg")
    doc = state.get("document_content", "")
    repo_id = state.get("repository_id", "")
    doc_type = state.get("doc_type", "readme").lower()

    if doc_type == "comments":
        logger.info("Tier1/entity_check: skipping for doc_type='comments'")
        return {"tier1_result": TierResult(tier=1, passed=True, score=1.0, issues=[], used_node_uris=[])}

    tokens = extract_entity_tokens(doc)
    if not tokens:
        logger.info("Tier1/entity_check: no identifiers found in doc, skipping")
        return {"tier1_result": TierResult(tier=1, passed=True, score=1.0, issues=[], used_node_uris=[])}

    # Build entity inventory: all node names in the KG for this repo.
    # This is a fresh KG query — completely independent of what the generator used.
    kg_entities: Set[str] = set()
    if kg:
        all_node_names = kg.get_all_node_names()  # returns List[str]
        kg_entities = set(all_node_names)

    result = check_entity_existence(tokens, kg_entities)
    hallucination_rate = result["hallucination_rate"]
    passed = hallucination_rate <= TIER1_ENTITY_HALLUCINATION_THRESHOLD
    score = max(0.0, 1.0 - hallucination_rate)

    issues = []
    if not passed:
        issues.append(
            f"Entity hallucination rate {hallucination_rate:.0%} exceeds threshold "
            f"{TIER1_ENTITY_HALLUCINATION_THRESHOLD:.0%}. "
            f"Unknown entities: {result['unknown'][:10]}"
        )

    logger.info(
        "Tier1/entity_check: passed=%s score=%.2f hallucination_rate=%.2f",
        passed, score, hallucination_rate,
    )
    return {
        "tier1_result": TierResult(
            tier=1, passed=passed, score=score, issues=issues, used_node_uris=[],
            claim_verdicts=[]
        )
    }


async def structural_rules_node(
    state: QAVerifierState, config: RunnableConfig
) -> Dict[str, Any]:
    """Apply doc-type-specific structural rules (no LLM, no KG)."""
    if not TIER1_STRUCTURAL_RULES_ENABLED:
        return {}

    doc_type = state.get("doc_type", "readme").lower()
    doc = state.get("document_content", "")
    rules = _STRUCTURAL_RULES.get(doc_type, [])

    failures = [desc for desc, check in rules if not check(doc)]
    passed = len(failures) == 0
    score = 1.0 - (len(failures) / max(len(rules), 1))

    # Merge with existing tier1_result if it exists
    existing = state.get("tier1_result") or {}
    merged_issues = list(existing.get("issues", [])) + failures
    merged_passed = existing.get("passed", True) and passed
    merged_score = min(existing.get("score", 1.0), score)

    logger.info("Tier1/structural_rules: doc_type=%s passed=%s failures=%s", doc_type, passed, failures)
    return {
        "tier1_result": TierResult(
            tier=1,
            passed=merged_passed,
            score=merged_score,
            issues=merged_issues,
            used_node_uris=existing.get("used_node_uris", []),
            claim_verdicts=existing.get("claim_verdicts", []),
        )
    }