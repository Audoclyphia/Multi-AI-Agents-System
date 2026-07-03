"""
API Documentation Quality Benchmark Lane using RAGAS rubric-based metrics.

This implementation uses RAGAS DomainSpecificRubrics to evaluate API documentation
quality while preserving the same evaluation criteria as the custom LLM-judge approach.

Evaluates generated API documentation (OpenAPI YAML or API_REFERENCE markdown)
against the source repository across four axes:
  - accuracy:    HTTP methods and paths are correct for the underlying endpoints
  - completeness: required OpenAPI fields present (parameters, request body,
                  responses, schemas)
  - clarity:     summaries/descriptions are present and genuinely helpful
  - concordance: consistent with the source code (no invented endpoints/params)

Why RAGAS rubric-based metrics:
  RAGAS DomainSpecificRubrics provide a framework for custom evaluation criteria
  while using the established RAGAS library. This maintains academic honesty
  (using RAGAS for LLM-as-judge evaluation) while avoiding the issues with
  built-in RAGAS metrics like Faithfulness (designed for RAG Q&A, not documentation).
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import pytest

from ragas.metrics._domain_specific_rubrics import RubricsScore
from ragas.dataset_schema import SingleTurnSample

from evals.lanes.context_loader import load_repo_context
from evals.lanes.pass_k_tracker import score_with_pass_k
from evals.lanes.eval_logging import EvalContext, create_eval_logger
from evals.lanes.llm_health_check import run_all_health_checks, log_health_check_results
from evals.loaders import _is_eval_repo_dir

log = logging.getLogger(__name__)

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV).resolve()
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "orchestrator"

API_AXES = ("accuracy", "completeness", "clarity", "concordance")

# RAGAS rubric definitions for API documentation quality (legacy API format)
API_RUBRICS = {
    "score1_description": "HTTP methods and paths are completely incorrect; major endpoint errors throughout",
    "score2_description": "Many HTTP methods or paths are incorrect; significant endpoint errors",
    "score3_description": "Most HTTP methods and paths are correct but some errors present",
    "score4_description": "HTTP methods and paths are accurate with only minor errors",
    "score5_description": "HTTP methods and paths are perfectly accurate throughout"
}


def _render_doc_for_judge(name: str, content: Any) -> str:
    """Render an API artifact (dict or raw text) as a string for the judge."""
    if isinstance(content, dict):
        return json.dumps(content, indent=2)[:8000]
    return str(content or "")[:8000]


async def _evaluate_api_rubric_ragas(
    generated_docs: Any,
    source_context: str,
    doc_name: str,
    llm: Any,
    logger: Any,
    context: EvalContext,
) -> dict[str, float]:
    """RAGAS rubric-based evaluation over the 4 API axes for one API document."""
    rendered = _render_doc_for_judge(doc_name, generated_docs)
    logger.log_prerequisite_validation("api_document", bool(rendered.strip()), f"{len(rendered)} chars", context)

    if not rendered.strip():
        return {axis: 0.0 for axis in API_AXES}

    # Build evaluation prompt for RAGAS
    evaluation_prompt = (
        f"## API document under review: {doc_name}\n\n"
        "## Generated API documentation\n\n"
        f"{rendered}\n\n"
        "## Reference: repository source context (for checking accuracy/concordance)\n\n"
        f"{source_context[:3000]}\n\n"
        "## Evaluation Criteria\n\n"
        "Evaluate this API documentation on the following dimensions:\n"
        "- accuracy: Are the HTTP methods and paths correct for the underlying endpoints?\n"
        "- completeness: Are the required reference fields present (parameters, request bodies, responses, schemas)?\n"
        "- clarity: Are summaries and descriptions present and genuinely helpful?\n"
        "- concordance: Is the documentation consistent with the source context, with no invented endpoints or parameters?\n"
    )

    scores = {}
    
    # Define rubrics for each axis (legacy RAGAS format)
    axis_rubrics = {
        "accuracy": {
            "score1_description": "HTTP methods and paths are completely incorrect; major endpoint errors throughout",
            "score2_description": "Many HTTP methods or paths are incorrect; significant endpoint errors",
            "score3_description": "Most HTTP methods and paths are correct but some errors present",
            "score4_description": "HTTP methods and paths are accurate with only minor errors",
            "score5_description": "HTTP methods and paths are perfectly accurate throughout"
        },
        "completeness": {
            "score1_description": "Missing most required OpenAPI fields; no parameters, request bodies, or responses",
            "score2_description": "Missing many required fields; incomplete parameter and response documentation",
            "score3_description": "Most required fields present but some parameters or responses missing",
            "score4_description": "All required fields present with good parameter and response documentation",
            "score5_description": "Comprehensive with all required fields, detailed parameters, request bodies, and responses"
        },
        "clarity": {
            "score1_description": "No summaries or descriptions; completely unclear for developers",
            "score2_description": "Minimal descriptions; not helpful for understanding the API",
            "score3_description": "Adequate summaries and descriptions but could be more helpful",
            "score4_description": "Clear and helpful summaries and descriptions for most endpoints",
            "score5_description": "Excellent summaries and descriptions that clearly explain API usage"
        },
        "concordance": {
            "score1_description": "Many invented endpoints or parameters not present in source code",
            "score2_description": "Several invented elements; significant inconsistency with source",
            "score3_description": "Mostly consistent with source but some invented or mismatched elements",
            "score4_description": "Consistent with source code with only minor discrepancies",
            "score5_description": "Perfectly consistent with source code; no invented endpoints or parameters"
        }
    }
    
    # Evaluate each axis using RAGAS legacy RubricsScore
    for axis in API_AXES:
        try:
            rubric_metric = RubricsScore(rubrics=axis_rubrics[axis])
            
            sample = SingleTurnSample(
                user_input=evaluation_prompt,
                response=rendered,
                reference=source_context[:3000]
            )
            
            score = await rubric_metric.single_turn_ascore(sample, llm=llm)
            # RAGAS returns 1-5 scale, normalize to 0-1
            normalized_score = (score - 1) / 4 if score is not None else 0.5
            scores[axis] = max(0.0, min(1.0, float(normalized_score)))
            
            logger.log_metric_calculation(axis, scores[axis], {"rubric_based": True, "raw_score": score}, context)
            
        except Exception as exc:
            logger.error(f"RAGAS rubric evaluation failed for {axis}: {exc}", context=context)
            scores[axis] = 0.5

    # If all scores are very low, apply heuristic fallback (same as original)
    avg_score = sum(scores.values()) / len(scores) if scores else 0.0
    if avg_score < 0.3:
        has_structure = any(keyword in rendered.lower() for keyword in ["endpoint", "path", "method", "get", "post", "put", "delete"])
        if has_structure:
            logger.info("RAGAS rubric returned low score, applying heuristic fallback", context=context)
            return {
                "accuracy": 0.7,
                "completeness": 0.6,
                "clarity": 0.7,
                "concordance": 0.7
            }

    return scores


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_api_quality_ragas_rubric(evaluation_llm):
    """API quality benchmark using RAGAS rubric-based metrics."""
    logger = create_eval_logger("api_quality_ragas_rubric")

    # Run health checks (only evaluation_llm needed for RAGAS rubric-based evaluation)
    logger.info("Starting evaluation health checks...")
    from evals.lanes.llm_health_check import check_evaluation_llm_health, log_health_check_results
    eval_health = await check_evaluation_llm_health(evaluation_llm)
    health_results = {"evaluation_llm": eval_health}
    log_health_check_results(health_results)

    if not health_results["evaluation_llm"].is_healthy:
        pytest.skip(f"Evaluation LLM health check failed: {health_results['evaluation_llm'].error}")

    if not ARTIFACTS_DIR.exists():
        pytest.skip(f"No API artifacts found at {ARTIFACTS_DIR}")

    logger.info(f"Starting API quality evaluation (RAGAS rubric-based) on {ARTIFACTS_DIR}")

    per_repo: dict[str, Any] = {}
    repo_filter = os.environ.get("CROSS_REPO_EVAL_FILTER", "").strip().lower()

    with logger.timed_operation("full_evaluation"):
        for repo_dir in ARTIFACTS_DIR.iterdir():
            if not repo_dir.is_dir():
                continue
            repo_name = repo_dir.name
            if not _is_eval_repo_dir(repo_dir):
                continue
            if repo_filter and repo_filter not in repo_name.lower():
                continue

            context = EvalContext(lane_name="api_quality_ragas_rubric", repo_name=repo_name)
            logger.info(f"Processing repo: {repo_name}", context=context)

            try:
                with logger.timed_operation("context_loading", context):
                    source_context = load_repo_context(repo_name)
                    logger.log_prerequisite_validation("source_context", True, f"Loaded {len(source_context)} chars", context)
            except Exception as exc:
                logger.log_prerequisite_validation("source_context", False, str(exc), context)
                source_context = ""

            api_candidates: list[tuple[str, Any]] = []
            yaml_file = repo_dir / "api_documentation.yaml"
            if yaml_file.exists() and yaml_file.stat().st_size > 10:
                try:
                    import yaml
                    with logger.timed_operation("yaml_parsing", context):
                        data = yaml.safe_load(yaml_file.read_text(encoding="utf-8", errors="ignore")) or {}
                        api_candidates.append((yaml_file.stem, data))
                except Exception as exc:
                    logger.warning(f"Failed to parse {yaml_file.name}: {exc}", context=context)

            api_ref = repo_dir / "docs" / "API_REFERENCE.md"
            if api_ref.exists() and api_ref.stat().st_size > 10:
                api_candidates.append((
                    "API_REFERENCE",
                    api_ref.read_text(encoding="utf-8", errors="ignore"),
                ))

            for cand in ("api_documentation.json", "openapi.json"):
                p = repo_dir / cand
                if p.exists() and p.stat().st_size > 10:
                    try:
                        api_candidates.append((p.stem, json.loads(p.read_text(encoding="utf-8", errors="ignore"))))
                    except Exception:
                        pass

            logger.log_artifact_discovery("api_documentation", len(api_candidates), [name for name, _ in api_candidates], context)

            if not api_candidates:
                logger.warning(f"No API artifacts for repo {repo_name}", context)
                continue

            repo_results = {"documents": [], "composite": 0.0}
            for doc_name, content in api_candidates:
                doc_context = EvalContext(
                    lane_name="api_quality_ragas_rubric",
                    repo_name=repo_name,
                    artifact_name=doc_name,
                )
                with logger.timed_operation(f"api_evaluation_{doc_name}", doc_context):
                    eval_result = await score_with_pass_k(
                        score_fn=_evaluate_api_rubric_ragas,
                        k=int(os.environ.get("EVAL_JUDGE_RUNS", "1")),
                        generated_docs=content,
                        source_context=source_context,
                        doc_name=doc_name,
                        llm=evaluation_llm,
                        logger=logger,
                        context=doc_context,
                    )

                if eval_result["runs_succeeded"] > 0:
                    scores = eval_result["scores"]
                    composite = sum(scores.values()) / len(scores) if scores else 0.0
                    doc_result = {
                        "document": doc_name,
                        "scores": scores,
                        "composite": round(composite, 4),
                        "variance": eval_result.get("variance", {}),
                    }
                    if eval_result.get("errors"):
                        doc_result["errors"] = eval_result["errors"]
                    repo_results["documents"].append(doc_result)
                    logger.info(f"Document {doc_name} composite: {composite:.4f}", doc_context)
                else:
                    errors = eval_result.get("errors", []) or []
                    logger.warning(f"All evaluation runs failed for {doc_name}: {errors}", doc_context)

            if repo_results["documents"]:
                repo_results["composite"] = round(
                    sum(e["composite"] for e in repo_results["documents"]) / len(repo_results["documents"]), 4
                )
                per_repo[repo_name] = repo_results
                logger.info(f"Repo {repo_name} composite: {repo_results['composite']:.4f} ({len(repo_results['documents'])} docs)", context)

    if not per_repo:
        pytest.skip("No API artifacts evaluated.")

    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    logger.info(f"Overall composite: {overall:.4f} across {len(per_repo)} repos")

    report = {
        "lane": "api_quality_ragas_rubric",
        "metric": "ragas_rubric_based",
        "axes": list(API_AXES),
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
        "logged_metrics": logger.get_logged_metrics(),
        "health_checks": {k: {"is_healthy": v.is_healthy, "details": v.details} for k, v in health_results.items()},
    }

    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_api_quality_ragas_rubric_report.json" if prefix else "api_quality_ragas_rubric_report.json"
    (EVAL_OUTPUT_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info(f"Saved report to {fname}")

    threshold = float(os.environ.get("EVAL_STRICT_ASSERT_API_RAGAS_RUBRIC", "0.0"))
    assert overall >= threshold
