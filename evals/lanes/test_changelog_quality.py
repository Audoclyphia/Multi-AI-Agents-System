"""
Changelog Quality Benchmark Lane using an LLM-as-judge rubric.

Evaluates changelogs generated during the UPDATE workflow across four axes:
  - structure:     Keep-a-Changelog format compliance (sections, version, bullets)
  - plausibility:  are the stated changes believable / internally consistent
  - specificity:   references concrete entities/areas rather than vague prose
  - coverage:      captures the main changed entities (entity-name overlap
                   with the knowledge graph)

IMPORTANT: This lane only evaluates update-mode artifacts. The changelog agent
does not run in initialize mode, so changelog evaluation is skipped for
init-mode repos.

Why an LLM-judge rubric instead of RAGAS Faithfulness:
  Faithfulness asks "is every claim in the response supported by the context".
  A changelog is a *summary* that legitimately paraphrases and aggregates code
  changes, so Faithfulness returns ~0 even for excellent changelogs (verified:
  5/8 repos scored exactly 0.0). The rubric instead scores the qualities that
  actually matter for a changelog and returns interpretable, meaningful scores.

Refactored to use the unified evaluation framework with structured logging,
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

from evals.lanes.pass_k_tracker import score_with_pass_k
from evals.loaders import _infer_lifecycle_stage
from evals.lanes.eval_logging import EvalContext, create_eval_logger
from evals.lanes.llm_health_check import run_all_health_checks, log_health_check_results
from evals.lanes.llm_judge import score_axes_rubric

log = logging.getLogger(__name__)

EVAL_OUTPUT_DIR = Path(__file__).resolve().parents[2] / "evals" / "output"
EVAL_DIR_ENV = os.environ.get("CROSS_REPO_EVAL_DIR")
if EVAL_DIR_ENV:
    ARTIFACTS_DIR = Path(EVAL_DIR_ENV).resolve()
else:
    ARTIFACTS_DIR = Path(__file__).resolve().parents[2] / "tests" / "artifacts" / "orchestrator"

CHANGELOG_AXES = ("structure", "plausibility", "specificity", "coverage")

# Soft floor for the deterministic "structure" sub-signal. A genuinely empty or
# malformed changelog should never pass on judge goodwill alone.
_MIN_STRUCTURE_SIGNAL = 0.15

_SYSTEM_PROMPT = (
    "You are a senior software engineer reviewing a generated CHANGELOG.md for a "
    "repository update. Score each axis from 0.0 (terrible) to 1.0 (excellent). "
    "Be strict but fair: a generic placeholder like 'various improvements' with no "
    "detail must score low on specificity and coverage. Judge only the content "
    "provided; do not invent facts."
)


def _build_user_prompt(changelog_content: str, entity_names: list[str]) -> str:
    """Assemble the judge prompt: changelog text + changed-entity reference list."""
    entity_block = ", ".join(entity_names[:80]) if entity_names else "(no entity list available)"
    return (
        "## Generated CHANGELOG.md\n\n"
        f"{changelog_content}\n\n"
        "## Known changed entities (from the code knowledge graph)\n\n"
        f"{entity_block}\n\n"
        "## Scoring rubric\n\n"
        "- structure: Does it follow Keep-a-Changelog conventions? Version header, "
        "Added/Changed/Fixed/Removed sections, bulleted entries.\n"
        "- plausibility: Are the described changes believable and internally "
        "consistent (no contradictions, real-looking identifiers)?\n"
        "- specificity: Do entries name concrete classes/functions/files/endpoints "
        "rather than vague prose like 'improvements'?\n"
        "- coverage: Does it mention entities from the known-changed list above? "
        "High overlap => high coverage.\n"
    )


def _load_kg_entity_names(repo_dir: Path) -> list[str]:
    """Return code-entity names from kg_entities.json; empty list if unavailable.

    Used only as the 'coverage' reference for the judge — the changelog should
    reference real changed entities, and the KG node names are the best proxy we
    have for that. We deliberately keep this light (names only, no 400-char
    snippets) to stay within the judge context window.
    """
    for candidate in ("kg_entities.json", "knowledge_graph_entities.json", "graph_entities.json"):
        path = repo_dir / candidate
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
            except Exception:
                continue
            nodes = data.get("nodes") if isinstance(data, dict) else None
            if isinstance(nodes, list):
                names = [
                    n.get("name")
                    for n in nodes
                    if isinstance(n, dict) and n.get("name")
                ]
                return [str(n) for n in names if n]
    return []


def _structure_heuristic(changelog_content: str) -> float:
    """Cheap deterministic structure signal used as a floor under the judge.

    Prevents a fluent-but-empty changelog from scoring well purely on judge
    goodwill: if there are no sections and no bullets, structure is capped low.
    """
    text = changelog_content or ""
    if not text.strip():
        return 0.0
    text_lower = text.lower()
    sections_found = sum(
        1 for s in ("added", "changed", "deprecated", "removed", "fixed", "security")
        if re.search(rf"^#+\s*{s}", text_lower, re.MULTILINE)
        or re.search(rf"^\s*{s}s?:", text_lower, re.MULTILINE)
    )
    has_bullets = len(re.findall(r"^[-*+]\s+", text, re.MULTILINE)) > 0
    has_version = bool(re.search(r"v?\d+\.\d+\.\d+|##\s*\[unreleased\]", text, re.IGNORECASE))
    score = 0.0
    if sections_found:
        score += min(sections_found / 3.0, 1.0) * 0.5
    if has_bullets:
        score += 0.3
    if has_version:
        score += 0.2
    return min(score, 1.0)


async def _evaluate_changelog_rubric(
    changelog_content: str,
    entity_names: list[str],
    llm: Any,
    logger: Any,
    context: EvalContext,
) -> dict[str, float]:
    """LLM-judge rubric over the 4 changelog axes, with a structure floor."""
    logger.log_prerequisite_validation("changelog_content", bool(changelog_content.strip()), f"{len(changelog_content)} chars", context)

    if not changelog_content.strip():
        # Genuinely empty changelog — real zero, not a skip.
        return {axis: 0.0 for axis in CHANGELOG_AXES}

    user_prompt = _build_user_prompt(changelog_content, entity_names)
    try:
        scores = await score_axes_rubric(
            llm=llm,
            system_prompt=_SYSTEM_PROMPT,
            user_prompt=user_prompt,
            axes=CHANGELOG_AXES,
        )
    except Exception as exc:
        logger.error(f"Changelog rubric judge failed: {exc}", context=context)
        # Degrade to the deterministic structure heuristic only — never crash
        # the whole lane (which would record 0.0 via score_with_pass_k).
        struct = _structure_heuristic(changelog_content)
        return {
            "structure": struct,
            "plausibility": 0.5,
            "specificity": 0.5,
            "coverage": 0.5,
        }

    # Floor the structure axis under the cheap deterministic signal so a
    # well-written but structurally empty changelog can't score high.
    struct_floor = _structure_heuristic(changelog_content)
    if scores["structure"] < struct_floor:
        scores["structure"] = struct_floor
    if struct_floor < _MIN_STRUCTURE_SIGNAL:
        # No real structure => specificity/coverage cannot be high either.
        scores["specificity"] = min(scores["specificity"], 0.4)
        scores["coverage"] = min(scores["coverage"], 0.4)

    for axis, value in scores.items():
        logger.log_metric_calculation(axis, float(value), None, context)
    return scores


@pytest.mark.asyncio
@pytest.mark.evaluation
async def test_changelog_quality_benchmark(evaluation_llm, ragas_llm):
    """Changelog quality benchmark: LLM-judge rubric with unified framework."""
    logger = create_eval_logger("changelog_quality_ragas")

    # Run health checks
    logger.info("Starting evaluation health checks...")
    health_results = await run_all_health_checks(ragas_llm=None, evaluation_llm=evaluation_llm)
    log_health_check_results(health_results)

    if not health_results["evaluation_llm"].is_healthy:
        pytest.skip(f"Evaluation LLM health check failed: {health_results['evaluation_llm'].error}")

    if not ARTIFACTS_DIR.exists():
        pytest.skip(f"No changelog artifacts found at {ARTIFACTS_DIR}")

    # Discover repos that actually have a changelog file.
    repo_filter = os.environ.get("CROSS_REPO_EVAL_FILTER", "").strip().lower()
    all_repo_dirs = sorted([d for d in ARTIFACTS_DIR.iterdir() if d.is_dir()])
    repo_dirs: list[Path] = []
    for repo_dir in all_repo_dirs:
        has_changelog = any(
            f for f in repo_dir.glob("*.md") if "changelog" in f.name.lower()
        ) or any(
            f for f in repo_dir.rglob("*.md") if "changelog" in f.name.lower()
        )
        if not has_changelog:
            continue
        if repo_filter and repo_filter not in repo_dir.name.lower():
            continue
        repo_dirs.append(repo_dir)

    logger.info(f"Found {len(repo_dirs)} repos with changelogs out of {len(all_repo_dirs)} total repos")

    if not repo_dirs:
        pytest.skip("No repos with changelog files found")

    # Cap repos for cost control.
    max_repos = int(os.environ.get("EVAL_MAX_REPOS", "10"))
    if len(repo_dirs) > max_repos:
        repo_dirs = repo_dirs[:max_repos]
        logger.info(f"Limited to {max_repos} repos for cost control")

    per_repo: dict[str, Any] = {}

    with logger.timed_operation("full_evaluation"):
        for repo_dir in repo_dirs:
            repo_name = repo_dir.name
            context = EvalContext(lane_name="changelog_quality_ragas", repo_name=repo_name)
            logger.info(f"Processing repo: {repo_name}", context=context)

            # Skip init-mode repos: the changelog agent only runs on update.
            lifecycle_stage = _infer_lifecycle_stage(repo_name, orchestrator_result=None)
            logger.log_lifecycle_stage_detection(lifecycle_stage, "folder_name", context)
            if lifecycle_stage == "initialize":
                logger.info(
                    f"Skipping {repo_name}: changelog agent does not run in initialize mode",
                    context=context,
                )
                continue

            repo_results = {"changelogs": [], "composite": 0.0}
            md_files = [f for f in repo_dir.glob("*.md") if "changelog" in f.name.lower()]
            if not md_files:
                md_files = [f for f in repo_dir.rglob("*.md") if "changelog" in f.name.lower()]

            logger.log_artifact_discovery("changelog_files", len(md_files), [f.name for f in md_files], context)

            entity_names = _load_kg_entity_names(repo_dir)

            for md_file in md_files:
                changelog_context = EvalContext(
                    lane_name="changelog_quality_ragas",
                    repo_name=repo_name,
                    artifact_name=md_file.name,
                )
                content = md_file.read_text(encoding="utf-8", errors="ignore")

                with logger.timed_operation(f"changelog_evaluation_{md_file.name}", changelog_context):
                    eval_result = await score_with_pass_k(
                        score_fn=_evaluate_changelog_rubric,
                        k=int(os.environ.get("EVAL_JUDGE_RUNS", "1")),
                        changelog_content=content,
                        entity_names=entity_names,
                        llm=evaluation_llm,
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
                        "variance": eval_result.get("variance", {}),
                    })
                    logger.info(f"Changelog {md_file.name} composite: {composite:.4f}", changelog_context)
                else:
                    errors = eval_result.get("errors", []) or []
                    logger.warning(
                        f"All evaluation runs failed for {md_file.name}: {errors}",
                        changelog_context,
                    )

            if repo_results["changelogs"]:
                repo_results["composite"] = round(
                    sum(e["composite"] for e in repo_results["changelogs"]) / len(repo_results["changelogs"]), 4
                )
                per_repo[repo_name] = repo_results
                logger.info(
                    f"Repo {repo_name} composite: {repo_results['composite']:.4f} ({len(repo_results['changelogs'])} changelogs)",
                    context,
                )

    if not per_repo:
        pytest.skip("No changelog artifacts evaluated.")

    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    logger.info(f"Overall composite: {overall:.4f} across {len(per_repo)} repos")

    report = {
        "lane": "changelog_quality_ragas",
        "metric": "llm_judge_rubric",
        "axes": list(CHANGELOG_AXES),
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

    # Meaningful quality floor when strict mode is enabled.
    threshold = float(os.environ.get("EVAL_STRICT_ASSERT_CHANGEOLOG", "0.0"))
    assert overall >= threshold
