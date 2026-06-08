"""
Changelog commit verification strategy.

Scope: verify ONLY the entries generated for the current commit push.
Ground truth: modified_nodes + added_nodes + deleted_nodes already in state.
No LLM call. No "last N entries". No external KG query.

Hallucination signal: a changelog entry mentions a component (class/function
name) that is not in the set of actually-changed nodes for this commit.

This is a soft signal — changelog descriptions use natural language and may
legitimately reference parent classes or related modules not directly changed.
Use CHANGELOG_HALLUCINATION_THRESHOLD from verifier_config (aligned with Tier 1).
"""

from __future__ import annotations

import logging
from typing import Any, Dict, Set

from langchain_core.runnables.config import RunnableConfig

from ..state import QAVerifierState, TierResult
from ..tools import extract_entity_tokens
from ..verifier_config import (
    CHANGELOG_HALLUCINATION_THRESHOLD,
    CHANGELOG_HALLUCINATION_WARNING,
)
from .base import DocVerificationStrategy
from .registry import StrategyRegistry

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class ChangelogStrategy(DocVerificationStrategy):

    @property
    def doc_type(self) -> str:
        return "changelog"

    async def verify(
        self,
        state: QAVerifierState,
        config: RunnableConfig,
    ) -> Dict[str, Any]:
        doc = state.get("document_content", "")
        if not doc.strip():
            return {"tier2_result": TierResult(tier=2, passed=True, score=1.0,
                                               issues=[], used_node_uris=[])}

        # Build the ground-truth set from the CURRENT commit's delta.
        # These are the nodes that actually changed in this push event.
        # Do NOT reach back into history — that's not what we're verifying.
        changed_names, changed_paths = self._build_commit_inventory(state)

        if not changed_names and not changed_paths:
            # No delta information available — we can't verify, pass vacuously.
            logger.info("ChangelogStrategy: no commit delta in state, skipping")
            return {"tier2_result": TierResult(tier=2, passed=True, score=0.75,
                                               issues=["No commit delta available for verification"],
                                               used_node_uris=[])}

        mentioned = extract_entity_tokens(doc)
        if not mentioned:
            return {"tier2_result": TierResult(tier=2, passed=True, score=1.0,
                                               issues=[], used_node_uris=[])}

        false_mentions = [
            e for e in mentioned
            if e.lower() not in changed_names
            and not any(e.lower() in fp for fp in changed_paths)
        ]

        hallucination_rate = len(false_mentions) / len(mentioned)
        passed = hallucination_rate <= CHANGELOG_HALLUCINATION_THRESHOLD
        score = max(0.0, 1.0 - hallucination_rate)

        issues = []
        if not passed:
            issues.append(
                f"Changelog references {len(false_mentions)} entities not in current commit's "
                f"changed nodes. Examples: {false_mentions[:5]}"
            )
        elif hallucination_rate > CHANGELOG_HALLUCINATION_WARNING:
            logger.warning(
                "ChangelogStrategy: borderline hallucination_rate=%.2f "
                "(warning=%.2f, threshold=%.2f) entities_checked=%d",
                hallucination_rate,
                CHANGELOG_HALLUCINATION_WARNING,
                CHANGELOG_HALLUCINATION_THRESHOLD,
                len(mentioned),
            )

        logger.info(
            "ChangelogStrategy: hallucination_rate=%.2f passed=%s entities_checked=%d",
            hallucination_rate, passed, len(mentioned),
        )
        return {
            "tier2_result": TierResult(
                tier=2, passed=passed, score=score,
                issues=issues, used_node_uris=[],
            )
        }

    @staticmethod
    def _build_commit_inventory(state: QAVerifierState):
        """
        Extract name and file_path sets from the three delta lists.
        All three are already populated by the time QAVerifier runs.
        """
        all_delta = (
            list(state.get("modified_nodes", []))
            + list(state.get("added_nodes", []))
            + list(state.get("deleted_nodes", []))
        )
        names: Set[str] = set()
        paths: Set[str] = set()
        for node in all_delta:
            if not isinstance(node, dict):
                continue
            if node.get("name"):
                names.add(node["name"].lower())
            if node.get("file_path"):
                paths.add(node["file_path"].lower())
        return names, paths