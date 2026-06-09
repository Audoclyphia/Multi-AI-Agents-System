"""
Competitor Metrics Adapter for Audoclyphia Evaluation.

This module loads artifacts from the evaluation pipeline and generates competitor
table formats (Prometheus Hit Rates, DocAgent Truthfulness/Completeness, CodeWiki Coverage).

Usage:
    python -m evals.competitor_report [--artifacts-root PATH] [--repo REPO_NAME] [--output FORMAT]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from .loaders import discover_artifact_repositories, load_repo_artifacts, default_artifacts_root
from .metrics import (
    evaluate_api_document,
    evaluate_readme_document,
    evaluate_retrieval_context_quality,
)


def _project_root() -> Path:
    """Return project-root directory (parent of evals package)."""
    return Path(__file__).resolve().parents[1]


def generate_prometheus_table(repo_artifacts: Any) -> Dict[str, float]:
    """
    Generate Prometheus Hit Rates from retrieval context quality metrics.
    
    Maps: file_hit_rate, symbol_hit_rate, span_hit_rate
    """
    # Use retrieval_context_quality from artifacts if present, else empty dict
    ctx_data = getattr(repo_artifacts, 'retrieval_context_quality', {}) or {}
    result = evaluate_retrieval_context_quality(ctx_data)
    
    if not result.available:
        return {
            "File Hit Rate": 0.0,
            "Class/Function Hit Rate": 0.0,
            "Span Hit Rate": 0.0,
        }
    
    metrics = result.metrics
    return {
        "File Hit Rate": round(metrics.get("file_hit_rate", 0.0), 4),
        "Class/Function Hit Rate": round(metrics.get("symbol_hit_rate", 0.0), 4),
        "Span Hit Rate": round(metrics.get("span_hit_rate", 0.0), 4),
    }


def generate_docagent_table(repo_artifacts: Any) -> Dict[str, float]:
    """
    Generate DocAgent Truthfulness & Completeness metrics from API document.
    
    Maps: Completeness (coverage + description + responses ratios averaged)
          Truthfulness (existence_ratio from KG cross-reference)
    """
    kg_dict = getattr(repo_artifacts, 'knowledge_graph_entities_by_document_type', {}) or {}
    kg_entities = kg_dict.get('api')
    
    result = evaluate_api_document(
        getattr(repo_artifacts, 'api_document', {}),
        knowledge_graph_entities=kg_entities
    )
    
    if not result.available:
        return {
            "Completeness": 0.0,
            "Truthfulness (Existence Ratio)": 0.0,
        }
    
    metrics = result.metrics
    
    # Completeness: average of endpoint coverage, description ratio, responses ratio
    completeness = (
        metrics.get("endpoint_coverage", 0.0) +
        metrics.get("description_ratio", 0.0) +
        metrics.get("responses_ratio", 0.0)
    ) / 3.0
    
    return {
        "Completeness": round(completeness, 4),
        "Truthfulness (Existence Ratio)": round(metrics.get("existence_ratio", 0.0), 4),
        "KG Coverage (Entity Recall)": round(metrics.get("entity_recall", 0.0), 4),
    }


def generate_codewiki_table(repo_artifacts: Any) -> Dict[str, float]:
    """
    Generate CodeWiki Coverage & Quality Score metrics from README.
    
    Maps: Coverage (section_coverage from README structure)
          Quality Score (overall score from README evaluation)
    """
    kg_dict = getattr(repo_artifacts, 'knowledge_graph_entities_by_document_type', {}) or {}
    kg_entities = kg_dict.get('readme')
    
    result = evaluate_readme_document(
        getattr(repo_artifacts, 'readme_text', ""),
        knowledge_graph_entities=kg_entities
    )
    
    if not result.available:
        return {
            "Coverage Score": 0.0,
            "Quality Score (Deterministic)": 0.0,
        }
    
    metrics = result.metrics
    
    return {
        "Coverage Score": round(metrics.get("section_coverage", 0.0), 4),
        "KG Entity Recall": round(metrics.get("entity_recall", 0.0), 4),
        "Quality Score (Deterministic)": round(result.score, 4),
    }


def build_competitor_report(repo_artifacts: Any) -> Dict[str, Any]:
    """
    Build the complete competitor report from loaded artifacts.
    """
    return {
        "repo_name": repo_artifacts.repo_name,
        "repo_dir": str(repo_artifacts.repo_dir),
        "Prometheus": generate_prometheus_table(repo_artifacts),
        "DocAgent": generate_docagent_table(repo_artifacts),
        "CodeWiki": generate_codewiki_table(repo_artifacts),
    }


def format_table_json_pretty(data: Dict[str, Any], indent: int = 2) -> str:
    """Format data as pretty-printed JSON."""
    return json.dumps(data, indent=indent, sort_keys=True)


def print_competitor_summary(reports: List[Dict[str, Any]], format_type: str = "text") -> None:
    if not reports:
        print("No artifacts found to report.", file=sys.stderr)
        return
    
    if format_type == "json":
        # Make a single output dictionary
        print(format_table_json_pretty({r["repo_name"]: {
            "Prometheus": r["Prometheus"],
            "DocAgent": r["DocAgent"],
            "CodeWiki": r["CodeWiki"],
        } for r in reports}))
        return
    
    print("\n" + "=" * 80)
    print("AUDOCLYPHIA COMPETITOR METRICS REPORT")
    print("=" * 80)
    
    for report in reports:
        repo_name = report["repo_name"]
        print(f"\nRepository: {repo_name}")
        print("-" * 80)
        
        # Prometheus Table
        print("\n### PROMETHEUS RETRIEVAL METRICS ###")
        print(f"{'Metric':<30} | Value")
        print("-" * 40)
        for key, value in report.get("Prometheus", {}).items():
            print(f"{key:<30} | {value:.4f}")
        
        # DocAgent Table
        print("\n### DOCAGENT COMPLETENESS & TRUTHFULNESS ###")
        print(f"{'Metric':<30} | Value")
        print("-" * 40)
        for key, value in report.get("DocAgent", {}).items():
            print(f"{key:<30} | {value:.4f}")
        
        # CodeWiki Table
        print("\n### CODEWIKI QUALITY & COVERAGE ###")
        print(f"{'Metric':<30} | Value")
        print("-" * 40)
        for key, value in report.get("CodeWiki", {}).items():
            print(f"{key:<30} | {value:.4f}")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Audoclyphia competitor metrics adapter")
    parser.add_argument(
        "--artifacts-root", 
        type=Path, 
        help=f"Root dir to search for repo artifacts"
    )
    parser.add_argument(
        "--repo",
        type=str,
        help="Run for a specific repository (folder name) only"
    )
    parser.add_argument(
        "--output",
        type=str,
        choices=["text", "json"],
        default="text",
        help="Output format"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    
    root_dir = args.artifacts_root or default_artifacts_root(_project_root())
    if not root_dir.exists():
        print(f"Error: Artifacts root directory '{root_dir}' does not exist.", file=sys.stderr)
        return 1
        
    repo_dirs = discover_artifact_repositories(root_dir)
    
    if args.repo:
        repo_dirs = [d for d in repo_dirs if d.name == args.repo]
        if not repo_dirs:
            print(f"Error: Repository '{args.repo}' not found in {root_dir}.", file=sys.stderr)
            return 1
            
    reports = []
    for repo_artifacts in repo_dirs:
        try:
            report = build_competitor_report(repo_artifacts)
            reports.append(report)
        except Exception as e:
            print(f"Warning: Failed to load or evaluate '{repo_artifacts.repo_name}': {e}", file=sys.stderr)
            
    print_competitor_summary(reports, format_type=args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())
