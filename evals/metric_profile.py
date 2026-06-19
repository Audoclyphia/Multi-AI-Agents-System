"""Metric-profile schema and helpers for deterministic evaluator scoring.

This module centralizes coefficient configuration for all deterministic categories,
including truthfulness blending, category weights, and UML renderability policy.
"""

from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, Mapping, Optional


DEFAULT_METRIC_PROFILE: Dict[str, Any] = {
    "profile_name": "heuristic_baseline_v2",
    "profile_version": "2.0",
    "derivation": {
        "method": "heuristic",
        "source": "manual_design",
        "notes": "Enhanced baseline with dedicated comments and changelog categories for comprehensive agent evaluation.",
    },
    "category_weights": {
        "api": 0.20,
        "readme": 0.20,
        "uml": 0.15,
        "comments": 0.15,
        "changelog": 0.10,
        "orchestration": 0.10,
        "retrieval": 0.10,
    },
    "categories": {
        "api": {
            "base_metric_weights": {
                "top_level_presence": 0.20,
                "openapi_version_valid": 0.10,
                "endpoint_coverage": 0.15,
                "operation_density": 0.15,
                "summary_ratio": 0.15,
                "description_ratio": 0.10,
                "responses_ratio": 0.15,
            },
            "truthfulness_weight": 0.12,
            "recall_weight": 0.10,
        },
        "readme": {
            "base_metric_weights": {
                "section_coverage": 0.45,
                "code_block_presence": 0.15,
                "heading_count_score": 0.15,
                "readability_proxy": 0.15,
                "length_score": 0.10,
            },
            "truthfulness_weight": 0.10,
            "recall_weight": 0.08,
        },
        "uml": {
            "base_metric_weights": {
                "syntax_ratio": 0.35,
                "non_empty_ratio": 0.20,
                "error_free_ratio": 0.20,
                "relation_ratio": 0.15,
                "svg_render_success_ratio": 0.10,  # Low weight: system embeds diagrams in markdown, not standalone SVGs
            },
            "truthfulness_weight": 0.15,
            "recall_weight": 0.12,
            "renderability_policy": {
                "mode": "soft_penalty",  # Soft penalty rather than hard cap for markdown-embedded diagrams
                "hard_cap": 0.90,
                "soft_penalty_alpha": 0.10,  # Very small penalty: only standalone .mmd without SVG pair
            },
        },

        "orchestration": {
            "base_metric_weights": {
                "field_presence": 0.15,
                "task_type_valid": 0.05,
                "documentation_present": 0.15,
                "cross_artifact_consistency": 0.15,
                "doc_synth_status": 0.10,
                "metadata_presence": 0.10,
                "sub_agent_diversity": 0.10,
                "comments_agent_status": 0.10,
                "changelog_agent_status": 0.10,
            }
        },
        "comments": {
            "base_metric_weights": {
                "file_coverage_ratio": 0.25,
                "comment_density": 0.20,
                "standard_compliance": 0.25,
                "function_coverage_proxy": 0.30,
            },
            "truthfulness_weight": 0.10,
            "recall_weight": 0.10,
        },
        "changelog": {
            "base_metric_weights": {
                "section_coverage": 0.25,
                "semver_score": 0.15,
                "entry_richness": 0.20,
                "entry_count_score": 0.15,
                "breaking_changes_score": 0.10,
                "commit_coverage": 0.15,
            },
            "truthfulness_weight": 0.10,
            "recall_weight": 0.10,
        },
        "retrieval": {
            "base_metric_weights": {
                "file_hit_rate": 0.30,
                "symbol_hit_rate": 0.25,
                "span_hit_rate": 0.25,
                "coverage_ratio": 0.10,
                "precision_ratio": 0.10,
            }
        },
    },
}


def _clamp(value: float, min_value: float, max_value: float) -> float:
    """Clamp numeric value to inclusive [min_value, max_value] range."""
    if value < min_value:
        return min_value
    if value > max_value:
        return max_value
    return value


def _coerce_positive_float(value: Any, default: float) -> float:
    """Convert input to non-negative float with default fallback."""
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return default
    if numeric < 0.0:
        return 0.0
    return numeric


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Recursively merge override mapping into base mapping copy."""
    merged = deepcopy(base)
    for key, value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(value, dict):
            merged[key] = _deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def _normalize_component_weights(
    weights: Mapping[str, Any],
    defaults: Mapping[str, float],
) -> Dict[str, float]:
    """Normalize component weights to sum to 1.0 with default fallbacks."""
    raw: Dict[str, float] = {}
    for key, default_value in defaults.items():
        raw[key] = _coerce_positive_float(weights.get(key), default_value)

    total = sum(raw.values())
    if total <= 0.0:
        return dict(defaults)
    return {key: value / total for key, value in raw.items()}


def normalize_metric_profile(profile: Mapping[str, Any]) -> Dict[str, Any]:
    """Normalize a profile to complete, bounded, and internally-consistent schema."""
    normalized = _deep_merge(DEFAULT_METRIC_PROFILE, dict(profile))

    category_defaults = DEFAULT_METRIC_PROFILE["category_weights"]
    category_weights = normalized.get("category_weights", {})
    normalized_category_weights: Dict[str, float] = {}
    for key, default_value in category_defaults.items():
        normalized_category_weights[key] = _coerce_positive_float(category_weights.get(key), default_value)
    normalized["category_weights"] = normalized_category_weights

    categories = normalized.get("categories", {})
    default_categories = DEFAULT_METRIC_PROFILE["categories"]

    for category_name, default_block in default_categories.items():
        current_block = categories.get(category_name, {})
        if not isinstance(current_block, dict):
            current_block = {}

        if "base_metric_weights" in default_block:
            current_weights = current_block.get("base_metric_weights", {})
            if not isinstance(current_weights, dict):
                current_weights = {}
            current_block["base_metric_weights"] = _normalize_component_weights(
                current_weights,
                default_block["base_metric_weights"],
            )

        if "truthfulness_weight" in default_block:
            current_block["truthfulness_weight"] = _clamp(
                _coerce_positive_float(
                    current_block.get("truthfulness_weight"),
                    float(default_block["truthfulness_weight"]),
                ),
                0.0,
                1.0,
            )

        if "recall_weight" in default_block:
            current_block["recall_weight"] = _clamp(
                _coerce_positive_float(
                    current_block.get("recall_weight"),
                    float(default_block["recall_weight"]),
                ),
                0.0,
                1.0,
            )

        if category_name == "uml":
            default_policy = default_block.get("renderability_policy", {})
            current_policy = current_block.get("renderability_policy", {})
            if not isinstance(current_policy, dict):
                current_policy = {}

            mode = str(current_policy.get("mode", default_policy.get("mode", "hard_cap"))).strip().lower()
            if mode not in {"hard_cap", "soft_penalty"}:
                mode = "hard_cap"

            hard_cap = _clamp(
                _coerce_positive_float(current_policy.get("hard_cap"), float(default_policy.get("hard_cap", 0.69))),
                0.0,
                1.0,
            )
            soft_penalty_alpha = _clamp(
                _coerce_positive_float(
                    current_policy.get("soft_penalty_alpha"),
                    float(default_policy.get("soft_penalty_alpha", 0.20)),
                ),
                0.0,
                1.0,
            )
            current_block["renderability_policy"] = {
                "mode": mode,
                "hard_cap": hard_cap,
                "soft_penalty_alpha": soft_penalty_alpha,
            }

        categories[category_name] = current_block

    normalized["categories"] = categories
    return normalized


def load_metric_profile(profile_path: Optional[Path] = None) -> Dict[str, Any]:
    """Load profile from disk or defaults, then return normalized structure."""
    if profile_path is None:
        return normalize_metric_profile(DEFAULT_METRIC_PROFILE)

    path = Path(profile_path)
    if not path.exists():
        raise FileNotFoundError(f"Metric profile file not found: {path}")

    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # pylint: disable=broad-except
        raise ValueError(f"Failed to parse metric profile JSON from {path}: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError(f"Metric profile must be a JSON object: {path}")

    merged = _deep_merge(DEFAULT_METRIC_PROFILE, payload)
    return normalize_metric_profile(merged)


def get_category_weights(profile: Mapping[str, Any]) -> Dict[str, float]:
    """Extract top-level category weights with default-safe coercion."""
    block = profile.get("category_weights", {})
    if not isinstance(block, dict):
        return dict(DEFAULT_METRIC_PROFILE["category_weights"])
    output: Dict[str, float] = {}
    defaults = DEFAULT_METRIC_PROFILE["category_weights"]
    for key, default_value in defaults.items():
        output[key] = _coerce_positive_float(block.get(key), default_value)
    return output


def get_base_metric_weights(profile: Mapping[str, Any], category_name: str) -> Dict[str, float]:
    """Return normalized base metric weights for the specified category."""
    defaults = DEFAULT_METRIC_PROFILE["categories"][category_name]["base_metric_weights"]
    categories = profile.get("categories", {})
    if not isinstance(categories, dict):
        return dict(defaults)
    category = categories.get(category_name, {})
    if not isinstance(category, dict):
        return dict(defaults)
    weights = category.get("base_metric_weights", {})
    if not isinstance(weights, dict):
        return dict(defaults)
    return _normalize_component_weights(weights, defaults)


def get_truthfulness_weight(
    profile: Mapping[str, Any],
    category_name: str,
    fallback: float,
) -> float:
    """Return bounded truthfulness blend weight for a category."""
    categories = profile.get("categories", {})
    if not isinstance(categories, dict):
        return fallback
    category = categories.get(category_name, {})
    if not isinstance(category, dict):
        return fallback
    value = _coerce_positive_float(category.get("truthfulness_weight"), fallback)
    return _clamp(value, 0.0, 1.0)


def get_recall_weight(
    profile: Mapping[str, Any],
    category_name: str,
    fallback: float,
) -> float:
    """Return bounded entity-recall blend weight for a category."""
    categories = profile.get("categories", {})
    if not isinstance(categories, dict):
        return fallback
    category = categories.get(category_name, {})
    if not isinstance(category, dict):
        return fallback
    default_recall = DEFAULT_METRIC_PROFILE["categories"].get(category_name, {}).get(
        "recall_weight", fallback
    )
    value = _coerce_positive_float(category.get("recall_weight"), float(default_recall))
    return _clamp(value, 0.0, 1.0)


def get_uml_renderability_policy(profile: Mapping[str, Any]) -> Dict[str, float | str]:
    """Return normalized UML renderability policy block from profile."""
    defaults = DEFAULT_METRIC_PROFILE["categories"]["uml"]["renderability_policy"]
    categories = profile.get("categories", {})
    if not isinstance(categories, dict):
        return dict(defaults)
    uml_block = categories.get("uml", {})
    if not isinstance(uml_block, dict):
        return dict(defaults)
    policy = uml_block.get("renderability_policy", {})
    if not isinstance(policy, dict):
        return dict(defaults)

    mode = str(policy.get("mode", defaults["mode"])).strip().lower()
    if mode not in {"hard_cap", "soft_penalty"}:
        mode = str(defaults["mode"])

    return {
        "mode": mode,
        "hard_cap": _clamp(_coerce_positive_float(policy.get("hard_cap"), float(defaults["hard_cap"])), 0.0, 1.0),
        "soft_penalty_alpha": _clamp(
            _coerce_positive_float(policy.get("soft_penalty_alpha"), float(defaults["soft_penalty_alpha"])),
            0.0,
            1.0,
        ),
    }


def metric_profile_summary(profile: Mapping[str, Any]) -> Dict[str, Any]:
    """Return compact profile summary embedded in evaluator reports."""
    return {
        "profile_name": str(profile.get("profile_name", "unknown")),
        "profile_version": str(profile.get("profile_version", "unknown")),
        "derivation": profile.get("derivation", {}),
        "category_weights": get_category_weights(profile),
        "base_metric_weights": {
            "api": get_base_metric_weights(profile, "api"),
            "readme": get_base_metric_weights(profile, "readme"),
            "uml": get_base_metric_weights(profile, "uml"),
            "comments": get_base_metric_weights(profile, "comments"),
            "changelog": get_base_metric_weights(profile, "changelog"),
            "orchestration": get_base_metric_weights(profile, "orchestration"),
            "retrieval": get_base_metric_weights(profile, "retrieval"),
        },
        "truthfulness_weights": {
            "api": get_truthfulness_weight(profile, "api", 0.12),
            "readme": get_truthfulness_weight(profile, "readme", 0.10),
            "uml": get_truthfulness_weight(profile, "uml", 0.15),
            "comments": get_truthfulness_weight(profile, "comments", 0.10),
            "changelog": get_truthfulness_weight(profile, "changelog", 0.10),
        },
        "recall_weights": {
            "api": get_recall_weight(profile, "api", 0.10),
            "readme": get_recall_weight(profile, "readme", 0.08),
            "uml": get_recall_weight(profile, "uml", 0.12),
            "comments": get_recall_weight(profile, "comments", 0.10),
            "changelog": get_recall_weight(profile, "changelog", 0.10),
        },
        "uml_renderability_policy": get_uml_renderability_policy(profile),
    }
