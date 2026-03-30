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
    """Map normalized score in [0, 1] to rubric level in [1, 5]."""
    if score < 0.2:
        return 1
    if score < 0.4:
        return 2
    if score < 0.6:
        return 3
    if score < 0.8:
        return 4
    return 5


def score_to_rubric_label(score: float) -> str:
    return RUBRIC_LABELS[score_to_rubric_level(score)]
