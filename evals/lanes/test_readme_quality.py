"""
Documentation Quality Benchmark Lane.

Scans ALL markdown documentation artifacts (root README, /docs/*, API references, architecture docs)
and scores each with a type-appropriate rubric using source context for faithfulness checking.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import HumanMessage

from evals.lanes.doc_classifier import classify_doc, DocType
from evals.lanes.doc_rubrics import RUBRICS, COMPOSITE_WEIGHTS
from evals.lanes.context_loader import load_repo_context
from evals.lanes.pass_k_tracker import score_with_pass_k

EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV)
    DOC_GLOB = "**/*.md"
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts"
    DOC_GLOB = "orchestrator/**/*.md"

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
MAX_CONTENT_CHARS = 5000


def _build_judge_prompt(
    doc_type: str,
    content: str,
    source_context: str,
    rubric: dict[str, dict[str, str]],
) -> str:
    rubric_text = "\n\n".join(
        f"{dim}:\n" + "\n".join(f"  {score}: {desc}" for score, desc in scores.items())
        for dim, scores in rubric.items()
    )
    dims_json = "{" + ", ".join(f'"{d}": <0.0-1.0>' for d in rubric) + "}"
    
    return f"""You are evaluating an automatically generated {doc_type.replace("_", " ")} document.

SOURCE CONTEXT (what the repository actually contains):
{source_context}

GENERATED DOCUMENT (first {MAX_CONTENT_CHARS} chars):
{content[:MAX_CONTENT_CHARS]}

Score the document on each dimension using the rubric below.
The SOURCE CONTEXT is authoritative — use it to judge source_faithfulness dimensions.

RUBRIC:
{rubric_text}

Return ONLY valid JSON with no extra text:
{dims_json}"""


import logging
log = logging.getLogger(__name__)

async def _run_llm_judge(
    judge: Any,
    prompt: str,
    rubric: dict[str, dict[str, str]],
) -> dict[str, float]:
    """Invoke the judge LLM and safely parse JSON response."""
    try:
        response = await judge.ainvoke([HumanMessage(content=prompt)])
        text = re.sub(
            r"```(?:json)?|```", "", getattr(response, "content", "") or ""
        ).strip()
        parsed = json.loads(text)
        return {dim: float(parsed.get(dim, 0.0)) for dim in rubric}
    except json.JSONDecodeError as exc:
        log.warning("Judge returned malformed JSON: %s … (%s)", text[:80], exc)
        return {dim: 0.0 for dim in rubric}
    except Exception as exc:
        log.warning("Judge invocation failed: %s", exc)
        return {dim: 0.0 for dim in rubric}


async def _score_document(
    llm: Any,
    path: Path,
    content: str,
    source_context: str,
) -> dict[str, Any]:
    doc_type = await classify_doc(path, content, llm=llm)
    rubric = RUBRICS.get(doc_type.value, RUBRICS[DocType.UNKNOWN.value])
    weights = COMPOSITE_WEIGHTS.get(doc_type.value, COMPOSITE_WEIGHTS[DocType.UNKNOWN.value])
    
    prompt = _build_judge_prompt(doc_type.value, content, source_context, rubric)
    
    # Use the pass_k_tracker
    eval_result = await score_with_pass_k(
        score_fn=_run_llm_judge,
        judge=llm,
        prompt=prompt,
        rubric=rubric
    )
    
    if eval_result.get("runs_succeeded", 0) == 0:
        return {"error": "judge_failed", "doc_type": doc_type.value, "composite": 0.0}
    
    final_scores = eval_result["scores"]
    composite = sum(weights.get(d, 0.0) * s for d, s in final_scores.items())
    
    return {
        **final_scores,
        "composite": round(composite, 4),
        "doc_type": doc_type.value,
        "source": str(path),
        "variance": eval_result.get("variance", {})
    }


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_docs_quality_benchmark(evaluation_llm):
    judge = getattr(evaluation_llm, "langchain_llm", evaluation_llm)
    doc_paths = [
        p for p in ARTIFACTS_DIR.glob(DOC_GLOB)
        if p.suffix.lower() in (".md", ".rst", ".txt")
        and not any(part.startswith(".") for part in p.parts)  # filter hidden dirs
        and p.name not in ("requirements.txt", "requirements-tests.txt")
        and p.stat().st_size > 50  # skip empty files without reading
    ]
    
    if not doc_paths:
        pytest.skip(f"No markdown artifacts found at {ARTIFACTS_DIR}/{DOC_GLOB}")
    
    per_repo: dict[str, dict[str, Any]] = {}
    
    for doc_path in doc_paths:
        content = doc_path.read_text(encoding="utf-8", errors="ignore").strip()
        if len(content) < 50:
            continue
        
        try:
            rel = doc_path.relative_to(ARTIFACTS_DIR)
            repo_name = rel.parts[1] if rel.parts[0] == "orchestrator" else rel.parts[0]
        except Exception:
            repo_name = doc_path.parent.name
            
        source_context = load_repo_context(repo_name)
        doc_result = await _score_document(judge, doc_path, content, source_context)
        
        if repo_name not in per_repo:
            per_repo[repo_name] = {"docs": [], "composite": 0.0}
        per_repo[repo_name]["docs"].append(doc_result)
    
    assert per_repo, "No documentation evaluated."
    
    for repo_name, data in per_repo.items():
        docs = data["docs"]
        data["composite"] = round(sum(d.get("composite", 0.0) for d in docs) / len(docs), 4)
        data["doc_count"] = len(docs)
        data["by_type"] = {}
        for d in docs:
            t = d.get("doc_type", "unknown")
            data["by_type"].setdefault(t, []).append(d.get("composite", 0.0))
    
    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    report = {
        "lane": "docs_quality_ragas",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
    }
    
    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_docs_quality_report.json" if prefix else "docs_quality_report.json"
    (EVAL_OUTPUT_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")
    
    assert overall >= 0.0
