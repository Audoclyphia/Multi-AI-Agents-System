"""
Tier 2: doc-type-aware verification via Strategy pattern.

This module contains no verification logic.  All logic lives in
app/agents/QAVerifier/strategies/.  To add a new doc type, write
a new strategy class and register it — this file never changes.
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from langchain_core.runnables.config import RunnableConfig

from .state import QAVerifierState, TierResult
from .strategies import StrategyRegistry  # importing triggers all @register decorators

logger = logging.getLogger(__name__)


async def tier2_verify_node(
    state: QAVerifierState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """
    Select the verification strategy for the document's doc_type and delegate
    entirely to it.

    The strategy is responsible for:
    - Extracting verifiable units (claims, edges, code samples, …)
    - Querying FRESH KG data (never the generator's kg_context)
    - Returning a dict with at minimum {'tier2_result': TierResult}

    This node never branches on doc_type itself.  Unknown doc_types fall back
    to ChunkedClaimStrategy via the registry — this node never sees a KeyError.
    """
    logger.info("Tier2/tier2_verify_node: START - node executing")
    doc_type = state.get("doc_type")

    if not doc_type:
        logger.warning("Tier2: no doc_type in state, treating as partial pass with score=0.7")
        return {
            "tier2_result": TierResult(
                tier=2,
                passed=True,
                score=0.7,
                issues=["Tier 2 skipped — no doc_type present in state."],
                used_node_uris=[],
                claim_verdicts=[],
            )
        }

    strategy = StrategyRegistry.get(doc_type)  # never raises — has fallback
    logger.info(
        "Tier2: dispatching doc_type='%s' → %s",
        doc_type,
        type(strategy).__name__,
    )
    result = await strategy.verify(state, config)
    if not isinstance(result, dict):
        logger.error(
            "Tier2: strategy %s returned non-dict (%s); falling back to None",
            type(strategy).__name__,
            type(result),
        )
        return {"tier2_result": None}
    if "tier2_result" not in result:
        # Strategy returned a plain dict (likely TierResult) without wrapping
        return {"tier2_result": result}
    return result