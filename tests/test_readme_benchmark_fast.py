"""Fast README benchmark lane for multi-model comparison.

This test avoids expensive end-to-end README generation and instead scores an
existing README artifact with lightweight LLM-as-judge checks, then writes the
standard benchmark report file consumed by the evaluation suite.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Dict, Tuple

import pytest

from langchain_core.messages import HumanMessage


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = PROJECT_ROOT / "tests" / "artifacts"


def _load_readme_candidate() -> Tuple[str, str]:
    """Load a README candidate from known artifacts with fallback."""
    candidates = [
        ARTIFACTS_DIR / "generated_readme_ragas_eval.md",
        PROJECT_ROOT / "README.md",
    ]
    for path in candidates:
        if path.exists():
            text = path.read_text(encoding="utf-8", errors="ignore").strip()
            if len(text) > 120:
                return text, str(path)

    fallback = "# Project\n\nREADME artifact unavailable for benchmark evaluation."
    return fallback, "inline-fallback"


async def _numeric_score(llm: Any, prompt: str) -> float:
    """Request a numeric score from the evaluator model and parse first number."""
    response = await llm.ainvoke([HumanMessage(content=prompt)])
    text = getattr(response, "content", "") or ""
    numbers = re.findall(r"\d+\.?\d*", text)
    if not numbers:
        return 0.0
    value = float(numbers[0])
    return max(0.0, min(10.0, value))


def _unwrap_chat_model(llm: Any) -> Any:
    """Return underlying chat model when fixture provides a wrapper."""
    return getattr(llm, "langchain_llm", llm)


async def _binary_score(llm: Any, prompt: str) -> float:
    """Request a binary 0/1 judgment and parse first numeric token."""
    response = await llm.ainvoke([HumanMessage(content=prompt)])
    text = (getattr(response, "content", "") or "").strip().lower()
    numbers = re.findall(r"\d+\.?\d*", text)
    if numbers:
        return 1.0 if float(numbers[0]) >= 1.0 else 0.0
    if "yes" in text:
        return 1.0
    return 0.0


@pytest.mark.asyncio
async def test_readme_fast_llm_benchmark(evaluation_llm):
    """Run fast LLM-eval checks and export report artifact for suite ingestion."""
    readme_text, source_path = _load_readme_candidate()

    judge_llm = _unwrap_chat_model(evaluation_llm)

    completeness_prompt = (
        "Return ONLY 1 or 0. "
        "Score 1 if this README includes clear project purpose and practical setup/usage guidance; "
        "otherwise score 0.\n\n"
        f"README:\n{readme_text}\n"
    )
    relevance_prompt = (
        "Return ONLY 1 or 0. "
        "Score 1 if this README is relevant to a software project and technically coherent; "
        "otherwise score 0.\n\n"
        f"README:\n{readme_text}\n"
    )

    completeness_score = await _binary_score(judge_llm, completeness_prompt)
    relevance_score = await _binary_score(judge_llm, relevance_prompt)

    readability_prompt = (
        "Rate this README readability from 0.0 to 10.0. "
        "Respond with a number and a short reason.\n\n"
        f"README:\n{readme_text}\n"
    )
    readability_score = await _numeric_score(judge_llm, readability_prompt)

    report: Dict[str, Dict[str, Any]] = {
        "completeness": {
            "score": completeness_score,
            "type": "binary",
        },
        "project_relevance": {
            "score": relevance_score,
            "type": "binary",
        },
        "readability": {
            "score": readability_score,
            "type": "numeric",
        },
        "metadata": {
            "source_readme": source_path,
        },
    }

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    filename = f"{prefix}_ragas_evaluation_report.json" if prefix else "ragas_evaluation_report.json"
    output_path = ARTIFACTS_DIR / filename
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    assert completeness_score in (0.0, 1.0)
    assert relevance_score in (0.0, 1.0)
    assert readability_score >= 0.0
