"""Calibrate evaluation metric profiles from benchmark lane proxy signals.

This script aligns deterministic evaluator coefficients with benchmark-lane outcomes
from API/README/UML RAGAS lanes plus workflow lanes (comments/changelog).
It performs random-search optimization with regularization and writes:
1) a calibrated profile JSON for eval runtime
2) a calibration diagnostics report JSON for reproducibility
"""

from __future__ import annotations

import argparse
import json
import random
import statistics
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evals.metric_profile import DEFAULT_METRIC_PROFILE, normalize_metric_profile


OUTPUT_DIR = PROJECT_ROOT / "evals" / "output"
WORKFLOW_TARGET_PREFIX = "orchestration_metric::"
VALID_LIFECYCLE_SCOPES = {"all", "initialize", "update"}


def _load_json(path: Path) -> Dict[str, Any]:
    """Load a JSON file and enforce object-shaped root payloads."""
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError(f"JSON root must be an object: {path}")
    return payload


def _normalize_score(value: float) -> float:
    """Normalize heterogeneous score scales into [0, 1]."""
    numeric = float(value)
    if numeric > 1.0 and numeric <= 5.0:
        numeric = numeric / 5.0
    elif numeric > 5.0 and numeric <= 10.0:
        numeric = numeric / 10.0
    elif numeric > 10.0 and numeric <= 100.0:
        numeric = numeric / 100.0
    if numeric < 0.0:
        return 0.0
    if numeric > 1.0:
        return 1.0
    return numeric


def _iter_numeric_scores(payload: Any, key_hint: str = "") -> Iterable[float]:
    """Recursively yield plausible score-like numeric values from nested payloads."""
    if isinstance(payload, dict):
        for key, value in payload.items():
            lowered = str(key).lower()
            if isinstance(value, (int, float)) and any(tok in lowered for tok in ("score", "average", "overall", "final")):
                yield _normalize_score(float(value))
            yield from _iter_numeric_scores(value, lowered)
    elif isinstance(payload, list):
        for item in payload:
            yield from _iter_numeric_scores(item, key_hint)


def _extract_api_target(lane: Dict[str, Any]) -> Optional[float]:
    """Extract API quality target from API benchmark artifact payload."""
    artifacts = lane.get("artifacts", {}) if isinstance(lane, dict) else {}
    eval_results = artifacts.get("evaluation_results") if isinstance(artifacts, dict) else None
    if isinstance(eval_results, dict):
        if "average_score" in eval_results:
            return _normalize_score(float(eval_results["average_score"]))
        scores = list(_iter_numeric_scores(eval_results))
        if scores:
            return float(statistics.mean(scores))
    return None


def _extract_ragas_target(lane: Dict[str, Any]) -> Optional[float]:
    """Extract README/UML target from generic RAGAS lane artifact payload."""
    artifacts = lane.get("artifacts", {}) if isinstance(lane, dict) else {}
    report = artifacts.get("ragas_report") if isinstance(artifacts, dict) else None
    if report is None:
        return None
    scores = list(_iter_numeric_scores(report))
    if not scores:
        return None
    return float(statistics.mean(scores))


def _lane_pass_rate(lane: Dict[str, Any]) -> Optional[float]:
    """Compute a pass-rate proxy for a benchmark lane from pytest summary counts."""
    summary = lane.get("summary", {}) if isinstance(lane, dict) else {}
    passed = float(summary.get("passed", 0))
    failed = float(summary.get("failed", 0))
    total = passed + failed
    if total <= 0:
        return None
    return passed / total


def _canonicalize_lifecycle_scope(scope: Any) -> str:
    """Normalize lifecycle scope labels to one of all/initialize/update."""
    value = str(scope or "").strip().lower()
    return value if value in VALID_LIFECYCLE_SCOPES else "all"


def _candidate_orchestration_metric_keys(agent_alias: str) -> List[str]:
    """Generate likely deterministic orchestration metric names for an alias."""
    alias = str(agent_alias or "").strip().lower()
    if not alias:
        return []

    candidates: List[str] = []
    if alias.endswith("_status"):
        candidates.append(alias)
    if alias.endswith("_agent"):
        candidates.append(f"{alias}_status")
        candidates.append(f"{alias[:-6]}_status")
    else:
        candidates.append(f"{alias}_agent_status")
        candidates.append(f"{alias}_status")

    deduped: List[str] = []
    for key in candidates:
        normalized = key.strip().lower()
        if normalized and normalized not in deduped:
            deduped.append(normalized)
    return deduped


def _infer_orchestration_metric_key_from_lane(lane: Dict[str, Any]) -> Optional[str]:
    """Infer target orchestration metric key for a workflow benchmark lane."""
    mapping = lane.get("target_mapping") if isinstance(lane, dict) else None
    if isinstance(mapping, dict):
        explicit = mapping.get("orchestration_metric_key")
        if isinstance(explicit, str) and explicit.strip():
            return explicit.strip().lower()

    lane_name = str(lane.get("lane", "")).strip().lower() if isinstance(lane, dict) else ""
    if not lane_name:
        return None

    agent_alias = lane_name
    if agent_alias.endswith("_benchmark"):
        agent_alias = agent_alias[: -len("_benchmark")]

    candidates = _candidate_orchestration_metric_keys(agent_alias)
    return candidates[0] if candidates else None


def _infer_lifecycle_scope_for_lane(lane: Dict[str, Any]) -> str:
    """Infer applicable lifecycle scope for a workflow lane."""
    mapping = lane.get("target_mapping") if isinstance(lane, dict) else None
    if isinstance(mapping, dict):
        explicit_scope = _canonicalize_lifecycle_scope(mapping.get("lifecycle_scope"))
        if explicit_scope != "all":
            return explicit_scope

    command = str(lane.get("command", "")).strip().lower() if isinstance(lane, dict) else ""
    if "update" in command and "initialize" not in command:
        return "update"
    return "all"


def _make_workflow_target_key(metric_key: str, lifecycle_scope: str) -> str:
    """Build canonical calibration target key for workflow agent signals."""
    return f"{WORKFLOW_TARGET_PREFIX}{metric_key}::{_canonicalize_lifecycle_scope(lifecycle_scope)}"


def _parse_workflow_target_key(target_key: str) -> Optional[Tuple[str, str]]:
    """Parse workflow target key and return (metric_key, lifecycle_scope)."""
    key = str(target_key or "").strip().lower()
    if not key:
        return None

    if key.startswith(WORKFLOW_TARGET_PREFIX):
        remainder = key[len(WORKFLOW_TARGET_PREFIX) :]
        metric_key, _, raw_scope = remainder.partition("::")
        metric_key = metric_key.strip().lower()
        scope = _canonicalize_lifecycle_scope(raw_scope)
        if metric_key:
            return metric_key, scope

    # Backward-compatible parsing for legacy keys such as orchestration_comments.
    if key.startswith("orchestration_"):
        alias = key[len("orchestration_") :].strip().lower()
        candidates = _candidate_orchestration_metric_keys(alias)
        if candidates:
            return candidates[0], "all"

    return None


def _extract_targets_from_benchmark_report(report: Dict[str, Any]) -> Dict[str, float]:
    """Extract calibration targets from benchmark report lanes.

    Workflow lanes are tracked separately so comments and changelog quality signals
    both influence calibration, rather than being collapsed into one hidden value.
    """
    lanes = report.get("lanes", [])
    if not isinstance(lanes, list):
        lanes = []

    by_name = {
        lane.get("lane"): lane
        for lane in lanes
        if isinstance(lane, dict) and isinstance(lane.get("lane"), str)
    }

    targets: Dict[str, float] = {}

    api_score = _extract_api_target(by_name.get("api_ragas", {}))
    if api_score is not None:
        targets["api"] = api_score

    readme_score = _extract_ragas_target(by_name.get("readme_ragas", {}))
    if readme_score is not None:
        targets["readme"] = readme_score

    uml_score = _extract_ragas_target(by_name.get("uml_ragas", {}))
    if uml_score is not None:
        targets["uml"] = uml_score

    for lane in lanes:
        if not isinstance(lane, dict):
            continue
        if str(lane.get("track", "")).strip().lower() != "workflow_benchmark":
            continue

        pass_rate = _lane_pass_rate(lane)
        if pass_rate is None:
            continue

        metric_key = _infer_orchestration_metric_key_from_lane(lane)
        if not metric_key:
            continue
        lifecycle_scope = _infer_lifecycle_scope_for_lane(lane)
        target_key = _make_workflow_target_key(metric_key, lifecycle_scope)
        targets[target_key] = pass_rate

    return targets


def _merge_target_maps(target_maps: List[Dict[str, float]]) -> Dict[str, float]:
    """Aggregate targets across runs/models using per-key medians."""
    merged: Dict[str, List[float]] = {}
    for target_map in target_maps:
        for category, value in target_map.items():
            merged.setdefault(category, []).append(float(value))

    return {
        category: float(statistics.median(values))
        for category, values in merged.items()
        if values
    }


def _prediction_category_for_target(target_key: str) -> str:
    """Map benchmark target keys to deterministic evaluator category keys."""
    if _parse_workflow_target_key(target_key) is not None:
        return "orchestration"
    return target_key


def _normalize_weight_map(weights: Dict[str, float]) -> Dict[str, float]:
    """Normalize weight map values to sum to 1.0 with zero-safe fallback."""
    total = float(sum(weights.values()))
    if total <= 0.0:
        keys = list(weights.keys())
        if not keys:
            return {}
        fallback = 1.0 / float(len(keys))
        return {key: fallback for key in keys}
    return {key: float(value) / total for key, value in weights.items()}


def _predict_category_average(
    repo_reports: List[Dict[str, Any]],
    category_name: str,
    candidate: Dict[str, Any],
    target_key: Optional[str] = None,
) -> Optional[float]:
    """Predict category average under a candidate metric profile parameter set."""
    values: List[float] = []

    for repo in repo_reports:
        categories = repo.get("categories", {})
        category = categories.get(category_name, {}) if isinstance(categories, dict) else {}
        metrics = category.get("metrics", {}) if isinstance(category, dict) else {}

        if category_name == "orchestration":
            workflow_target = _parse_workflow_target_key(target_key or "")
            if workflow_target is not None:
                workflow_metric_name, lifecycle_scope = workflow_target
                lifecycle_stage = str(repo.get("lifecycle_stage", "")).strip().lower()
                if lifecycle_scope != "all" and lifecycle_stage != lifecycle_scope:
                    continue

                if (
                    isinstance(category, dict)
                    and category.get("available", False)
                    and isinstance(metrics, dict)
                ):
                    orchestr_w = candidate.get("orchestration_metric_weights", {})
                    if isinstance(orchestr_w, dict) and orchestr_w:
                        # Predict the full orchestration score under candidate weights so
                        # that weight perturbations actually affect the loss function.
                        # This mirrors what the live evaluator computes.
                        score = sum(
                            float(w) * float(metrics.get(k, 0.0))
                            for k, w in orchestr_w.items()
                        )
                        values.append(max(0.0, min(1.0, score)))
                    elif workflow_metric_name in metrics:
                        # Fallback: no candidate weights — use the raw metric value.
                        values.append(max(0.0, min(1.0, float(metrics[workflow_metric_name]))))
                    else:
                        values.append(0.0)
                else:
                    # Missing orchestration payload — treated as zero.
                    values.append(0.0)
                continue

            # Non-workflow orchestration target: apply candidate weights to all metrics.
            orchestr_w = candidate.get("orchestration_metric_weights", {})
            if isinstance(orchestr_w, dict) and all(key in metrics for key in orchestr_w):
                score = 0.0
                for key, weight in orchestr_w.items():
                    score += float(weight) * float(metrics.get(key, 0.0))
                score = max(0.0, min(1.0, score))
                values.append(score)
                continue

        if not isinstance(category, dict) or not category.get("available", False):
            continue

        if not isinstance(metrics, dict):
            continue

        if category_name in {"api", "readme", "uml"}:
            base_score = float(metrics.get("base_score", category.get("score", 0.0)))
            existence_ratio = float(metrics.get("existence_ratio", 1.0))
            validated = float(metrics.get("truthfulness_validated", 0.0))
            truth_w = float(candidate["truthfulness_weights"][category_name])

            score = base_score if validated < 0.5 else ((1.0 - truth_w) * base_score + truth_w * existence_ratio)

            if category_name == "uml":
                svg_success = float(metrics.get("svg_render_success_ratio", 1.0))
                if svg_success < 1.0:
                    if candidate["uml_policy_mode"] == "soft_penalty":
                        alpha = float(candidate["uml_soft_alpha"])
                        penalty_factor = max(0.0, min(1.0, 1.0 - alpha * (1.0 - svg_success)))
                        score = score * penalty_factor
                    else:
                        score = min(score, float(candidate["uml_hard_cap"]))

            score = max(0.0, min(1.0, score))
            values.append(score)
            continue

        values.append(float(category.get("score", 0.0)))

    if not values:
        return None
    return float(statistics.mean(values))


def _evaluate_candidate(
    repo_reports: List[Dict[str, Any]],
    benchmark_targets: Dict[str, float],
    baseline: Dict[str, Any],
    candidate: Dict[str, Any],
    regularization: float,
) -> Tuple[float, Dict[str, float]]:
    """Return objective value and target-wise predictions for a candidate profile."""
    predicted: Dict[str, float] = {}
    squared_error = 0.0
    used = 0

    for target_key, target in benchmark_targets.items():
        prediction_category = _prediction_category_for_target(target_key)
        prediction = _predict_category_average(
            repo_reports,
            prediction_category,
            candidate,
            target_key=target_key,
        )
        if prediction is None:
            continue
        predicted[target_key] = prediction
        squared_error += (prediction - target) ** 2
        used += 1

    if used == 0:
        return float("inf"), predicted

    baseline_truth = baseline["truthfulness_weights"]
    penalty = 0.0
    for category in ("api", "readme", "uml"):
        penalty += (candidate["truthfulness_weights"][category] - baseline_truth[category]) ** 2
    for key in baseline["orchestration_metric_weights"]:
        penalty += (
            candidate["orchestration_metric_weights"][key]
            - baseline["orchestration_metric_weights"][key]
        ) ** 2
    penalty += (candidate["uml_hard_cap"] - baseline["uml_hard_cap"]) ** 2

    loss = (squared_error / used) + regularization * penalty
    return loss, predicted


def _sample_candidate(rng: random.Random, baseline: Dict[str, Any]) -> Dict[str, Any]:
    """Sample a candidate parameter set around baseline profile values."""
    raw_orch_weights: Dict[str, float] = {}
    for key, baseline_weight in baseline["orchestration_metric_weights"].items():
        perturb = rng.uniform(0.60, 1.40)
        raw_orch_weights[key] = max(0.0001, baseline_weight * perturb)
    orchestration_metric_weights = _normalize_weight_map(raw_orch_weights)

    truthfulness_weights = {
        "api": max(0.0, min(0.4, baseline["truthfulness_weights"]["api"] + rng.uniform(-0.08, 0.08))),
        "readme": max(0.0, min(0.4, baseline["truthfulness_weights"]["readme"] + rng.uniform(-0.08, 0.08))),
        "uml": max(0.0, min(0.4, baseline["truthfulness_weights"]["uml"] + rng.uniform(-0.08, 0.08))),
    }

    mode = "soft_penalty" if rng.random() < 0.30 else "hard_cap"

    hard_cap = max(0.55, min(0.85, baseline["uml_hard_cap"] + rng.uniform(-0.10, 0.10)))
    soft_alpha = max(0.0, min(1.0, baseline["uml_soft_alpha"] + rng.uniform(-0.20, 0.20)))

    return {
        "orchestration_metric_weights": orchestration_metric_weights,
        "truthfulness_weights": truthfulness_weights,
        "uml_policy_mode": mode,
        "uml_hard_cap": hard_cap,
        "uml_soft_alpha": soft_alpha,
    }


def _default_baseline() -> Dict[str, Any]:
    """Build baseline optimization parameters from default metric profile."""
    baseline_profile = normalize_metric_profile(DEFAULT_METRIC_PROFILE)

    truth = {
        "api": float(baseline_profile["categories"]["api"]["truthfulness_weight"]),
        "readme": float(baseline_profile["categories"]["readme"]["truthfulness_weight"]),
        "uml": float(baseline_profile["categories"]["uml"]["truthfulness_weight"]),
    }

    policy = baseline_profile["categories"]["uml"]["renderability_policy"]
    orchestration_weights = _normalize_weight_map(
        {
            key: float(value)
            for key, value in baseline_profile["categories"]["orchestration"]["base_metric_weights"].items()
        }
    )

    return {
        "orchestration_metric_weights": orchestration_weights,
        "truthfulness_weights": truth,
        "uml_hard_cap": float(policy.get("hard_cap", 0.69)),
        "uml_soft_alpha": float(policy.get("soft_penalty_alpha", 0.20)),
        "uml_policy_mode": str(policy.get("mode", "hard_cap")),
    }


def _build_calibrated_profile(best: Dict[str, Any], seed: int, trials: int, regularization: float) -> Dict[str, Any]:
    """Materialize calibrated optimization parameters back into full profile schema."""
    profile = normalize_metric_profile(DEFAULT_METRIC_PROFILE)

    profile["profile_name"] = "calibrated_proxy_v1"
    profile["profile_version"] = "2.0"
    profile["derivation"] = {
        "method": "proxy_alignment_random_search",
        "source": "benchmark_lane_artifacts_no_human_labels",
        "notes": (
            "Calibrated via proxy alignment against benchmark-lane targets with regularization. "
            "Workflow lanes include comments and changelog independently. "
            f"seed={seed}, trials={trials}, regularization={regularization}."
        ),
    }

    profile["categories"]["orchestration"]["base_metric_weights"] = {
        key: float(value)
        for key, value in best["orchestration_metric_weights"].items()
    }

    profile["categories"]["api"]["truthfulness_weight"] = float(best["truthfulness_weights"]["api"])
    profile["categories"]["readme"]["truthfulness_weight"] = float(best["truthfulness_weights"]["readme"])
    profile["categories"]["uml"]["truthfulness_weight"] = float(best["truthfulness_weights"]["uml"])

    profile["categories"]["uml"]["renderability_policy"] = {
        "mode": str(best["uml_policy_mode"]),
        "hard_cap": float(best["uml_hard_cap"]),
        "soft_penalty_alpha": float(best["uml_soft_alpha"]),
    }

    return normalize_metric_profile(profile)


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for calibration input/output and optimizer settings."""
    parser = argparse.ArgumentParser(
        description="Calibrate metric profile coefficients using benchmark proxy signals (no human labels)."
    )
    parser.add_argument(
        "--comprehensive-report",
        type=Path,
        default=OUTPUT_DIR / "latest_comprehensive_evaluation.json",
        help="Comprehensive evaluation report generated by scripts/run_evaluation_suite.py.",
    )
    parser.add_argument(
        "--multi-model-summary",
        type=Path,
        default=None,
        help="Optional aggregate summary generated by scripts/run_multi_model_benchmarks.py.",
    )
    parser.add_argument(
        "--output-profile",
        type=Path,
        default=OUTPUT_DIR / "calibrated_metric_profile.json",
        help="Where to write calibrated profile JSON.",
    )
    parser.add_argument(
        "--output-report",
        type=Path,
        default=OUTPUT_DIR / "calibration_report.json",
        help="Where to write calibration diagnostics JSON.",
    )
    parser.add_argument("--trials", type=int, default=4000, help="Random-search trial count.")
    parser.add_argument("--seed", type=int, default=42, help="Random seed for reproducibility.")
    parser.add_argument(
        "--regularization",
        type=float,
        default=0.05,
        help="Penalty weight to keep candidate close to baseline profile.",
    )
    return parser.parse_args()


def main() -> int:
    """Run full calibration workflow and persist profile/report outputs."""
    args = parse_args()

    if not args.comprehensive_report.exists():
        print(f"Comprehensive report not found: {args.comprehensive_report}")
        return 1

    comprehensive = _load_json(args.comprehensive_report)
    deterministic_block = comprehensive.get("deterministic", {})
    deterministic_report = deterministic_block.get("report") if isinstance(deterministic_block, dict) else None

    if not isinstance(deterministic_report, dict):
        print("Deterministic report payload missing in comprehensive report.")
        return 1

    repo_reports = deterministic_report.get("repositories", [])
    if not isinstance(repo_reports, list) or not repo_reports:
        print("No deterministic repository reports found for calibration.")
        return 1

    target_maps: List[Dict[str, float]] = []

    if args.multi_model_summary is not None and args.multi_model_summary.exists():
        multi_summary = _load_json(args.multi_model_summary)
        for item in multi_summary.get("results", []):
            if not isinstance(item, dict):
                continue
            benchmark_path = item.get("benchmark_report_path")
            if not benchmark_path:
                continue
            benchmark_file = Path(str(benchmark_path))
            if not benchmark_file.exists():
                continue
            benchmark_report = _load_json(benchmark_file)
            target_map = _extract_targets_from_benchmark_report(benchmark_report)
            if target_map:
                target_maps.append(target_map)
    else:
        benchmark_block = comprehensive.get("benchmarks", {})
        if isinstance(benchmark_block, dict):
            single_target_map = _extract_targets_from_benchmark_report(benchmark_block)
            if single_target_map:
                target_maps.append(single_target_map)

    benchmark_targets = _merge_target_maps(target_maps)

    if not benchmark_targets:
        print("No benchmark targets could be extracted. Run benchmark lanes (preferably multi-model) before calibration.")
        return 2

    baseline = _default_baseline()
    baseline_loss, baseline_pred = _evaluate_candidate(
        repo_reports,
        benchmark_targets,
        baseline,
        baseline,
        regularization=args.regularization,
    )

    rng = random.Random(args.seed)
    best_candidate = dict(baseline)
    best_loss = baseline_loss
    best_prediction = dict(baseline_pred)

    for _ in range(max(1, args.trials)):
        candidate = _sample_candidate(rng, baseline)
        loss, prediction = _evaluate_candidate(
            repo_reports,
            benchmark_targets,
            baseline,
            candidate,
            regularization=args.regularization,
        )
        if loss < best_loss:
            best_loss = loss
            best_candidate = candidate
            best_prediction = prediction

    calibrated_profile = _build_calibrated_profile(
        best_candidate,
        seed=args.seed,
        trials=args.trials,
        regularization=args.regularization,
    )

    target_gaps = {
        key: float(benchmark_targets[key]) - float(best_prediction.get(key, 0.0))
        for key in benchmark_targets
        if key in best_prediction
    }
    unresolved_target_gaps = {
        key: value
        for key, value in target_gaps.items()
        if abs(value) >= 0.15
    }

    calibration_report = {
        "seed": args.seed,
        "trials": args.trials,
        "regularization": args.regularization,
        "benchmark_targets": benchmark_targets,
        "baseline": {
            "loss": baseline_loss,
            "prediction": baseline_pred,
            "candidate": baseline,
        },
        "best": {
            "loss": best_loss,
            "prediction": best_prediction,
            "candidate": best_candidate,
        },
        "improvement": baseline_loss - best_loss,
        "target_gaps": target_gaps,
        "diagnostics": {
            "unresolved_target_gaps": unresolved_target_gaps,
            "note": (
                "Large unresolved gaps usually indicate mismatch between benchmark lane behavior "
                "and deterministic artifact signals available for calibration."
            ),
        },
        "source_reports": {
            "comprehensive_report": str(args.comprehensive_report),
            "multi_model_summary": str(args.multi_model_summary) if args.multi_model_summary else None,
        },
    }

    args.output_profile.parent.mkdir(parents=True, exist_ok=True)
    args.output_report.parent.mkdir(parents=True, exist_ok=True)

    args.output_profile.write_text(json.dumps(calibrated_profile, indent=2), encoding="utf-8")
    args.output_report.write_text(json.dumps(calibration_report, indent=2), encoding="utf-8")

    print(f"Saved calibrated metric profile: {args.output_profile}")
    print(f"Saved calibration report:       {args.output_report}")
    print(f"Baseline loss: {baseline_loss:.6f}")
    print(f"Best loss:     {best_loss:.6f}")
    print(f"Improvement:   {baseline_loss - best_loss:.6f}")
    if unresolved_target_gaps:
        keys = ", ".join(sorted(unresolved_target_gaps))
        print(f"Warning: unresolved target gaps for: {keys}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
