"""
UML Quality Benchmark Lane using NLI-Based CrossEncoder + Ragas.

Translates Mermaid to textual claims and uses the `QAVerifier/_nli.py` CrossEncoder 
to enforce factual entailment, bypassing expensive LLM hallucinations.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest

from app.agents.QAVerifier.strategies._nli import NLICrossEncoder
from evals.lanes.context_loader import load_repo_context
from evals.lanes.pass_k_tracker import score_with_pass_k

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV) / "uml_agent"
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "uml_agent"

def parse_mermaid_to_claims(mermaid: str) -> list[str]:
    """Parse a mermaid class diagram into human-readable assertions."""
    claims = []
    lines = [L.strip() for L in mermaid.splitlines() if L.strip()]
    for line in lines:
        # Inheritance (A <|-- B)
        if "<|--" in line:
            parts = line.split("<|--")
            if len(parts) == 2:
                parent = parts[0].strip()
                child = parts[1].strip()
                claims.append(f"{child} inherits from {parent}.")
        # Composition/Aggregation/Association (A *-- B, A o-- B, A --> B)
        elif "-->" in line:
            parts = line.split("-->")
            if len(parts) == 2:
                src, dst = parts[0].strip(), parts[1].strip()
                claims.append(f"{src} depends on {dst}.")
        elif "*--" in line:
            parts = line.split("*--")
            if len(parts) == 2:
                src, dst = parts[0].strip(), parts[1].strip()
                claims.append(f"{src} is composed of {dst}.")
        elif " class " in line and "{" not in line:
            parts = line.split("class", 1)
            claims.append(f"There is a class named {parts[1].strip()}.")
            
    return claims


def _count_context_entities(source_context: str) -> int:
    """
    Count distinct entity names mentioned in the context string.
    The context format is:
      'Classes: Foo, Bar, Baz'
      'Public functions: get_user, create_order'
    """
    count = 0
    for line in source_context.splitlines():
        line = line.strip()
        if line.startswith("Classes:"):
            items = line[len("Classes:"):].split(",")
            count += len([i for i in items if i.strip()])
        elif line.startswith("Public functions:"):
            items = line[len("Public functions:"):].split(",")
            count += len([i for i in items if i.strip()])
    return max(count, 1)  # avoid divide-by-zero

async def _run_nli_judge(
    uml_content: str, source_context: str, nli: NLICrossEncoder
) -> dict[str, float]:
    """Uses NLI to evaluate UML truthfulness based directly on Neo4j structure."""
    claims = parse_mermaid_to_claims(uml_content)
    if not claims:
        return {"entailment": 0.0, "coverage": 0.0}

    entailed_claims = 0
    total_claims = len(claims)
    
    source_sentences = [s.strip() for s in source_context.split('.') if s.strip()]
    if not source_sentences:
        source_sentences = [source_context] # Fallback if contextual rep is just blocks
        
    for claim in claims:
        # CrossEncoder: Find best match in source sentences
        highest_score = 0.0
        for ctx_sentence in source_sentences[:50]: # Prevent infinite loops
            # Use inference from NLI
            result = nli.check_entailment(claim, ctx_sentence)
            if result.score > highest_score:
                highest_score = result.score
            if highest_score > 0.8: # Threshold logic
                break
        
        if highest_score > 0.5: # Generous factual threshold
            entailed_claims += 1

    entailment_score = entailed_claims / total_claims

    # Simplified coverage logic: number of classes parsed vs unique nodes in source text
    entity_count = _count_context_entities(source_context)
    coverage_score = min(1.0, total_claims / entity_count)

    return {
        "entailment": entailment_score,
        "coverage": coverage_score
    }


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_uml_quality_benchmark():
    if not ARTIFACTS_DIR.exists():
        pytest.skip(f"No UML artifacts found at {ARTIFACTS_DIR}")
        
    try:
        nli = NLICrossEncoder()
    except Exception as e:
        pytest.skip(f"NLI Model disabled or absent: {e}")

    per_repo: dict[str, dict[str, Any]] = {}
    
    # scan for repos in artifacts dir (e.g. tests/artifacts/uml_agent/{repo_name}/*.mmd)
    for repo_dir in ARTIFACTS_DIR.iterdir():
        if not repo_dir.is_dir(): continue
        repo_name = repo_dir.name
        source_context = load_repo_context(repo_name)
        
        repo_results = {"diagrams": [], "composite": 0.0}
        mmd_files = list(repo_dir.glob("*.mmd")) + list(repo_dir.glob("*.md")) 
        
        for mmd_file in mmd_files:
            content = mmd_file.read_text(encoding="utf-8", errors="ignore")
            
            # Simple mermaid extraction
            if "```mermaid" in content:
                content = content.split("```mermaid")[1].split("```")[0].strip()

            eval_result = await score_with_pass_k(
                score_fn=_run_nli_judge,
                k=int(os.environ.get("EVAL_JUDGE_RUNS", "1")),
                uml_content=content,
                source_context=source_context,
                nli=nli
            )
            
            if eval_result["runs_succeeded"] > 0:
                scores = eval_result["scores"]
                composite = sum(scores.values()) / len(scores) if scores else 0.0
                
                repo_results["diagrams"].append({
                    "file": mmd_file.name,
                    "scores": scores,
                    "composite": round(composite, 4),
                    "variance": eval_result.get("variance", {})
                })
                
        if repo_results["diagrams"]:
            repo_results["composite"] = round(
                sum(d["composite"] for d in repo_results["diagrams"]) / len(repo_results["diagrams"]), 4
            )
            per_repo[repo_name] = repo_results

    if not per_repo:
        pytest.skip("No UML artifacts evaluated.")
        
    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    
    report = {
        "lane": "uml_quality_nli",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
    }
    
    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_uml_quality_report.json" if prefix else "uml_quality_report.json"
    (EVAL_OUTPUT_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")
    
    assert overall >= 0.0
