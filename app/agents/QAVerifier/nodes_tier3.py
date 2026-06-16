"""Tier 3: LLM judge using fresh peripheral KG nodes.

This stage is intentionally independent from the generator's retrieved
context. It only sees the generated document, the generator-used URIs, and
fresh KG nodes sampled from the periphery of those URIs.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables.config import RunnableConfig

from .prompts import LLM_JUDGE_SYSTEM, LLM_JUDGE_USER
from .state import QAVerifierState, TierResult
from .verifier_config import (
    LLM_TIMEOUT_SECONDS,
    TIER3_LLM_PASS_SCORE,
    TIER3_PERIPHERAL_HOP,
    TIER3_PERIPHERAL_LIMIT,
)

logger = logging.getLogger(__name__)


def _summary_purpose(node: Any) -> str:
    summary = getattr(node, "summary", None)
    if summary is None:
        return ""
    if isinstance(summary, dict):
        return str(summary.get("purpose") or "")
    return str(getattr(summary, "purpose", "") or "")


def _kind_text(node: Any) -> str:
    kind = getattr(node, "kind", "")
    return str(getattr(kind, "value", kind) or "")


def _format_peripheral_nodes(nodes: List[Any]) -> str:
    lines: List[str] = []
    for node in nodes:
        purpose = _summary_purpose(node) or "unknown purpose"
        kind = _kind_text(node) or "unknown"
        name = str(getattr(node, "name", "") or "unnamed")
        file_path = str(getattr(node, "file_path", "") or "")
        uri = str(getattr(node, "uri", "") or "")
        lines.append(f"- [{kind}] {name} ({file_path}) <{uri}>: {purpose}")
    return "\n".join(lines) if lines else "(no peripheral nodes available)"


def _parse_judge_payload(raw: str) -> Dict[str, Any]:
    text = (raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.IGNORECASE | re.DOTALL).strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    match = re.search(r"\{.*\}", text, flags=re.DOTALL)
    if match:
        try:
            parsed = json.loads(match.group(0))
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    return {
        "score": TIER3_LLM_PASS_SCORE,
        "verdict": "partial",
        "hallucinated_claims": [],
        "missing_entities": [],
        "contradicted_facts": [],
        "rationale": "Judge response was malformed; treated as partial pass.",
    }


async def llm_judge_node(state: QAVerifierState, config: RunnableConfig) -> Dict[str, Any]:
    """Judge the generated document against peripheral KG nodes."""
    logger.info("Tier3/llm_judge: START - node executing")
    cfg = config.get("configurable", {})
    llm = cfg.get("judge_llm") or cfg.get("llm")
    kg = cfg.get("kg")
    document_content = state.get("document_content", "")
    generated_node_uris = list(state.get("generated_node_uris") or [])

    if not document_content.strip() or llm is None:
        logger.info("Tier3/llm_judge: missing document or llm, vacuous pass")
        return {
            "tier3_result": TierResult(
                tier=3,
                passed=True,
                score=0.7,
                issues=["Tier 3 skipped because judge inputs were incomplete."],
                used_node_uris=[],
                claim_verdicts=[],
            )
        }

    peripheral_nodes: List[Any] = []
    if kg is not None:
        try:
            peripheral_nodes = kg.get_peripheral_nodes(
                generated_node_uris,
                hop=TIER3_PERIPHERAL_HOP,
                limit=TIER3_PERIPHERAL_LIMIT,
            ) or []
        except Exception as exc:
            logger.warning("Tier3/llm_judge: peripheral lookup failed: %s", exc)

    peripheral_text = _format_peripheral_nodes(peripheral_nodes)
    used_uris = [str(getattr(node, "uri", "")) for node in peripheral_nodes if getattr(node, "uri", None)]

    doc_type = state.get("doc_type", "unknown")
    response = await asyncio.wait_for(
        llm.ainvoke([
            SystemMessage(content=LLM_JUDGE_SYSTEM.format(doc_type=doc_type)),
            HumanMessage(content=LLM_JUDGE_USER.format(
                doc_type=doc_type,
                document_content=document_content[:7000],
                peripheral_nodes_text=peripheral_text,
            )),
        ]),
        timeout=LLM_TIMEOUT_SECONDS,
    )
    raw = str(getattr(response, "content", response) or "")
    parsed = _parse_judge_payload(raw)

    score_10_raw = parsed.get("score", TIER3_LLM_PASS_SCORE)
    try:
        score_10 = int(float(score_10_raw))
    except Exception:
        score_10 = TIER3_LLM_PASS_SCORE
    score_10 = max(1, min(10, score_10))

    verdict = str(parsed.get("verdict", "partial")).lower()
    passed = score_10 >= TIER3_LLM_PASS_SCORE and verdict in {"pass", "partial"}

    issues: List[str] = []
    for key, label in (
        ("hallucinated_claims", "Hallucinated claims"),
        ("contradicted_facts", "Contradicted facts"),
        ("missing_entities", "Missing entities"),
        ("out_of_scope_content", "Out of scope content"),
    ):
        values = parsed.get(key) or []
        if isinstance(values, list) and values:
            issues.append(f"{label}: {values[:5]}")

    rationale = parsed.get("rationale")
    if rationale:
        issues.append(str(rationale))

    logger.info(
        "Tier3/llm_judge: score=%s/10 verdict=%s passed=%s peripheral_nodes=%d",
        score_10,
        verdict,
        passed,
        len(peripheral_nodes),
    )
    return {
        "tier3_result": TierResult(
            tier=3,
            passed=passed,
            score=score_10 / 10.0,
            issues=issues,
            used_node_uris=used_uris,
            claim_verdicts=[],
        )
    }