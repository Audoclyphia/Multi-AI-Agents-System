"""
API Docs verification Strategy

Deterministic verification of API documentation by checking that operationIds
refer to actual handler functions in the knowledge graph.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Set

from langchain_core.runnables.config import RunnableConfig

from ..state import QAVerifierState, TierResult, ClaimVerdict
from ..verifier_config import TIER2_API_OPERATION_PASS_SCORE
from .base import DocVerificationStrategy
from .registry import StrategyRegistry
from app.infrastructure.knowledge_graph.entity_resolution import resolve_entity

logger = logging.getLogger(__name__)


@StrategyRegistry.register
class StructuralApiStrategy(DocVerificationStrategy):
    """
    Tier 2 verification strategy for API documentation (OpenAPI/Swagger).

    Verification approach:
    1. Parse the API doc to extract operationIds and endpoints.
    2. For each operationId, resolve it against the KG to verify the handler exists.
    3. Compute compliance score = (verified operationIds) / (total operationIds).
    4. Return deterministic TierResult (no NLI needed for structural verification).
    """

    @property
    def doc_type(self) -> str:
        return "api"

    async def verify(
        self,
        state: QAVerifierState,
        config: RunnableConfig,
    ) -> Dict[str, Any]:
        """
        Verify API documentation by checking operationId linkage to KG.

        Returns:
            Dict with 'tier2_result' key containing TierResult.
        """
        doc = state.get("document_content", "")
        if not doc.strip():
            logger.info("StructuralApiStrategy: empty document, vacuous pass.")
            return {
                "tier2_result": TierResult(
                    tier=2, passed=True, score=1.0,
                    issues=[], used_node_uris=[], claim_verdicts=[],
                )
            }

        # Clean up markdown fences if present
        doc = self._clean_markdown_fences(doc)

        # Determine if it's YAML or JSON based on the content
        # YAML indicators: starts with openapi/swagger/info, or has indented key-value pairs
        is_yaml = doc.lstrip().startswith(("-", "openapi:", "info:", "swagger:"))
        if not is_yaml:
            # Check for YAML-like indentation patterns (key: followed by newline and indented value)
            # Match lines like "paths:" followed by newline and indented content
            is_yaml = bool(re.search(r'^\w+:\s*\n\s+', doc, re.MULTILINE))
        doc_type = "yaml" if is_yaml else "json"
        parsed = self._parse_api_docs(doc, doc_type)

        if not parsed or not parsed.get("operationIds"):
            logger.info("StructuralApiStrategy: no operationIds found, passing vacuously.")
            return {
                "tier2_result": TierResult(
                    tier=2, passed=True, score=0.75,
                    issues=["No operationIds found in API documentation."],
                    used_node_uris=[], claim_verdicts=[],
                )
            }

        # Get KG client from config
        kg = config["configurable"].get("kg")
        repo_id = state.get("repository_id", "")

        # Verify each operationId against the KG
        operation_ids: Set[str] = parsed["operationIds"]
        verdicts: List[ClaimVerdict] = []
        used_uris: List[str] = []
        verified_count = 0

        for op_id in operation_ids:
            verdict, uri = await self._verify_operation_id(op_id, kg, repo_id)
            verdicts.append(verdict)
            if uri:
                used_uris.append(uri)
            if verdict.get("label") == "entailment":
                verified_count += 1

        # Compute compliance score
        total_ops = max(len(operation_ids), 1)
        score = verified_count / total_ops
        passed = score >= TIER2_API_OPERATION_PASS_SCORE

        issues: List[str] = []
        if not passed:
            missing = [
                v["claim"] for v in verdicts
                if v.get("label") == "contradiction"
            ][:5]
            issues.append(
                f"Only {verified_count}/{total_ops} operationIds verified in KG. "
                f"Missing handlers: {missing}"
            )

        logger.info(
            "StructuralApiStrategy: score=%.2f passed=%s verified=%d/%d",
            score, passed, verified_count, total_ops,
        )

        return {
            "tier2_result": TierResult(
                tier=2,
                passed=passed,
                score=score,
                issues=issues,
                used_node_uris=list(set(used_uris)),
                claim_verdicts=verdicts,
            )
        }

    async def _verify_operation_id(
        self,
        operation_id: str,
        kg,
        repo_id: str,
    ) -> tuple[ClaimVerdict, str | None]:
        """
        Verify a single operationId by resolving it in the KG.

        Returns:
            (ClaimVerdict, node_uri | None)
        """
        claim_text = f"operationId: {operation_id}"

        if not kg:
            return (
                ClaimVerdict(
                    claim=claim_text,
                    label="neutral",
                    score=0.5,
                    rationale="No KG client available for verification.",
                ),
                None,
            )

        # Try to resolve the operationId as a function/method name
        # We search for FUNCTION or INTERFACE nodes with matching names
        try:
            # First try as a function
            rows = await resolve_entity(kg, operation_id.lower(), repo_id, kind="FUNCTION")
            if not rows:
                # Try as an interface/method
                rows = await resolve_entity(kg, operation_id.lower(), repo_id, kind="INTERFACE")
            if not rows:
                # Try generic search without kind
                rows = await resolve_entity(kg, operation_id.lower(), repo_id)

            if rows:
                uri = rows[0].get("uri", "")
                return (
                    ClaimVerdict(
                        claim=claim_text,
                        source_node_uri=uri,
                        label="entailment",
                        score=1.0,
                        rationale=f"KG confirms handler exists: {operation_id}",
                    ),
                    uri,
                )
            else:
                return (
                    ClaimVerdict(
                        claim=claim_text,
                        label="contradiction",
                        score=0.0,
                        rationale=f"KG has no handler matching operationId: {operation_id}",
                    ),
                    None,
                )
        except Exception as exc:
            logger.warning(
                "StructuralApiStrategy: error resolving operationId '%s': %s",
                operation_id, exc
            )
            return (
                ClaimVerdict(
                    claim=claim_text,
                    label="neutral",
                    score=0.5,
                    rationale=f"Error during KG lookup: {exc}",
                ),
                None,
            )

    def _clean_markdown_fences(self, doc: str) -> str:
        """
        Remove markdown code fences (```json, ```yaml, etc.) from the document.

        Handles both fenced and unfenced content robustly.
        """
        doc = doc.strip()
        # Remove opening fence
        if doc.startswith("```"):
            first_newline = doc.find("\n")
            if first_newline != -1:
                doc = doc[first_newline + 1:]
            else:
                doc = ""
        # Remove closing fence
        if doc.endswith("```"):
            doc = doc[:-3].rstrip()
        return doc

    def _parse_api_docs(self, doc: str, _doc_type: str) -> Dict[str, Set[str]]:
        """Parse OpenAPI document using yaml.safe_load (handles both YAML and JSON)."""
        import yaml
        try:
            spec = yaml.safe_load(doc)
        except Exception as exc:
            logger.warning("StructuralApiStrategy: failed to parse API doc: %s", exc)
            return {}

        if not isinstance(spec, dict):
            return {}

        paths = spec.get("paths") or {}
        operation_ids: Set[str] = set()
        endpoints: Set[str] = set()
        METHODS = {"get", "post", "put", "patch", "delete", "head", "options", "trace"}

        for path, path_item in paths.items():
            if not isinstance(path_item, dict):
                continue
            for method, operation in path_item.items():
                if method.lower() not in METHODS:
                    continue
                endpoints.add(f"{method.lower()} {path}")
                if isinstance(operation, dict) and operation.get("operationId"):
                    operation_ids.add(str(operation["operationId"]))

        return {"operationIds": operation_ids, "endpoints": endpoints}
