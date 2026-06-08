"""Unified evaluation suite runner for deterministic, RAGAS, CLEAR, and workflow lanes."""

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
from typing import Any, Dict, List, Optional

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "evals" / "output"
SUITE_VERSION = "comprehensive-eval-v2"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_json(path: Path) -> Dict[str, Any] | None:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _safe_float(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _parse_pytest_summary(stdout: str) -> Dict[str, int]:
    summary = {"passed": 0, "failed": 0, "skipped": 0, "errors": 0, "xfailed": 0, "xpassed": 0}
    match = re.search(
        r"(\d+) passed(?:, (\d+) failed)?(?:, (\d+) skipped)?(?:, (\d+) error)?",
        stdout,
        flags=re.IGNORECASE,
    )
    if match:
        summary["passed"] = int(match.group(1) or 0)
        summary["failed"] = int(match.group(2) or 0)
        summary["skipped"] = int(match.group(3) or 0)
        summary["errors"] = int(match.group(4) or 0)
    return summary


def _lane_status(return_code: int, timed_out: bool) -> str:
    if timed_out:
        return "timeout"
    if return_code == 0:
        return "passed"
    if return_code == 5:
        return "skipped"
    return "failed"


@dataclass
class LaneResult:
    lane: str
    track: str
    status: str
    command: str
    return_code: int
    duration_seconds: float
    summary: Dict[str, int] = field(default_factory=dict)
    artifacts: Dict[str, Any] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)
    target_mapping: Dict[str, Any] = field(default_factory=dict)


LANE_DEFINITIONS: Dict[str, Dict[str, Any]] = {
    "api": {
        "lane": "api_quality_ragas",
        "track": "llm_benchmark",
        "path": "evals/lanes/test_api_quality.py",
        "artifact_suffix": "_api_quality_report.json",
        "target_mapping": {"target_category": "api"},
    },
    "docs": {
        "lane": "readme_quality_ragas",
        "track": "llm_benchmark",
        "path": "evals/lanes/test_readme_quality.py",
        "artifact_suffix": "_docs_quality_report.json",
        "target_mapping": {"target_category": "readme"},
    },
    "uml": {
        "lane": "uml_quality_ragas",
        "track": "llm_benchmark",
        "path": "evals/lanes/test_uml_quality.py",
        "artifact_suffix": "_uml_quality_report.json",
        "target_mapping": {"target_category": "uml"},
    },
    "changelog": {
        "lane": "changelog_quality_ragas",
        "track": "llm_benchmark",
        "path": "evals/lanes/test_changelog_quality.py",
        "artifact_suffix": "_changelog_quality_report.json",
        "target_mapping": {"target_category": "changelog"},
    },
    "comments": {
        "lane": "comments_quality_ragas",
        "track": "llm_benchmark",
        "path": "evals/lanes/test_comments_quality.py",
        "artifact_suffix": "_comments_quality_report.json",
        "target_mapping": {"target_category": "comments"},
    },
    "clear": {
        "lane": "clear_metrics",
        "track": "clear_benchmark",
        "path": "evals/lanes/test_clear_metrics.py",
        "artifact_suffix": "_clear_metrics_report.json",
        "target_mapping": {"target_category": "clear"},
    },
    "comments_workflow": {
        "lane": "comments_agent_benchmark",
        "track": "workflow_benchmark",
        "command": [
            "-m",
            "pytest",
            "tests/doc_synthesizer/test_unit.py",
            "-q",
            "--tb=short",
            "-k",
            "TestInvokeComments or test_bug2_comment_agent_receives_file_changes",
        ],
        "target_mapping": {
            "target_category": "orchestration",
            "orchestration_metric_key": "comments_agent_status",
            "lifecycle_scope": "all",
        },
    },
    "changelog_workflow": {
        "lane": "changelog_agent_benchmark",
        "track": "workflow_benchmark",
        "command": [
            "-m",
            "pytest",
            "tests/orchestrator/test_unit.py",
            "-q",
            "--tb=short",
            "-k",
            "TestRunChangelog or test_both_agents_called_for_update_with_commits or test_changelog_comes_from_changelog_content_key",
        ],
        "target_mapping": {
            "target_category": "orchestration",
            "orchestration_metric_key": "changelog_agent_status",
            "lifecycle_scope": "update",
        },
    },
}


def _run_subprocess(command: List[str], *, timeout_seconds: int = 7200) -> Dict[str, Any]:
    started = time.time()
    try:
        proc = subprocess.run(  # noqa: S603
            command,
            cwd=str(PROJECT_ROOT),
            text=True,
            capture_output=True,
            check=False,
            timeout=max(60, timeout_seconds),
        )
        return {
            "return_code": proc.returncode,
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "timed_out": False,
            "duration_seconds": round(time.time() - started, 2),
        }
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        stderr = exc.stderr if isinstance(exc.stderr, str) else ""
        return {
            "return_code": 124,
            "stdout": stdout,
            "stderr": stderr,
            "timed_out": True,
            "duration_seconds": round(time.time() - started, 2),
        }


def _model_spec() -> Dict[str, Any]:
    return {
        "llm_backend": os.getenv("LLM_BACKEND"),
        "openrouter_model": os.getenv("OPENROUTER_MODEL"),
        "openrouter_eval_model": os.getenv("OPENROUTER_EVAL_MODEL"),
        "ragas_model": os.getenv("RAGAS_MODEL"),
        "local_hf_model": os.getenv("LOCAL_HF_MODEL"),
        "judge_models": os.getenv("BENCHMARK_MODELS"),
    }


def _resolve_prefix(output_prefix: str) -> str:
    return output_prefix.strip() or "latest"


def _artifact_path(prefix: str, suffix: str) -> Path:
    return OUTPUT_DIR / f"{prefix}{suffix}"


def _attach_lane_artifact(lane: LaneResult, prefix: str, suffix: str) -> None:
    path = _artifact_path(prefix, suffix)
    report = _load_json(path)
    lane.artifacts["report_path"] = str(path)
    lane.artifacts["report"] = report
    if report is None:
        lane.artifacts["load_error"] = f"missing or invalid report: {path}"


def _run_lane(definition: Dict[str, Any], *, timeout_seconds: int) -> LaneResult:
    if "command" in definition:
        command = [sys.executable, *definition["command"]]
    else:
        command = [sys.executable, "-m", "pytest", "-q", "--tb=short", definition["path"]]

    run = _run_subprocess(command, timeout_seconds=timeout_seconds)
    summary = _parse_pytest_summary(run["stdout"])
    lane = LaneResult(
        lane=str(definition["lane"]),
        track=str(definition["track"]),
        status=_lane_status(run["return_code"], run["timed_out"]),
        command=" ".join(command),
        return_code=int(run["return_code"]),
        duration_seconds=float(run["duration_seconds"]),
        summary=summary,
        target_mapping=dict(definition.get("target_mapping") or {}),
        notes=[f"stdout_tail: {run['stdout'][-1200:]}"],
    )
    suffix = definition.get("artifact_suffix")
    if suffix:
        prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
        _attach_lane_artifact(lane, prefix, suffix)
    return lane


def _run_deterministic_eval(
    *,
    artifacts_root: Path,
    output_path: Path,
    metric_profile: Path | None,
    timeout_seconds: int,
) -> Dict[str, Any]:
    command = [
        sys.executable,
        "-m",
        "evals.run_evals",
        "--artifacts-root",
        str(artifacts_root),
        "--output",
        str(output_path),
        "--root-only",
    ]
    if metric_profile is not None:
        command.extend(["--metric-profile", str(metric_profile)])

    run = _run_subprocess(command, timeout_seconds=timeout_seconds)
    report = _load_json(output_path)
    return {
        "command": " ".join(command),
        "status": "passed" if run["return_code"] == 0 else "failed",
        "return_code": run["return_code"],
        "duration_seconds": run["duration_seconds"],
        "stdout_tail": run["stdout"][-2000:],
        "stderr_tail": run["stderr"][-2000:],
        "report_path": str(output_path),
        "report": report,
    }


def _summarize_workflow_agents(lanes: List[LaneResult]) -> Dict[str, Any]:
    def _pass_rate(lane_name: str) -> float:
        for lane in lanes:
            if lane.lane != lane_name:
                continue
            passed = int(lane.summary.get("passed", 0) or 0)
            failed = int(lane.summary.get("failed", 0) or 0)
            total = passed + failed
            return (passed / total) if total > 0 else 0.0
        return 0.0

    comments = _pass_rate("comments_agent_benchmark")
    changelog = _pass_rate("changelog_agent_benchmark")
    combined = (comments + changelog) / 2.0 if (comments or changelog) else 0.0
    return {
        "comments_agent": {"pass_rate": comments},
        "changelog_agent": {"pass_rate": changelog},
        "combined_pass_rate": combined,
    }


def _summarize_lanes(lanes: List[LaneResult]) -> Dict[str, Any]:
    status_counts: Dict[str, int] = {}
    for lane in lanes:
        status_counts[lane.status] = status_counts.get(lane.status, 0) + 1
    return {
        "status_counts": status_counts,
        "workflow_agents": _summarize_workflow_agents(lanes),
        "lane_count": len(lanes),
    }


def _extract_multi_model_comparison(payload: Dict[str, Any], _benchmark_report: Dict[str, Any] | None) -> Dict[str, Any]:
    from scripts.run_multi_model_benchmarks import _build_model_comparison

    results = payload.get("results")
    if not isinstance(results, list):
        return {
            "rows": [],
            "recommended_model": None,
            "is_tie": False,
            "tied_top_models": [],
            "insufficient_signal": True,
        }
    return _build_model_comparison(results)


def _print_run_summary(
    *,
    prefix: str,
    deterministic: Dict[str, Any] | None,
    lanes: List[LaneResult],
    benchmark_report_path: Path,
    merged_report_path: Path,
) -> None:
    print("\n" + "=" * 72)
    print("EVALUATION RUN SUMMARY")
    print("=" * 72)
    print(f"Output prefix : {prefix}")
    print(f"Benchmark JSON: {benchmark_report_path}")
    print(f"Merged JSON   : {merged_report_path}")

    if deterministic and isinstance(deterministic.get("report"), dict):
        report = deterministic["report"]
        print("\n[DETERMINISTIC]")
        print(f"  status      : {deterministic.get('status')}")
        print(f"  overall     : {report.get('overall_average_score')}")
        clear_summary = report.get("clear_summary")
        if isinstance(clear_summary, dict):
            print(f"  CLEAR composite (inferred/measured): {clear_summary.get('composite_score')}")
            print(f"  CLEAR source  : {clear_summary.get('source', 'mixed')}")

    print("\n[RAGAS / LLM LANES]")
    for lane in lanes:
        if lane.track != "llm_benchmark":
            continue
        composite = None
        report = lane.artifacts.get("report")
        if isinstance(report, dict):
            composite = report.get("overall_composite") or report.get("average_score")
        print(
            f"  {lane.lane:28} status={lane.status:8} "
            f"composite={composite if composite is not None else 'n/a'}"
        )
        report_path = lane.artifacts.get("report_path")
        if report_path:
            print(f"    -> {report_path}")

    print("\n[CLEAR LANE]")
    for lane in lanes:
        if lane.lane != "clear_metrics":
            continue
        report = lane.artifacts.get("report")
        composite = report.get("overall_composite") if isinstance(report, dict) else None
        print(f"  status={lane.status} composite={composite}")
        if lane.artifacts.get("report_path"):
            print(f"    -> {lane.artifacts['report_path']}")

    workflow = _summarize_workflow_agents(lanes)
    print("\n[WORKFLOW BENCHMARKS]")
    print(f"  comments pass rate : {workflow['comments_agent']['pass_rate']:.2f}")
    print(f"  changelog pass rate: {workflow['changelog_agent']['pass_rate']:.2f}")
    print(f"  combined           : {workflow['combined_pass_rate']:.2f}")
    print("=" * 72 + "\n")


def _selected_lane_keys(lane: str, *, include_workflow: bool) -> List[str]:
    if lane != "all":
        keys = [lane]
    else:
        keys = ["api", "docs", "uml", "changelog", "comments", "clear"]
    if include_workflow and lane in ("all", "workflow"):
        keys.extend(["comments_workflow", "changelog_workflow"])
    return keys


def _resolve_artifacts_root(artifacts_root: Path | None, artifacts_dir: Path | None) -> Path:
    if artifacts_dir is not None:
        orchestrator = artifacts_dir / "orchestrator"
        return orchestrator if orchestrator.exists() else artifacts_dir
    if artifacts_root is not None:
        return artifacts_root
    return PROJECT_ROOT / "tests" / "artifacts" / "orchestrator"


def _write_reports(
    *,
    prefix: str,
    mode: str,
    deterministic: Dict[str, Any] | None,
    lanes: List[LaneResult],
) -> tuple[Path, Path]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    benchmark_path = OUTPUT_DIR / f"{prefix}_benchmark_report.json"
    merged_path = OUTPUT_DIR / f"{prefix}_comprehensive_evaluation.json"
    deterministic_path = OUTPUT_DIR / f"{prefix}_deterministic_report.json"

    benchmark_report = {
        "generated_at": _now_iso(),
        "suite_version": SUITE_VERSION,
        "mode": mode,
        "model_spec": _model_spec(),
        "lanes": [asdict(lane) for lane in lanes],
        "summary": _summarize_lanes(lanes),
    }
    benchmark_path.write_text(json.dumps(benchmark_report, indent=2), encoding="utf-8")

    merged = {
        "generated_at": _now_iso(),
        "suite_version": SUITE_VERSION,
        "mode": mode,
        "paths": {
            "deterministic_report": str(deterministic_path),
            "benchmark_report": str(benchmark_path),
            "merged_report": str(merged_path),
        },
        "model_spec": _model_spec(),
        "deterministic": deterministic,
        "benchmark": benchmark_report,
    }
    merged_path.write_text(json.dumps(merged, indent=2), encoding="utf-8")
    return benchmark_path, merged_path


def _run_report_only(args: argparse.Namespace) -> int:
    prefix = _resolve_prefix(args.output_prefix)
    benchmark_path = OUTPUT_DIR / f"{prefix}_benchmark_report.json"
    merged_path = OUTPUT_DIR / f"{prefix}_comprehensive_evaluation.json"
    benchmark = _load_json(benchmark_path)
    merged = _load_json(merged_path)

    if args.multi_model_summary:
        summary = _load_json(Path(args.multi_model_summary))
        if summary:
            comparison = _extract_multi_model_comparison(summary, benchmark)
            print(json.dumps(comparison, indent=2))
            return 0

    if merged:
        print(json.dumps({"paths": merged.get("paths"), "summary": merged.get("benchmark", {}).get("summary")}, indent=2))
        return 0
    if benchmark:
        print(json.dumps({"summary": benchmark.get("summary"), "paths": {"benchmark_report": str(benchmark_path)}}, indent=2))
        return 0

    print(f"No reports found for prefix '{prefix}' under {OUTPUT_DIR}")
    return 1


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Audoclyphia evaluation suite.")
    parser.add_argument(
        "--mode",
        choices=["comprehensive", "benchmarks-only", "deterministic-only", "report-only"],
        default="comprehensive",
    )
    parser.add_argument("--pass-k", type=int, default=1, help="Judge repetitions for variance tracking.")
    parser.add_argument(
        "--lane",
        type=str,
        default="all",
        choices=["all", "docs", "api", "uml", "changelog", "comments", "clear", "workflow"],
    )
    parser.add_argument("--output-prefix", type=str, default="latest")
    parser.add_argument("--artifacts-root", type=Path, default=None, help="Orchestrator artifacts root for deterministic eval.")
    parser.add_argument(
        "--artifacts-dir",
        type=Path,
        default=None,
        help="Scenario artifact root (sets CROSS_REPO_EVAL_DIR); used by RAGAS lanes.",
    )
    parser.add_argument("--metric-profile", type=Path, default=None)
    parser.add_argument("--multi-model-summary", type=str, default="", help="Used by report-only mode.")
    parser.add_argument("--timeout-seconds", type=int, default=7200)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    prefix = _resolve_prefix(args.output_prefix)

    if args.mode == "report-only":
        return _run_report_only(args)

    os.environ["EVAL_JUDGE_RUNS"] = str(args.pass_k)
    os.environ["EVAL_OUTPUT_PREFIX"] = prefix
    if args.artifacts_dir:
        os.environ["CROSS_REPO_EVAL_DIR"] = str(args.artifacts_dir.resolve())

    artifacts_root = _resolve_artifacts_root(args.artifacts_root, args.artifacts_dir)
    deterministic: Dict[str, Any] | None = None
    lanes: List[LaneResult] = []

    if args.mode in ("comprehensive", "deterministic-only"):
        deterministic_path = OUTPUT_DIR / f"{prefix}_deterministic_report.json"
        deterministic = _run_deterministic_eval(
            artifacts_root=artifacts_root,
            output_path=deterministic_path,
            metric_profile=args.metric_profile,
            timeout_seconds=args.timeout_seconds,
        )

    if args.mode in ("comprehensive", "benchmarks-only"):
        include_workflow = args.mode == "comprehensive"
        for key in _selected_lane_keys(args.lane, include_workflow=include_workflow):
            definition = LANE_DEFINITIONS[key]
            print(f"Running lane: {definition['lane']}")
            lanes.append(_run_lane(definition, timeout_seconds=args.timeout_seconds))

    benchmark_path, merged_path = _write_reports(
        prefix=prefix,
        mode=args.mode,
        deterministic=deterministic,
        lanes=lanes,
    )
    _print_run_summary(
        prefix=prefix,
        deterministic=deterministic,
        lanes=lanes,
        benchmark_report_path=benchmark_path,
        merged_report_path=merged_path,
    )

    failed = 0
    if deterministic and deterministic.get("return_code") not in (0, None):
        failed += 1
    failed += sum(1 for lane in lanes if lane.status == "failed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
