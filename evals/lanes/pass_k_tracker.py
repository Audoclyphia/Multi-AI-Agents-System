"""
pass@k tracking for LLM-judged evals.
Run each judge k times, report variance and median.
Flags high-variance evaluations for human review.

Defaults to k=1 for local dev and CI speed. Set EVAL_JUDGE_RUNS=3
for producing the final variance-tracked paper benchmarks.
"""
from __future__ import annotations

import os
import statistics
from typing import Any, Awaitable, Callable, Optional


async def score_with_pass_k(
    score_fn: Callable[..., Awaitable[dict[str, float]]],
    k: Optional[int] = None,          # ← None means read env at call time
    variance_threshold: float = 0.15,
    **score_fn_kwargs: Any,
) -> dict[str, Any]:
    """
    Run score_fn k times, return median scores and variance metadata.
    
    k defaults to the EVAL_JUDGE_RUNS env var (read at call time, not import time).
    Set EVAL_JUDGE_RUNS=3 for paper benchmarks, leave at 1 for local dev.

    Returns:
        {
            "scores": {dim: median_score},   # use these for reporting
            "variance": {dim: std_dev},
            "high_variance_dims": [...],     # flag for human review
            "k": k,
            "runs_succeeded": n,
            "errors": [error_messages],      # NEW: track errors for debugging
        }
    """
    if k is None:
        k = int(os.environ.get("EVAL_JUDGE_RUNS", "1"))

    runs = []
    errors = []
    
    for i in range(k):
        try:
            result = await score_fn(**score_fn_kwargs)
            if isinstance(result, dict):
                runs.append(result)
        except Exception as exc:
            # Capture error details instead of silently swallowing
            error_msg = f"Run {i+1}/{k} failed: {type(exc).__name__}: {str(exc)}"
            errors.append(error_msg)
    
    if not runs:
        return {
            "scores": {}, 
            "variance": {}, 
            "high_variance_dims": [], 
            "k": k, 
            "runs_succeeded": 0,
            "errors": errors  # Return captured errors
        }
    
    dims = list(runs[0].keys())
    median_scores = {}
    variance = {}
    high_variance = []
    
    for dim in dims:
        values = sorted(r.get(dim, 0.0) for r in runs)
        median_scores[dim] = values[len(values) // 2]
        std = statistics.stdev([r.get(dim, 0.0) for r in runs]) if len(runs) > 1 else 0.0
        variance[dim] = round(std, 4)
        if std > variance_threshold:
            high_variance.append(dim)
    
    return {
        "scores": median_scores,
        "variance": variance,
        "high_variance_dims": high_variance,
        "k": k,
        "runs_succeeded": len(runs),
        "errors": errors if errors else None  # Include errors if any occurred
    }
