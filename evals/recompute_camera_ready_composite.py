"""Reconstruct the camera-ready composite from archived evaluation outputs.

This script performs arithmetic only. It does not invoke documentation agents,
LLMs, embedding models, or repository checkouts.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import fmean
from typing import Any


OUTPUT_DIR = Path(__file__).resolve().parent / "output"

SOURCES = {
    "deterministic": OUTPUT_DIR / "camera_ready_deterministic_all.json",
    "docs_judge": OUTPUT_DIR / "audoclyphia_docs_quality_report.json",
    "api_judge": OUTPUT_DIR / "audoclyphia_api_quality_report.json",
    "uml_judge": OUTPUT_DIR / "audoclyphia_uml_quality_report.json",
    "comments_judge": OUTPUT_DIR / "audoclyphia_comments_quality_report.json",
    "changelog_judge": OUTPUT_DIR / "audoclyphia_changelog_quality_report.json",
}

INITIALIZE_REPOS = (
    "audoclyphia-evals_black",
    "audoclyphia-evals_code",
    "audoclyphia-evals_petclinic-api-gateway",
    "audoclyphia-evals_petclinic-customers-service",
    "audoclyphia-evals_petclinic-vets-service",
    "audoclyphia-evals_petclinic-visits-service",
    "audoclyphia-evals_spdlog",
)
VALID_UPDATE_REPOS = (
    "audoclyphia-evals_code_update",
    "audoclyphia-evals_petclinic-api-gateway_update",
    "audoclyphia-evals_petclinic-vets-service_update",
    "audoclyphia-evals_petclinic-visits-service_update",
    "audoclyphia-evals_spdlog_update",
)
EXCLUDED_ZERO_DIFF_UPDATE = "audoclyphia-evals_petclinic-customers-service_update"

DETERMINISTIC_WEIGHTS = {
    "api": 0.20,
    "readme": 0.20,
    "uml": 0.15,
    "comments": 0.15,
    "changelog": 0.10,
    "orchestration": 0.10,
}
AI_JUDGED_WEIGHTS = {
    "api": 0.20,
    "readme": 0.20,
    "uml": 0.15,
    "comments": 0.15,
    "changelog": 0.10,
}
TRACK_WEIGHTS = {"deterministic": 0.40, "ai_judged": 0.40, "clear": 0.20}
CODEWIKI_REPORTED_SCORE = 0.6879


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def mean_summary(values: list[float]) -> dict[str, float | int]:
    if not values:
        raise ValueError("Cannot summarize an empty score collection")
    return {"n": len(values), "mean": round(fmean(values), 6)}


def weighted_mean(categories: dict[str, dict[str, float | int]], weights: dict[str, float]) -> float:
    denominator = sum(weights[name] for name in categories)
    numerator = sum(float(categories[name]["mean"]) * weights[name] for name in categories)
    return numerator / denominator


def deterministic_track(report: dict[str, Any]) -> dict[str, Any]:
    repos = {item["repo_name"]: item for item in report["repositories"]}
    categories: dict[str, dict[str, float | int]] = {}
    for category in ("readme", "api", "uml", "orchestration"):
        values = [
            float(repos[name]["categories"][category]["score"])
            for name in INITIALIZE_REPOS
            if repos[name]["categories"][category]["available"]
        ]
        categories[category] = mean_summary(values)
    for category in ("comments", "changelog"):
        values = [
            float(repos[name]["categories"][category]["score"])
            for name in VALID_UPDATE_REPOS
            if repos[name]["categories"][category]["available"]
        ]
        categories[category] = mean_summary(values)
    return {
        "category_scores": categories,
        "weights": DETERMINISTIC_WEIGHTS,
        "weight_sum_before_normalization": sum(DETERMINISTIC_WEIGHTS.values()),
        "score": round(weighted_mean(categories, DETERMINISTIC_WEIGHTS), 6),
        "cohort_rule": (
            "README/API/UML/orchestration use seven canonical initialize snapshots "
            "with actual availability denominators; comments/changelog use five "
            "nonempty update scenarios."
        ),
    }


def ai_judged_track(reports: dict[str, dict[str, Any]]) -> dict[str, Any]:
    docs = reports["docs_judge"]["per_repo"]
    api = reports["api_judge"]["per_repo"]
    uml = reports["uml_judge"]["per_repo"]
    comments = reports["comments_judge"]["per_repo"]
    changelog = reports["changelog_judge"]["per_repo"]

    readme_values: list[float] = []
    for name in INITIALIZE_REPOS:
        scores = docs[name]["by_type"].get("readme", [])
        if not isinstance(scores, list):
            scores = [scores]
        readme_values.extend(float(value) for value in scores)

    category_values = {
        "readme": readme_values,
        "api": [float(api[name]["composite"]) for name in INITIALIZE_REPOS if name in api],
        "uml": [float(uml[name]["composite"]) for name in INITIALIZE_REPOS if name in uml],
        "comments": [float(comments[name]["composite"]) for name in VALID_UPDATE_REPOS],
        "changelog": [float(changelog[name]["composite"]) for name in VALID_UPDATE_REPOS],
    }
    categories = {name: mean_summary(values) for name, values in category_values.items()}
    return {
        "category_scores": categories,
        "weights": AI_JUDGED_WEIGHTS,
        "weight_sum_before_normalization": sum(AI_JUDGED_WEIGHTS.values()),
        "score": round(weighted_mean(categories, AI_JUDGED_WEIGHTS), 6),
        "cohort_rule": (
            "README/API/UML use canonical initialize snapshots; comments/changelog "
            "use five nonempty update scenarios. Duplicate OLD Customers data is ignored."
        ),
        "provenance_limitation": (
            "The archived reports preserve scores and health checks but do not record "
            "the evaluation model identifier. Report as archived AI-judged scores, not "
            "as a newly replicated judge experiment."
        ),
    }


def clear_track(report: dict[str, Any]) -> dict[str, Any]:
    allowed = set(INITIALIZE_REPOS) | set(VALID_UPDATE_REPOS)
    included: list[dict[str, Any]] = []
    excluded: list[dict[str, str]] = []
    for repo in report["repositories"]:
        name = repo["repo_name"]
        if name not in allowed:
            continue
        metrics = repo["clear_metrics"]["metrics"]
        scores = repo["clear_metrics"]["scores"]
        latency = metrics.get("latency") or {}
        total_seconds = latency.get("total_seconds")
        agent_seconds = sum(float(value) for value in (latency.get("by_agent") or {}).values())
        if total_seconds == 0 and agent_seconds > 0:
            excluded.append(
                {"repo": name, "reason": "zero total_seconds with nonzero by_agent latency"}
            )
            continue
        included.append({"repo": name, "scores": scores})

    dimensions = (
        "cost_score",
        "latency_score",
        "efficacy_score",
        "assurance_score",
        "reliability_score",
    )
    dimension_scores = {
        name.removesuffix("_score"): round(
            fmean(float(row["scores"][name]) for row in included), 6
        )
        for name in dimensions
    }
    composite_values = [float(row["scores"]["composite"]) for row in included]
    return {
        "n": len(included),
        "score": round(fmean(composite_values), 6),
        "dimension_scores": dimension_scores,
        "included_repositories": [row["repo"] for row in included],
        "excluded_records": excluded,
        "aggregation": "Arithmetic mean of archived equal-weight CLEAR composites.",
        "limitations": [
            "Three telemetry records are excluded rather than imputed because their wall-clock latency is internally inconsistent.",
            "The local implementation maps generation success to assurance and milestone completion to reliability; this naming differs from some CLEAR descriptions.",
        ],
    }


def main() -> None:
    reports = {name: load_json(path) for name, path in SOURCES.items()}
    deterministic = deterministic_track(reports["deterministic"])
    ai_judged = ai_judged_track(reports)
    clear = clear_track(reports["deterministic"])
    track_scores = {
        "deterministic": deterministic["score"],
        "ai_judged": ai_judged["score"],
        "clear": clear["score"],
    }
    overall = sum(track_scores[name] * weight for name, weight in TRACK_WEIGHTS.items())
    legacy_rounded = 0.40 * 0.76 + 0.40 * 0.72 + 0.20 * 0.73

    result = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "operation": "arithmetic reconstruction from archived outputs; no agents or LLMs invoked",
        "cohorts": {
            "initialize": list(INITIALIZE_REPOS),
            "valid_updates": list(VALID_UPDATE_REPOS),
            "excluded_zero_diff_update": EXCLUDED_ZERO_DIFF_UPDATE,
        },
        "tracks": {
            "deterministic": deterministic,
            "ai_judged": ai_judged,
            "clear": clear,
        },
        "composite": {
            "weights": TRACK_WEIGHTS,
            "score": round(overall, 6),
            "percentage": round(overall * 100, 2),
        },
        "legacy_reproduction": {
            "inputs": {"deterministic": 0.76, "ai_judged": 0.72, "clear": 0.73},
            "score": round(legacy_rounded, 6),
            "percentage": round(legacy_rounded * 100, 2),
            "note": "Reproduces the paper's rounded 73.8%, but does not clean invalid cohorts or telemetry.",
        },
        "codewiki_context": {
            "author_reported_score": CODEWIKI_REPORTED_SCORE,
            "author_reported_percentage": CODEWIKI_REPORTED_SCORE * 100,
            "descriptive_difference_percentage_points": round(
                (overall - CODEWIKI_REPORTED_SCORE) * 100, 2
            ),
            "source": "https://arxiv.org/abs/2510.24428",
            "comparison_limit": (
                "CodeWiki uses CodeWikiBench hierarchical, repository-specific rubrics and "
                "multi-judge aggregation. Audoclyphia uses a different corpus and a composite "
                "of deterministic, archived AI-judged, and operational metrics. The numerical "
                "difference is descriptive and is not a controlled head-to-head superiority claim."
            ),
        },
        "source_files": {
            name: {"path": str(path), "sha256": sha256(path)} for name, path in SOURCES.items()
        },
    }
    output_path = OUTPUT_DIR / "camera_ready_composite_reconstruction.json"
    output_path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["composite"], indent=2))
    print(f"Wrote {output_path}")


if __name__ == "__main__":
    main()
