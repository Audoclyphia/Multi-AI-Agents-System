"""Tests for cross-model comparison and recommendation logic in evaluation reports."""

from __future__ import annotations

import math

import scripts.run_evaluation_suite as suite


def _result(model: str, combined: float, comments: float, changelog: float, passed: int, failed: int, skipped: int) -> dict:
    return {
        "model": model,
        "return_code": 2,
        "workflow_agents": {
            "combined_pass_rate": combined,
            "comments_agent": {"pass_rate": comments},
            "changelog_agent": {"pass_rate": changelog},
        },
        "benchmark_status_counts": {
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
        },
    }


def test_multi_model_comparison_handles_ties_deterministically() -> None:
    payload = {
        "results": [
            _result("google/gemini-2.5-flash-lite", 0.625, 0.25, 1.0, 1, 1, 3),
            _result("deepseek/deepseek-v3.2", 0.625, 0.25, 1.0, 1, 1, 3),
            _result("qwen/qwen-2.5-72b-instruct", 0.625, 0.25, 1.0, 1, 1, 3),
        ]
    }

    comparison = suite._extract_multi_model_comparison(payload, None)

    assert comparison is not None
    assert comparison["is_tie"] is True
    assert comparison["recommended_model"] == "google/gemini-2.5-flash-lite"
    assert len(comparison["tied_top_models"]) == 3
    assert all(math.isclose(row["composite_score"], comparison["rows"][0]["composite_score"], rel_tol=1e-9) for row in comparison["rows"])


def test_multi_model_comparison_selects_unique_best_model() -> None:
    payload = {
        "results": [
            _result("model-a", 0.625, 0.25, 1.0, 1, 1, 3),
            _result("model-b", 0.8, 0.8, 0.8, 2, 0, 3),
            _result("model-c", 0.5, 0.5, 0.5, 1, 1, 3),
        ]
    }

    comparison = suite._extract_multi_model_comparison(payload, None)

    assert comparison is not None
    assert comparison["is_tie"] is False
    assert comparison["recommended_model"] == "model-b"
    assert comparison["rows"][0]["model"] == "model-b"
    assert comparison["rows"][0]["rank"] == 1
