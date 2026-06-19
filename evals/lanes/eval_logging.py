"""
Structured logging module for evaluation lanes.

Provides consistent, structured logging across all evaluation lanes with:
- Standardized log format
- Context-aware logging (repo, artifact, metric)
- Performance timing
- Error tracking with full context
- Prerequisite validation logging
- Metric calculation logging
"""
from __future__ import annotations

import json
import logging
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

# Configure structured logging
logger = logging.getLogger("evals")


@dataclass
class EvalContext:
    """Context information for evaluation logging."""
    lane_name: str
    repo_name: str | None = None
    artifact_name: str | None = None
    metric_name: str | None = None
    lifecycle_stage: str | None = None
    additional_context: dict[str, Any] = field(default_factory=dict)


class EvalLogger:
    """Structured logger for evaluation lanes."""
    
    def __init__(self, lane_name: str):
        self.lane_name = lane_name
        self._metrics_logged: list[dict[str, Any]] = []
    
    def _format_context(self, context: EvalContext | None = None) -> str:
        """Format context for logging."""
        if context is None:
            return f"[{self.lane_name}]"
        
        parts = [f"[{self.lane_name}"]
        if context.repo_name:
            parts.append(f"repo={context.repo_name}")
        if context.artifact_name:
            parts.append(f"artifact={context.artifact_name}")
        if context.metric_name:
            parts.append(f"metric={context.metric_name}")
        if context.lifecycle_stage:
            parts.append(f"stage={context.lifecycle_stage}")
        if context.additional_context:
            # Use JSON for nested structures, truncate to avoid log spam
            ctx_json = json.dumps(context.additional_context, default=str)
            ctx_str = ctx_json[:200] + "..." if len(ctx_json) > 200 else ctx_json
            parts.append(ctx_str)
        
        return " ".join(parts) + "]"
    
    def info(self, message: str, context: EvalContext | None = None, **kwargs):
        """Log info message."""
        ctx_str = self._format_context(context)
        logger.info(f"{ctx_str} {message}", **kwargs)
    
    def warning(self, message: str, context: EvalContext | None = None, **kwargs):
        """Log warning message."""
        ctx_str = self._format_context(context)
        logger.warning(f"{ctx_str} {message}", **kwargs)
    
    def error(self, message: str, context: EvalContext | None = None, exc_info: bool = False, **kwargs):
        """Log error message."""
        ctx_str = self._format_context(context)
        logger.error(f"{ctx_str} {message}", exc_info=exc_info, **kwargs)
    
    def debug(self, message: str, context: EvalContext | None = None, **kwargs):
        """Log debug message."""
        ctx_str = self._format_context(context)
        logger.debug(f"{ctx_str} {message}", **kwargs)
    
    def log_prerequisite_validation(
        self,
        prerequisite_name: str,
        is_valid: bool,
        details: str | None = None,
        context: EvalContext | None = None
    ):
        """Log prerequisite validation result."""
        status = "PASS" if is_valid else "FAIL"
        self.info(
            f"Prerequisite validation: {prerequisite_name} = {status}" + (f" ({details})" if details else ""),
            context=context
        )
    
    def log_metric_calculation(
        self,
        metric_name: str,
        value: float,
        details: dict[str, Any] | None = None,
        context: EvalContext | None = None
    ):
        """Log metric calculation result."""
        self._metrics_logged.append({
            "metric": metric_name,
            "value": value,
            "details": details or {},
            "context": context.additional_context if context else {},
            "timestamp": datetime.utcnow().isoformat()
        })
        
        # Truncate details in log to avoid spam
        details_str = ""
        if details:
            details_json = json.dumps(details, default=str)
            details_str = details_json[:100] + "..." if len(details_json) > 100 else details_json
        
        self.info(
            f"Metric calculated: {metric_name} = {value:.4f}" + (f" ({details_str})" if details_str else ""),
            context=context
        )
    
    def log_artifact_discovery(
        self,
        artifact_type: str,
        count: int,
        artifacts: list[str] | None = None,
        context: EvalContext | None = None
    ):
        """Log artifact discovery results."""
        artifacts_str = ""
        if artifacts:
            artifacts_str = ": " + ", ".join(artifacts[:10])
            if len(artifacts) > 10:
                artifacts_str += f" ... and {len(artifacts) - 10} more"
        
        self.info(
            f"Discovered {count} {artifact_type} artifacts{artifacts_str}",
            context=context
        )
    
    def log_lifecycle_stage_detection(
        self,
        lifecycle_stage: str,
        detection_method: str,
        context: EvalContext | None = None
    ):
        """Log lifecycle stage detection."""
        self.info(
            f"Lifecycle stage detected: {lifecycle_stage} (method: {detection_method})",
            context=context
        )
    
    def get_logged_metrics(self) -> list[dict[str, Any]]:
        """Get all logged metrics for this lane."""
        return self._metrics_logged.copy()
    
    @contextmanager
    def timed_operation(self, operation_name: str, context: EvalContext | None = None):
        """Context manager for timing operations."""
        start = time.time()
        self.debug(f"Starting operation: {operation_name}", context=context)
        try:
            yield
        finally:
            elapsed = time.time() - start
            self.debug(f"Completed operation: {operation_name} in {elapsed:.2f}s", context=context)


def create_eval_logger(lane_name: str) -> EvalLogger:
    """Factory function to create an EvalLogger."""
    return EvalLogger(lane_name)
