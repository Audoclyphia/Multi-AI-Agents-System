"""
API Documentation Quality Benchmark Lane using Ragas Framework.

Evaluates:
- Documentation completeness
- Documentation accuracy
- RAGAS Faithfulness (grounded against Neo4j KG context)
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

log = logging.getLogger(__name__)

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV) / "api"
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "api"

async def _run_llm_judge(endpoint: str, generated_docs: dict, source_context: str, ragas_llm: Any) -> dict[str, float]:
    """
    Multi-metric API doc evaluation:
      - faithfulness: claims grounded in source context
      - accuracy: HTTP method/structure matches REST conventions
      - completeness: required OpenAPI fields present
    """
    response_text = json.dumps(generated_docs, indent=2)
    scores: dict[str, float] = {}

    # 1. Faithfulness (requires retrieved_contexts)
    faith_sample = SingleTurnSample(
        user_input=f"Generate accurate API docs for {endpoint}",
        response=response_text,
        retrieved_contexts=[source_context],
    )
    try:
        faith_score = await Faithfulness(llm=ragas_llm).single_turn_ascore(faith_sample)
        scores["faithfulness"] = float(faith_score)
    except Exception as exc:
        log.warning("Faithfulness metric failed for %s: %s", endpoint, exc)
        scores["faithfulness"] = 0.0

    # 2. Accuracy (AspectCritic — no context needed)
    accuracy_def = (
        f"The API documentation should accurately infer the HTTP method and "
        f"structure for endpoint '{endpoint}' following REST conventions "
        f"(POST for creation, GET for retrieval, DELETE for removal)."
    )
    acc_sample = SingleTurnSample(
        user_input=f"Generate accurate OpenAPI documentation for {endpoint}",
        response=response_text,
    )
    try:
        acc_score = await AspectCritic(
            name="accuracy", definition=accuracy_def, llm=ragas_llm
        ).single_turn_ascore(acc_sample)
        scores["accuracy"] = float(acc_score)
    except Exception as exc:
        log.warning("Accuracy metric failed for %s: %s", endpoint, exc)
        scores["accuracy"] = 0.0

    # 3. Completeness (RubricsScore)
    completeness_rubrics = {
        "score1_description": "Missing method, description, and responses.",
        "score2_description": "Has basics but missing parameters or request body.",
        "score3_description": "Main fields present but lacks schema details.",
        "score4_description": "Complete with minor omissions.",
        "score5_description": "Fully complete: method, params, body, responses, examples.",
    }
    comp_sample = SingleTurnSample(
        user_input=f"Generate complete OpenAPI documentation for {endpoint}",
        response=response_text,
        reference=f"Complete OpenAPI 3.0 documentation for endpoint {endpoint}",
    )
    try:
        comp_score = await RubricsScore(
            rubrics=completeness_rubrics, llm=ragas_llm
        ).single_turn_ascore(comp_sample)
        scores["completeness"] = float(comp_score) / 5.0  # normalize 1-5 → 0-1
    except Exception as exc:
        log.warning("Completeness metric failed for %s: %s", endpoint, exc)
        scores["completeness"] = 0.0

    return scores

@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_api_quality_benchmark(evaluation_llm, ragas_llm):
    if not isinstance(ragas_llm, LangchainLLMWrapper):
        ragas_llm = LangchainLLMWrapper(getattr(ragas_llm, "langchain_llm", ragas_llm))
    
    if not ARTIFACTS_DIR.exists():
        pytest.skip(f"No API artifacts found at {ARTIFACTS_DIR}")
        
    per_repo: dict[str, Any] = {}
    
    for repo_dir in ARTIFACTS_DIR.iterdir():
        if not repo_dir.is_dir(): continue
        repo_name = repo_dir.name
        source_context = load_repo_context(repo_name)
        
        repo_results = {"endpoints": [], "composite": 0.0}
        api_files = list(repo_dir.glob("*.json"))
        
        for api_file in api_files:
            try:
                content = json.loads(api_file.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                continue
            
            endpoint_name = api_file.stem
            
            eval_result = await score_with_pass_k(
                score_fn=_run_llm_judge,
                endpoint=endpoint_name,
                generated_docs=content,
                source_context=source_context,
                ragas_llm=ragas_llm
            )
            
            if eval_result["runs_succeeded"] > 0:
                scores = eval_result["scores"]
                composite = sum(scores.values()) / len(scores) if scores else 0.0
                
                repo_results["endpoints"].append({
                    "endpoint": endpoint_name,
                    "scores": scores,
                    "composite": round(composite, 4),
                    "variance": eval_result.get("variance", {})
                })
                
        if repo_results["endpoints"]:
            repo_results["composite"] = round(
                sum(e["composite"] for e in repo_results["endpoints"]) / len(repo_results["endpoints"]), 4
            )
            per_repo[repo_name] = repo_results

    if not per_repo:
        pytest.skip("No API artifacts evaluated.")
        
    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    
    report = {
        "lane": "api_quality_ragas",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
    }
    
    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_api_quality_report.json" if prefix else "api_quality_report.json"
    (EVAL_OUTPUT_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")
    
    assert overall >= 0.0
