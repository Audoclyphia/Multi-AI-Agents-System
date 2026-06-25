"""
Chunked claim strategy for README and prose markdown documents.

Approach:
  1. Split the document by H2 headings so each section is independently verifiable.
  2. For each section: extract 2–4 atomic claims in parallel via a small LLM call.
  3. Deduplicate claims across sections by embedding cosine similarity so repeated
     phrasing doesn't inflate the verified count.
  4. For each unique claim: call kg_vector_search() for the most semantically
     similar KG node — this is a FRESH query, never the generator's kg_context.
     If vector search returns nothing, fall back to peripheral node sampling.
  5. Run the NLI cross-encoder on (claim, node_text) pairs.
     Label index: 0=contradiction, 1=entailment, 2=neutral.
  6. Score = entailment_rate over all unique claims.
     passed  if entailment_rate >= TIER2_PASS_SCORE
     skip_tier3 if entailment_rate >= TIER2_HIGH_CONFIDENCE
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables.config import RunnableConfig

from ..state import QAVerifierState, ClaimVerdict, TierResult
from ..prompts import CLAIM_DECOMPOSITION_SYSTEM, CLAIM_DECOMPOSITION_USER
from ..verifier_config import (
    LLM_TIMEOUT_SECONDS,
    TIER2_MIN_CLAIMS,
    TIER2_MAX_CLAIMS,
    TIER2_ENTAILMENT_THRESHOLD,
    TIER2_PASS_SCORE,
    TIER2_HIGH_CONFIDENCE,
)
from .base import DocVerificationStrategy
from .registry import StrategyRegistry
from ._nli import get_nli_model, nli_predict_async, NLI_LABELS

logger = logging.getLogger(__name__)

_embedding_model = None


def _get_embedding_model():
    """Return cached SentenceTransformer, loading once per process."""
    global _embedding_model
    if _embedding_model is None:
        logger.info("Loading embedding model 'all-MiniLM-L6-v2' — first call only.")
        from sentence_transformers import SentenceTransformer
        _embedding_model = SentenceTransformer("all-MiniLM-L6-v2")
        logger.info("Embedding model loaded.")
    return _embedding_model


@StrategyRegistry.register
class ChunkedClaimStrategy(DocVerificationStrategy):
    """
    Tier 2 verification strategy for README / prose markdown documents.

    Registered under doc_type='readme'.  Also used as the registry fallback
    for any doc_type without a dedicated strategy.
    """

    @property
    def doc_type(self) -> str:
        return "readme"

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def verify(
        self,
        state: QAVerifierState,
        config: RunnableConfig,
    ) -> Dict[str, Any]:
        doc = state.get("document_content", "")
        if not doc.strip():
            logger.info("ChunkedClaimStrategy: empty document, vacuous pass.")
            return {
                "tier2_result": TierResult(
                    tier=2, passed=True, score=1.0,
                    issues=[], used_node_uris=[], claim_verdicts=[],
                )
            }

        llm = config["configurable"].get("llm")
        kg = config["configurable"].get("kg")
        # URI list the generator already used — we avoid re-querying these
        # so the verifier gets genuinely independent signal.
        generated_node_uris: List[str] = state.get("generated_node_uris") or []

        # ── Step 1: split into sections ──────────────────────────────
        sections = self._split_by_heading(doc)
        if not sections:
            sections = [doc[:4000]]  # fallback: whole doc as one section

        n_sections = max(1, len(sections)) # number of H2 heading chunks, not characters
        per_section_max = max(2, TIER2_MAX_CLAIMS // n_sections)
        logger.info(
            "ChunkedClaimStrategy: processing %d H2 heading sections, "
            "target %d claims per section",
            n_sections, per_section_max,
        )

        # ── Step 2: parallel claim extraction ────────────────────────
        # Each section yields 2–4 claims; gather runs them concurrently.
        claims_per_section: List[Any] = await asyncio.gather(
            *[self._extract_claims_for_section(s, llm, per_section_max) for s in sections],
            return_exceptions=True,
        )
        all_claims: List[str] = []
        for result in claims_per_section:
            if isinstance(result, list):
                all_claims.extend(result)
            elif isinstance(result, Exception):
                logger.warning("ChunkedClaimStrategy: claim extraction error: %s", result, exc_info=True)

        if not all_claims:
            logger.warning("ChunkedClaimStrategy: no claims extracted, marking as failure.")
            return {
                "tier2_result": TierResult(
                    tier=2, passed=False, score=0.0,
                    issues=["No verifiable claims could be extracted from document. LLM failed to produce valid claims."],
                    used_node_uris=[], claim_verdicts=[],
                )
            }

        # ── Step 3: deduplication ─────────────────────────────────────
        unique_claims = self._deduplicate_claims(all_claims, threshold=0.92)
        logger.info(
            "ChunkedClaimStrategy: %d raw claims → %d after dedup",
            len(all_claims), len(unique_claims),
        )

        # ── Steps 4 & 5: KG retrieval + NLI verification ─────────────
        nli = get_nli_model()
        verdicts: List[ClaimVerdict] = []
        used_uris: List[str] = []

        for claim in unique_claims:
            verdict, node_uri = await self._verify_single_claim(
                claim, kg, generated_node_uris, nli
            )
            verdicts.append(verdict)
            if node_uri:
                used_uris.append(node_uri)

        # ── Step 6: scoring ───────────────────────────────────────────
        n_entailed = sum(1 for v in verdicts if v.get("label") == "entailment")
        entailment_rate = n_entailed / max(len(verdicts), 1)
        passed = entailment_rate >= TIER2_PASS_SCORE
        skip_tier3 = entailment_rate >= TIER2_HIGH_CONFIDENCE

        issues: List[str] = []
        if not passed:
            contradicted = [
                v["claim"] for v in verdicts if v.get("label") == "contradiction"
            ][:5]
            issues.append(
                f"Only {entailment_rate:.0%} of claims verified "
                f"(threshold {TIER2_PASS_SCORE:.0%}). "
                f"Contradicted claims: {contradicted}"
            )

        logger.info(
            "ChunkedClaimStrategy: entailment_rate=%.2f passed=%s skip_tier3=%s "
            "claims=%d used_nodes=%d",
            entailment_rate, passed, skip_tier3, len(verdicts), len(set(used_uris)),
        )

        return {
            "tier2_result": TierResult(
                tier=2,
                passed=passed,
                score=entailment_rate,
                issues=issues,
                used_node_uris=list(dict.fromkeys(used_uris)),  # deduplicated, ordered
                claim_verdicts=verdicts,
            ),
            "skip_tier3": skip_tier3,
        }

    # ------------------------------------------------------------------
    # KG retrieval + NLI for a single claim
    # ------------------------------------------------------------------

    async def _verify_single_claim(
        self,
        claim: str,
        kg,
        generated_node_uris: List[str],
        nli_model,
    ):
        """
        Retrieve the best KG node for this claim and run NLI against it.

        Returns:
            (ClaimVerdict, node_uri | None)
        """
        nodes = []

        if kg:
            # Primary: vector search — completely independent of generator context.
            try:
                nodes = kg.kg_vector_search(claim, top_k=3)
            except NotImplementedError:
                logger.error(
                    "kg_vector_search not implemented on KG instance — "
                    "falling back to peripheral sampling."
                )
            except Exception as exc:
                logger.warning("kg_vector_search error for claim '%s': %s", claim[:60], exc)

            # Fallback: peripheral nodes from 2-hop neighbourhood of URIs
            # the generator DID use — we want different nodes, so we sample
            # the periphery (nodes the generator did NOT see).
            if not nodes and generated_node_uris:
                try:
                    nodes = kg.get_peripheral_nodes(
                        generated_node_uris, hop=2, limit=3
                    )
                except Exception as exc:
                    logger.warning("get_peripheral_nodes error: %s", exc)

        if not nodes:
            return (
                ClaimVerdict(
                    claim=claim,
                    label="neutral",
                    score=0.5,
                    rationale="No KG node found for this claim — treated as neutral.",
                ),
                None,
            )

        # ── Pick the best-scoring node via NLI ───────────────────────
        # Build (claim, node_text) pairs for all candidates, score them
        # in one batch call, then keep the best.
        pairs: List[tuple] = []
        candidate_nodes = []
        for node in nodes:
            node_text = self._node_to_text(node)
            if node_text:
                pairs.append((claim, node_text))
                candidate_nodes.append(node)

        if not pairs:
            return (
                ClaimVerdict(
                    claim=claim,
                    label="neutral",
                    score=0.5,
                    rationale="KG nodes found but none had usable text fields.",
                ),
                None,
            )

        # nli_model.predict expects List[Tuple[str, str]] and returns
        # ndarray of shape (n_pairs, 3):  [:, 0]=contradiction, [:, 1]=entailment, [:, 2]=neutral
        raw_scores = await nli_predict_async(pairs) # shape (n_pairs, 3)

        # Find the pair with the highest entailment score (index 1).
        best_idx = int(raw_scores[:, 1].argmax())
        best_scores = raw_scores[best_idx]           # shape (3,)
        best_label_idx = int(best_scores.argmax())
        best_label = NLI_LABELS[best_label_idx]
        best_score = float(best_scores[best_label_idx])
        best_node = candidate_nodes[best_idx]

        node_uri = getattr(best_node, "uri", None) or getattr(best_node, "id", None) or ""
        node_name = getattr(best_node, "name", node_uri)

        # Apply threshold: if the winning label is entailment but the
        # confidence is below TIER2_ENTAILMENT_THRESHOLD, downgrade to neutral.
        if best_label == "entailment" and best_score < TIER2_ENTAILMENT_THRESHOLD:
            best_label = "neutral"
            rationale = (
                f"Entailment score {best_score:.2f} is below threshold "
                f"{TIER2_ENTAILMENT_THRESHOLD} — treated as neutral. "
                f"Best KG node: {node_name}"
            )
        else:
            rationale = (
                f"NLI label='{best_label}' score={best_score:.2f} "
                f"against KG node '{node_name}'."
            )

        return (
            ClaimVerdict(
                claim=claim,
                source_node_uri=node_uri,
                label=best_label,
                score=best_score,
                rationale=rationale,
            ),
            node_uri,
        )

    # ------------------------------------------------------------------
    # Claim extraction helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _split_by_heading(doc: str) -> List[str]:
        """Split a markdown document at every H2 heading (## …)."""
        sections = re.split(r"\n(?=## )", doc)
        return [s.strip() for s in sections if len(s.strip()) > 50]

    async def _extract_claims_for_section(
        self,
        section: str,
        llm,
        per_section_max: int | None = None,
    ) -> List[str]:
        """
        Call the LLM to extract 2–4 atomic factual claims from one section.

        Returns an empty list (never raises) so asyncio.gather sees a list
        result it can extend, not an exception that would silence other sections.
        """
        if not llm:
            logger.warning(
                "ChunkedClaimStrategy: no LLM in config — cannot extract claims."
            )
            return []

        # Per-section claim budget: divide the global cap across sections,
        # but always ask for at least 2 to get something useful.
        if per_section_max is None:
            per_section_max = max(2, TIER2_MAX_CLAIMS // 3) # safe standalone default
        per_section_min = 2

        system_content = CLAIM_DECOMPOSITION_SYSTEM.format(
            min_claims=per_section_min,
            max_claims=per_section_max,
        )
        user_content = CLAIM_DECOMPOSITION_USER.format(
            document_content=section[:2000],  # cap to avoid token overflow
            min_claims=per_section_min,
            max_claims=per_section_max,
        )

        try:
            response = await asyncio.wait_for(
                llm.ainvoke(
                    [
                        SystemMessage(content=system_content),
                        HumanMessage(content=user_content),
                    ]
                ),
                timeout=LLM_TIMEOUT_SECONDS,
            )

            # Debug: log response type and content
            logger.debug("ChunkedClaimStrategy: response type=%s, content type=%s", type(response), type(response.content))

            raw = (response.content or "").strip()

            # Strip markdown fences the LLM might add despite instructions.
            if raw.startswith("```json"):
                raw = raw[7:]
            elif raw.startswith("```"):
                raw = raw[3:]
            if raw.endswith("```"):
                raw = raw[:-3]
            raw = raw.strip()

            if not raw:
                logger.warning("ChunkedClaimStrategy: empty LLM response after stripping")
                return []

            parsed = json.loads(raw)

            # Handle various LLM response formats
            if isinstance(parsed, list):
                claims = []
                for c in parsed:
                    if isinstance(c, str) and c.strip():
                        claims.append(c)
                    elif isinstance(c, dict):
                        # Handle {"id": 1, "claim": "..."} or {"text": "..."}
                        for key in ["claim", "text", "content", "statement", "description"]:
                            val = c.get(key)
                            if isinstance(val, str) and val.strip():
                                claims.append(val)
                                break
                return claims

            if isinstance(parsed, dict):
                # Try common keys in order of preference
                for key in ["claims", "data", "items", "results"]:
                    if key in parsed and parsed[key] is not None:
                        value = parsed[key]
                        # Handle nested {"data": {"claims": [...]}}
                        if isinstance(value, dict) and "claims" in value and value["claims"] is not None:
                            value = value["claims"]
                        if isinstance(value, list):
                            claims = []
                            for c in value:
                                if isinstance(c, str) and c.strip():
                                    claims.append(c)
                                elif isinstance(c, dict):
                                    for subkey in ["claim", "text", "content", "statement"]:
                                        val = c.get(subkey)
                                        if isinstance(val, str) and val.strip():
                                            claims.append(val)
                                            break
                            return claims

                # Fallback: extract any string values that look like claims (>20 chars)
                potential_claims = [v for v in parsed.values() if isinstance(v, str) and len(v) > 20]
                if potential_claims:
                    return potential_claims

            logger.warning(
                "ChunkedClaimStrategy: unexpected claim format from LLM: %s. Raw response: %s",
                type(parsed),
                raw[:200],
            )
            return []

        except json.JSONDecodeError as exc:
            logger.warning(
                "ChunkedClaimStrategy: JSON parse error in claim extraction: %s. Raw: %s", exc, raw[:200] if 'raw' in locals() else 'N/A'
            )
            return []
        except Exception as exc:
            logger.error(
                "ChunkedClaimStrategy: unexpected error in claim extraction: %s. Raw: %s", exc, raw[:200] if 'raw' in locals() else 'N/A',
                exc_info=True
            )
            return []

    # ------------------------------------------------------------------
    # Deduplication
    # ------------------------------------------------------------------

    @staticmethod
    def _deduplicate_claims(claims: List[str], threshold: float) -> List[str]:
        """
        Remove semantically duplicate claims using embedding cosine similarity.

        Uses a lightweight sentence-transformer model (all-MiniLM-L6-v2, ~22 MB).
        If the library is unavailable, skips deduplication and returns all claims
        so the rest of the pipeline still runs.

        A claim is dropped if its cosine similarity to any already-kept claim
        is >= threshold (default 0.92).
        """
        if len(claims) <= 1:
            return claims

        try:
            from sklearn.metrics.pairwise import cosine_similarity

            model = _get_embedding_model()
            embeddings = model.encode(claims, show_progress_bar=False)

            kept: List[str] = []
            kept_embs: List = []

            for claim, emb in zip(claims, embeddings):
                if not kept_embs:
                    kept.append(claim)
                    kept_embs.append(emb)
                    continue
                sims = cosine_similarity([emb], kept_embs)[0]
                if float(sims.max()) < threshold:
                    kept.append(claim)
                    kept_embs.append(emb)

            return kept

        except ImportError:
            logger.warning(
                "ChunkedClaimStrategy: sklearn or sentence_transformers not available, "
                "skipping claim deduplication."
            )
            return claims
        except Exception as exc:
            logger.warning(
                "ChunkedClaimStrategy: deduplication failed (%s), returning all claims.",
                exc,
            )
            return claims

    # ------------------------------------------------------------------
    # Node text extraction
    # ------------------------------------------------------------------

    @staticmethod
    def _node_to_text(node) -> Optional[str]:
        """
        Extract a usable text representation from a KG node.

        Tries attributes in priority order:
          node.summary.purpose  (nested summary object)
          node.summary          (if it's a string)
          node.purpose
          node.props["purpose"] / node.props["summary"]
          node.name             (last resort — at least something)
        """
        # Nested summary object with a purpose field
        summary = getattr(node, "summary", None)
        if summary and not isinstance(summary, str):
            purpose = getattr(summary, "purpose", None)
            if purpose and isinstance(purpose, str) and purpose.strip():
                return purpose.strip()

        # Summary as a plain string
        if isinstance(summary, str) and summary.strip():
            return summary.strip()

        # Top-level purpose attribute
        purpose = getattr(node, "purpose", None)
        if purpose and isinstance(purpose, str) and purpose.strip():
            return purpose.strip()

        # props dict fallback
        props = getattr(node, "props", None)
        if isinstance(props, dict):
            for key in ("purpose", "summary", "description", "docstring"):
                val = props.get(key)
                if val and isinstance(val, str) and val.strip():
                    return val.strip()

        # name as absolute last resort
        name = getattr(node, "name", None)
        if name and isinstance(name, str) and name.strip():
            return name.strip()

        return None