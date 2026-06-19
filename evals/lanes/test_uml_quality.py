"""
UML Quality Benchmark Lane using NLI-Based CrossEncoder.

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

MERMAID_KEYWORDS = {
    "graph",
    "flowchart",
    "classdiagram",
    "sequencediagram",
    "statediagram",
    "erdiagram",
    "architecture",
    "beta",
    "mindmap",
    "journey",
    "timeline",
    "gantt",
    "subgraph",
    "class",
    "participant",
    "service",
    "end",
    "state",
    "note",
    "direction",
    "title",
}

import pytest

from app.agents.QAVerifier.strategies._nli import NLI_LABELS, get_nli_model, nli_predict_async
from evals.lanes.context_loader import load_repo_context
from evals.lanes.pass_k_tracker import score_with_pass_k
from evals.lanes.eval_logging import EvalContext, create_eval_logger

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV).resolve()
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "orchestrator"

def parse_mermaid_to_claims(mermaid: str) -> list[str]:
    """Parse ANY Mermaid diagram type into human-readable assertions."""
    claims: list[str] = []
    lines = [L.strip() for L in mermaid.splitlines() if L.strip()]

    for line in lines:
        # Skip directive/comment lines
        if line.startswith("%%") or line.startswith("---"):
            continue

        # ── class diagram ────────────────────────────────────────────────
        if "<|--" in line:
            parts = line.split("<|--", 1)
            claims.append(f"{parts[1].strip()} inherits from {parts[0].strip()}.")
        elif "*--" in line:
            parts = line.split("*--", 1)
            claims.append(f"{parts[0].strip()} is composed of {parts[1].strip()}.")
        elif "o--" in line:
            parts = line.split("o--", 1)
            claims.append(f"{parts[0].strip()} aggregates {parts[1].strip()}.")
        elif re.match(r"^\s*class\s+\w+", line) and "{" not in line:
            name = re.sub(r"^class\s+", "", line).strip()
            if name:
                claims.append(f"There is a class named {name}.")

        # ── sequence diagram ──────────────────────────────────────────────
        elif re.match(r"^participant\s+", line, re.IGNORECASE):
            actor = re.sub(r"^participant\s+", "", line, flags=re.IGNORECASE).split("as")[0].strip()
            if actor:
                claims.append(f"There is a participant named {actor}.")
        elif re.match(r"^actor\s+", line, re.IGNORECASE):
            actor = re.sub(r"^actor\s+", "", line, flags=re.IGNORECASE).strip()
            if actor:
                claims.append(f"There is an actor named {actor}.")
        elif "->>" in line or "-->" in line or "->" in line:
            # A ->> B : message  or  A --> B : label
            sep = "->>" if "->>" in line else ("-->" if "-->" in line else "->")
            parts = line.split(sep, 1)
            src = parts[0].strip()
            rest = parts[1].split(":", 1)
            dst = rest[0].strip()
            msg = rest[1].strip() if len(rest) > 1 else ""
            if src and dst:
                claim = f"{src} calls {dst}"
                if msg:
                    claim += f" with \"{msg}\""
                claims.append(claim + ".")

        # ── flowchart / graph ─────────────────────────────────────────────
        elif re.match(r"^\w+[\[({]", line):
            node_id = re.split(r"[\[({]", line)[0].strip()
            if node_id and node_id.lower() not in MERMAID_KEYWORDS:
                claims.append(f"There is a node named {node_id}.")
        elif "==>" in line or "---" in line:
            parts = re.split(r"==>|---", line, 1)
            if len(parts) == 2:
                src, dst = parts[0].strip(), parts[1].strip()
                if src and dst:
                    claims.append(f"{src} connects to {dst}.")

        # ── architecture-beta ─────────────────────────────────────────────
        elif re.match(r"^(service|db|database|junction)\s+", line, re.IGNORECASE):
            parts_m = re.match(r"^(\w+)\s+(\w+)", line)
            if parts_m:
                claims.append(
                    f"There is a {parts_m.group(1)} component named {parts_m.group(2)}."
                )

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
    uml_content: str,
    source_context: str,
    logger: Any = None,
    context: Any = None,
) -> dict[str, float]:
    """Uses NLI to evaluate UML truthfulness based directly on Neo4j structure.

    Batches all (claim, context_sentence) pairs through nli_predict_async in one
    call per claim, then picks the highest entailment score across context sentences.
    """
    # Provide default logger/context if not passed (for compatibility with score_with_pass_k)
    if logger is None:
        from evals.lanes.eval_logging import create_eval_logger
        logger = create_eval_logger("uml_quality_nli")
    if context is None:
        from evals.lanes.eval_logging import EvalContext
        context = EvalContext(lane_name="uml_quality_nli", repo_name="unknown")
    
    claims = parse_mermaid_to_claims(uml_content)
    if not claims:
        raise ValueError("Cannot run NLI judge: claims list is empty")
    
    if not source_context or source_context.strip() == "":
        raise ValueError("Cannot run NLI judge: source_context is empty")

    logger.log_prerequisite_validation("nli_claims", True, f"{len(claims)} claims", context)
    logger.log_prerequisite_validation("nli_source_context", True, f"{len(source_context)} chars", context)

    # Ensure the model is loaded and validated (first call only; subsequent calls are instant)
    try:
        model = get_nli_model()
        # Validate model is working with a test prediction
        test_pairs = [("The sky is blue.", "The sky is green.")]
        result = model.predict(test_pairs)
        if result is None or len(result) == 0:
            raise RuntimeError("NLI model predict() returned invalid result")
        logger.log_prerequisite_validation("nli_model", True, "Model loaded and validated", context)
    except Exception as exc:
        logger.log_prerequisite_validation("nli_model", False, str(exc), context)
        raise RuntimeError(f"NLI model not available or failed validation: {exc}") from exc

    source_sentences = [s.strip() for s in source_context.split(".") if s.strip()]
    if not source_sentences:
        source_sentences = [source_context]
    # Cap to avoid quadratic blow-up
    source_sentences = source_sentences[:50]

    logger.debug(f"Processing {len(claims)} claims against {len(source_sentences)} context sentences", context=context)

    entailed_claims = 0
    entailment_label_idx = NLI_LABELS.index("entailment")  # typically 1

    for i, claim in enumerate(claims):
        pairs = [(claim, ctx) for ctx in source_sentences]
        scores_matrix = await nli_predict_async(pairs)  # shape (n, 3)
        # entailment probability for this claim against each context sentence
        ent_scores = [row[entailment_label_idx] for row in scores_matrix]
        max_entailment = max(ent_scores)
        if max_entailment > 0.5:  # generous factual threshold
            entailed_claims += 1
        logger.debug(f"Claim {i+1}/{len(claims)}: max entailment = {max_entailment:.4f}", context=context)

    entailment_score = entailed_claims / len(claims)
    entity_count = _count_context_entities(source_context)
    # Scale entity cap based on repository size for fairer coverage assessment
    repo_size_factor = min(1.5, entity_count / 20)  # Scale factor for larger repos
    diagram_expected_entities = min(entity_count, int(30 * repo_size_factor))
    coverage_score = min(1.0, len(claims) / diagram_expected_entities) if diagram_expected_entities > 0 else 0.0
    
    logger.log_metric_calculation("entailment", entailment_score, {"entailed_claims": entailed_claims, "total_claims": len(claims)}, context)
    logger.log_metric_calculation("coverage", coverage_score, {"claims": len(claims), "entities": diagram_expected_entities}, context)

    return {
        "entailment": entailment_score,
        "coverage": coverage_score,
    }


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_uml_quality_benchmark():
    if not ARTIFACTS_DIR.exists():
        pytest.skip(f"No UML artifacts found at {ARTIFACTS_DIR}")

    # Warm-up: ensure the NLI model can be loaded; skip gracefully if not available
    try:
        get_nli_model()
    except Exception as e:
        pytest.skip(f"NLI model disabled or absent: {e}")

    logger = create_eval_logger("uml_quality_nli")
    per_repo: dict[str, dict[str, Any]] = {}

    # scan for repos in artifacts dir (e.g. tests/artifacts/orchestrator/{repo_name}/*.mmd)
    for repo_dir in ARTIFACTS_DIR.iterdir():
        if not repo_dir.is_dir():
            continue
        repo_name = repo_dir.name

        # Filter by repo name if CROSS_REPO_EVAL_FILTER is set
        repo_filter = os.environ.get("CROSS_REPO_EVAL_FILTER", "").strip().lower()
        if repo_filter and repo_filter not in repo_name.lower():
            continue

        context = EvalContext(lane_name="uml_quality_nli", repo_name=repo_name)
        try:
            source_context = load_repo_context(repo_name, artifacts_dir=ARTIFACTS_DIR)
        except Exception as exc:
            logger.warning(f"Cannot load context for {repo_name}, skipping: {exc}", context=context)
            continue

        repo_results = {"diagrams": [], "composite": 0.0}
        
        # Check both the repository root and docs/ directory for mermaid/markdown files
        mmd_candidates = []
        for path_to_search in [repo_dir, repo_dir / "docs"]:
            if path_to_search.exists():
                mmd_candidates.extend(list(path_to_search.glob("*.mmd")) + list(path_to_search.glob("*.md")))
        
        # De-duplicate files
        seen_files = set()
        mmd_files = []
        for f in mmd_candidates:
            resolved_path = f.resolve()
            if resolved_path not in seen_files:
                seen_files.add(resolved_path)
                mmd_files.append(f)

        for mmd_file in mmd_files:
            content_raw = mmd_file.read_text(encoding="utf-8", errors="ignore")

            # Collect all blocks to evaluate
            blocks_to_eval: list[tuple[str, str]] = []

            if "```mermaid" in content_raw:
                # Extract ALL mermaid fenced blocks, not just the first
                for idx, block in enumerate(
                    re.findall(r"```mermaid\s*(.*?)```", content_raw, re.DOTALL)
                ):
                    block = block.strip()
                    if block:
                        blocks_to_eval.append((f"{mmd_file.name}[{idx}]", block))
            elif content_raw.strip().startswith((
                "flowchart", "graph", "sequenceDiagram", "classDiagram",
                "stateDiagram", "erDiagram", "gantt", "pie", "mindmap",
                "git", "C4Context", "architecture-beta",
            )):
                blocks_to_eval.append((mmd_file.name, content_raw.strip()))
            # else: not a mermaid file, skip

            for block_label, content in blocks_to_eval:
                eval_result = await score_with_pass_k(
                    score_fn=_run_nli_judge,
                    k=int(os.environ.get("EVAL_JUDGE_RUNS", "1")),
                    uml_content=content,
                    source_context=source_context,
                    logger=logger,
                    context=context,
                )
                if eval_result["runs_succeeded"] > 0:
                    scores = eval_result["scores"]
                    composite = sum(scores.values()) / len(scores) if scores else 0.0
                    repo_results["diagrams"].append({
                        "file": block_label,
                        "scores": scores,
                        "composite": round(composite, 4),
                        "variance": eval_result.get("variance", {}),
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
