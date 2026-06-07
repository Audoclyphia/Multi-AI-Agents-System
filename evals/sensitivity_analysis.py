"""
Monte Carlo Sensitivity Analysis for Audoclyphia metric parameters.
Replaces the original hash-based deterministic perturbation with proper
random sampling. No subprocess calls — runs in <10 seconds on cached data.

Usage:
    python -m evals.sensitivity_analysis
    python -m evals.sensitivity_analysis --report evals/output/my_report.json
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import spearmanr

from evals.metric_profile import DEFAULT_METRIC_PROFILE

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


# ── helpers ──────────────────────────────────────────────────────────────────

def _load_component_scores(report_path: Path) -> dict[str, dict[str, float]]:
    """
    Pull per-repo, per-category scores from a deterministic report JSON.
    Returns {repo_name: {category: score}} — the category score already
    incorporates the truthfulness blend, so we only re-perturb category weights.
    """
    report = json.loads(report_path.read_text(encoding="utf-8"))
    out: dict[str, dict[str, float]] = {}
    for repo in report.get("repositories", []):
        name = repo.get("repo_name") or repo.get("name", "unknown")
        scores: dict[str, float] = {}
        for cat, data in repo.get("categories", {}).items():
            if isinstance(data, dict) and data.get("available", False):
                scores[cat] = float(data.get("score", 0.0))
        if scores:
            out[name] = scores
    return out


def _weighted_mean(cat_scores: dict[str, float], weights: dict[str, float]) -> float:
    """Weighted average; skips categories missing from cat_scores."""
    num = sum(weights.get(c, 0.0) * s for c, s in cat_scores.items())
    den = sum(weights.get(c, 0.0) for c in cat_scores)
    return num / den if den > 0 else 0.0


# ── core Monte Carlo engine ───────────────────────────────────────────────────

def monte_carlo_category_weights(
    repo_scores: dict[str, dict[str, float]],
    base_weights: dict[str, float],
    n_trials: int = 1000,
    noise_pct: float = 0.20,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Perturb category weights by uniform noise in [-noise_pct, +noise_pct],
    renormalise to sum=1, recompute per-repo overall scores, measure
    Spearman rank-correlation against the baseline ordering.

    Returns a dict with summary statistics and per-weight importance scores.
    """
    rng = np.random.default_rng(seed)
    categories = list(base_weights.keys())
    repos = list(repo_scores.keys())

    # Baseline: normalise weights, compute per-repo overall score
    base_w = np.array([base_weights[c] for c in categories], dtype=float)
    base_w /= base_w.sum()
    base_overall = np.array([
        _weighted_mean(repo_scores[r], dict(zip(categories, base_w)))
        for r in repos
    ])

    rhos: list[float] = []
    trial_scores: list[np.ndarray] = []

    for _ in range(n_trials):
        # Uniform multiplicative noise: w_i' = w_i * (1 + U[-eps, +eps])
        eps = rng.uniform(-noise_pct, noise_pct, size=len(categories))
        pw = base_w * (1.0 + eps)
        pw = np.maximum(pw, 1e-6)   # no negative weights
        pw /= pw.sum()              # renormalise → still sums to 1

        trial = np.array([
            _weighted_mean(repo_scores[r], dict(zip(categories, pw)))
            for r in repos
        ])
        trial_scores.append(trial)
        rho, _ = spearmanr(base_overall, trial)
        rhos.append(float(rho))

    rho_arr = np.array(rhos)
    ts_arr  = np.array(trial_scores)   # (n_trials, n_repos)

    # Per-weight importance: how much does doubling one weight disrupt rankings?
    importance: dict[str, float] = {}
    for i, cat in enumerate(categories):
        dw = base_w.copy()
        dw[i] *= 2.0
        dw /= dw.sum()
        doubled = np.array([
            _weighted_mean(repo_scores[r], dict(zip(categories, dw)))
            for r in repos
        ])
        rho_d, _ = spearmanr(base_overall, doubled)
        importance[cat] = round(float(1.0 - rho_d), 4)
        # 0 = ranking unchanged; 1 = completely disrupted

    return {
        "n_trials": n_trials,
        "noise_pct": noise_pct,
        "n_repos": len(repos),
        "baseline_scores": dict(zip(repos, base_overall.round(4).tolist())),
        "rank_correlation": {
            "mean":  round(float(rho_arr.mean()), 4),
            "std":   round(float(rho_arr.std()),  4),
            "min":   round(float(rho_arr.min()),  4),
            "p5":    round(float(np.percentile(rho_arr,  5)), 4),
            "p95":   round(float(np.percentile(rho_arr, 95)), 4),
        },
        "score_variance": {
            "mean_std": round(float(ts_arr.std(axis=0).mean()), 4),
            "max_std":  round(float(ts_arr.std(axis=0).max()),  4),
        },
        "weight_importance_rank_disruption": importance,
    }


# ── main runner ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Monte Carlo sensitivity analysis")
    parser.add_argument(
        "--report",
        default="evals/output/latest_deterministic_report.json",
        help="Path to deterministic report JSON",
    )
    parser.add_argument(
        "--output",
        default="evals/output/sensitivity_analysis_results.json",
        help="Where to write results JSON",
    )
    parser.add_argument("--trials", type=int, default=1000)
    args = parser.parse_args()

    report_path = Path(args.report)
    if not report_path.exists():
        log.error(f"Report not found: {report_path}")
        return

    repo_scores = _load_component_scores(report_path)
    if not repo_scores:
        log.error("No repository scores found in report. Aborting.")
        return

    log.info(f"Loaded {len(repo_scores)} repositories from {report_path}")

    base_weights = DEFAULT_METRIC_PROFILE["category_weights"]
    all_results: dict[str, Any] = {
        "methodology": "monte_carlo_spearman_rank_correlation",
        "description": (
            "For each trial, all category weights are independently perturbed "
            "by uniform noise in [-noise_pct, +noise_pct], renormalised to "
            "sum=1, and per-repo overall scores are recomputed. Spearman rank "
            "correlation against the baseline ordering measures ranking stability."
        ),
        "base_weights": base_weights,
    }

    print(f"\n{'Noise':>8}  {'Mean ρ':>8}  {'Min ρ':>8}  {'p5 ρ':>8}  {'StdDev':>8}")
    print("-" * 50)

    for noise in [0.10, 0.20, 0.30]:
        result = monte_carlo_category_weights(
            repo_scores, base_weights,
            n_trials=args.trials, noise_pct=noise,
        )
        key = f"noise_{int(noise * 100)}pct"
        all_results[key] = result
        rc = result["rank_correlation"]
        print(
            f"  ±{int(noise*100):>2}%   "
            f"  {rc['mean']:>6.4f}   "
            f"  {rc['min']:>6.4f}   "
            f"  {rc['p5']:>6.4f}   "
            f"  {rc['std']:>6.4f}"
        )

    print("\nPer-weight rank disruption (0=stable, 1=fully disrupted):")
    disruption = all_results["noise_20pct"]["weight_importance_rank_disruption"]
    for cat, score in sorted(disruption.items(), key=lambda x: -x[1]):
        print(f"  {cat:<20} {score:.4f}")

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(all_results, indent=2), encoding="utf-8")
    log.info(f"Results written to {output_path}")


if __name__ == "__main__":
    main()
