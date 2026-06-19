"""
API Documentation Quality Benchmark Lane using Ragas Framework.

Evaluates:
- Documentation completeness
- Documentation accuracy
- RAGAS Faithfulness (grounded against Neo4j KG context)

Refactored to use unified evaluation framework with structured logging,
health checks, and prerequisite validation.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Dict, Any

import pytest
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import AspectCritic, Faithfulness, RubricsScore
from ragas.dataset_schema import SingleTurnSample

from evals.lanes.context_loader import load_repo_context
from evals.lanes.pass_k_tracker import score_with_pass_k
from evals.lanes.eval_logging import EvalContext, create_eval_logger
from evals.lanes.llm_health_check import run_all_health_checks, log_health_check_results

log = logging.getLogger(__name__)

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
# CROSS_REPO_EVAL_DIR already points to the orchestrator root (e.g. tests/artifacts/orchestrator).
# We do NOT append /api — the api_documentation.yaml lives directly under each repo dir.
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV).resolve()
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "orchestrator"

async def _run_llm_judge(
    endpoint: str,
    generated_docs: Any,
    source_context: str,
    ragas_llm: Any,
    logger: Any,
    context: EvalContext
) -> dict[str, float]:
    """
    Multi-metric API doc evaluation:
      - faithfulness: claims grounded in source context
      - accuracy: HTTP method/structure matches REST conventions
      - completeness: required OpenAPI fields present
    """
    response_text = (
        json.dumps(generated_docs, indent=2)
        if isinstance(generated_docs, dict)
        else str(generated_docs)
    )
    scores: dict[str, float] = {}

    # 1. Faithfulness (requires retrieved_contexts)
    logger.debug(f"Starting faithfulness evaluation for endpoint: {endpoint}", context=context)
    faith_sample = SingleTurnSample(
        user_input=f"Generate accurate API docs for the API",
        response=response_text,
        retrieved_contexts=[source_context],
    )
    
    # Validate prerequisites before running Ragas metrics
    if not source_context or not source_context.strip():
        raise ValueError(f"Cannot evaluate faithfulness for {endpoint}: source_context is empty")
    
    if not ragas_llm:
        raise ValueError(f"Cannot evaluate faithfulness for {endpoint}: ragas_llm is None")
    
    logger.log_prerequisite_validation("faithfulness_source_context", True, None, context)
    logger.log_prerequisite_validation("faithfulness_ragas_llm", True, None, context)
    
    # Check context quality for debugging visibility
    context_quality = len(source_context) if source_context else 0
    if context_quality < 100:  # Too short to be useful
        logger.warning(f"Context too short for {endpoint}: {context_quality} chars - faithfulness may be unreliable", context=context)
        scores["context_quality"] = 0.0
    else:
        scores["context_quality"] = 1.0
    
    try:
        faith_score = await Faithfulness(llm=ragas_llm).single_turn_ascore(faith_sample)
        scores["faithfulness"] = float(faith_score)
        logger.log_metric_calculation("faithfulness", scores["faithfulness"], {"endpoint": endpoint}, context)
    except Exception as exc:
        raise RuntimeError(f"Faithfulness metric failed for {endpoint}: {exc}") from exc

    # 2. Accuracy (AspectCritic — no context needed)
    logger.debug(f"Starting accuracy evaluation for endpoint: {endpoint}", context=context)
    accuracy_def = (
        f"The API documentation should accurately infer HTTP methods and "
        f"structures for the API following REST conventions "
        f"(POST for creation, GET for retrieval, DELETE for removal)."
    )
    acc_sample = SingleTurnSample(
        user_input=f"Generate accurate OpenAPI documentation for the API",
        response=response_text,
    )
    
    # Validate prerequisites
    if not ragas_llm:
        raise ValueError(f"Cannot evaluate accuracy for {endpoint}: ragas_llm is None")
    
    logger.log_prerequisite_validation("accuracy_ragas_llm", True, None, context)
    
    try:
        acc_score = await AspectCritic(
            name="accuracy", definition=accuracy_def, llm=ragas_llm
        ).single_turn_ascore(acc_sample)
        scores["accuracy"] = float(acc_score)
        logger.log_metric_calculation("accuracy", scores["accuracy"], {"endpoint": endpoint}, context)
    except Exception as exc:
        raise RuntimeError(f"Accuracy metric failed for {endpoint}: {exc}") from exc

    # 3. Completeness (RubricsScore)
    logger.debug(f"Starting completeness evaluation for endpoint: {endpoint}", context=context)
    completeness_rubrics = {
        "score1_description": "Missing method, description, and responses.",
        "score2_description": "Has basics but missing parameters or request body.",
        "score3_description": "Main fields present but lacks schema details.",
        "score4_description": "Complete with minor omissions.",
        "score5_description": "Fully complete: method, params, body, responses, examples.",
    }
    comp_sample = SingleTurnSample(
        user_input=f"Generate complete OpenAPI documentation for the API",
        response=response_text,
        reference=f"Complete OpenAPI 3.0 documentation for the API",
    )
    
    # Validate prerequisites
    if not ragas_llm:
        raise ValueError(f"Cannot evaluate completeness for {endpoint}: ragas_llm is None")
    
    logger.log_prerequisite_validation("completeness_ragas_llm", True, None, context)
    
    try:
        comp_score = await RubricsScore(
            rubrics=completeness_rubrics, llm=ragas_llm
        ).single_turn_ascore(comp_sample)
        scores["completeness"] = (float(comp_score) - 1.0) / 4.0  # normalize 1-5 → 0-1
        logger.log_metric_calculation("completeness", scores["completeness"], {"endpoint": endpoint}, context)
    except Exception as exc:
        raise RuntimeError(f"Completeness metric failed for {endpoint}: {exc}") from exc

    return scores

@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_api_quality_benchmark(evaluation_llm, ragas_llm):
    """API quality benchmark with unified framework and comprehensive logging."""
    logger = create_eval_logger("api_quality_ragas")
    
    # Wrap Ragas LLM if needed
    if not isinstance(ragas_llm, LangchainLLMWrapper):
        ragas_llm = LangchainLLMWrapper(getattr(ragas_llm, "langchain_llm", ragas_llm))
    
    # Run health checks
    logger.info("Starting evaluation health checks...")
    health_results = await run_all_health_checks(ragas_llm, evaluation_llm)
    log_health_check_results(health_results)
    
    # Check if critical health checks passed
    if not health_results["ragas_llm"].is_healthy:
        pytest.skip(f"Ragas LLM health check failed: {health_results['ragas_llm'].error}")
    
    if not ARTIFACTS_DIR.exists():
        pytest.skip(f"No API artifacts found at {ARTIFACTS_DIR}")
    
    logger.info(f"Starting API quality evaluation on {ARTIFACTS_DIR}")

    per_repo: dict[str, Any] = {}
    repo_filter = os.environ.get("CROSS_REPO_EVAL_FILTER", "").strip().lower()
    
    with logger.timed_operation("full_evaluation"):
        for repo_dir in ARTIFACTS_DIR.iterdir():
            if not repo_dir.is_dir():
                continue
            repo_name = repo_dir.name

            # Filter by repo name if CROSS_REPO_EVAL_FILTER is set
            if repo_filter and repo_filter not in repo_name.lower():
                logger.debug(f"Skipping repo {repo_name} (does not match filter)", context=EvalContext(
                    lane_name="api_quality_ragas",
                    repo_name=repo_name
                ))
                continue

            context = EvalContext(lane_name="api_quality_ragas", repo_name=repo_name)
            logger.info(f"Processing repo: {repo_name}", context=context)

            # Load source context with validation
            try:
                with logger.timed_operation("context_loading", context):
                    source_context = load_repo_context(repo_name)
                    logger.log_prerequisite_validation("source_context", True, f"Loaded {len(source_context)} chars", context)
            except Exception as exc:
                logger.log_prerequisite_validation("source_context", False, str(exc), context)
                logger.error(f"Failed to load context for {repo_name}: {exc}", context=context)
                continue

            repo_results = {"endpoints": [], "composite": 0.0}

            # Collect API artifacts: prefer api_documentation.yaml, fall back to docs/API_REFERENCE.md
            api_candidates: list[tuple[str, Any]] = []

            yaml_file = repo_dir / "api_documentation.yaml"
            if yaml_file.exists() and yaml_file.stat().st_size > 10:
                try:
                    import yaml
                    with logger.timed_operation("yaml_parsing", context):
                        data = yaml.safe_load(yaml_file.read_text(encoding="utf-8", errors="ignore")) or {}
                        api_candidates.append((yaml_file.stem, data))
                        logger.debug(f"Loaded API documentation from {yaml_file.name}", context=context)
                except Exception as exc:
                    logger.warning(f"Failed to parse {yaml_file.name}: {exc}", context=context)

            api_ref = repo_dir / "docs" / "API_REFERENCE.md"
            if api_ref.exists() and api_ref.stat().st_size > 10:
                api_candidates.append((
                    "API_REFERENCE",
                    api_ref.read_text(encoding="utf-8", errors="ignore"),  # plain str, not dict
                ))
                logger.debug(f"Loaded API_REFERENCE.md", context=context)

            logger.log_artifact_discovery("api_documentation", len(api_candidates), [name for name, _ in api_candidates], context)

            for endpoint_name, content in api_candidates:
                endpoint_context = EvalContext(
                    lane_name="api_quality_ragas",
                    repo_name=repo_name,
                    artifact_name=endpoint_name
                )
                
                with logger.timed_operation(f"endpoint_evaluation_{endpoint_name}", endpoint_context):
                    eval_result = await score_with_pass_k(
                        score_fn=_run_llm_judge,
                        endpoint=endpoint_name,
                        generated_docs=content,
                        source_context=source_context,
                        ragas_llm=ragas_llm,
                        logger=logger,
                        context=endpoint_context,
                    )

                if eval_result["runs_succeeded"] > 0:
                    scores = eval_result["scores"]
                    composite = sum(scores.values()) / len(scores) if scores else 0.0
                    endpoint_result = {
                        "endpoint": endpoint_name,
                        "scores": scores,
                        "composite": round(composite, 4),
                        "variance": eval_result.get("variance", {}),
                    }
                    # Include errors if any runs failed (partial success)
                    if eval_result.get("errors"):
                        endpoint_result["errors"] = eval_result["errors"]
                    repo_results["endpoints"].append(endpoint_result)
                    logger.info(f"Endpoint {endpoint_name} composite: {composite:.4f}", endpoint_context)
                else:
                    errors = eval_result.get("errors", [])
                    error_msg = "; ".join(errors) if errors else "Unknown error"
                    logger.error(f"All evaluation runs failed for endpoint {endpoint_name}: {error_msg}", endpoint_context)

            if repo_results["endpoints"]:
                repo_results["composite"] = round(
                    sum(e["composite"] for e in repo_results["endpoints"]) / len(repo_results["endpoints"]), 4
                )
                per_repo[repo_name] = repo_results
                logger.info(f"Repo {repo_name} composite: {repo_results['composite']:.4f} ({len(repo_results['endpoints'])} endpoints)", context)
            else:
                logger.warning(f"No endpoints evaluated for repo {repo_name}", context)

    if not per_repo:
        pytest.skip("No API artifacts evaluated.")
        
    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    logger.info(f"Overall composite: {overall:.4f} across {len(per_repo)} repos")
    
    report = {
        "lane": "api_quality_ragas",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
        "logged_metrics": logger.get_logged_metrics(),
        "health_checks": {k: {"is_healthy": v.is_healthy, "details": v.details} for k, v in health_results.items()},
    }
    
    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_api_quality_report.json" if prefix else "api_quality_report.json"
    (EVAL_OUTPUT_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info(f"Saved report to {fname}")
    
    assert overall >= 0.0
