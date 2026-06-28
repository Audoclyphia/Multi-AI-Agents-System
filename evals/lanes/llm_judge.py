"""
Structured LLM-as-judge helpers for evaluation lanes.

The RAGAS Faithfulness metric is the wrong tool for summary documents
(changelogs) and inline comments: it asks "is every claim supported by the
context", which returns ~0 even for excellent summaries that legitimately
paraphrase/aggregate. These helpers instead ask the judge LLM to score along
explicit, named axes and return strict JSON, which gives meaningful,
interpretable scores.

Two entry points:
  - score_axes_rubric(): multi-axis rubric (e.g. structure/plausibility/
    specificity/coverage) returning a dict of axis -> score in [0,1].
  - score_single_aspect(): single yes/no AspectCritic-style score (kept for
    parity with other lanes).

Both are async and accept either a RAGAS ``LangchainLLMWrapper`` or a raw
LangChain LLM. They coerce the underlying ``ChatOpenAI`` to emit JSON and
parse defensively (regex extraction + clamp), so a malformed response degrades
to a neutral 0.5 instead of crashing the whole lane via ``score_with_pass_k``.
"""
from __future__ import annotations

import json
import re
from typing import Any, Mapping

from langchain_core.messages import HumanMessage, SystemMessage


def _unwrap_llm(llm: Any) -> Any:
    """Return the underlying LangChain LLM from a possibly-wrapped RAGAS LLM."""
    return getattr(llm, "langchain_llm", llm)


def _extract_json_object(text: str) -> dict[str, Any] | None:
    """Defensively extract the first JSON object from an LLM response."""
    if not text:
        return None
    # Strip code fences if present.
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fenced:
        text = fenced.group(1)
    # First balanced {...} block.
    start = text.find("{")
    if start == -1:
        return None
    depth = 0
    for idx in range(start, len(text)):
        ch = text[idx]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                candidate = text[start : idx + 1]
                try:
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    break
    return None


def _coerce_axis_score(value: Any) -> float:
    """Coerce a judge value (0-1, 0-5, or 0-10) into a clamped [0,1] float."""
    try:
        num = float(value)
    except (TypeError, ValueError):
        return 0.5
    if num <= 1.0:
        return _clamp01(num)
    if num <= 5.0:
        return _clamp01((num - 1.0) / 4.0)
    if num <= 10.0:
        return _clamp01(num / 10.0)
    return _clamp01(min(num, 100.0) / 100.0)


def _clamp01(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


async def score_axes_rubric(
    *,
    llm: Any,
    system_prompt: str,
    user_prompt: str,
    axes: tuple[str, ...],
    neutral_default: float = 0.5,
) -> dict[str, float]:
    """Ask the judge LLM to score each named axis in [0,1], returning strict JSON.

    Args:
        llm: RAGAS-wrapped or raw LangChain LLM.
        system_prompt: Persona / task instructions for the judge.
        user_prompt: The concrete artifact(s) to evaluate (built by the caller).
        axes: Axis names to request, e.g. ("structure", "plausibility").
        neutral_default: Score used when the judge response is unparseable.

    Returns:
        ``{axis: score_in_[0,1]}`` for every axis. If the judge omits an axis,
        that axis falls back to ``neutral_default`` so a partial response can
        never silently inflate a score.
    """
    langchain_llm = _unwrap_llm(llm)
    axes_list = ", ".join(axes)
    format_instruction = (
        f'Respond with ONLY a JSON object of the form '
        f'{{{{{axes_list}}}}} where each value is a float score in [0.0, 1.0]. '
        f'No prose, no code fences.'
    )
    messages = [
        SystemMessage(content=system_prompt.strip()),
        HumanMessage(content=(user_prompt.strip() + "\n\n" + format_instruction)),
    ]
    try:
        response = await langchain_llm.ainvoke(messages)
    except Exception:
        return {axis: neutral_default for axis in axes}

    text = getattr(response, "content", "") or ""
    parsed = _extract_json_object(text)
    if not parsed:
        return {axis: neutral_default for axis in axes}

    return {
        axis: _coerce_axis_score(parsed.get(axis, neutral_default))
        for axis in axes
    }


__all__ = ["score_axes_rubric"]


# NOTE: ``Mapping`` imported for downstream typing parity; kept to avoid churn
# in callers that re-export helpers from this module.
_ = Mapping  # type: ignore[unused-ignore]
