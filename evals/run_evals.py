from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from .loaders import discover_artifact_repositories, default_artifacts_root
from .metrics import (
    CATEGORY_WEIGHTS,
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
        "--output",
        type=Path,
        default=_project_root() / "evals" / "output" / "latest_report.json",
        help="Where to write the JSON evaluation report.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    artifacts = discover_artifact_repositories(
        artifacts_root=args.artifacts_root,
        repo_name_filter=args.repo_filter,
        max_repos=args.max_repos,
    )

    if not artifacts:
        print(f"No repository artifacts found under: {args.artifacts_root}")
        return 1

    repo_reports: List[Dict[str, Any]] = []
    for repo_artifacts in artifacts:
        categories: Dict[str, CategoryResult] = {
            "api": evaluate_api_document(
                repo_artifacts.api_document,
                repo_artifacts.knowledge_graph_entities,
            ),
            "readme": evaluate_readme_document(
                repo_artifacts.readme_text,
                repo_artifacts.knowledge_graph_entities,
            ),
            "uml": evaluate_uml_documents(
                repo_artifacts.diagram_sources,
                repo_artifacts.knowledge_graph_entities,
            ),
            "orchestration": evaluate_orchestrator_result(repo_artifacts.orchestrator_result),
            "retrieval": evaluate_retrieval_context_quality(repo_artifacts.retrieval_context_quality),
        }
        overall = compute_weighted_overall(categories, CATEGORY_WEIGHTS)

        repo_reports.append(
            {
                "repo_name": repo_artifacts.repo_name,
                "repo_dir": str(repo_artifacts.repo_dir),
                "optional_inputs": {
                    "kg_entity_count": len(repo_artifacts.knowledge_graph_entities or set()),
                    "kg_entity_source": repo_artifacts.knowledge_graph_source or "none",
                    "retrieval_payload_present": bool(repo_artifacts.retrieval_context_quality),
                    "retrieval_payload_source": repo_artifacts.retrieval_context_source or "none",
                },
                "overall": overall,
                "categories": {name: result.to_dict() for name, result in categories.items()},
            }
        )

    summary = _build_summary(repo_reports)
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "artifacts_root": str(args.artifacts_root),
        "category_weights": dict(CATEGORY_WEIGHTS),
        "methodology": dict(METHODOLOGY_METADATA),
        "summary": summary,
        "repositories": repo_reports,
    }

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")

    _print_console_summary(report, args.output)
    return 0


def _build_summary(repo_reports: List[Dict[str, Any]]) -> Dict[str, Any]:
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
    return Path(__file__).resolve().parents[1]


if __name__ == "__main__":
    raise SystemExit(main())
