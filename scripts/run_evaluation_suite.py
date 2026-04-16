"""Unified evaluation runner for deterministic and benchmark tracks.

This script orchestrates:
1) deterministic artifact scoring (`evals.run_evals`)
2) benchmark lanes (API/README/UML RAGAS + workflow lanes)
3) merged JSON reports and paper-facing Evaluation.tex generation

It is the canonical single-command entry point for evaluation reporting.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from dotenv import load_dotenv

from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple


PROJECT_ROOT = Path(__file__).resolve().parents[1]

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

EVALS_OUTPUT_DIR = PROJECT_ROOT / "evals" / "output"
DOCS_EVAL_DIR = PROJECT_ROOT / "docs" / "evaluation"


REPO_LANGUAGE_OVERRIDES: Dict[str, str] = {
    "abanobessam19__test_danevent": "JavaScript",
    "abanobessam19__test_danevent_update": "JavaScript",
    "abanobessam19__test_lms": "Java",
    "abanobessam19__test_fuzzy_logic": "Java",
    "abanobessam19__test_genetic_algorithm": "Java",
    "abanobessam19__test_ml": "Python",
    "abanobessam19__test_nn": "Java",
}


REPO_DISPLAY_NAME_OVERRIDES: Dict[str, str] = {
    "abanobessam19__test_danevent": "DanEvent",
    "abanobessam19__test_danevent_update": "DanEvent (Update)",
    "abanobessam19__test_fuzzy_logic": "Fuzzy Logic",
    "abanobessam19__test_fuzzy_logic_update": "Fuzzy Logic (Update)",
    "abanobessam19__test_genetic_algorithm": "Genetic Algorithm",
    "abanobessam19__test_genetic_algorithm_update": "Genetic Algorithm (Update)",
    "abanobessam19__test_lms": "LMS",
    "abanobessam19__test_lms_update": "LMS (Update)",
    "abanobessam19__test_ml": "Machine Learning",
    "abanobessam19__test_ml_update": "Machine Learning (Update)",
    "abanobessam19__test_nn": "Neural Network",
    "abanobessam19__test_nn_update": "Neural Network (Update)",
}


def _canonical_repo_key(repo_name: str) -> str:
    """Normalize repository names for corpus metadata lookup."""
    return str(repo_name or "").strip().lower()


def _normalize_language_label(raw_language: Any) -> str:
    """Normalize language labels for consistent manuscript reporting."""
    raw = str(raw_language or "").strip()
    if not raw:
        return "Unknown"

    normalized = raw.lower()
    label_map = {
        "js": "JavaScript",
        "javascript": "JavaScript",
        "node": "JavaScript",
        "node.js": "JavaScript",
        "py": "Python",
        "python": "Python",
        "java": "Java",
        "ts": "TypeScript",
        "typescript": "TypeScript",
    }
    return label_map.get(normalized, raw)


def _repo_primary_language(repo_name: str, repo_entry: Optional[Dict[str, Any]] = None) -> str:
    """Return repository language for corpus reporting using artifact metadata with fallback."""
    if isinstance(repo_entry, dict):
        repo_dir_value = str(repo_entry.get("repo_dir") or "").strip()
        if repo_dir_value:
            repo_dir = Path(repo_dir_value)
            if not repo_dir.is_absolute():
                repo_dir = PROJECT_ROOT / repo_dir
            context_quality_path = repo_dir / "context_quality.json"
            if context_quality_path.exists():
                context_payload, _ = _load_json(context_quality_path)
                if isinstance(context_payload, dict):
                    context_chunks = context_payload.get("context_chunks", [])
                    if isinstance(context_chunks, list):
                        for chunk in context_chunks:
                            if not isinstance(chunk, dict) or chunk.get("source") != "get_repository_overview":
                                continue
                            overview_raw = chunk.get("data")
                            overview_payload: Optional[Dict[str, Any]] = None
                            if isinstance(overview_raw, str):
                                try:
                                    parsed_overview = json.loads(overview_raw)
                                    if isinstance(parsed_overview, dict):
                                        overview_payload = parsed_overview
                                except Exception:  # pylint: disable=broad-except
                                    overview_payload = None
                            elif isinstance(overview_raw, dict):
                                overview_payload = overview_raw

                            if not isinstance(overview_payload, dict):
                                continue

                            languages_value = overview_payload.get("languages")
                            if isinstance(languages_value, list):
                                for language in languages_value:
                                    normalized = _normalize_language_label(language)
                                    if normalized != "Unknown":
                                        return normalized

                            if "language" in overview_payload:
                                normalized = _normalize_language_label(overview_payload.get("language"))
                                if normalized != "Unknown":
                                    return normalized

    return REPO_LANGUAGE_OVERRIDES.get(_canonical_repo_key(repo_name), "Unknown")


def _repo_display_name(repo_name: str) -> str:
    """Return manuscript-friendly repository display name."""
    canonical_key = _canonical_repo_key(repo_name)
    if canonical_key in REPO_DISPLAY_NAME_OVERRIDES:
        return REPO_DISPLAY_NAME_OVERRIDES[canonical_key]

    raw_name = str(repo_name or "").strip()
    trimmed = re.sub(r"^abanobessam19__test_", "", raw_name, flags=re.IGNORECASE)

    is_update = False
    if trimmed.lower().endswith("_update"):
        trimmed = trimmed[:-7]
        is_update = True

    tokens = [token for token in trimmed.split("_") if token]
    if not tokens:
        return raw_name or "Unknown Repo"

    acronyms = {"api", "uml", "ml", "nn", "lms"}
    formatted_tokens: List[str] = []
    for token in tokens:
        lowered = token.lower()
        if lowered in acronyms:
            formatted_tokens.append(lowered.upper())
        else:
            formatted_tokens.append(lowered.capitalize())

    display_name = " ".join(formatted_tokens)
    if is_update:
        display_name = f"{display_name} (Update)"
    return display_name


@dataclass
class CommandResult:
    """Result metadata for a single subprocess command execution."""

    status: str
    return_code: int
    duration_seconds: float
    stdout: str
    stderr: str


@dataclass
class LaneResult:
    """Execution result and artifacts for one benchmark lane."""

    lane: str
    track: str
    status: str
    command: str
    return_code: int
    duration_seconds: float
    summary: Dict[str, Any]
    artifacts: Dict[str, Any]
    notes: List[str]
    target_mapping: Dict[str, Any] = field(default_factory=dict)


@dataclass
class LaneDefinition:
    """Configuration needed to execute a benchmark lane."""

    lane: str
    track: str
    command: Sequence[str]
    timeout_seconds: int
    required_env_any: Optional[Sequence[str]] = None
    artifact_collector: Optional[Callable[[], Dict[str, Any]]] = None
    target_mapping: Dict[str, Any] = field(default_factory=dict)


def _now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _tail(text: str, max_chars: int = 6000) -> str:
    """Return the final tail segment of text for compact report notes."""
    if not text:
        return ""
    return text[-max_chars:]


def _latex_escape(text: Any) -> str:
    """Escape special LaTeX characters in arbitrary text values."""
    value = str(text)
    replacements = {
        "\\": r"\textbackslash{}",
        "&": r"\&",
        "%": r"\%",
        "$": r"\$",
        "#": r"\#",
        "_": r"\_",
        "{": r"\{",
        "}": r"\}",
        "~": r"\textasciitilde{}",
        "^": r"\textasciicircum{}",
    }
    return "".join(replacements.get(ch, ch) for ch in value)


def _load_json(path: Path) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Load JSON from disk and return (payload, error_message)."""
    if not path.exists():
        return None, f"File not found: {path}"
    try:
        return json.loads(path.read_text(encoding="utf-8")), None
    except Exception as exc:  # pylint: disable=broad-except
        return None, f"Failed to read JSON from {path}: {exc}"


def _find_latest_file(pattern_root: Path, suffix_pattern: str) -> Optional[Path]:
    """Return most recently modified file matching a recursive suffix pattern."""
    if not pattern_root.exists():
        return None
    candidates = list(pattern_root.rglob(suffix_pattern))
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime)


def _run_command(command: Sequence[str], timeout_seconds: int) -> CommandResult:
    """Execute a subprocess command and normalize output into CommandResult."""
    started = time.perf_counter()
    try:
        proc = subprocess.run(  # noqa: S603
            list(command),
            cwd=PROJECT_ROOT,
            text=True,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
        )
        elapsed = time.perf_counter() - started
        status = "passed" if proc.returncode == 0 else "failed"
        return CommandResult(
            status=status,
            return_code=proc.returncode,
            duration_seconds=round(elapsed, 2),
            stdout=proc.stdout or "",
            stderr=proc.stderr or "",
        )
    except subprocess.TimeoutExpired as exc:
        elapsed = time.perf_counter() - started
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        stderr = exc.stderr if isinstance(exc.stderr, str) else ""
        return CommandResult(
            status="timeout",
            return_code=124,
            duration_seconds=round(elapsed, 2),
            stdout=stdout,
            stderr=stderr,
        )


def _parse_pytest_summary(text: str) -> Dict[str, int]:
    """Parse pytest terminal summary counts from stdout/stderr text."""
    counts = {
        "passed": 0,
        "failed": 0,
        "skipped": 0,
        "errors": 0,
        "xfailed": 0,
        "xpassed": 0,
    }
    for number, label in re.findall(r"(\d+)\s+(passed|failed|skipped|error|errors|xfailed|xpassed)", text, flags=re.IGNORECASE):
        key = label.lower()
        if key in {"error", "errors"}:
            key = "errors"
        counts[key] = counts.get(key, 0) + int(number)
    return counts


def _collect_api_benchmark_artifacts() -> Dict[str, Any]:
    """Collect API benchmark artifact payload after lane execution."""
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "")
    fname = f"{prefix}_evaluation_results.json" if prefix else "evaluation_results.json"
    result_path = PROJECT_ROOT / "tests" / "output" / fname
    payload, error = _load_json(result_path)
    return {
        "evaluation_results_path": str(result_path),
        "evaluation_results": payload,
        "load_error": error,
    }


def _collect_readme_benchmark_artifacts() -> Dict[str, Any]:
    """Collect README benchmark artifact payload after lane execution."""
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "")
    fname = f"{prefix}_ragas_evaluation_report.json" if prefix else "ragas_evaluation_report.json"
    report_path = PROJECT_ROOT / "tests" / "artifacts" / fname
    payload, error = _load_json(report_path)
    return {
        "ragas_report_path": str(report_path),
        "ragas_report": payload,
        "load_error": error,
    }


def _collect_uml_benchmark_artifacts() -> Dict[str, Any]:
    """Collect latest UML benchmark artifact payload after lane execution."""
    root = PROJECT_ROOT / "tests" / "artifacts" / "uml"
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "")
    pattern = f"{prefix}_*_ragas_report.json" if prefix else "*_ragas_report.json"
    latest = _find_latest_file(root, pattern)
    if latest is None:
        return {
            "latest_ragas_report_path": None,
            "ragas_report": None,
            "load_error": f"No {pattern} found under {root}",
        }
    payload, error = _load_json(latest)
    return {
        "latest_ragas_report_path": str(latest),
        "ragas_report": payload,
        "load_error": error,
    }


def _collect_no_artifacts() -> Dict[str, Any]:
    """Artifact collector placeholder for lanes without structured outputs."""
    return {}


def _collect_model_spec_metadata() -> Dict[str, Any]:
    """Capture generator/judge model metadata from environment variables."""
    return {
        "llm_backend": os.getenv("LLM_BACKEND", "openrouter"),
        "openrouter_model": os.getenv("OPENROUTER_MODEL"),
        "openrouter_eval_model": os.getenv("OPENROUTER_EVAL_MODEL"),
        "ragas_model": os.getenv("RAGAS_MODEL"),
        "local_hf_model": os.getenv("LOCAL_HF_MODEL"),
        "judge_models": os.getenv("EVAL_JUDGE_MODELS"),
    }


def _run_lane(lane: LaneDefinition) -> LaneResult:
    """Run one benchmark lane and return normalized lane result details."""
    notes: List[str] = []

    if lane.required_env_any:
        has_any = any(bool(os.getenv(var)) for var in lane.required_env_any)
        if not has_any:
            notes.append(
                "Skipped due to missing environment variables. Required any of: "
                + ", ".join(lane.required_env_any)
            )
            return LaneResult(
                lane=lane.lane,
                track=lane.track,
                status="skipped",
                command=" ".join(lane.command),
                return_code=0,
                duration_seconds=0.0,
                summary={
                    "passed": 0,
                    "failed": 0,
                    "skipped": 0,
                    "errors": 0,
                    "xfailed": 0,
                    "xpassed": 0,
                },
                artifacts={},
                notes=notes,
                target_mapping=dict(lane.target_mapping),
            )

    result = _run_command(lane.command, timeout_seconds=lane.timeout_seconds)
    combined_output = (result.stdout or "") + "\n" + (result.stderr or "")
    summary = _parse_pytest_summary(combined_output)

    artifacts = lane.artifact_collector() if lane.artifact_collector else {}
    notes.append(f"stdout_tail: {_tail(result.stdout, max_chars=800)}")
    if result.stderr.strip():
        notes.append(f"stderr_tail: {_tail(result.stderr, max_chars=800)}")

    return LaneResult(
        lane=lane.lane,
        track=lane.track,
        status=result.status,
        command=" ".join(lane.command),
        return_code=result.return_code,
        duration_seconds=result.duration_seconds,
        summary=summary,
        artifacts=artifacts,
        notes=notes,
        target_mapping=dict(lane.target_mapping),
    )


def _build_benchmark_lanes() -> List[LaneDefinition]:
    """Build default benchmark lane set used by comprehensive suite mode."""
    python_cmd = sys.executable
    return [
        LaneDefinition(
            lane="api_ragas",
            track="llm_benchmark",
            command=[python_cmd, "-m", "pytest", "tests/test_api_agent_ragas.py", "-q", "--tb=short"],
            timeout_seconds=1800,
            required_env_any=["OPENROUTER_API_KEY", "LLM_OPENROUTER_API_KEY"],
            artifact_collector=_collect_api_benchmark_artifacts,
            target_mapping={"target_category": "api"},
        ),
        LaneDefinition(
            lane="readme_ragas",
            track="llm_benchmark",
            command=[
                python_cmd,
                "-m",
                "pytest",
                "tests/test_readme_benchmark_fast.py",
                "-q",
                "--tb=short",
            ],
            timeout_seconds=900,
            required_env_any=["OPENROUTER_API_KEY", "LLM_OPENROUTER_API_KEY"],
            artifact_collector=_collect_readme_benchmark_artifacts,
            target_mapping={"target_category": "readme"},
        ),
        LaneDefinition(
            lane="uml_ragas",
            track="llm_benchmark",
            command=[python_cmd, "-m", "pytest", "tests/uml_agent/test_ragas_eval.py", "-q", "--tb=short"],
            timeout_seconds=2400,
            required_env_any=["OPENROUTER_API_KEY", "LLM_OPENROUTER_API_KEY"],
            artifact_collector=_collect_uml_benchmark_artifacts,
            target_mapping={"target_category": "uml"},
        ),
        LaneDefinition(
            lane="comments_agent_benchmark",
            track="workflow_benchmark",
            command=[
                python_cmd,
                "-m",
                "pytest",
                "tests/doc_synthesizer/test_unit.py",
                "-q",
                "--tb=short",
                "-k",
                "TestInvokeComments or test_bug2_comment_agent_receives_file_changes",
            ],
            timeout_seconds=900,
            artifact_collector=_collect_no_artifacts,
            target_mapping={
                "target_category": "orchestration",
                "orchestration_metric_key": "comments_agent_status",
                "lifecycle_scope": "all",
            },
        ),
        LaneDefinition(
            lane="changelog_agent_benchmark",
            track="workflow_benchmark",
            command=[
                python_cmd,
                "-m",
                "pytest",
                "tests/orchestrator/test_unit.py",
                "-q",
                "--tb=short",
                "-k",
                "TestRunChangelog or test_both_agents_called_for_update_with_commits or test_changelog_comes_from_changelog_content_key",
            ],
            timeout_seconds=900,
            artifact_collector=_collect_no_artifacts,
            target_mapping={
                "target_category": "orchestration",
                "orchestration_metric_key": "changelog_agent_status",
                "lifecycle_scope": "update",
            },
        ),
    ]


def _safe_float(value: Any, default: float = 0.0) -> float:
    """Convert values to float with default fallback for missing/non-numeric data."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _extract_multi_model_comparison(
    multi_model_summary: Optional[Dict[str, Any]],
    source_path: Optional[Path],
) -> Optional[Dict[str, Any]]:
    """Compute comparable model ranking and recommendation from multi-model summary."""
    if not isinstance(multi_model_summary, dict):
        return None

    comparison_payload = multi_model_summary.get("comparison")
    if isinstance(comparison_payload, dict) and isinstance(comparison_payload.get("rows"), list):
        comparison = dict(comparison_payload)
        comparison["source_path"] = str(source_path) if source_path is not None else comparison.get("source_path")
        return comparison

    results = multi_model_summary.get("results")
    if not isinstance(results, list) or not results:
        return None

    model_rows: List[Dict[str, Any]] = []
    for index, item in enumerate(results):
        if not isinstance(item, dict):
            continue

        model = str(item.get("model") or "unknown-model")
        workflow = item.get("workflow_agents")
        if not isinstance(workflow, dict):
            workflow = ((item.get("benchmark_summary") or {}).get("workflow_agents"))
        if not isinstance(workflow, dict):
            workflow = {}

        status_counts = item.get("benchmark_status_counts")
        if not isinstance(status_counts, dict):
            status_counts = ((item.get("benchmark_summary") or {}).get("status_counts"))
        if not isinstance(status_counts, dict):
            status_counts = {}

        passed_lanes = int(status_counts.get("passed", 0) or 0)
        failed_lanes = int(status_counts.get("failed", 0) or 0)
        skipped_lanes = int(status_counts.get("skipped", 0) or 0)
        lane_total = passed_lanes + failed_lanes + skipped_lanes
        executable_lanes = passed_lanes + failed_lanes

        strict_pass_rate = (passed_lanes / executable_lanes) if executable_lanes > 0 else 0.0
        lane_health = ((passed_lanes + (0.5 * skipped_lanes)) / lane_total) if lane_total > 0 else 0.0

        workflow_combined = _safe_float(workflow.get("combined_pass_rate"), 0.0)
        comments_pass_rate = _safe_float((workflow.get("comments_agent") or {}).get("pass_rate"), 0.0)
        changelog_pass_rate = _safe_float((workflow.get("changelog_agent") or {}).get("pass_rate"), 0.0)

        composite_score = (
            (0.60 * workflow_combined)
            + (0.25 * strict_pass_rate)
            + (0.15 * lane_health)
        )

        model_rows.append(
            {
                "index": index,
                "model": model,
                "return_code": int(item.get("return_code", 1)),
                "workflow_combined": workflow_combined,
                "comments_pass_rate": comments_pass_rate,
                "changelog_pass_rate": changelog_pass_rate,
                "strict_pass_rate": strict_pass_rate,
                "lane_health": lane_health,
                "passed_lanes": passed_lanes,
                "failed_lanes": failed_lanes,
                "skipped_lanes": skipped_lanes,
                "composite_score": composite_score,
            }
        )

    if not model_rows:
        return None

    ranked = sorted(
        model_rows,
        key=lambda row: (
            -row["composite_score"],
            row["return_code"],
            -row["workflow_combined"],
            -row["strict_pass_rate"],
            row["failed_lanes"],
            row["index"],
        ),
    )

    for rank, row in enumerate(ranked, start=1):
        row["rank"] = rank

    top_score = ranked[0]["composite_score"]
    tied_top = [row for row in ranked if abs(row["composite_score"] - top_score) <= 1e-9]
    recommended = tied_top[0]

    return {
        "source_path": str(source_path) if source_path is not None else None,
        "scoring_formula": "0.60*workflow_combined + 0.25*strict_lane_pass_rate + 0.15*lane_health",
        "rows": ranked,
        "recommended_model": recommended["model"],
        "recommended_composite_score": recommended["composite_score"],
        "is_tie": len(tied_top) > 1,
        "tied_top_models": [row["model"] for row in tied_top],
        "insufficient_signal": all(row["skipped_lanes"] > 0 for row in ranked),
    }


def _resolve_multi_model_summary_payload(
    explicit_path: Optional[Path],
    output_prefix: Optional[str] = None,
) -> Tuple[Optional[Dict[str, Any]], Optional[Path]]:
    """Resolve and load a multi-model summary payload for report comparison."""
    if explicit_path is not None:
        payload, error = _load_json(explicit_path)
        if error is None and isinstance(payload, dict):
            return payload, explicit_path
        return None, explicit_path

    if output_prefix:
        preferred = EVALS_OUTPUT_DIR / f"{output_prefix}_multi_model_benchmark_summary.json"
        if preferred.exists():
            payload, error = _load_json(preferred)
            if error is None and isinstance(payload, dict):
                return payload, preferred

    latest = _find_latest_file(EVALS_OUTPUT_DIR, "*_multi_model_benchmark_summary.json")
    if latest is None:
        return None, None

    payload, error = _load_json(latest)
    if error is None and isinstance(payload, dict):
        return payload, latest
    return None, latest


def _run_deterministic_eval(
    artifacts_root: Path,
    output_path: Path,
    include_experiments: bool,
    metric_profile_path: Optional[Path],
) -> Dict[str, Any]:
    """Run deterministic evaluator process and return execution/report metadata."""
    command = [
        sys.executable,
        "-m",
        "evals.run_evals",
        "--artifacts-root",
        str(artifacts_root),
        "--output",
        str(output_path),
    ]
    if metric_profile_path is not None:
        command.extend(["--metric-profile", str(metric_profile_path)])
    if not include_experiments:
        command.append("--root-only")

    cmd_result = _run_command(command, timeout_seconds=1200)
    report_payload, load_error = _load_json(output_path)

    return {
        "command": " ".join(command),
        "status": cmd_result.status,
        "return_code": cmd_result.return_code,
        "duration_seconds": cmd_result.duration_seconds,
        "stdout_tail": _tail(cmd_result.stdout, max_chars=1000),
        "stderr_tail": _tail(cmd_result.stderr, max_chars=1000),
        "report_path": str(output_path),
        "report": report_payload,
        "load_error": load_error,
    }


def _summarize_workflow_agents(lanes: List[LaneResult]) -> Dict[str, Any]:
    """Summarize comments/changelog workflow benchmark lanes.

    Returns per-agent status/pass-rate plus a combined pass-rate proxy.
    """
    lane_map = {lane.lane: lane for lane in lanes}

    def _agent_summary(lane_name: str) -> Dict[str, Any]:
        lane = lane_map.get(lane_name)
        if lane is None:
            return {
                "status": "not-run",
                "pass_rate": 0.0,
                "passed": 0,
                "failed": 0,
                "skipped": 0,
            }

        passed = int(lane.summary.get("passed", 0))
        failed = int(lane.summary.get("failed", 0))
        total = passed + failed
        pass_rate = (passed / total) if total > 0 else 0.0
        return {
            "status": lane.status,
            "pass_rate": round(pass_rate, 4),
            "passed": passed,
            "failed": failed,
            "skipped": int(lane.summary.get("skipped", 0)),
        }

    comments = _agent_summary("comments_agent_benchmark")
    changelog = _agent_summary("changelog_agent_benchmark")

    pass_rates: List[float] = []
    if comments["passed"] + comments["failed"] > 0:
        pass_rates.append(float(comments["pass_rate"]))
    if changelog["passed"] + changelog["failed"] > 0:
        pass_rates.append(float(changelog["pass_rate"]))

    combined = sum(pass_rates) / len(pass_rates) if pass_rates else 0.0
    return {
        "comments_agent": comments,
        "changelog_agent": changelog,
        "combined_pass_rate": round(combined, 4),
    }


def _generate_evaluation_latex(
    output_path: Path,
    deterministic_report: Optional[Dict[str, Any]],
    lanes: List[LaneResult],
    model_spec: Dict[str, Any],
    multi_model_comparison: Optional[Dict[str, Any]],
) -> None:
    """Generate paper-ready Evaluation.tex section from suite outputs."""
    summary = (deterministic_report or {}).get("summary", {})
    category_averages = summary.get("category_averages", {})
    cohorts = summary.get("cohorts", {})

    metric_profile = (deterministic_report or {}).get("metric_profile", {})
    base_metric_weights = metric_profile.get("base_metric_weights", {})
    truthfulness_weights = metric_profile.get("truthfulness_weights", {})
    category_weights = metric_profile.get("category_weights", {})
    renderability_policy = metric_profile.get("uml_renderability_policy", {})
    derivation = metric_profile.get("derivation", {})

    def _coefficient(category: str, key: str, default: float) -> float:
        category_block = base_metric_weights.get(category, {})
        if isinstance(category_block, dict):
            try:
                return float(category_block.get(key, default))
            except (TypeError, ValueError):
                return default
        return default

    def _truth_weight(category: str, default: float) -> float:
        try:
            return float(truthfulness_weights.get(category, default))
        except (TypeError, ValueError):
            return default

    def _category_weight(category: str, default: float) -> float:
        try:
            return float(category_weights.get(category, default))
        except (TypeError, ValueError):
            return default

    def _fmt(value: float) -> str:
        return f"{float(value):.2f}"

    det_repo_count = summary.get("repo_count", 0)
    det_overall_avg = summary.get("overall_average", 0.0)

    row_end = r"\\"

    repo_entries = (deterministic_report or {}).get("repositories", [])
    if not isinstance(repo_entries, list):
        repo_entries = []

    corpus_language_order: List[str] = []
    repo_profile_rows: List[str] = []
    for repo_entry in repo_entries:
        if not isinstance(repo_entry, dict):
            continue
        repo_name = str(repo_entry.get("repo_name") or "unknown-repo")
        repo_display_name = _repo_display_name(repo_name)
        repo_language = _repo_primary_language(repo_name, repo_entry)

        if repo_language != "Unknown" and repo_language not in corpus_language_order:
            corpus_language_order.append(repo_language)

        repo_profile_rows.append(
            f"{_latex_escape(repo_display_name)} & {_latex_escape(repo_language)} {row_end}"
        )

    if not repo_profile_rows:
        repo_profile_rows.append(
            f"no\\_data & Unknown {row_end}"
        )

    corpus_language_text = ", ".join(corpus_language_order) if corpus_language_order else "not-specified"

    lane_rows: List[str] = []
    for lane in lanes:
        s = lane.summary
        row = (
            f"{_latex_escape(lane.lane)} & {_latex_escape(lane.track)} & {_latex_escape(lane.status)} & "
            f"{s.get('passed', 0)} & {s.get('failed', 0)} & {s.get('skipped', 0)} & {lane.duration_seconds:.2f} {row_end}"
        )
        lane_rows.append(row)

    if not lane_rows:
        lane_rows.append(f"No benchmark lanes executed & - & - & 0 & 0 & 0 & 0.00 {row_end}")

    workflow_summary = _summarize_workflow_agents(lanes)
    workflow_rows: List[str] = []
    for key, label in (
        ("comments_agent", "Comments Agent"),
        ("changelog_agent", "Changelog Agent"),
    ):
        info = workflow_summary.get(key, {})
        workflow_rows.append(
            f"{_latex_escape(label)} & {_latex_escape(info.get('status', 'not-run'))} & "
            f"{float(info.get('pass_rate', 0.0)):.4f} & {int(info.get('passed', 0))} & {int(info.get('failed', 0))} {row_end}"
        )

    category_rows: List[str] = []
    for name, score in sorted(category_averages.items()):
        category_rows.append(f"{_latex_escape(name)} & {float(score):.4f} {row_end}")
    if not category_rows:
        category_rows.append(f"no\\_data & 0.0000 {row_end}")

    cohort_rows: List[str] = []
    for cohort_name in ("initialize", "update", "unknown"):
        if cohort_name not in cohorts:
            continue
        cohort = cohorts[cohort_name]
        cohort_rows.append(
            f"{_latex_escape(cohort_name)} & {int(cohort.get('repo_count', 0))} & {float(cohort.get('overall_average', 0.0)):.4f} {row_end}"
        )
    if not cohort_rows:
        cohort_rows.append(f"no\\_data & 0 & 0.0000 {row_end}")

    api_t = _coefficient("api", "top_level_presence", 0.20)
    api_v = _coefficient("api", "openapi_version_valid", 0.10)
    api_e = _coefficient("api", "endpoint_coverage", 0.15)
    api_d = _coefficient("api", "operation_density", 0.15)
    api_s = _coefficient("api", "summary_ratio", 0.15)
    api_r = _coefficient("api", "description_ratio", 0.10)
    api_p = _coefficient("api", "responses_ratio", 0.15)
    api_truth_w = _truth_weight("api", 0.12)

    readme_c = _coefficient("readme", "section_coverage", 0.45)
    readme_b = _coefficient("readme", "code_block_presence", 0.15)
    readme_h = _coefficient("readme", "heading_count_score", 0.15)
    readme_r = _coefficient("readme", "readability_proxy", 0.15)
    readme_l = _coefficient("readme", "length_score", 0.10)
    readme_truth_w = _truth_weight("readme", 0.10)

    uml_y = _coefficient("uml", "syntax_ratio", 0.30)
    uml_n = _coefficient("uml", "non_empty_ratio", 0.15)
    uml_f = _coefficient("uml", "error_free_ratio", 0.15)
    uml_q = _coefficient("uml", "relation_ratio", 0.10)
    uml_v = _coefficient("uml", "svg_render_success_ratio", 0.30)
    uml_truth_w = _truth_weight("uml", 0.15)

    orch_f = _coefficient("orchestration", "field_presence", 0.15)
    orch_t = _coefficient("orchestration", "task_type_valid", 0.10)
    orch_d = _coefficient("orchestration", "documentation_present", 0.15)
    orch_a = _coefficient("orchestration", "cross_artifact_consistency", 0.15)
    orch_s = _coefficient("orchestration", "doc_synth_status", 0.15)
    orch_m = _coefficient("orchestration", "metadata_presence", 0.10)
    orch_c = _coefficient("orchestration", "comments_agent_status", 0.10)
    orch_g = _coefficient("orchestration", "changelog_agent_status", 0.10)

    retrieval_f = _coefficient("retrieval", "file_hit_rate", 0.30)
    retrieval_y = _coefficient("retrieval", "symbol_hit_rate", 0.25)
    retrieval_s = _coefficient("retrieval", "span_hit_rate", 0.25)
    retrieval_c = _coefficient("retrieval", "coverage_ratio", 0.10)
    retrieval_p = _coefficient("retrieval", "precision_ratio", 0.10)

    overall_api_w = _category_weight("api", 0.35)
    overall_readme_w = _category_weight("readme", 0.30)
    overall_uml_w = _category_weight("uml", 0.20)
    overall_orch_w = _category_weight("orchestration", 0.15)
    overall_retrieval_w = _category_weight("retrieval", 0.15)

    policy_mode = str(renderability_policy.get("mode", "hard_cap")).strip().lower()
    hard_cap = float(renderability_policy.get("hard_cap", 0.70))
    soft_alpha = float(renderability_policy.get("soft_penalty_alpha", 0.20))

    if policy_mode == "soft_penalty":
        renderability_equation = (
            "\\begin{equation}\n"
            f"S_{{uml}}^{{final}} = S_{{uml}} \\cdot (1 - {_fmt(soft_alpha)}(1 - V))\n"
            "\\end{equation}"
        )
        renderability_text = (
            f"with soft renderability penalty coefficient $\\alpha={_fmt(soft_alpha)}$ applied when render success is below 1.0."
        )
    else:
        renderability_equation = (
            "\\begin{equation}\n"
            f"S_{{uml}}^{{final}} = \\min(S_{{uml}}, {_fmt(hard_cap)}) \\quad \\mathrm{{if~}} V < 1.0\n"
            "\\end{equation}"
        )
        renderability_text = (
            f"with hard renderability cap ${_fmt(hard_cap)}$ applied when render success is below 1.0."
        )

    profile_name = str(metric_profile.get("profile_name", "unknown-profile"))
    profile_version = str(metric_profile.get("profile_version", "unknown-version"))
    derivation_method = _latex_escape(derivation.get("method", "unspecified"))
    derivation_source = _latex_escape(derivation.get("source", "unspecified"))
    derivation_notes = _latex_escape(derivation.get("notes", "none"))

    llm_backend = _latex_escape(model_spec.get("llm_backend") or "not-configured")
    generator_model = _latex_escape(model_spec.get("openrouter_model") or model_spec.get("ragas_model") or "not-configured")
    judge_model = _latex_escape(model_spec.get("openrouter_eval_model") or "not-configured")
    judge_models = _latex_escape(model_spec.get("judge_models") or "not-configured")
    local_hf_model = _latex_escape(model_spec.get("local_hf_model") or "not-configured")

    comparison_section = ""
    if isinstance(multi_model_comparison, dict):
        comparison_rows: List[str] = []
        for row in multi_model_comparison.get("rows", []):
            if not isinstance(row, dict):
                continue
            comparison_rows.append(
                f"{int(row.get('rank', 0))} & {_latex_escape(row.get('model', 'unknown-model'))} & "
                f"{_safe_float(row.get('composite_score')):.4f} & "
                f"{_safe_float(row.get('workflow_combined')):.4f} & "
                f"{_safe_float(row.get('comments_pass_rate')):.4f} & "
                f"{_safe_float(row.get('changelog_pass_rate')):.4f} & "
                f"{int(row.get('passed_lanes', 0))} & {int(row.get('failed_lanes', 0))} & "
                f"{int(row.get('skipped_lanes', 0))} & {int(row.get('return_code', 0))} {row_end}"
            )

        if not comparison_rows:
            comparison_rows.append(f"1 & no\\_data & 0.0000 & 0.0000 & 0.0000 & 0.0000 & 0 & 0 & 0 & 0 {row_end}")

        tie_models = multi_model_comparison.get("tied_top_models", [])
        tie_model_text = ", ".join(_latex_escape(model) for model in tie_models) if tie_models else "none"
        recommendation_note = (
            f"Based on the highest and best result from the LLM models evals, we will use model \\texttt{{{_latex_escape(multi_model_comparison.get('recommended_model', 'unknown-model'))}}} "
            f"with an overall multi-agent composite workflow score of {float(_safe_float(multi_model_comparison.get('recommended_composite_score'))):.4f}."
        )
        if bool(multi_model_comparison.get("is_tie", False)):
            recommendation_note += (
                f" Top models are tied ({tie_model_text}); recommendation uses deterministic tie-break ordering "
                "until additional update-focused smoke benchmarks and non-skipped RAGAS lanes increase discriminative signal."
            )
        if bool(multi_model_comparison.get("insufficient_signal", False)):
            recommendation_note += " Signal confidence is limited because one or more benchmark lanes were skipped for all models."

        source_path_raw = str(multi_model_comparison.get("source_path") or "not-provided")
        source_path = _latex_escape(source_path_raw.replace("\\", "/"))
        formula = _latex_escape(multi_model_comparison.get("scoring_formula") or "not-provided")

        comparison_section = f"""
\\subsubsection{{Cross-Model Comparison and Recommendation}}
The latest multi-model benchmark summary was used to rank candidate models for deployment guidance.

\\begin{{table}}[h]
\\centering
\\caption{{Cross-model benchmark comparison}}
\\footnotesize
\\begin{{tabular}}{{rlllllllll}}
\\hline
Rank & Model & Comp. Score & Workflow & Comm. & Chlog & Passed & Failed & Skipped & Ret. Code \\\\
\\hline
{chr(10).join(comparison_rows)}
\\hline
\\end{{tabular}}
\\end{{table}}

Scoring formula: {formula}.
Source summary: \\texttt{{{source_path}}}.

{recommendation_note}
"""
    else:
        comparison_section = """
\\subsubsection{Cross-Model Comparison and Recommendation}
Cross-model comparison data is not available in the current run context. Provide a multi-model summary artifact to generate model ranking and deployment recommendation.
"""

    latex = f"""% Auto-generated by scripts/run_evaluation_suite.py. Do not edit manually.
\\section{{Evaluation}}

\\subsection{{Evaluation Objectives and Research Questions}}
We evaluate the multi-agent documentation system through a unified protocol that keeps deterministic artifact scoring and LLM-as-judge benchmarking semantically close while preserving methodological traceability.
The protocol addresses three core research questions:
\\begin{{enumerate}}
  \\item How strong is generated documentation quality under deterministic, reproducible scoring across API, README, UML, orchestration metadata, and retrieval evidence?
  \\item How do LLM-as-judge benchmark lanes assess quality for key generation agents (API, README, UML) and workflow agents (comments, changelog)?
  \\item Are initialize and update lifecycle cohorts comparably measurable under one comprehensive evaluation surface?
\\end{{enumerate}}

\\subsection{{Unified Evaluation Tracks}}
We execute two synchronized tracks:
\\begin{{itemize}}
  \\item \\textbf{{Deterministic runtime track}}: file-based evaluator over saved artifacts (no runtime LLM calls).
  \\item \\textbf{{Benchmark track}}: pytest-based benchmark lanes including RAGAS/LLM-as-judge for API/README/UML and workflow benchmarks for comments/changelog.
\\end{{itemize}}

\\subsection{{Evaluation Model Specifications}}
Benchmark and judge models are configured via environment-driven model selection and captured in the merged report metadata.
\\begin{{itemize}}
    \\item Backend: {llm_backend}
    \\item Generator model: {generator_model}
    \\item Primary judge model: {judge_model}
    \\item Declared judge-model set for comparison: {judge_models}
    \\item Local fallback model: {local_hf_model}
\\end{{itemize}}

\\subsection{{Coefficient Derivation and Calibration Status}}
Active metric profile: \\texttt{{{_latex_escape(profile_name)}}} (version {_latex_escape(profile_version)}).
Derivation metadata: method={derivation_method}, source={derivation_source}.
Calibration note: {derivation_notes}

\\subsection{{Deterministic Criteria and Metric Design}}
Deterministic evaluation is category-specific with normalized score range $[0,1]$ and optional truthfulness blending via entity existence-ratio against knowledge-graph inventories.

\\subsubsection{{API Documentation Score}}
\\begin{{equation}}
B_{{api}} = {_fmt(api_t)}T + {_fmt(api_v)}V + {_fmt(api_e)}E + {_fmt(api_d)}D + {_fmt(api_s)}S + {_fmt(api_r)}R + {_fmt(api_p)}P
\\end{{equation}}
\\begin{{equation}}
S_{{api}} = {_fmt(1.0 - api_truth_w)}B_{{api}} + {_fmt(api_truth_w)}X_{{api}}
\\end{{equation}}
where $T$ is top-level presence, $V$ OpenAPI version validity, $E$ endpoint coverage, $D$ operation density, $S$ summary ratio, $R$ description ratio, $P$ responses ratio, and $X_{{api}}$ truthfulness existence-ratio.

\\subsubsection{{README Documentation Score}}
\\begin{{equation}}
B_{{readme}} = {_fmt(readme_c)}C + {_fmt(readme_b)}B + {_fmt(readme_h)}H + {_fmt(readme_r)}R + {_fmt(readme_l)}L
\\end{{equation}}
\\begin{{equation}}
S_{{readme}} = {_fmt(1.0 - readme_truth_w)}B_{{readme}} + {_fmt(readme_truth_w)}X_{{readme}}
\\end{{equation}}
where $C$ is section coverage, $B$ code-block presence, $H$ heading score, $R$ readability proxy, $L$ length score, and $X_{{readme}}$ truthfulness existence-ratio.

\\subsubsection{{UML Score with Renderability Gate}}
\\begin{{equation}}
B_{{uml}} = {_fmt(uml_y)}Y + {_fmt(uml_n)}N + {_fmt(uml_f)}F + {_fmt(uml_q)}Q + {_fmt(uml_v)}V
\\end{{equation}}
\\begin{{equation}}
S_{{uml}} = {_fmt(1.0 - uml_truth_w)}B_{{uml}} + {_fmt(uml_truth_w)}X_{{uml}}
\\end{{equation}}
{renderability_equation}
{renderability_text}
where $Y$ is syntax ratio, $N$ non-empty ratio, $F$ error-free ratio, $Q$ relation signal ratio, $V$ SVG render success ratio, and $X_{{uml}}$ truthfulness existence-ratio.

\\subsubsection{{Orchestration Metadata Score}}
\\begin{{equation}}
S_{{orch}} = {_fmt(orch_f)}F + {_fmt(orch_t)}T + {_fmt(orch_d)}D + {_fmt(orch_a)}A + {_fmt(orch_s)}S + {_fmt(orch_m)}M + {_fmt(orch_c)}C + {_fmt(orch_g)}G
\\end{{equation}}
where $F$ is field presence, $T$ task-type validity, $D$ documentation presence, $A$ cross-artifact consistency, $S$ doc-synth status, $M$ metadata presence, $C$ comments-agent status proxy, and $G$ changelog-agent status proxy.

\\subsubsection{{Retrieval/Context Quality Score}}
\\begin{{equation}}
S_{{retrieval}} = {_fmt(retrieval_f)}F + {_fmt(retrieval_y)}Y + {_fmt(retrieval_s)}S + {_fmt(retrieval_c)}C + {_fmt(retrieval_p)}P
\\end{{equation}}
where $F$ is file hit rate, $Y$ symbol hit rate, $S$ span hit rate, $C$ coverage ratio, and $P$ precision ratio.

\\subsubsection{{Overall Deterministic Score}}
\\begin{{equation}}
S_{{overall}} = \\frac{{\\sum_i w_i S_i}}{{\\sum_i w_i}}
\\end{{equation}}
Default weights are: API ${_fmt(overall_api_w)}$, README ${_fmt(overall_readme_w)}$, UML ${_fmt(overall_uml_w)}$, orchestration ${_fmt(overall_orch_w)}$, and retrieval ${_fmt(overall_retrieval_w)}$.

\\subsection{{Rubric Mapping and Terminology}}
Normalized deterministic scores map to a five-level rubric scale: very poor, weak, acceptable, good, and excellent.
We use the following research terms across both tracks: truthfulness existence-ratio, retrieval hit-rate family (file/symbol/span), renderability gate, confidence proxy, and lifecycle cohort analysis.

\\subsection{{Repository Evaluation Corpus}}
This evaluation run covers {det_repo_count} repositories spanning {_latex_escape(corpus_language_text)}.

\\begin{{table}}[h]
\\centering
\\caption{{Repository corpus used in this evaluation run}}
\\small
\\begin{{tabular}}{{ll}}
\\hline
Repository & Primary Language \\\\
\\hline
{chr(10).join(repo_profile_rows)}
\\hline
\\end{{tabular}}
\\end{{table}}

\\subsection{{Results}}

\\subsubsection{{Deterministic Runtime Results}}
Repositories evaluated: {det_repo_count}. Overall average score: {float(det_overall_avg):.4f}.

\\begin{{table}}[h]
\\centering
\\caption{{Deterministic category averages}}
\\begin{{tabular}}{{lr}}
\\hline
Category & Average Score \\\\
\\hline
{chr(10).join(category_rows)}
\\hline
\\end{{tabular}}
\\end{{table}}

\\begin{{table}}[h]
\\centering
\\caption{{Lifecycle cohort summary (deterministic track)}}
\\begin{{tabular}}{{lrr}}
\\hline
Cohort & Repo Count & Overall Average \\\\
\\hline
{chr(10).join(cohort_rows)}
\\hline
\\end{{tabular}}
\\end{{table}}

\\subsubsection{{Benchmark Lane Results}}
Benchmark lanes were executed under one orchestrated run to keep agent-level benchmarking aligned with deterministic scoring context.

\\begin{{table}}[h]
\\centering
\\caption{{Benchmark lane execution summary}}
\\small
\\begin{{tabular}}{{llllrrr}}
\\hline
Lane & Track & Status & Passed & Failed & Skipped & Time (s) \\\\
\\hline
{chr(10).join(lane_rows)}
\\hline
\\end{{tabular}}
\\end{{table}}

\\begin{{table}}[h]
\\centering
\\caption{{Workflow benchmark summary (comments/changelog)}}
\\begin{{tabular}}{{llrrr}}
\\hline
Agent & Status & Pass Rate & Passed & Failed \\\\
\\hline
{chr(10).join(workflow_rows)}
\\hline
\\end{{tabular}}
\\end{{table}}

Combined workflow pass-rate proxy: {float(workflow_summary.get("combined_pass_rate", 0.0)):.4f}.

{comparison_section}

\\subsection{{Reproducibility and Execution Notes}}
All outputs are generated from one comprehensive execution surface:
\\begin{{itemize}}
  \\item Deterministic report JSON
  \\item Benchmark lane report JSON
  \\item Merged comprehensive report JSON
  \\item This LaTeX section file
\\end{{itemize}}
This design prevents command fragmentation, reduces methodological drift between eval and benchmark outputs, and improves reproducibility for research reporting.
"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(latex, encoding="utf-8")


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    """Write a JSON object to disk with parent-directory creation."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _summarize_lanes(lanes: List[LaneResult]) -> Dict[str, Any]:
    """Aggregate lane execution statuses and pytest counts across all lanes."""
    status_counts: Dict[str, int] = {}
    for lane in lanes:
        status_counts[lane.status] = status_counts.get(lane.status, 0) + 1
    return {
        "lane_count": len(lanes),
        "status_counts": status_counts,
        "total_passed_tests": sum(l.summary.get("passed", 0) for l in lanes),
        "total_failed_tests": sum(l.summary.get("failed", 0) for l in lanes),
        "total_skipped_tests": sum(l.summary.get("skipped", 0) for l in lanes),
        "total_errors": sum(l.summary.get("errors", 0) for l in lanes),
        "workflow_agents": _summarize_workflow_agents(lanes),
    }


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for suite mode, inputs, and output naming."""
    parser = argparse.ArgumentParser(
        description="Run comprehensive evaluation suite: deterministic eval + benchmark lanes + merged report + LaTeX section."
    )
    parser.add_argument(
        "--mode",
        choices=["comprehensive", "deterministic-only", "benchmarks-only", "report-only"],
        default="comprehensive",
        help="Execution mode for the suite.",
    )
    parser.add_argument(
        "--artifacts-root",
        type=Path,
        default=PROJECT_ROOT / "tests" / "artifacts" / "orchestrator",
        help="Artifacts root passed to deterministic evaluator.",
    )
    parser.add_argument(
        "--include-experiments",
        action="store_true",
        help="Include experiments/* artifacts in deterministic run.",
    )
    parser.add_argument(
        "--output-prefix",
        type=str,
        default="latest",
        help="Output filename prefix for generated reports.",
    )
    parser.add_argument(
        "--metric-profile",
        type=Path,
        default=None,
        help="Optional metric profile JSON passed to deterministic evaluator.",
    )
    parser.add_argument(
        "--multi-model-summary",
        type=Path,
        default=None,
        help="Optional multi-model benchmark summary JSON used for cross-model comparison in LaTeX.",
    )
    return parser.parse_args()


def main() -> int:
    """Run suite flow, write reports, generate LaTeX, and return exit code."""
    args = parse_args()
    os.environ["EVAL_OUTPUT_PREFIX"] = args.output_prefix
    model_spec = _collect_model_spec_metadata()

    deterministic_path = EVALS_OUTPUT_DIR / f"{args.output_prefix}_deterministic_report.json"
    benchmark_path = EVALS_OUTPUT_DIR / f"{args.output_prefix}_benchmark_report.json"
    merged_path = EVALS_OUTPUT_DIR / f"{args.output_prefix}_comprehensive_evaluation.json"
    latex_path = DOCS_EVAL_DIR / "Evaluation.tex"

    deterministic_block: Dict[str, Any] = {
        "status": "not-run",
        "report": None,
        "report_path": str(deterministic_path),
    }

    lanes: List[LaneResult] = []
    multi_model_summary_payload, multi_model_summary_path = _resolve_multi_model_summary_payload(
        args.multi_model_summary,
        output_prefix=args.output_prefix,
    )
    multi_model_comparison = _extract_multi_model_comparison(
        multi_model_summary_payload,
        multi_model_summary_path,
    )

    if args.mode in {"comprehensive", "deterministic-only"}:
        deterministic_block = _run_deterministic_eval(
            artifacts_root=args.artifacts_root,
            output_path=deterministic_path,
            include_experiments=args.include_experiments,
            metric_profile_path=args.metric_profile,
        )
    elif args.mode == "report-only":
        deterministic_payload, deterministic_error = _load_json(deterministic_path)
        if isinstance(deterministic_payload, dict):
            deterministic_block = {
                "status": "loaded",
                "return_code": 0,
                "duration_seconds": 0.0,
                "stdout_tail": "",
                "stderr_tail": "",
                "report_path": str(deterministic_path),
                "report": deterministic_payload,
                "load_error": None,
            }
        else:
            deterministic_block = {
                "status": "missing",
                "return_code": 1,
                "duration_seconds": 0.0,
                "stdout_tail": "",
                "stderr_tail": "",
                "report_path": str(deterministic_path),
                "report": None,
                "load_error": deterministic_error,
            }

    if args.mode in {"comprehensive", "benchmarks-only"}:
        for lane in _build_benchmark_lanes():
            lanes.append(_run_lane(lane))
    elif args.mode == "report-only":
        if benchmark_path.exists():
            try:
                benchmark_data = json.loads(benchmark_path.read_text(encoding="utf-8"))
                for l in benchmark_data.get("lanes", []):
                    lanes.append(LaneResult(**l))
            except Exception:
                pass

    benchmark_report = {
        "generated_at": _now_iso(),
        "suite_version": "comprehensive-eval-v1",
        "mode": args.mode,
        "model_spec": model_spec,
        "lanes": [asdict(lane) for lane in lanes],
        "summary": _summarize_lanes(lanes),
    }

    merged_report = {
        "generated_at": _now_iso(),
        "suite_version": "comprehensive-eval-v1",
        "mode": args.mode,
        "paths": {
            "deterministic_report": str(deterministic_path),
            "benchmark_report": str(benchmark_path),
            "merged_report": str(merged_path),
            "evaluation_tex": str(latex_path),
        },
        "model_spec": model_spec,
        "methodology": {
            "tracks": {
                "deterministic_runtime": {
                    "description": "Artifact-based deterministic scoring with category equations and rubric mapping.",
                    "uses_llm_judge": False,
                },
                "benchmark_lanes": {
                    "description": "pytest benchmark lanes including RAGAS/LLM-as-judge (API/README/UML) and workflow benchmarks (comments/changelog).",
                    "uses_llm_judge": True,
                },
            },
            "terminology": [
                "truthfulness existence-ratio",
                "retrieval file/symbol/span hit rates",
                "renderability gate",
                "confidence proxy",
                "lifecycle cohort analysis",
            ],
        },
        "deterministic": deterministic_block,
        "benchmarks": benchmark_report,
        "cross_model_comparison": multi_model_comparison,
    }

    _write_json(benchmark_path, benchmark_report)
    _write_json(merged_path, merged_report)

    deterministic_report_payload = deterministic_block.get("report")
    if not isinstance(deterministic_report_payload, dict):
        deterministic_report_payload = None

    _generate_evaluation_latex(
        output_path=latex_path,
        deterministic_report=deterministic_report_payload,
        lanes=lanes,
        model_spec=model_spec,
        multi_model_comparison=multi_model_comparison,
    )

    print("Comprehensive evaluation suite finished.")
    print(f"Deterministic report: {deterministic_path}")
    print(f"Benchmark report:     {benchmark_path}")
    print(f"Merged report:        {merged_path}")
    print(f"Evaluation LaTeX:     {latex_path}")

    det_status = deterministic_block.get("status", "not-run")
    lane_summary = benchmark_report["summary"]["status_counts"]
    print(f"Deterministic status: {det_status}")
    print(f"Benchmark statuses:   {lane_summary}")

    if det_status == "failed" and args.mode in {"comprehensive", "deterministic-only"}:
        return 1

    any_failed_lane = any(l.status in {"failed", "timeout"} for l in lanes)
    if any_failed_lane and args.mode in {"comprehensive", "benchmarks-only"}:
        return 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
