"""CLI entrypoint for deterministic artifact evaluation.

This module discovers repository artifact folders, computes category scores,
aggregates overall/cohort summaries, and writes JSON evaluation reports.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from .loaders import discover_artifact_repositories, default_artifacts_root
from .metric_profile import (
    get_category_weights,
    load_metric_profile,
    metric_profile_summary,
)
from .metrics import (
    CategoryResult,
    compute_weighted_overall,
    evaluate_api_document,
    evaluate_orchestrator_result,
    evaluate_retrieval_context_quality,
    evaluate_readme_document,
    evaluate_uml_documents,
)

METHODOLOGY_METADATA: Dict[str, Any] = {
    "version": "paper-aligned-v1",
    "runtime_evaluator": "deterministic-file-based",
    "runtime_uses_llm_judge": False,
    "runtime_uses_ragas": False,
    "separate_llm_benchmark_lane": "pytest tests/*ragas*.py",
    "paper_alignment": {
        "codewiki": "adopted-partial",
        "docagent": "adopted-partial",
        "prometheus": "adopted-partial",
        "architecture_views_2603_21178": "adopted-partial",
        "notebook_metrics_2602_08133": "adopted-partial",
    },
    "notes": "External benchmark numbers are references only and are not directly comparable to this evaluator.",
}


def parse_args() -> argparse.Namespace:
    """Parse CLI arguments for deterministic evaluator execution."""
    parser = argparse.ArgumentParser(
        description="Run artifact-level evaluation for generated documentation outputs."
    )
    parser.add_argument(
        "--artifacts-root",
        type=Path,
        default=default_artifacts_root(_project_root()),
        help="Folder containing per-repository artifact subfolders.",
    )
    parser.add_argument(
        "--repo-filter",
        type=str,
        default="",
        help="Optional substring filter for repository folder names.",
    )
    parser.add_argument(
        "--max-repos",
        type=int,
        default=None,
        help="Optional max number of repositories to evaluate.",
    )
    parser.add_argument(
        "--root-only",
        action="store_true",
        help="Evaluate only direct repository folders under artifacts root (exclude experiments/* batches).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=_project_root() / "evals" / "output" / "latest_report.json",
        help="Where to write the JSON evaluation report.",
    )
    parser.add_argument(
        "--metric-profile",
        type=Path,
        default=None,
        help="Optional JSON metric profile used to override scoring coefficients and policies.",
    )
    return parser.parse_args()


def main() -> int:
    """Run deterministic evaluation and persist JSON report to output path."""
    args = parse_args()

    try:
        metric_profile = load_metric_profile(args.metric_profile)
    except Exception as exc:  # pylint: disable=broad-except
        print(f"Failed to load metric profile: {exc}")
        return 1

    category_weights = get_category_weights(metric_profile)

    artifacts = discover_artifact_repositories(
        artifacts_root=args.artifacts_root,
        repo_name_filter=args.repo_filter,
        max_repos=args.max_repos,
        include_experiments=not args.root_only,
    )

    if not artifacts:
        print(f"No repository artifacts found under: {args.artifacts_root}")
        return 1

    repo_reports: List[Dict[str, Any]] = []
    for repo_artifacts in artifacts:
        kg_entities_by_document_type = (
            repo_artifacts.knowledge_graph_entities_by_document_type or {}
        )
        api_kg = kg_entities_by_document_type.get("api") or repo_artifacts.knowledge_graph_entities
        readme_kg = kg_entities_by_document_type.get("readme") or repo_artifacts.knowledge_graph_entities
        uml_kg = kg_entities_by_document_type.get("uml") or repo_artifacts.knowledge_graph_entities

        categories: Dict[str, CategoryResult] = {
            "api": evaluate_api_document(
                repo_artifacts.api_document,
                api_kg,
                profile=metric_profile,
            ),
            "readme": evaluate_readme_document(
                repo_artifacts.readme_text,
                readme_kg,
                profile=metric_profile,
            ),
            "uml": evaluate_uml_documents(
                repo_artifacts.diagram_sources,
                uml_kg,
                repo_artifacts.diagram_renders,
                profile=metric_profile,
            ),
            "orchestration": evaluate_orchestrator_result(
                repo_artifacts.orchestrator_result,
                readme_text=repo_artifacts.readme_text,
                api_document=repo_artifacts.api_document,
                diagram_sources=repo_artifacts.diagram_sources,
                profile=metric_profile,
            ),
            "retrieval": evaluate_retrieval_context_quality(
                repo_artifacts.retrieval_context_quality,
                profile=metric_profile,
            ),
        }
        overall = compute_weighted_overall(categories, category_weights)

        kg_counts_by_document_type = {
            document_type: len(entity_set)
            for document_type, entity_set in sorted(kg_entities_by_document_type.items())
        }

        repo_reports.append(
            {
                "repo_name": repo_artifacts.repo_name,
                "repo_dir": str(repo_artifacts.repo_dir),
                "lifecycle_stage": repo_artifacts.lifecycle_stage,
                "experiment_batch": repo_artifacts.experiment_batch or "root",
                "optional_inputs": {
                    "kg_entity_count": len(repo_artifacts.knowledge_graph_entities or set()),
                    "kg_entity_source": repo_artifacts.knowledge_graph_source or "none",
                    "kg_document_type_inventory_present": bool(kg_entities_by_document_type),
                    "kg_entity_count_by_document_type": kg_counts_by_document_type,
                    "kg_document_type_source": (
                        repo_artifacts.knowledge_graph_document_type_source or "none"
                    ),
                    "retrieval_payload_present": bool(repo_artifacts.retrieval_context_quality),
                    "retrieval_payload_source": repo_artifacts.retrieval_context_source or "none",
                    "lifecycle_stage": repo_artifacts.lifecycle_stage,
                    "experiment_batch": repo_artifacts.experiment_batch or "root",
                },
                "overall": overall,
                "categories": {name: result.to_dict() for name, result in categories.items()},
            }
        )

    summary = _build_summary(repo_reports)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "evaluation_track": "deterministic-runtime",
        "artifacts_root": str(args.artifacts_root),
        "discovery_scope": "root-only" if args.root_only else "all",
        "category_weights": dict(category_weights),
        "metric_profile": metric_profile_summary(metric_profile),
        "metric_profile_path": str(args.metric_profile) if args.metric_profile else None,
        "methodology": dict(METHODOLOGY_METADATA),
        "summary": summary,
        "repositories": repo_reports,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    _print_console_summary(report, args.output)
    return 0


def _build_summary(repo_reports: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Build global and cohort-aware summary blocks from repo reports."""
    if not repo_reports:
        return {
            "repo_count": 0,
            "overall_average": 0.0,
            "category_averages": {},
            "cohorts": {},
        }

    summary = _aggregate_summary(repo_reports)

    cohorts: Dict[str, Dict[str, Any]] = {}
    for stage in ("initialize", "update", "unknown"):
        subset = [repo for repo in repo_reports if repo.get("lifecycle_stage") == stage]
        if not subset:
            continue
        cohorts[stage] = _aggregate_summary(subset)

    summary["cohorts"] = cohorts
    return summary


def _aggregate_summary(repo_reports: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Aggregate average overall/category scores over a repo report subset."""
    if not repo_reports:
        return {
            "repo_count": 0,
            "overall_average": 0.0,
            "category_averages": {},
        }

    overall_scores = [float(repo["overall"]["score"]) for repo in repo_reports]
    overall_average = sum(overall_scores) / len(overall_scores)

    category_totals: Dict[str, float] = {}
    category_counts: Dict[str, int] = {}

    for repo in repo_reports:
        for category_name, result in repo["categories"].items():
            if not result.get("available", False):
                continue
            category_totals[category_name] = category_totals.get(category_name, 0.0) + float(result["score"])
            category_counts[category_name] = category_counts.get(category_name, 0) + 1

    category_averages: Dict[str, float] = {}
    for category_name, total in category_totals.items():
        category_averages[category_name] = round(total / category_counts[category_name], 4)

    return {
        "repo_count": len(repo_reports),
        "overall_average": round(overall_average, 4),
        "category_averages": category_averages,
    }


def _print_console_summary(report: Dict[str, Any], output_path: Path) -> None:
    """Print human-readable execution summary to terminal."""
    summary = report["summary"]
    print("\nEvaluation summary")
    print("------------------")
    print(f"Repositories evaluated: {summary['repo_count']}")
    print(f"Overall average score: {summary['overall_average']:.4f}")

    category_averages = summary.get("category_averages", {})
    if category_averages:
        print("Category averages:")
        for category_name in sorted(category_averages):
            print(f"  {category_name}: {category_averages[category_name]:.4f}")

    print("\nPer-repository scores:")
    for repo in report["repositories"]:
        overall = repo["overall"]
        print(
            f"  {repo['repo_name']}: {overall['score']:.4f} "
            f"(rubric {overall['rubric_level']} - {overall['rubric_label']})"
        )

    print(f"\nSaved report: {output_path}")


def _project_root() -> Path:
    """Return project-root directory (parent of evals package)."""
    return Path(__file__).resolve().parents[1]


if __name__ == "__main__":
    raise SystemExit(main())
