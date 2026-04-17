"""Run evaluation suite across multiple judge models and aggregate outputs.

The script iterates over model IDs, sets `OPENROUTER_EVAL_MODEL` per run,
executes `scripts/run_evaluation_suite.py`, and writes one aggregate summary
to `evals/output/*_multi_model_benchmark_summary.json`.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "evals" / "output"


def _now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def _slugify(value: str) -> str:
    """Convert model identifiers to filesystem-safe lowercase slugs."""
    return re.sub(r"[^a-zA-Z0-9]+", "_", value.strip()).strip("_").lower()


def _load_json(path: Path) -> Dict[str, Any] | None:
    """Load JSON file if present; return None when missing or invalid."""
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:  # pylint: disable=broad-except
        return None


def _safe_float(value: Any, default: float = 0.0) -> float:
    """Convert values to float with default fallback for missing/non-numeric data."""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def _run_subprocess(
    command: List[str],
    *,
    cwd: Path,
    env: Dict[str, str] | None,
    timeout_seconds: int,
) -> Dict[str, Any]:
    """Run a subprocess with timeout and return normalized execution metadata."""
    try:
        proc = subprocess.run(  # noqa: S603
            command,
            cwd=cwd,
            text=True,
            capture_output=True,
            check=False,
            env=env,
            timeout=timeout_seconds,
        )
        return {
            "return_code": proc.returncode,
            "stdout": proc.stdout or "",
            "stderr": proc.stderr or "",
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as exc:
        stdout = exc.stdout if isinstance(exc.stdout, str) else ""
        stderr = exc.stderr if isinstance(exc.stderr, str) else ""
        timeout_note = f"Process timed out after {timeout_seconds} seconds."
        stderr = f"{stderr}\n{timeout_note}" if stderr else timeout_note
        return {
            "return_code": 124,
            "stdout": stdout,
            "stderr": stderr,
            "timed_out": True,
        }


LLM_LANE_WEIGHTS = {
    "api_ragas": 0.40,
    "readme_ragas": 0.20,
    "uml_ragas": 0.40,
}


def _extract_llm_lane_signals(benchmark_report: Dict[str, Any]) -> Dict[str, Any]:
    """Extract per-lane LLM quality and runtime signals from benchmark report."""
    result: Dict[str, Any] = {
        "api_pass_rate": 0.0,
        "readme_pass_rate": 0.0,
        "uml_pass_rate": 0.0,
        "llm_weighted_quality": 0.0,
        "llm_non_timeout_seconds": 0.0,
        "llm_timeout_lanes": 0,
    }
    if not isinstance(benchmark_report, dict):
        return result

    lanes_payload = benchmark_report.get("lanes")
    if not isinstance(lanes_payload, list):
        return result

    lane_map: Dict[str, Dict[str, Any]] = {}
    for lane_payload in lanes_payload:
        if not isinstance(lane_payload, dict):
            continue
        lane_name = str(lane_payload.get("lane") or "")
        if lane_name:
            lane_map[lane_name] = lane_payload

    for lane_name, field_prefix in (("api_ragas", "api"), ("readme_ragas", "readme"), ("uml_ragas", "uml")):
        lane_payload = lane_map.get(lane_name)
        if not isinstance(lane_payload, dict):
            continue

        summary = lane_payload.get("summary")
        if isinstance(summary, dict):
            passed = int(summary.get("passed", 0) or 0)
            failed = int(summary.get("failed", 0) or 0)
            executable = passed + failed
            if executable > 0:
                result[f"{field_prefix}_pass_rate"] = passed / executable

        status = str(lane_payload.get("status") or "").strip().lower()
        if status == "timeout":
            result["llm_timeout_lanes"] += 1
        elif status != "skipped":
            result["llm_non_timeout_seconds"] += _safe_float(lane_payload.get("duration_seconds"), 0.0)

    result["llm_weighted_quality"] = (
        (LLM_LANE_WEIGHTS["api_ragas"] * _safe_float(result.get("api_pass_rate"), 0.0))
        + (LLM_LANE_WEIGHTS["readme_ragas"] * _safe_float(result.get("readme_pass_rate"), 0.0))
        + (LLM_LANE_WEIGHTS["uml_ragas"] * _safe_float(result.get("uml_pass_rate"), 0.0))
    )
    return result


def _build_model_comparison(results: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Compute ranked model comparison and deployment recommendation."""
    rows: List[Dict[str, Any]] = []
    for index, item in enumerate(results):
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

        benchmark_report = item.get("benchmark_report")
        if not isinstance(benchmark_report, dict):
            benchmark_report = None

        if benchmark_report is None:
            benchmark_report_path = item.get("benchmark_report_path")
            if isinstance(benchmark_report_path, Path):
                benchmark_report = _load_json(benchmark_report_path)
            elif isinstance(benchmark_report_path, str) and benchmark_report_path.strip():
                benchmark_report = _load_json(Path(benchmark_report_path))

        llm_signals = _extract_llm_lane_signals(benchmark_report or {})

        rows.append(
            {
                "index": index,
                "model": str(item.get("model") or "unknown-model"),
                "return_code": int(item.get("return_code", 1)),
                "workflow_combined": workflow_combined,
                "comments_pass_rate": comments_pass_rate,
                "changelog_pass_rate": changelog_pass_rate,
                "strict_pass_rate": strict_pass_rate,
                "lane_health": lane_health,
                "passed_lanes": passed_lanes,
                "failed_lanes": failed_lanes,
                "skipped_lanes": skipped_lanes,
                "api_pass_rate": _safe_float(llm_signals.get("api_pass_rate"), 0.0),
                "readme_pass_rate": _safe_float(llm_signals.get("readme_pass_rate"), 0.0),
                "uml_pass_rate": _safe_float(llm_signals.get("uml_pass_rate"), 0.0),
                "llm_weighted_quality": _safe_float(llm_signals.get("llm_weighted_quality"), 0.0),
                "llm_non_timeout_seconds": _safe_float(llm_signals.get("llm_non_timeout_seconds"), 0.0),
                "llm_timeout_lanes": int(llm_signals.get("llm_timeout_lanes", 0) or 0),
                "speed_score": 0.0,
                "timeout_penalty": 0.0,
                "composite_score": 0.0,
            }
        )

    if not rows:
        return {
            "scoring_formula": "0.50*workflow_combined + 0.20*strict_lane_pass_rate + 0.10*lane_health + 0.15*llm_weighted_quality + 0.05*speed_score - 0.05*timeout_penalty; timeout_penalty=llm_timeout_lanes/3",
            "rows": [],
            "recommended_model": None,
            "recommended_composite_score": None,
            "is_tie": False,
            "tied_top_models": [],
            "insufficient_signal": True,
        }

    min_non_timeout_seconds = min(
        (row["llm_non_timeout_seconds"] for row in rows if row["llm_non_timeout_seconds"] > 0),
        default=0.0,
    )

    for row in rows:
        non_timeout_seconds = row["llm_non_timeout_seconds"]
        speed_score = (
            (min_non_timeout_seconds / non_timeout_seconds)
            if (min_non_timeout_seconds > 0 and non_timeout_seconds > 0)
            else 0.0
        )
        timeout_penalty = row["llm_timeout_lanes"] / 3.0
        composite_score = (
            (0.50 * row["workflow_combined"])
            + (0.20 * row["strict_pass_rate"])
            + (0.10 * row["lane_health"])
            + (0.15 * row["llm_weighted_quality"])
            + (0.05 * speed_score)
            - (0.05 * timeout_penalty)
        )

        row["speed_score"] = speed_score
        row["timeout_penalty"] = timeout_penalty
        row["composite_score"] = composite_score

    ranked = sorted(
        rows,
        key=lambda row: (
            -row["composite_score"],
            row["return_code"],
            -row["llm_weighted_quality"],
            -row["speed_score"],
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
        "scoring_formula": "0.50*workflow_combined + 0.20*strict_lane_pass_rate + 0.10*lane_health + 0.15*llm_weighted_quality + 0.05*speed_score - 0.05*timeout_penalty; timeout_penalty=llm_timeout_lanes/3",
        "rows": ranked,
        "recommended_model": recommended["model"],
        "recommended_composite_score": recommended["composite_score"],
        "is_tie": len(tied_top) > 1,
        "tied_top_models": [row["model"] for row in tied_top],
        "insufficient_signal": all(row["skipped_lanes"] > 0 for row in ranked),
    }


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for multi-model benchmark orchestration."""
    parser = argparse.ArgumentParser(
        description="Run benchmark lanes across multiple judge models and aggregate results."
    )
    parser.add_argument(
        "--models",
        type=str,
        required=True,
        help="Comma-separated judge model IDs (for OPENROUTER_EVAL_MODEL).",
    )
    parser.add_argument(
        "--output-prefix-base",
        type=str,
        default="multi_model",
        help="Prefix used for per-model output files.",
    )
    parser.add_argument(
        "--mode",
        choices=["benchmarks-only", "comprehensive"],
        default="benchmarks-only",
        help="Suite mode to run for each model.",
    )
    parser.add_argument(
        "--artifacts-root",
        type=Path,
        default=PROJECT_ROOT / "tests" / "artifacts" / "orchestrator",
        help="Artifacts root forwarded to run_evaluation_suite.py.",
    )
    parser.add_argument(
        "--metric-profile",
        type=Path,
        default=None,
        help="Optional metric profile forwarded to run_evaluation_suite.py.",
    )
    parser.add_argument(
        "--set-generator-model",
        action="store_true",
        help="Also set OPENROUTER_MODEL to the same value as each judge model.",
    )
    parser.add_argument(
        "--suite-timeout-seconds",
        type=int,
        default=5400,
        help="Timeout per model run of run_evaluation_suite.py.",
    )
    parser.add_argument(
        "--final-report-timeout-seconds",
        type=int,
        default=600,
        help="Timeout for the final report-only run.",
    )
    return parser.parse_args()


def main() -> int:
    """Execute the suite per model and persist an aggregate multi-model report."""
    args = parse_args()

    models = [model.strip() for model in args.models.split(",") if model.strip()]
    if not models:
        print("No models provided. Use --models with at least one model ID.")
        return 1

    results: List[Dict[str, Any]] = []

    for model in models:
        slug = _slugify(model)
        output_prefix = f"{args.output_prefix_base}_{slug}"

        command = [
            sys.executable,
            "scripts/run_evaluation_suite.py",
            "--mode",
            args.mode,
            "--artifacts-root",
            str(args.artifacts_root),
            "--output-prefix",
            output_prefix,
        ]
        if args.metric_profile is not None:
            command.extend(["--metric-profile", str(args.metric_profile)])

        env = os.environ.copy()
        env["OPENROUTER_EVAL_MODEL"] = model
        if args.set_generator_model:
            env["OPENROUTER_MODEL"] = model

        run_result = _run_subprocess(
            command,
            cwd=PROJECT_ROOT,
            env=env,
            timeout_seconds=max(60, int(args.suite_timeout_seconds)),
        )
        if run_result["timed_out"]:
            print(f"[{model}] run timed out after {args.suite_timeout_seconds}s")

        benchmark_path = OUTPUT_DIR / f"{output_prefix}_benchmark_report.json"
        merged_path = OUTPUT_DIR / f"{output_prefix}_comprehensive_evaluation.json"
        benchmark_report = _load_json(benchmark_path)

        results.append(
            {
                "model": model,
                "output_prefix": output_prefix,
                "command": " ".join(command),
                "return_code": run_result["return_code"],
                "benchmark_report_path": str(benchmark_path),
                "merged_report_path": str(merged_path),
                "benchmark_summary": (benchmark_report or {}).get("summary", {}),
                "benchmark_status_counts": ((benchmark_report or {}).get("summary", {})).get("status_counts", {}),
                "workflow_agents": ((benchmark_report or {}).get("summary", {})).get("workflow_agents", {}),
                "stdout_tail": run_result["stdout"][-1200:],
                "stderr_tail": run_result["stderr"][-1200:],
            }
        )

        print(f"[{model}] return_code={run_result['return_code']} output_prefix={output_prefix}")

    aggregate = {
        "generated_at": _now_iso(),
        "mode": args.mode,
        "models": models,
        "output_prefix_base": args.output_prefix_base,
        "metric_profile": str(args.metric_profile) if args.metric_profile else None,
        "set_generator_model": bool(args.set_generator_model),
        "results": results,
        "comparison": _build_model_comparison(results),
    }

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    aggregate_path = OUTPUT_DIR / f"{args.output_prefix_base}_multi_model_benchmark_summary.json"
    aggregate_path.write_text(json.dumps(aggregate, indent=2), encoding="utf-8")

    print(f"Saved aggregate multi-model summary: {aggregate_path}")
    comparison = aggregate.get("comparison") if isinstance(aggregate, dict) else None
    
    recommended_prefix = args.output_prefix_base
    if isinstance(comparison, dict):
        recommended = comparison.get("recommended_model")
        if recommended:
            print(f"Recommended model (current signals): {recommended}")
            recommended_prefix = f"{args.output_prefix_base}_{_slugify(recommended)}"
        
    print("\n--- Generating final LaTeX report with complete cross-model data ---")
    final_report_cmd = [
        sys.executable,
        "scripts/run_evaluation_suite.py",
        "--mode",
        "report-only",
        "--output-prefix",
        recommended_prefix,
        "--multi-model-summary",
        str(aggregate_path),
    ]
    final_result = _run_subprocess(
        final_report_cmd,
        cwd=PROJECT_ROOT,
        env=os.environ.copy(),
        timeout_seconds=max(60, int(args.final_report_timeout_seconds)),
    )
    if final_result["timed_out"]:
        print(f"[final-report] timed out after {args.final_report_timeout_seconds}s")

    nonzero = sum(1 for item in results if int(item.get("return_code", 1)) != 0)
    return 0 if nonzero == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
