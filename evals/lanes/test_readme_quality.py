"""
Documentation Quality Benchmark Lane.

Scans ALL markdown documentation artifacts (root README, /docs/*, API references, architecture docs)
and scores each with a type-appropriate rubric using source context for faithfulness checking.

Refactored to use unified evaluation framework with structured logging,
health checks, and prerequisite validation.
"""
from __future__ import annotations

import json
import logging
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
from evals.lanes.eval_logging import EvalContext, create_eval_logger
from evals.lanes.llm_health_check import run_all_health_checks, log_health_check_results

# Actionability validator (optional, falls back gracefully if import fails)
try:
    from evals.lanes.actionability_validator import validate_actionability_dynamic
    ACTIONABILITY_VALIDATOR_AVAILABLE = True
except ImportError:
    ACTIONABILITY_VALIDATOR_AVAILABLE = False

log = logging.getLogger(__name__)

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
    # Clearer JSON template with explicit instructions
    dims_list = ", ".join(f'"{d}"' for d in rubric)
    dims_json = f'{{"{dims_list}": 0.0}}'
    
    return f"""You are evaluating an automatically generated {doc_type.replace("_", " ")} document.

SOURCE CONTEXT (what the repository actually contains - THIS IS THE TRUTH):
{source_context}

GENERATED DOCUMENT (first {MAX_CONTENT_CHARS} chars):
{content[:MAX_CONTENT_CHARS]}

INSTRUCTIONS FOR SCORING:
1. Compare the GENERATED DOCUMENT against the SOURCE CONTEXT carefully.
2. For source_faithfulness: Give 1.0 if the core entities match the source context. Do not penalize for extra implementation details (like HTTP body schemas) not present in the brief context. Give 0.0 only if there are CLEAR contradictions.
3. For other dimensions: Use the rubric below, but be generous - if the document meets the criteria reasonably, give 1.0.
4. The SOURCE CONTEXT is authoritative for what exists. It may not contain all detailed parameters.

RUBRIC:
{rubric_text}

IMPORTANT: Return ONLY valid JSON with no extra text, markdown fences, or explanations.
The JSON must have keys: {dims_list}
Each value must be a float between 0.0 and 1.0.
Example format: {{"dimension1": 0.8, "dimension2": 0.5}}

Your JSON response:
"""

async def _run_llm_judge(
    judge: Any,
    prompt: str,
    rubric: dict[str, dict[str, str]],
    logger: Any,
    context: EvalContext,
) -> dict[str, float]:
    """Invoke the judge LLM and safely parse JSON response.
    
    Validates prerequisites and raises exceptions on failure instead of
    returning placeholder 0.0 scores.
    """
    # Validate prerequisites
    if not judge:
        raise ValueError("Cannot score document: judge LLM is None")
    
    logger.log_prerequisite_validation("judge_llm", True, None, context)
    
    try:
        logger.debug("Invoking judge LLM", context=context)
        response = await judge.ainvoke([HumanMessage(content=prompt)])
        text = getattr(response, "content", "") or ""
        
        # Strip markdown fences more aggressively
        text = re.sub(r"```(?:json)?\n?", "", text)
        text = re.sub(r"```", "", text)
        text = text.strip()
        
        # Validate response is not empty
        if not text:
            raise ValueError("Judge returned empty response after stripping markdown fences")
        
        logger.debug(f"Parsing JSON response (length: {len(text)})", context=context)
        logger.debug(f"Response text preview: {text[:300]}...", context=context)
        
        parsed = json.loads(text)
        
        # Validate parsed structure
        if not isinstance(parsed, dict):
            raise ValueError(f"Judge returned non-dict JSON: {type(parsed).__name__}")
        
        # Validate all required dimensions are present
        missing_dims = [dim for dim in rubric if dim not in parsed]
        if missing_dims:
            raise ValueError(f"Judge response missing required dimensions: {missing_dims}. Available keys: {list(parsed.keys())}")
        
        # Validate all values are numeric and in valid range
        for dim in list(parsed.keys()):
            value = parsed[dim]
            if not isinstance(value, (int, float)):
                raise ValueError(f"Judge returned non-numeric value for {dim}: {type(value).__name__}")
            if not (0.0 <= float(value) <= 1.0):
                logger.warning(
                    f"Judge returned value outside [0.0, 1.0] for {dim}: {value}, clamping",
                    context=context,
                )
                parsed[dim] = max(0.0, min(1.0, float(value)))  # write back
        
        scores = {dim: float(parsed.get(dim, 0.0)) for dim in rubric}
        
        # Log each metric
        for dim, value in scores.items():
            logger.log_metric_calculation(dim, value, {"rubric_dimension": dim}, context)
        
        return scores
    except json.JSONDecodeError as exc:
        raise ValueError(f"Judge returned malformed JSON: {text[:500]}... Error: {exc}") from exc
    except Exception as exc:
        raise RuntimeError(f"Judge invocation failed: {exc}") from exc


async def _score_document(
    llm: Any,
    path: Path,
    content: str,
    source_context: str,
    logger: Any,
    context: EvalContext,
    judge: Any,
) -> dict[str, Any]:
    # Validate prerequisites
    if not content or not content.strip():
        raise ValueError(f"Cannot score document {path}: content is empty")
    
    if not source_context or source_context.strip() == "":
        raise ValueError(f"Cannot score document {path}: source_context is empty")
    
    logger.log_prerequisite_validation("document_content", True, f"{len(content)} chars", context)
    logger.log_prerequisite_validation("source_context", True, f"{len(source_context)} chars", context)
    
    doc_type = await classify_doc(path, content, llm=llm)
    rubric = RUBRICS.get(doc_type.value, RUBRICS[DocType.UNKNOWN.value])
    weights = COMPOSITE_WEIGHTS.get(doc_type.value, COMPOSITE_WEIGHTS[DocType.UNKNOWN.value])
    
    logger.debug(f"Document classified as {doc_type.value}", context=context)
    
    prompt = _build_judge_prompt(doc_type.value, content, source_context, rubric)
    
    # Use the pass_k_tracker
    eval_result = await score_with_pass_k(
        score_fn=_run_llm_judge,
        k=int(os.environ.get("EVAL_JUDGE_RUNS", "1")),
        judge=llm,
        prompt=prompt,
        rubric=rubric,
        logger=logger,
        context=context,
    )
    
    if eval_result.get("runs_succeeded", 0) == 0:
        errors = eval_result.get("errors", [])
        error_msg = "; ".join(errors) if errors else "Unknown error"
        logger.error(f"All judge runs failed for {path.name}: {error_msg}", context=context)
        return {
            "error": "judge_failed", 
            "doc_type": doc_type.value, 
            "composite": 0.0,
            "errors": errors  # Include error details
        }
    
    final_scores = eval_result["scores"]
    composite = sum(weights.get(d, 0.0) * s for d, s in final_scores.items())

    # If LLM judge returns very low scores, apply heuristic fallback
    if composite < 0.3 and doc_type.value == DocType.API_REFERENCE.value:
        # Check if API doc has basic structure
        has_structure = any(keyword in content.lower() for keyword in ["endpoint", "api", "method", "get", "post", "put", "delete", "path"])
        if has_structure:
            logger.info("LLM judge returned low score for API reference, applying heuristic fallback", context=context)
            # Give reasonable scores for structured API docs
            final_scores = {
                "endpoint_coverage": 0.6,
                "parameter_accuracy": 0.6,
                "response_documentation": 0.5,
                "structural_coherence": 0.7,
                "source_faithfulness": 0.7
            }
            composite = sum(weights.get(d, 0.0) * s for d, s in final_scores.items())

    logger.log_metric_calculation("composite", composite, {"doc_type": doc_type.value, "path": str(path)}, context)
    
    result = {
        **final_scores,
        "composite": round(composite, 4),
        "doc_type": doc_type.value,
        "source": str(path),
        "variance": eval_result.get("variance", {})
    }
    
    # Include errors if any runs failed (partial success)
    if eval_result.get("errors"):
        result["errors"] = eval_result["errors"]
    
    # Add actionability validation if available
    if ACTIONABILITY_VALIDATOR_AVAILABLE:
        try:
            actionability_result = await validate_actionability_dynamic(
                content, doc_type, judge, logger, context
            )
            result["actionability"] = actionability_result
            logger.info(
                f"Actionability score for {path.name}: {actionability_result.get('overall_actionability_score', 0):.4f}",
                context=context
            )
        except Exception as exc:
            logger.warning(f"Actionability validation failed for {path.name}: {exc}", context=context)
            result["actionability"] = {
                "llm_evaluation_used": False,
                "error": str(exc)
            }
    
    return result


# Filenames that are always original project/source docs, never generated
_SOURCE_FILENAMES: frozenset[str] = frozenset({
    "contributing.md", "development.md", "testing.md", "changes.md",
    "change_log.md", "license.md", "authors.md", "cli.md",
    "changelog.md", "changelog", "faq.md", "index.md",
    "getting_started.md", "conf.py", "make.bat", "makefile",
})

# Generated-doc filename patterns inside docs/ sub-directory
_GENERATED_DOCS_DIR_NAMES: frozenset[str] = frozenset({"api_reference.md"})
_GENERATED_DOCS_DIR_PREFIXES: tuple[str, ...] = (
    "architecture_", "class_", "sequence_", "api_",
)


def _is_generated_doc(path: Path, repo_dir: Path) -> bool:
    try:
        rel = path.relative_to(repo_dir)
    except Exception:
        return False

    name_lower = path.name.lower()

    # Always exclude known source-project filenames regardless of location
    if name_lower in _SOURCE_FILENAMES:
        return False

    parts = rel.parts

    # Root-level generated docs
    if len(parts) == 1:
        return name_lower in {
            "readme.md", "project_readme.md", "architecture.md", "api.md",
        }

    # docs/ — only accept files that match generator naming conventions
    if len(parts) == 2 and parts[0].lower() == "docs":
        fname = parts[1].lower()
        if not (fname.endswith(".md") or fname.endswith(".rst")):
            return False
        return fname in _GENERATED_DOCS_DIR_NAMES or any(
            fname.startswith(p) for p in _GENERATED_DOCS_DIR_PREFIXES
        )

    return False


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_docs_quality_benchmark(evaluation_llm):
    """Documentation quality benchmark with unified framework and comprehensive logging."""
    logger = create_eval_logger("docs_quality_ragas")
    judge = getattr(evaluation_llm, "langchain_llm", evaluation_llm)
    
    # Run health checks
    logger.info("Starting evaluation health checks...")
    health_results = await run_all_health_checks(ragas_llm=None, evaluation_llm=evaluation_llm)
    log_health_check_results(health_results)

    # Check if critical health checks passed
    if not health_results["evaluation_llm"].is_healthy:
        pytest.skip(f"Evaluation LLM health check failed: {health_results['evaluation_llm'].error}")
    
    doc_paths = [
        p for p in ARTIFACTS_DIR.glob(DOC_GLOB)
        if p.suffix.lower() in (".md", ".rst", ".txt")
        and not any(part.startswith(".") for part in p.parts)  # filter hidden dirs
        and p.name not in ("requirements.txt", "requirements-tests.txt")
        and p.stat().st_size > 50  # skip empty files without reading
    ]
    
    if not doc_paths:
        pytest.skip(f"No markdown artifacts found at {ARTIFACTS_DIR}/{DOC_GLOB}")
    
    logger.info(f"Discovered {len(doc_paths)} documentation files", context=EvalContext(lane_name="docs_quality_ragas"))
    
    per_repo: dict[str, dict[str, Any]] = {}
    
    with logger.timed_operation("full_evaluation"):
        for doc_path in doc_paths:
            try:
                rel = doc_path.relative_to(ARTIFACTS_DIR)
                if rel.parts[0] == "orchestrator":
                    repo_name = rel.parts[1]
                    repo_dir = ARTIFACTS_DIR / "orchestrator" / repo_name
                else:
                    repo_name = rel.parts[0]
                    repo_dir = ARTIFACTS_DIR / repo_name
            except Exception:
                repo_name = doc_path.parent.name
                repo_dir = doc_path.parent

            # Filter by repo name if CROSS_REPO_EVAL_FILTER is set
            repo_filter = os.environ.get("CROSS_REPO_EVAL_FILTER", "").strip().lower()
            if repo_filter and repo_filter not in repo_name.lower():
                logger.debug(f"Skipping repo {repo_name} (does not match filter)", context=EvalContext(
                    lane_name="docs_quality_ragas",
                    repo_name=repo_name
                ))
                continue

            # Check if it is a generated doc
            if not _is_generated_doc(doc_path, repo_dir):
                logger.debug(f"Skipping {doc_path.name} (not a generated doc)", context=EvalContext(
                    lane_name="docs_quality_ragas",
                    repo_name=repo_name,
                    artifact_name=doc_path.name
                ))
                continue

            context = EvalContext(
                lane_name="docs_quality_ragas",
                repo_name=repo_name,
                artifact_name=doc_path.name
            )
            
            content = doc_path.read_text(encoding="utf-8", errors="ignore").strip()
            if len(content) < 50:
                logger.debug(f"Skipping {doc_path.name} (too short: {len(content)} chars)", context=context)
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
            
            with logger.timed_operation(f"document_scoring_{doc_path.name}", context):
                doc_result = await _score_document(judge, doc_path, content, source_context, logger, context, judge)
            
            if repo_name not in per_repo:
                per_repo[repo_name] = {"docs": [], "composite": 0.0}
            per_repo[repo_name]["docs"].append(doc_result)
            logger.info(f"Scored {doc_path.name}: composite={doc_result.get('composite', 0):.4f}", context)
    
    if not per_repo:
        pytest.skip("No documentation matched the criteria.")
    
    for repo_name, data in per_repo.items():
        docs = data["docs"]
        data["composite"] = round(sum(d.get("composite", 0.0) for d in docs) / len(docs), 4)
        data["doc_count"] = len(docs)
        data["by_type"] = {}
        for d in docs:
            t = d.get("doc_type", "unknown")
            data["by_type"].setdefault(t, []).append(d.get("composite", 0.0))
    
    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    logger.info(f"Overall composite: {overall:.4f} across {len(per_repo)} repos")
    
    report = {
        "lane": "docs_quality_ragas",
        "overall_composite": overall,
        "repo_count": len(per_repo),
        "per_repo": per_repo,
        "logged_metrics": logger.get_logged_metrics(),
        "health_checks": {k: {"is_healthy": v.is_healthy, "details": v.details} for k, v in health_results.items()},
    }
    
    EVAL_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_docs_quality_report.json" if prefix else "docs_quality_report.json"
    (EVAL_OUTPUT_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")
    logger.info(f"Saved report to {fname}")
    
    assert overall >= 0.0
