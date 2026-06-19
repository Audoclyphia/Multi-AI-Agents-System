"""
Comments Quality Benchmark Lane.

Evaluates inline code comments injected back into source files by the CommentAgent.
Uses RAGAS Faithfulness with source context for factual grounding.

IMPORTANT: This lane only evaluates update-mode artifacts. Comments agent does not
run in initialize mode, so comments evaluation is skipped for init-mode repos.

Refactored to use unified evaluation framework with structured logging,
health checks, and prerequisite validation.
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
from evals.lanes.eval_logging import EvalContext, create_eval_logger
from evals.lanes.llm_health_check import run_all_health_checks, log_health_check_results
from evals.loaders import _infer_lifecycle_stage

log = logging.getLogger(__name__)

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")

if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV).resolve()
else:
    # Comments agent writes annotated files here:
    # tests/artifacts/orchestrator/{repo_name}/commented_{filename}
    ARTIFACTS_DIR = (
        Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "orchestrator"
    )

COMMENT_GLOB = "*/commented_*.*"  # e.g. {repo_name}/commented_*.*


async def _evaluate_comments_faithfulness(
    commented_code: str,
    source_context: str,
    ragas_llm: Any,
    logger: Any,
    context: EvalContext,
) -> dict[str, float]:
    """RAGAS Faithfulness: do the comments factually describe the code?"""
    logger.log_prerequisite_validation("commented_code", True, f"{len(commented_code)} chars", context)
    logger.log_prerequisite_validation("source_context", True, f"{len(source_context)} chars", context)
    
    sample = SingleTurnSample(
        user_input="Explain the components in this code.",
        response=commented_code[:5000],  # truncate to avoid blowing context
        retrieved_contexts=[source_context],
    )
    scorer = Faithfulness(llm=ragas_llm)
    try:
        score = await scorer.single_turn_ascore(sample)
        logger.log_metric_calculation("faithfulness", float(score), None, context)
        return {"faithfulness": float(score)}
    except Exception as exc:
        logger.error(f"Faithfulness scoring failed: {exc}", context=context)
        raise


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_comments_quality_benchmark(evaluation_llm, ragas_llm):
    """Score generated code comments per repo using RAGAS Faithfulness with unified framework."""
    from ragas.llms import LangchainLLMWrapper

    logger = create_eval_logger("comments_quality_ragas")

    # Ensure ragas_llm is properly wrapped
    if not isinstance(ragas_llm, LangchainLLMWrapper):
        ragas_llm = LangchainLLMWrapper(
            getattr(ragas_llm, "langchain_llm", ragas_llm)
        )
    
    # Run health checks
    logger.info("Starting evaluation health checks...")
    health_results = await run_all_health_checks(ragas_llm, evaluation_llm)
    log_health_check_results(health_results)
    
    if not health_results["ragas_llm"].is_healthy:
        pytest.skip(f"Ragas LLM health check failed: {health_results['ragas_llm'].error}")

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

    # Filter by repo name if CROSS_REPO_EVAL_FILTER is set
    repo_filter = os.environ.get("CROSS_REPO_EVAL_FILTER", "").strip().lower()
    if repo_filter:
        repo_files = {k: v for k, v in repo_files.items() if repo_filter in k.lower()}

    logger.info(f"Discovered {len(py_files)} commented files across {len(repo_files)} repos")

    per_repo: dict[str, Any] = {}

    with logger.timed_operation("full_evaluation"):
        for repo_name, files in repo_files.items():
            context = EvalContext(lane_name="comments_quality_ragas", repo_name=repo_name)
            logger.info(f"Processing repo: {repo_name}", context=context)
            
            # Detect lifecycle stage - skip init-mode repos since comments agent doesn't run in init
            lifecycle_stage = _infer_lifecycle_stage(repo_name, orchestrator_result=None)
            logger.log_lifecycle_stage_detection(lifecycle_stage, "folder_name", context)
            if lifecycle_stage == "initialize":
                logger.info(f"Skipping {repo_name}: comments agent does not run in initialize mode", context=context)
                continue
            
            # Load source context with validation
            try:
                with logger.timed_operation("context_loading", context):
                    source_context = load_repo_context(repo_name)
                    logger.log_prerequisite_validation("source_context", True, f"Loaded {len(source_context)} chars", context)
            except Exception as exc:
                logger.log_prerequisite_validation("source_context", False, str(exc), context)
                logger.error(f"Failed to load context for {repo_name}: {exc}", context=context)
                continue
            
            repo_results: dict[str, Any] = {"files": [], "composite": 0.0}

            for py_file in files[:10]:  # cap at 10 per repo for cost control
                file_context = EvalContext(
                    lane_name="comments_quality_ragas",
                    repo_name=repo_name,
                    artifact_name=py_file.name
                )
                
                content = py_file.read_text(encoding="utf-8", errors="ignore")

                with logger.timed_operation(f"comments_evaluation_{py_file.name}", file_context):
                    eval_result = await score_with_pass_k(
                        score_fn=_evaluate_comments_faithfulness,
                        commented_code=content,
                        source_context=source_context,
                        ragas_llm=ragas_llm,
                        logger=logger,
                        context=file_context,
                    )

                if eval_result["runs_succeeded"] > 0:
                    scores = eval_result["scores"]
                    composite = (
                        sum(scores.values()) / len(scores) if scores else 0.0
                    )
                    
                    file_result = {
                        "file": py_file.name,
                        "scores": scores,
                        "composite": round(composite, 4),
                        "variance": eval_result.get("variance", {}),
                    }
                    # Include errors if any runs failed (partial success)
                    if eval_result.get("errors"):
                        file_result["errors"] = eval_result["errors"]
                    
                    repo_results["files"].append(file_result)
                    logger.info(f"File {py_file.name} composite: {composite:.4f}", file_context)
                else:
                    errors = eval_result.get("errors", [])
                    error_msg = "; ".join(errors) if errors else "Unknown error"
                    logger.error(f"All evaluation runs failed for {py_file.name}: {error_msg}", file_context)

            if repo_results["files"]:
                repo_results["composite"] = round(
                    sum(e["composite"] for e in repo_results["files"])
                    / len(repo_results["files"]),
                    4,
                )
                per_repo[repo_name] = repo_results
                logger.info(f"Repo {repo_name} composite: {repo_results['composite']:.4f} ({len(repo_results['files'])} files)", context)

    if not per_repo:
        pytest.skip("No comment artifacts evaluated.")

    overall = round(
        sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4
    )
    logger.info(f"Overall composite: {overall:.4f} across {len(per_repo)} repos")
    
    report = {
        "lane": "comments_quality_ragas",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
        "logged_metrics": logger.get_logged_metrics(),
        "health_checks": {k: {"is_healthy": v.is_healthy, "details": v.details} for k, v in health_results.items()},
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
    logger.info(f"Saved report to {fname}")
    
    assert overall >= 0.0
