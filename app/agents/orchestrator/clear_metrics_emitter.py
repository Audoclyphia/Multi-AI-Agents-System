"""CLEAR metrics emitter for the orchestrator pipeline.

This module provides utilities to emit clear_metrics.json sidecar files
during pipeline execution. The sidecar contains measured CLEAR (Cost, Latency,
Efficacy, Assurance, Reliability) metrics for each repository documentation run.

Reference: https://arxiv.org/html/2511.14136v1
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional
from uuid import uuid4

from evals.schemas.clear_metrics_schema import (
    CLEARMetrics,
    CostMetrics,
    LatencyMetrics,
    ReliabilityMetrics,
    MilestoneMetrics,
    QAOutcomes,
    generate_run_id,
    get_current_timestamp,
)


class CLEARMetricsEmitter:
    """Emits CLEAR metrics sidecar files for pipeline runs."""
    
    def __init__(self, output_dir: Path):
        """Initialize the emitter with an output directory.
        
        Args:
            output_dir: Directory where clear_metrics.json files will be written.
                       Typically tests/artifacts/orchestrator/<repo_name>/
        """
        self.output_dir = output_dir
        self._start_time: Optional[datetime] = None
        self._agent_costs: Dict[str, float] = {}
        self._agent_latencies: Dict[str, float] = {}
        self._failed_agents: list[str] = []
        self._retry_count: int = 0
        self._milestones: Dict[str, bool] = {
            "M1_task_classified": False,
            "M2_kg_context_retrieved": False,
            "M3_all_agents_produced_output": False,
            "M4_qa_tier1_syntax_passed": False,
            "M5_qa_tier2_semantic_passed": False,
            "M6_pr_opened": False,
        }
        self._qa_outcomes: Optional[Dict[str, Any]] = None
    
    def start_run(self, repo_name: str) -> None:
        """Start tracking a new repository run.
        
        Args:
            repo_name: Name of the repository being documented.
        """
        self._start_time = datetime.now(timezone.utc)
        self.repo_name = repo_name
        self.run_id = generate_run_id()
        self._agent_costs.clear()
        self._agent_latencies.clear()
        self._failed_agents.clear()
        self._retry_count = 0
        self._milestones = {
            "M1_task_classified": False,
            "M2_kg_context_retrieved": False,
            "M3_all_agents_produced_output": False,
            "M4_qa_tier1_syntax_passed": False,
            "M5_qa_tier2_semantic_passed": False,
            "M6_pr_opened": False,
        }
        self._qa_outcomes = None
    
    def record_agent_cost(self, agent_name: str, cost_usd: float) -> None:
        """Record the cost incurred by an agent.
        
        Args:
            agent_name: Name of the agent (e.g., "readme_agent", "api_agent").
            cost_usd: Cost in USD for this agent's execution.
        """
        self._agent_costs[agent_name] = cost_usd
    
    def record_agent_latency(self, agent_name: str, latency_seconds: float) -> None:
        """Record the latency of an agent execution.
        
        Args:
            agent_name: Name of the agent.
            latency_seconds: Execution time in seconds.
        """
        self._agent_latencies[agent_name] = latency_seconds
    
    def record_agent_failure(self, agent_name: str) -> None:
        """Record that an agent failed during execution.
        
        Args:
            agent_name: Name of the agent that failed.
        """
        if agent_name not in self._failed_agents:
            self._failed_agents.append(agent_name)
    
    def record_retry(self) -> None:
        """Increment the retry counter."""
        self._retry_count += 1
    
    def set_milestone(self, milestone_key: str, value: bool = True) -> None:
        """Set a milestone status.
        
        Args:
            milestone_key: One of the M1-M6 milestone keys.
            value: Whether the milestone was achieved (default True).
        """
        if milestone_key in self._milestones:
            self._milestones[milestone_key] = value
    
    def set_qa_outcomes(
        self,
        pass_rate: float,
        tier1_pass: int,
        tier2_pass: int,
        tier3_pass: int,
        total_artifacts: int,
    ) -> None:
        """Set QA verifier outcomes.
        
        Args:
            pass_rate: Overall QA pass rate (0-1).
            tier1_pass: Number of artifacts passing tier-1 (syntax).
            tier2_pass: Number of artifacts passing tier-2 (semantic).
            tier3_pass: Number of artifacts passing tier-3 (comprehensive).
            total_artifacts: Total number of artifacts evaluated.
        """
        self._qa_outcomes = {
            "qa_verifier_pass_rate": pass_rate,
            "tier1_pass": tier1_pass,
            "tier2_pass": tier2_pass,
            "tier3_pass": tier3_pass,
            "total_artifacts": total_artifacts,
        }
    
    def emit(self) -> Path:
        """Emit the clear_metrics.json sidecar file.
        
        Returns:
            Path to the emitted file.
        """
        if self._start_time is None:
            raise RuntimeError("Cannot emit CLEAR metrics: run not started. Call start_run() first.")
        
        end_time = datetime.now(timezone.utc)
        total_seconds = (end_time - self._start_time).total_seconds()
        
        # Calculate total cost
        total_cost = sum(self._agent_costs.values())
        
        # Calculate reliability metrics
        total_agents = len(self._agent_costs) + len(self._failed_agents)
        agent_failure_rate = len(self._failed_agents) / total_agents if total_agents > 0 else 0.0
        retry_rate = self._retry_count / total_agents if total_agents > 0 else 0.0
        
        # Determine doc generation success rate
        # If all agents produced output (M3), success rate is 1.0
        doc_generation_success_rate = 1.0 if self._milestones.get("M3_all_agents_produced_output") else 0.0
        
        # Build CLEARMetrics object
        metrics = CLEARMetrics(
            schema_version="1.0",
            repo_name=self.repo_name,
            run_id=self.run_id,
            recorded_at=get_current_timestamp(),
            cost=CostMetrics(
                total_usd=total_cost,
                by_agent=self._agent_costs,
                source="measured",
            ),
            latency=LatencyMetrics(
                total_seconds=total_seconds,
                webhook_to_pr_seconds=total_seconds,  # For now, same as total
                by_agent=self._agent_latencies,
                source="measured",
            ),
            reliability=ReliabilityMetrics(
                agent_failure_rate=agent_failure_rate,
                retry_rate=retry_rate,
                doc_generation_success_rate=doc_generation_success_rate,
                failed_agents=self._failed_agents,
                source="measured",
            ),
            milestones=MilestoneMetrics(
                M1_task_classified=self._milestones["M1_task_classified"],
                M2_kg_context_retrieved=self._milestones["M2_kg_context_retrieved"],
                M3_all_agents_produced_output=self._milestones["M3_all_agents_produced_output"],
                M4_qa_tier1_syntax_passed=self._milestones["M4_qa_tier1_syntax_passed"],
                M5_qa_tier2_semantic_passed=self._milestones["M5_qa_tier2_semantic_passed"],
                M6_pr_opened=self._milestones["M6_pr_opened"],
                source="measured",
            ),
        )
        
        # Add QA outcomes if available
        if self._qa_outcomes:
            metrics.qa_outcomes = QAOutcomes(
                qa_verifier_pass_rate=self._qa_outcomes["qa_verifier_pass_rate"],
                tier1_pass=self._qa_outcomes["tier1_pass"],
                tier2_pass=self._qa_outcomes["tier2_pass"],
                tier3_pass=self._qa_outcomes["tier3_pass"],
                total_artifacts=self._qa_outcomes["total_artifacts"],
            )
        
        # Ensure output directory exists
        self.output_dir.mkdir(parents=True, exist_ok=True)
        
        # Write to file
        output_path = self.output_dir / "clear_metrics.json"
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(metrics.to_dict(), f, indent=2)
        
        return output_path


def create_emitter_for_repo(repo_name: str, artifacts_root: Path) -> CLEARMetricsEmitter:
    """Create a CLEAR metrics emitter for a specific repository.
    
    Args:
        repo_name: Name of the repository.
        artifacts_root: Root artifacts directory (e.g., tests/artifacts/orchestrator).
    
    Returns:
        Configured CLEARMetricsEmitter instance.
    """
    repo_dir = artifacts_root / repo_name
    return CLEARMetricsEmitter(output_dir=repo_dir)
