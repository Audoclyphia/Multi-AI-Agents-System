"""
Utility functions for evaluation lanes.

This module provides helper functions for:
- Standardized result building
- Result saving with consistent format
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from evals.lanes.eval_logging import EvalLogger


@dataclass
class LaneResult:
    """Standardized result structure for evaluation lanes."""
    lane_name: str
    overall_composite: float
    repo_count: int
    per_repo: dict[str, Any]
    metadata: dict[str, Any] = field(default_factory=dict)
    errors: list[dict[str, Any]] = field(default_factory=list)
    logged_metrics: list[dict[str, Any]] = field(default_factory=list)
    health_checks: dict[str, dict[str, Any]] = field(default_factory=dict)


def build_lane_result(
    lane_name: str,
    overall_composite: float,
    repo_count: int,
    per_repo: dict[str, Any],
    logger: EvalLogger,
    health_checks: dict[str, dict[str, Any]] | None = None,
    metadata: dict[str, Any] | None = None,
) -> LaneResult:
    """Build a standardized LaneResult."""
    return LaneResult(
        lane_name=lane_name,
        overall_composite=overall_composite,
        repo_count=repo_count,
        per_repo=per_repo,
        metadata=metadata or {},
        errors=[],
        logged_metrics=logger.get_logged_metrics(),
        health_checks=health_checks or {},
    )


def save_lane_result(
    result: LaneResult,
    output_dir: Path,
    prefix: str = "",
) -> Path:
    """Save result to JSON file and return the path."""
    output_dir.mkdir(parents=True, exist_ok=True)
    
    filename = f"{prefix}_{result.lane_name}_report.json" if prefix else f"{result.lane_name}_report.json"
    output_path = output_dir / filename
    
    result_dict = {
        "lane": result.lane_name,
        "overall_composite": result.overall_composite,
        "repo_count": result.repo_count,
        "per_repo": result.per_repo,
        "metadata": result.metadata,
        "errors": result.errors,
        "logged_metrics": result.logged_metrics,
        "health_checks": result.health_checks,
        "timestamp": datetime.utcnow().isoformat()
    }
    
    output_path.write_text(json.dumps(result_dict, indent=2), encoding="utf-8")
    return output_path
