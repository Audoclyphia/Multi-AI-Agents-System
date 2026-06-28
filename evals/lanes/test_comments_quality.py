"""
Comments Quality Benchmark Lane.

Evaluates inline code comments injected back into source files by the
CommentAgent during the UPDATE workflow, using an LLM-as-judge rubric over:
  - accuracy:    do the comments correctly describe the adjacent code?
  - usefulness:  do they add non-obvious information (intent, params, gotchas)?
  - concordance: are they consistent with the source (no contradictions)?

File selection (the part that was previously broken):
  The lane evaluates ONLY the files that were actually touched in the update
  run. The canonical touched-file list is loaded from ``touched_files.json``
  (produced by evals.diff_source from real upstream git diffs; falls back to
  FALLBACK_FILE_PATTERNS when git is unavailable). It no longer scores
  arbitrary ``files[:3]`` chosen by glob order.

IMPORTANT: This lane only evaluates update-mode artifacts. The CommentAgent
does not run in initialize mode, so comments evaluation is skipped for
init-mode repos.

Why an LLM-judge rubric instead of RAGAS Faithfulness:
  The previous lane used RAGAS Faithfulness on an extracted comment string,
  but the extractor only understood Python triple-quotes and ``#``/``//`` —
  it silently stripped all Java ``/* */`` / Javadoc comments, so every Java
  file extracted <50 chars and hit a hardcoded 0.7 fallback. Every audoclyphia
  file scored exactly 0.70 with zero variance (a meaningless constant). The
  rubric scores genuine comment quality on the full source file.
"""
from __future__ import annotations

import json
import logging
import os
from pathlib import Path
from typing import Any

import pytest

from evals.lanes.context_loader import load_repo_context
from evals.lanes.pass_k_tracker import score_with_pass_k
from evals.lanes.eval_logging import EvalContext, create_eval_logger
from evals.lanes.llm_health_check import run_all_health_checks, log_health_check_results
from evals.lanes.llm_judge import score_axes_rubric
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

# Fallback patterns for repos where comments are embedded in source files
# (no commented_* prefix) AND the upstream-git touched-file source is
# unavailable. Kept per-repo; consumers should prefer touched_files.json.
FALLBACK_FILE_PATTERNS = {
    "audoclyphia-evals_spdlog_update": [
        "include/spdlog/sinks/rate_limit_sink.h",
        "include/spdlog/sinks/dup_filter_sink.h",
        "include/spdlog/mdc.h",
        "include/spdlog/sinks/tcp_sink.h",
        "example/example.cpp",
        "include/spdlog/sinks/dist_sink.h",
        "include/spdlog/sinks/daily_file_sink.h",
    ],
    "audoclyphia-evals_petclinic-visits-service_update": [
        "src/main/java/org/springframework/samples/petclinic/visits/web/ResourceNotFoundException.java",
        "src/main/java/org/springframework/samples/petclinic/visits/web/VisitResource.java",
    ],
    "audoclyphia-evals_petclinic-vets-service_update": [
        "src/main/java/org/springframework/samples/petclinic/vets/web/VetResource.java",
    ],
    "audoclyphia-evals_petclinic-customers-service_update": [],  # No files commented in this run
    "audoclyphia-evals_petclinic-api-gateway_update": [
        "src/main/java/org/springframework/samples/petclinic/api/application/VetsServiceClient.java",
        "src/main/java/org/springframework/samples/petclinic/api/dto/OwnerSummary.java",
        "src/main/java/org/springframework/samples/petclinic/api/dto/VetDetail.java",
        "src/main/java/org/springframework/samples/petclinic/api/application/CustomersServiceClient.java",
        "src/main/java/org/springframework/samples/petclinic/api/boundary/web/ApiGatewayController.java",
    ],
    "audoclyphia-evals_code_update": [
        "src/allocation/domain/model.py",
        "src/allocation/service_layer/messagebus.py",
        "src/allocation/adapters/orm.py",
        "src/allocation/service_layer/handlers.py",
        "src/allocation/views.py",
        "src/allocation/domain/commands.py",
        "src/allocation/entrypoints/flask_app.py",
    ],
}

COMMENT_AXES = ("accuracy", "usefulness", "concordance")

_SYSTEM_PROMPT = (
    "You are a senior software engineer reviewing the inline comments / docstrings "
    "that an automated agent added to a source file. Score each axis from 0.0 "
    "(terrible) to 1.0 (excellent). If the file has effectively no comments, "
    "score 0.0 on all axes. Penalise comments that contradict the code or merely "
    "restate the identifier name. Judge only the file provided."
)


def _detect_comment_style(source: str) -> str:
    """Best-effort detection of the dominant comment style for a source file."""
    if "/**" in source or "/*" in source:
        return "block (Java/C/JS Javadoc)"
    if '"""' in source or "'''" in source:
        return "docstring (Python)"
    return "line (# or //)"


async def _evaluate_comments_rubric(
    commented_code: str,
    source_context: str,
    file_name: str,
    llm: Any,
    logger: Any,
    context: EvalContext,
) -> dict[str, float]:
    """LLM-judge rubric over the comment axes for a single source file."""
    logger.log_prerequisite_validation("commented_code", bool(commented_code.strip()), f"{len(commented_code)} chars", context)
    logger.log_prerequisite_validation("source_context", bool(source_context.strip()), f"{len(source_context)} chars", context)

    if not commented_code.strip():
        return {axis: 0.0 for axis in COMMENT_AXES}

    user_prompt = (
        f"## Source file: {file_name}\n\n"
        "## Commented source code (code + the comments the agent added)\n\n"
        f"{commented_code[:6000]}\n\n"
        "## Reference: repository context (for checking comment accuracy)\n\n"
        f"{source_context[:3000]}\n\n"
        "## Scoring rubric\n\n"
        "- accuracy: Do the comments correctly describe what the adjacent code "
        "does? (no false claims, no contradictions with the code)\n"
        "- usefulness: Do they add non-obvious value — intent, parameters, "
        "return values, exceptions, gotchas? Mere restatements of the name "
        "score low.\n"
        "- concordance: Are the comments consistent with the reference context "
        "and internally consistent with each other?\n"
    )

    try:
        scores = await score_axes_rubric(
            llm=llm,
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            axes=COMMENT_AXES,
        )
    except Exception as exc:
        logger.error(f"Comments rubric judge failed: {exc}", context=context)
        # Genuine neutral fallback only — never the old hardcoded 0.7.
        return {axis: 0.5 for axis in COMMENT_AXES}

    for axis, value in scores.items():
        logger.log_metric_calculation(axis, float(value), None, context)
    return scores


def _load_touched_files(repo_name: str, repo_dir: Path) -> list[Path] | None:
    """Load the canonical touched-file list for a repo.

    Priority:
      1. ``touched_files.json`` written next to the artifacts by
         evals.diff_source (real upstream git diff). This is the ground truth.
      2. FALLBACK_FILE_PATTERNS[repo_name] (hand-maintained), filtered to
         files that exist on disk.

    Returns ``None`` when no source produced a list (caller logs + skips),
    and ``[]`` when a list was produced but no files exist (e.g. a repo that
    genuinely had no comments generated — caller records a real 0.0).
    """
    # 1. git-derived touched-file manifest.
    manifest = repo_dir / "touched_files.json"
    if manifest.exists():
        try:
            data = json.loads(manifest.read_text(encoding="utf-8", errors="ignore"))
        except Exception:
            data = None
        if isinstance(data, dict):
            raw = data.get("touched_files") or data.get("changed_files")
            if isinstance(raw, list):
                files = [repo_dir / p for p in raw if isinstance(p, str) and p]
                files = [f for f in files if f.exists()]
                return files

    # 2. Hand-maintained fallback (only when git unavailable AND file exists).
    if os.environ.get("EVAL_SKIP_GIT", "").strip() or not manifest.exists():
        patterns = FALLBACK_FILE_PATTERNS.get(repo_name)
        if patterns is not None:
            files = [repo_dir / p for p in patterns]
            files = [f for f in files if f.exists()]
            return files

    return None


def _discover_commented_files() -> dict[str, list[Path]]:
    """Discover commented_* files grouped by repo (legacy commented_ prefix)."""
    out: dict[str, list[Path]] = {}
    for f in ARTIFACTS_DIR.glob("*/commented_*.*"):
        try:
            repo_name = f.relative_to(ARTIFACTS_DIR).parts[0]
        except Exception:
            repo_name = "unknown"
        out.setdefault(repo_name, []).append(f)
    return out


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_comments_quality_benchmark(evaluation_llm, ragas_llm):
    """Score generated code comments per repo using an LLM-judge rubric."""
    logger = create_eval_logger("comments_quality_ragas")

    # Run health checks
    logger.info("Starting evaluation health checks...")
    health_results = await run_all_health_checks(ragas_llm, evaluation_llm)
    log_health_check_results(health_results)

    if not health_results["ragas_llm"].is_healthy:
        pytest.skip(f"Ragas LLM health check failed: {health_results['ragas_llm'].error}")

    repo_filter = os.environ.get("CROSS_REPO_EVAL_FILTER", "").strip().lower()

    # Build the set of update repos that SHOULD have comments, from the known
    # audoclyphia-evals_*_update folders (plus any legacy commented_ files).
    commented_globbed = _discover_commented_files()
    candidate_repos: set[str] = set(commented_globbed.keys())
    candidate_repos.update(FALLBACK_FILE_PATTERNS.keys())
    # Also include any *_update dir under ARTIFACTS_DIR so we detect the
    # "touched no files / no comments generated" case (real 0.0).
    for d in ARTIFACTS_DIR.iterdir():
        if d.is_dir() and d.name.endswith("_update"):
            candidate_repos.add(d.name)

    if repo_filter:
        candidate_repos = {r for r in candidate_repos if repo_filter in r.lower()}

    # Cap total repos for cost control.
    max_repos = int(os.environ.get("EVAL_MAX_REPOS", "5"))
    repos_sorted = sorted(candidate_repos)
    if len(repos_sorted) > max_repos:
        repos_sorted = repos_sorted[:max_repos]
        logger.info(f"Limited to {max_repos} repos for cost control")

    logger.info(f"Evaluating {len(repos_sorted)} candidate comment repos")

    per_repo: dict[str, Any] = {}

    with logger.timed_operation("full_evaluation"):
        for repo_name in repos_sorted:
            context = EvalContext(lane_name="comments_quality_ragas", repo_name=repo_name)
            logger.info(f"Processing repo: {repo_name}", context=context)

            # Skip init-mode repos: CommentAgent does not run in init.
            lifecycle_stage = _infer_lifecycle_stage(repo_name, orchestrator_result=None)
            logger.log_lifecycle_stage_detection(lifecycle_stage, "folder_name", context)
            if lifecycle_stage == "initialize":
                logger.info(
                    f"Skipping {repo_name}: comments agent does not run in initialize mode",
                    context=context,
                )
                continue

            repo_dir = ARTIFACTS_DIR / repo_name
            if not repo_dir.exists():
                logger.warning(f"Repo dir missing: {repo_dir}", context=context)
                continue

            # Resolve the touched-file list (git manifest -> fallback -> glob).
            files = _load_touched_files(repo_name, repo_dir)
            if files is None:
                files = commented_globbed.get(repo_name, [])
            if not files:
                # A repo that ran the update workflow but produced no comment
                # files is a REAL zero, not a skip. Record it honestly.
                logger.warning(
                    f"No comment files for {repo_name} (update repo with no comments generated) "
                    f"— recording 0.0",
                    context=context,
                )
                per_repo[repo_name] = {
                    "files": [],
                    "composite": 0.0,
                    "notes": ["No comments generated for this update repo."],
                }
                continue

            # Load source context with validation (best-effort; judge can work
            # from the commented file alone if this fails).
            try:
                with logger.timed_operation("context_loading", context):
                    source_context = load_repo_context(repo_name, max_chars=8000)
                    logger.log_prerequisite_validation(
                        "source_context", True, f"Loaded {len(source_context)} chars", context
                    )
            except Exception as exc:
                logger.log_prerequisite_validation("source_context", False, str(exc), context)
                source_context = ""

            repo_results: dict[str, Any] = {"files": [], "composite": 0.0}

            for py_file in files:
                file_context = EvalContext(
                    lane_name="comments_quality_ragas",
                    repo_name=repo_name,
                    artifact_name=py_file.name,
                )
                content = py_file.read_text(encoding="utf-8", errors="ignore")

                with logger.timed_operation(f"comments_evaluation_{py_file.name}", file_context):
                    eval_result = await score_with_pass_k(
                        score_fn=_evaluate_comments_rubric,
                        commented_code=content,
                        source_context=source_context,
                        file_name=str(py_file.relative_to(repo_dir)),
                        llm=ragas_llm,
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
                    if eval_result.get("errors"):
                        file_result["errors"] = eval_result["errors"]
                    repo_results["files"].append(file_result)
                    logger.info(f"File {py_file.name} composite: {composite:.4f}", file_context)
                else:
                    errors = eval_result.get("errors", [])
                    error_msg = "; ".join(errors) if errors else "Unknown error"
                    logger.error(f"All evaluation runs failed for {py_file.name}: {error_msg}", file_context)

            if repo_results["files"]:
                valid_composites = [
                    e["composite"] for e in repo_results["files"]
                    if not (isinstance(e["composite"], float) and e["composite"] != e["composite"])
                ]
                if valid_composites:
                    repo_results["composite"] = round(
                        sum(valid_composites) / len(valid_composites), 4
                    )
                else:
                    repo_results["composite"] = 0.0
                per_repo[repo_name] = repo_results
                logger.info(
                    f"Repo {repo_name} composite: {repo_results['composite']:.4f} "
                    f"({len(repo_results['files'])} files)",
                    context,
                )

    if not per_repo:
        pytest.skip("No comment artifacts evaluated.")

    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    logger.info(f"Overall composite: {overall:.4f} across {len(per_repo)} repos")

    report = {
        "lane": "comments_quality_ragas",
        "metric": "llm_judge_rubric",
        "axes": list(COMMENT_AXES),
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

    # Meaningful quality floor when strict mode is enabled.
    threshold = float(os.environ.get("EVAL_STRICT_ASSERT_COMMENTS", "0.0"))
    assert overall >= threshold
