"""Rubric mappings for deterministic evaluation score interpretation."""

from __future__ import annotations

from typing import Dict

RUBRIC_LABELS: Dict[int, str] = {
    1: "very_poor",
    2: "weak",
    3: "acceptable",
    4: "good",
    5: "excellent",
}

RUBRIC_DESCRIPTIONS: Dict[int, str] = {
    1: "Major gaps. Output is unreliable as documentation.",
    2: "Partially useful, but still missing critical quality elements.",
    3: "Usable baseline quality with clear room for improvement.",
    4: "Strong quality. Only minor issues remain.",
    5: "Publication-quality output with high confidence.",
}


def score_to_rubric_level(score: float) -> int:
    """Map normalized score in [0, 1] to rubric level in [1, 5].

    Boundaries are set to produce meaningful discrimination in the observed
    score range. The previous equal-width bins (0.20 each) clustered most
    results in level 5 because scores rarely fall below 0.70 for successful
    runs. These thresholds ensure "excellent" requires genuinely strong
    performance (≥0.90) while keeping the lower end appropriate for failing
    or degraded outputs.

    Thresholds:
        [0.00, 0.40) → 1 (very_poor)
        [0.40, 0.60) → 2 (weak)
        [0.60, 0.75) → 3 (acceptable)
        [0.75, 0.90) → 4 (good)
        [0.90, 1.00] → 5 (excellent)
    """
    if score < 0.40:
        return 1
    if score < 0.60:
        return 2
    if score < 0.75:
        return 3
    if score < 0.90:
        return 4
    return 5


def score_to_rubric_label(score: float) -> str:
    """Map normalized score in [0, 1] to rubric label string."""
    return RUBRIC_LABELS[score_to_rubric_level(score)]
