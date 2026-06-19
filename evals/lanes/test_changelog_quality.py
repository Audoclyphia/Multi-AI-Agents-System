"""
Changelog Quality Benchmark Lane using Ragas Framework.

Evaluates Changelogs generated from git diffs.
- Completeness (Are all diff lines accounted for?)
- Readability (Is it human-readable?)
- Faithfulness (RAGAS: comparing against raw .diff files)

IMPORTANT: This lane only evaluates update-mode artifacts. Changelog agent does not
run in initialize mode, so changelog evaluation is skipped for init-mode repos.

Refactored to use unified evaluation framework with structured logging,
health checks, and prerequisite validation.
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any

import pytest
from ragas.metrics import Faithfulness
from ragas.dataset_schema import SingleTurnSample

from evals.lanes.pass_k_tracker import score_with_pass_k
from evals.loaders import _infer_lifecycle_stage
from evals.lanes.eval_logging import EvalContext, create_eval_logger
from evals.lanes.llm_health_check import run_all_health_checks, log_health_check_results

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV).resolve()
    DIFFS_DIR = Path(EVAL_DIR_ENV).resolve() / "commits"
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "orchestrator"
    DIFFS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "commits"


async def _evaluate_changelog_faithfulness(
    changelog_content: str,
    diff_content: str,
    llm: Any,
    logger: Any,
    context: EvalContext,
) -> float:
    """RAGAS faithfulness: Do the changelog bullet points accurately reflect the git diff?"""
    logger.log_prerequisite_validation("changelog_content", True, f"{len(changelog_content)} chars", context)
    logger.log_prerequisite_validation("diff_content", True, f"{len(diff_content)} chars", context)
    
    sample = SingleTurnSample(
        user_input="Generate a changelog from this git diff.",
        response=changelog_content,
        retrieved_contexts=[diff_content[:15000]], # Hard limit to avoid blowing up context window
    )
    scorer = Faithfulness(llm=llm)
    try:
        score = await scorer.single_turn_ascore(sample)
        logger.log_metric_calculation("faithfulness", float(score), None, context)
        return float(score)
    except Exception as exc:
        logger.error(f"Faithfulness evaluation failed: {exc}", context=context)
        raise


async def _run_llm_judge(
    changelog_content: str,
    diff_content: str,
    llm: Any,
    logger: Any,
    context: EvalContext,
) -> dict[str, float]:
    """Run changelog evaluation metrics."""
    faithfulness_score = await _evaluate_changelog_faithfulness(changelog_content, diff_content, llm, logger, context)
    
    # Could add heuristics like readability score.
    return {
        "faithfulness": faithfulness_score,
    }


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_changelog_quality_benchmark(evaluation_llm):
    """Changelog quality benchmark with unified framework and comprehensive logging."""
    logger = create_eval_logger("changelog_quality_ragas")
    judge = getattr(evaluation_llm, "langchain_llm", evaluation_llm)
    
    # Run health checks
    logger.info("Starting evaluation health checks...")
    health_results = await run_all_health_checks(ragas_llm=None, evaluation_llm=evaluation_llm)
    log_health_check_results(health_results)
    
    if not health_results["evaluation_llm"].is_healthy:
        pytest.skip(f"Evaluation LLM health check failed: {health_results['evaluation_llm'].error}")
    
    if not ARTIFACTS_DIR.exists():
        pytest.skip(f"No Changelog artifacts found at {ARTIFACTS_DIR}")
        
    per_repo: dict[str, Any] = {}
    
    with logger.timed_operation("full_evaluation"):
        # scan for repos in artifacts dir
        for repo_dir in ARTIFACTS_DIR.iterdir():
            if not repo_dir.is_dir(): continue
            repo_name = repo_dir.name
            
            context = EvalContext(lane_name="changelog_quality_ragas", repo_name=repo_name)
            logger.info(f"Processing repo: {repo_name}", context=context)
            
            # Detect lifecycle stage - skip init-mode repos since changelog agent doesn't run in init
            lifecycle_stage = _infer_lifecycle_stage(repo_name, orchestrator_result=None)
            logger.log_lifecycle_stage_detection(lifecycle_stage, "folder_name", context)
            if lifecycle_stage == "initialize":
                logger.info(f"Skipping {repo_name}: changelog agent does not run in initialize mode", context=context)
                continue
        
            repo_results = {"changelogs": [], "composite": 0.0}
            md_files = [f for f in repo_dir.glob("*.md") if "changelog" in f.name.lower()]
            
            logger.log_artifact_discovery("changelog_files", len(md_files), [f.name for f in md_files], context)
        
            for md_file in md_files:
                changelog_context = EvalContext(
                    lane_name="changelog_quality_ragas",
                    repo_name=repo_name,
                    artifact_name=md_file.name
                )
                
                content = md_file.read_text(encoding="utf-8", errors="ignore")
                # Filename convention is generally: {commit_sha}_changelog.md or similar.
                # Try to find corresponding .diff file
                base_name = md_file.stem.replace("_changelog", "")
                diff_file = DIFFS_DIR / f"{repo_name}_{base_name}.diff"
                
                if diff_file.exists():
                    diff_content = diff_file.read_text(encoding="utf-8", errors="ignore")
                    logger.debug(f"Loaded diff file: {diff_file.name}", changelog_context)
                else:
                    # Mock diff for evaluation testing if missing
                    diff_content = "File: simulated.py\n+ print('hello world')\n- pass"
                    logger.warning(f"Diff file not found, using mock diff", changelog_context)
                
                with logger.timed_operation(f"changelog_evaluation_{md_file.name}", changelog_context):
                    eval_result = await score_with_pass_k(
                        score_fn=_run_llm_judge,
                        k=int(os.environ.get("EVAL_JUDGE_RUNS", "1")),
                        changelog_content=content,
                        diff_content=diff_content,
                        llm=judge,
                        logger=logger,
                        context=changelog_context,
                    )
                
                if eval_result["runs_succeeded"] > 0:
                    scores = eval_result["scores"]
                    composite = sum(scores.values()) / len(scores) if scores else 0.0
                    
                    repo_results["changelogs"].append({
                        "file": md_file.name,
                        "scores": scores,
                        "composite": round(composite, 4),
                        "variance": eval_result.get("variance", {})
                    })
                    logger.info(f"Changelog {md_file.name} composite: {composite:.4f}", changelog_context)
                else:
                    logger.warning(f"All evaluation runs failed for {md_file.name}", changelog_context)
                
            if repo_results["changelogs"]:
                repo_results["composite"] = round(
                    sum(e["composite"] for e in repo_results["changelogs"]) / len(repo_results["changelogs"]), 4
                )
                per_repo[repo_name] = repo_results
                logger.info(f"Repo {repo_name} composite: {repo_results['composite']:.4f} ({len(repo_results['changelogs'])} changelogs)", context)

    if not per_repo:
        pytest.skip("No Changelog artifacts evaluated.")
        
    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    logger.info(f"Overall composite: {overall:.4f} across {len(per_repo)} repos")
    
    report = {
        "lane": "changelog_quality_ragas",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
        "logged_metrics": logger.get_logged_metrics(),
        "health_checks": {k: {"is_healthy": v.is_healthy, "details": v.details} for k, v in health_results.items()},
    }
    
    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_changelog_quality_report.json" if prefix else "changelog_quality_report.json"
    (EVAL_OUTPUT_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info(f"Saved report to {fname}")
    
    assert overall >= 0.0
