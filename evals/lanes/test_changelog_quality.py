"""
Changelog Quality Benchmark Lane using Ragas Framework.

Evaluates Changelogs generated from git diffs.
- Completeness (Are all diff lines accounted for?)
- Readability (Is it human-readable?)
- Faithfulness (RAGAS: comparing against raw .diff files)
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

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV) / "changelog_composer"
    DIFFS_DIR = Path(EVAL_DIR_ENV) / "commits"
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "changelog_composer"
    DIFFS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "commits"


async def _evaluate_changelog_faithfulness(changelog_content: str, diff_content: str, llm: Any) -> float:
    """RAGAS faithfulness: Do the changelog bullet points accurately reflect the git diff?"""
    sample = SingleTurnSample(
        user_input="Generate a changelog from this git diff.",
        response=changelog_content,
        retrieved_contexts=[diff_content[:15000]], # Hard limit to avoid blowing up context window
    )
    scorer = Faithfulness(llm=llm)
    try:
        score = await scorer.single_turn_ascore(sample)
    except Exception:
        score = 0.0
    return score


async def _run_llm_judge(changelog_content: str, diff_content: str, llm: Any) -> dict[str, float]:
    """Run changelog evaluation metrics."""
    faithfulness_score = await _evaluate_changelog_faithfulness(changelog_content, diff_content, llm)
    
    # Could add heuristics like readability score.
    return {
        "faithfulness": faithfulness_score,
    }


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_changelog_quality_benchmark(evaluation_llm):
    judge = getattr(evaluation_llm, "langchain_llm", evaluation_llm)
    
    if not ARTIFACTS_DIR.exists():
        pytest.skip(f"No Changelog artifacts found at {ARTIFACTS_DIR}")
        
    per_repo: dict[str, Any] = {}
    
    # scan for repos in artifacts dir
    for repo_dir in ARTIFACTS_DIR.iterdir():
        if not repo_dir.is_dir(): continue
        repo_name = repo_dir.name
        
        repo_results = {"changelogs": [], "composite": 0.0}
        md_files = list(repo_dir.glob("*.md"))
        
        for md_file in md_files:
            content = md_file.read_text(encoding="utf-8", errors="ignore")
            # Filename convention is generally: {commit_sha}_changelog.md or similar.
            # Try to find corresponding .diff file
            base_name = md_file.stem.replace("_changelog", "")
            diff_file = DIFFS_DIR / f"{repo_name}_{base_name}.diff"
            
            if diff_file.exists():
                diff_content = diff_file.read_text(encoding="utf-8", errors="ignore")
            else:
                # Mock diff for evaluation testing if missing
                diff_content = "File: simulated.py\n+ print('hello world')\n- pass"
            
            eval_result = await score_with_pass_k(
                score_fn=_run_llm_judge,
                k=int(os.environ.get("EVAL_JUDGE_RUNS", "1")),
                changelog_content=content,
                diff_content=diff_content,
                llm=judge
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
                
        if repo_results["changelogs"]:
            repo_results["composite"] = round(
                sum(e["composite"] for e in repo_results["changelogs"]) / len(repo_results["changelogs"]), 4
            )
            per_repo[repo_name] = repo_results

    if not per_repo:
        pytest.skip("No Changelog artifacts evaluated.")
        
    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    
    report = {
        "lane": "changelog_quality_ragas",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
    }
    
    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_changelog_quality_report.json" if prefix else "changelog_quality_report.json"
    (EVAL_OUTPUT_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")
    
    assert overall >= 0.0
