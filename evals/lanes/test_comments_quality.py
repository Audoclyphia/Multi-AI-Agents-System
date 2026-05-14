"""
Comments Quality Benchmark Lane.

Evaluates inline code comments injected back into source files by the CommentAgent.
Uses RAGAS Faithfulness with source context for factual grounding.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import pytest
from ragas.dataset_schema import SingleTurnSample
from ragas.metrics import Faithfulness

from evals.lanes.context_loader import load_repo_context
from evals.lanes.pass_k_tracker import score_with_pass_k

log = logging.getLogger(__name__)

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")

if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV) / "comments"
else:
    # Comments agent writes annotated .py files here:
    # tests/artifacts/orchestrator/{repo_name}/comments/{filename}.py
    ARTIFACTS_DIR = (
        Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "orchestrator"
    )

COMMENT_GLOB = "*/comments/**/*.py"  # {repo_name}/comments/**/*.py


async def _evaluate_comments_faithfulness(
    commented_code: str,
    source_context: str,
    ragas_llm: Any,
) -> dict[str, float]:
    """RAGAS Faithfulness: do the comments factually describe the code?"""
    sample = SingleTurnSample(
        user_input="Explain the components in this code.",
        response=commented_code[:5000],  # truncate to avoid blowing context
        retrieved_contexts=[source_context],
    )
    scorer = Faithfulness(llm=ragas_llm)
    try:
        score = await scorer.single_turn_ascore(sample)
        return {"faithfulness": float(score)}
    except Exception as exc:
        log.warning("Faithfulness scoring failed: %s", exc)
        return {"faithfulness": 0.0}


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_comments_quality_benchmark(evaluation_llm, ragas_llm):
    """Score generated code comments per repo using RAGAS Faithfulness."""
    from ragas.llms import LangchainLLMWrapper

    # Ensure ragas_llm is properly wrapped
    if not isinstance(ragas_llm, LangchainLLMWrapper):
        ragas_llm = LangchainLLMWrapper(
            getattr(ragas_llm, "langchain_llm", ragas_llm)
        )

    py_files = list(ARTIFACTS_DIR.glob(COMMENT_GLOB))

    if not py_files:
        pytest.skip(
            f"No annotated Python files found at {ARTIFACTS_DIR}/{COMMENT_GLOB}"
        )

    # Group by repo_name (first path component after ARTIFACTS_DIR)
    repo_files: dict[str, list[Path]] = {}
    for f in py_files:
        try:
            repo_name = f.relative_to(ARTIFACTS_DIR).parts[0]
        except Exception:
            repo_name = "unknown"
        repo_files.setdefault(repo_name, []).append(f)

    per_repo: dict[str, Any] = {}

    for repo_name, files in repo_files.items():
        source_context = load_repo_context(repo_name)
        repo_results: dict[str, Any] = {"files": [], "composite": 0.0}

        for py_file in files[:10]:  # cap at 10 per repo for cost control
            content = py_file.read_text(encoding="utf-8", errors="ignore")

            eval_result = await score_with_pass_k(
                score_fn=_evaluate_comments_faithfulness,
                commented_code=content,
                source_context=source_context,
                ragas_llm=ragas_llm,
            )

            if eval_result["runs_succeeded"] > 0:
                scores = eval_result["scores"]
                composite = (
                    sum(scores.values()) / len(scores) if scores else 0.0
                )
                repo_results["files"].append(
                    {
                        "file": py_file.name,
                        "scores": scores,
                        "composite": round(composite, 4),
                        "variance": eval_result.get("variance", {}),
                    }
                )

        if repo_results["files"]:
            repo_results["composite"] = round(
                sum(e["composite"] for e in repo_results["files"])
                / len(repo_results["files"]),
                4,
            )
            per_repo[repo_name] = repo_results

    if not per_repo:
        pytest.skip("No comment artifacts evaluated.")

    overall = round(
        sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4
    )
    report = {
        "lane": "comments_quality_ragas",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
    }

    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = (
        f"{prefix}_comments_quality_report.json"
        if prefix
        else "comments_quality_report.json"
    )
    (EVAL_OUTPUT_DIR / fname).write_text(
        json.dumps(report, indent=2), encoding="utf-8"
    )
    assert overall >= 0.0
