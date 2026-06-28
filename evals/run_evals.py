"""CLI entrypoint for deterministic artifact evaluation.

This module discovers repository artifact folders, computes category scores,
aggregates overall/cohort summaries, and writes JSON evaluation reports.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .loaders import discover_artifact_repositories, default_artifacts_root
from .metric_profile import (
    get_category_weights,
    load_metric_profile,
    metric_profile_summary,
)
from .kg_coverage import evaluate_kg_documentation_coverage
from .metrics import (
    CategoryResult,
    _extract_api_entities,
    _extract_readme_entities,
    _extract_uml_entities,
    _unavailable,
    compute_weighted_overall,
    evaluate_api_document,
    evaluate_changelog_quality,
    evaluate_comments_quality,
    evaluate_orchestrator_result,
    evaluate_readme_document,
    evaluate_retrieval_context_quality,
    evaluate_uml_documents,
)
from .clear_metrics_integration import (
    aggregate_clear_summary,
    compute_clear_composite_score,
    load_clear_metrics_for_repo,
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

        entity_records = repo_artifacts.knowledge_graph_entity_records
        uml_relations = (
            (repo_artifacts.knowledge_graph_relations_by_document_type or {}).get("uml")
            or repo_artifacts.knowledge_graph_relations
        )

        categories: Dict[str, CategoryResult] = {
            "api": evaluate_api_document(
                repo_artifacts.api_document,
                api_kg,
                profile=metric_profile,
                entity_records=entity_records,
            ),
            "readme": evaluate_readme_document(
                repo_artifacts.readme_text,
                readme_kg,
                profile=metric_profile,
                entity_records=entity_records,
            ),
            "uml": evaluate_uml_documents(
                repo_artifacts.diagram_sources,
                uml_kg,
                repo_artifacts.diagram_renders,
                profile=metric_profile,
                entity_records=entity_records,
                relations=uml_relations,
            ),
            "comments": (
                evaluate_comments_quality(
                    repo_artifacts.comments_result,
                    repo_artifacts.knowledge_graph_entities,
                    entity_records,
                    metric_profile,
                    touched_file_count=(
                        len(repo_artifacts.touched_files)
                        if repo_artifacts.touched_files
                        else None
                    ),
                )
                if repo_artifacts.lifecycle_stage == "update"
                else _unavailable("Comments not generated during initialization.")
            ),
            "changelog": (
                evaluate_changelog_quality(
                    repo_artifacts.changelog_text,
                    _extract_commits_from_orchestrator(repo_artifacts.orchestrator_result),
                    repo_artifacts.knowledge_graph_entities,
                    entity_records,
                    metric_profile,
                )
                if repo_artifacts.lifecycle_stage == "update"
                else _unavailable("Changelog not generated during initialization.")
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

        kg_documentation_coverage = evaluate_kg_documentation_coverage(
            readme_text=repo_artifacts.readme_text,
            api_document=repo_artifacts.api_document,
            diagram_sources=repo_artifacts.diagram_sources,
            knowledge_graph_entities=repo_artifacts.knowledge_graph_entities,
            knowledge_graph_entities_by_document_type=kg_entities_by_document_type,
            entity_records=entity_records,
            relations=uml_relations,
            extract_readme_entities_fn=_extract_readme_entities,
            extract_api_entities_fn=_extract_api_entities,
            extract_uml_entities_fn=_extract_uml_entities,
        )

        kg_counts_by_document_type = {
            document_type: len(entity_set)
            for document_type, entity_set in sorted(kg_entities_by_document_type.items())
        }

        # Load CLEAR metrics for this repository
        clear_metrics_data = load_clear_metrics_for_repo(repo_artifacts.repo_dir)
        clear_metrics = None
        if clear_metrics_data:
            portfolio_cov = kg_documentation_coverage.get("portfolio", {})
            relations_cov = kg_documentation_coverage.get("relations") or {}
            clear_metrics_data = dict(clear_metrics_data)
            clear_metrics_data["kg_coverage"] = {
                "entity_recall_portfolio": portfolio_cov.get("entity_recall", 0.0),
                "relation_recall_uml": relations_cov.get("relation_recall", 0.0),
            }
            clear_scores = compute_clear_composite_score(clear_metrics_data)
            clear_metrics = {
                "metrics": clear_metrics_data,
                "scores": clear_scores,
                "_source": clear_metrics_data.get("_source", "unknown"),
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
                "kg_documentation_coverage": kg_documentation_coverage,
                "clear_metrics": clear_metrics,
            }
        )

    summary = _build_summary(repo_reports)
    clear_summary = aggregate_clear_summary(repo_reports)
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
        "clear_summary": clear_summary,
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
    summary["agent_scorecard"] = _build_agent_scorecard(repo_reports)

    # Three headline system scores derived from the cohorts.
    init_avg = cohorts.get("initialize", {}).get("overall_average", 0.0)
    update_avg = cohorts.get("update", {}).get("overall_average", 0.0)
    summary["system_scores"] = {
        "init_score": round(init_avg, 4),
        "update_score": round(update_avg, 4),
        "overall_score": round(summary["overall_average"], 4),
        "init_repo_count": cohorts.get("initialize", {}).get("repo_count", 0),
        "update_repo_count": cohorts.get("update", {}).get("repo_count", 0),
    }
    return summary


def _build_agent_scorecard(repo_reports: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    """Per-agent (per-category) scorecard across all repos where it ran.

    For each category (readme/api/uml/comments/changelog/orchestration/retrieval)
    reports: how many repos it ran in, mean/min/max score, and the fraction of
    candidate repos where it was available (available_ratio). This directly
    answers "which agent is weakest" for the report.
    """
    # Candidate denominator per category = repos where the category COULD have
    # run. Comments/changelog only apply to update repos; everything else
    # applies to all repos.
    update_repos = [r for r in repo_reports if r.get("lifecycle_stage") == "update"]
    all_count = len(repo_reports)
    update_count = len(update_repos)

    scorecard: Dict[str, Dict[str, Any]] = {}
    for category in ("readme", "api", "uml", "orchestration", "retrieval", "comments", "changelog"):
        denominator = update_count if category in ("comments", "changelog") else all_count
        scores: List[float] = []
        for repo in repo_reports:
            cat = repo["categories"].get(category, {})
            if cat.get("available", False):
                scores.append(float(cat["score"]))
        if scores:
            entry = {
                "repos_evaluated": len(scores),
                "candidate_repos": denominator,
                "available_ratio": round(len(scores) / denominator, 4) if denominator else 0.0,
                "mean_score": round(sum(scores) / len(scores), 4),
                "min_score": round(min(scores), 4),
                "max_score": round(max(scores), 4),
            }
        else:
            entry = {
                "repos_evaluated": 0,
                "candidate_repos": denominator,
                "available_ratio": 0.0,
                "mean_score": 0.0,
                "min_score": None,
                "max_score": None,
            }
        scorecard[category] = entry
    return scorecard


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

    portfolio_recalls: List[float] = []
    for repo in repo_reports:
        coverage = repo.get("kg_documentation_coverage", {})
        portfolio = coverage.get("portfolio", {})
        if portfolio.get("truthfulness_validated", 0) >= 0.5:
            portfolio_recalls.append(float(portfolio.get("entity_recall", 0.0)))

    kg_coverage_summary: Dict[str, float] = {}
    if portfolio_recalls:
        kg_coverage_summary["entity_recall_portfolio_average"] = round(
            sum(portfolio_recalls) / len(portfolio_recalls), 4
        )

    return {
        "repo_count": len(repo_reports),
        "overall_average": round(overall_average, 4),
        "category_averages": category_averages,
        "kg_coverage": kg_coverage_summary,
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

    system_scores = summary.get("system_scores", {})
    if system_scores:
        print("\nSystem scores")
        print("-------------")
        print(f"  Init score:    {system_scores['init_score']:.4f} ({system_scores['init_repo_count']} repos)")
        print(f"  Update score:  {system_scores['update_score']:.4f} ({system_scores['update_repo_count']} repos)")
        print(f"  Overall score: {system_scores['overall_score']:.4f}")

    scorecard = summary.get("agent_scorecard", {})
    if scorecard:
        print("\nPer-agent scorecard (mean over repos where agent ran)")
        print("------------------------------------------------------")
        for category in ("readme", "api", "uml", "orchestration", "retrieval", "comments", "changelog"):
            entry = scorecard.get(category, {})
            mean = entry.get("mean_score", 0.0)
            avail = entry.get("available_ratio", 0.0)
            n = entry.get("repos_evaluated", 0)
            print(f"  {category:14s}: {mean:.4f}  ({n} repos, available {avail:.0%})")

    # Print CLEAR metrics summary if available
    clear_summary = report.get("clear_summary", {})
    if clear_summary and clear_summary.get("repo_count", 0) > 0:
        print("\nCLEAR Framework summary")
        print("----------------------")
        print(f"Repositories with CLEAR metrics: {clear_summary['repo_count']}")
        print(f"  Measured: {clear_summary['measured_count']}")
        print(f"  Inferred: {clear_summary['inferred_count']}")
        print(f"CLEAR composite average: {clear_summary['composite_average']:.4f}")
        
        dimension_averages = clear_summary.get("dimension_averages", {})
        if dimension_averages:
            print("CLEAR dimension averages:")
            for dim_name in sorted(dimension_averages):
                print(f"  {dim_name}: {dimension_averages[dim_name]:.4f}")

    print("\nPer-repository scores:")
    for repo in report["repositories"]:
        overall = repo["overall"]
        clear_score = None
        if repo.get("clear_metrics") and repo["clear_metrics"].get("scores"):
            clear_score = repo["clear_metrics"]["scores"].get("composite")
        
        score_line = f"  {repo['repo_name']}: {overall['score']:.4f} "
        score_line += f"(rubric {overall['rubric_level']} - {overall['rubric_label']})"
        if clear_score is not None:
            score_line += f" | CLEAR: {clear_score:.4f}"
        print(score_line)

    print(f"\nSaved report: {output_path}")


def _extract_commits_from_orchestrator(orchestrator_result: Any) -> Optional[List[str]]:
    """Extract commits from orchestrator result for changelog evaluation."""
    if not isinstance(orchestrator_result, dict):
        return None
    
    task_data = orchestrator_result.get("task_data", {})
    if not isinstance(task_data, dict):
        return None
    
    commits_data = task_data.get("commits", [])
    if not isinstance(commits_data, list):
        return None
    
    return [
        str(c.get("message") if isinstance(c, dict) else c)
        for c in commits_data
    ]


def _project_root() -> Path:
    """Return project-root directory (parent of evals package)."""
    return Path(__file__).resolve().parents[1]


if __name__ == "__main__":
    raise SystemExit(main())
