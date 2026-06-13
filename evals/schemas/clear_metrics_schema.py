"""CLEAR Framework metrics schema for Audoclyphia documentation generation system.

This module defines the schema for clear_metrics.json sidecar files that the pipeline
emits per repository run. The CLEAR Framework (arXiv:2511.14136) measures:
- Cost (C): Economic efficiency, API token consumption, inference costs, infrastructure overhead
- Latency (L): Response time through planning, execution, reflection phases
- Efficacy (E): Task completion quality through accuracy metrics + domain-specific measurements
- Assurance (A): Safety, security, policy compliance
- Reliability (R): Consistency through pass@k metric (probability of achieving k consecutive successes)

For Audoclyphia's documentation generation use case:
- Cost: Total OpenRouter spend per doc run, cost-normalized accuracy (CNA), cost per success (CPS)
- Latency: End-to-end time from webhook receipt to PR open, SLA compliance rate
- Efficacy: Documentation quality metrics (RAGAS scores, functional correctness)
- Assurance: QA verifier pass rates, policy adherence, security assessment
- Reliability: Milestone-based KPIs, pass@k for consecutive successful runs

Reference: https://arxiv.org/html/2511.14136v1, https://galileo.ai/blog/benchmarks-multi-agent-ai
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, Optional
from uuid import uuid4


@dataclass
class CostMetrics:
    """Cost metrics for a single repository documentation run."""
    
    total_usd: float
    by_agent: Dict[str, float]
    source: str = "measured"  # "measured", "inferred", "unavailable"


@dataclass
class LatencyMetrics:
    """Latency metrics for a single repository documentation run."""
    
    total_seconds: float
    webhook_to_pr_seconds: float
    by_agent: Dict[str, float]
    source: str = "measured"  # "measured", "inferred", "unavailable"


@dataclass
class ReliabilityMetrics:
    """Reliability metrics for a single repository documentation run."""
    
    agent_failure_rate: float
    retry_rate: float
    doc_generation_success_rate: float
    failed_agents: list[str]
    source: str = "measured"  # "measured", "inferred", "unavailable"


@dataclass
class MilestoneMetrics:
    """Milestone-based KPIs for pipeline stages."""
    
    M1_task_classified: bool
    M2_kg_context_retrieved: bool
    M3_all_agents_produced_output: bool
    M4_qa_tier1_syntax_passed: bool
    M5_qa_tier2_semantic_passed: bool
    M6_pr_opened: bool
    source: str = "measured"  # "measured", "inferred", "unavailable"


@dataclass
class QAOutcomes:
    """QA verifier outcomes for generated artifacts."""
    
    qa_verifier_pass_rate: float
    tier1_pass: int
    tier2_pass: int
    tier3_pass: int
    total_artifacts: int


@dataclass
class CLEARMetrics:
    """Complete CLEAR metrics for a single repository documentation run."""
    
    schema_version: str = "1.0"
    repo_name: str = ""
    run_id: str = ""
    recorded_at: str = ""
    cost: Optional[CostMetrics] = None
    latency: Optional[LatencyMetrics] = None
    reliability: Optional[ReliabilityMetrics] = None
    milestones: Optional[MilestoneMetrics] = None
    qa_outcomes: Optional[QAOutcomes] = None
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary representation for JSON serialization."""
        result: Dict[str, Any] = {
            "schema_version": self.schema_version,
            "repo_name": self.repo_name,
            "run_id": self.run_id,
            "recorded_at": self.recorded_at,
        }
        
        if self.cost:
            result["cost"] = {
                "total_usd": self.cost.total_usd,
                "by_agent": self.cost.by_agent,
                "source": self.cost.source,
            }
        
        if self.latency:
            result["latency"] = {
                "total_seconds": self.latency.total_seconds,
                "webhook_to_pr_seconds": self.latency.webhook_to_pr_seconds,
                "by_agent": self.latency.by_agent,
                "source": self.latency.source,
            }
        
        if self.reliability:
            result["reliability"] = {
                "agent_failure_rate": self.reliability.agent_failure_rate,
                "retry_rate": self.reliability.retry_rate,
                "doc_generation_success_rate": self.reliability.doc_generation_success_rate,
                "failed_agents": self.reliability.failed_agents,
                "source": self.reliability.source,
            }
        
        if self.milestones:
            result["milestones"] = {
                "M1_task_classified": self.milestones.M1_task_classified,
                "M2_kg_context_retrieved": self.milestones.M2_kg_context_retrieved,
                "M3_all_agents_produced_output": self.milestones.M3_all_agents_produced_output,
                "M4_qa_tier1_syntax_passed": self.milestones.M4_qa_tier1_syntax_passed,
                "M5_qa_tier2_semantic_passed": self.milestones.M5_qa_tier2_semantic_passed,
                "M6_pr_opened": self.milestones.M6_pr_opened,
                "source": self.milestones.source,
            }
        
        if self.qa_outcomes:
            result["qa_outcomes"] = {
                "qa_verifier_pass_rate": self.qa_outcomes.qa_verifier_pass_rate,
                "tier1_pass": self.qa_outcomes.tier1_pass,
                "tier2_pass": self.qa_outcomes.tier2_pass,
                "tier3_pass": self.qa_outcomes.tier3_pass,
                "total_artifacts": self.qa_outcomes.total_artifacts,
            }
        
        return result
    
    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CLEARMetrics":
        """Create CLEARMetrics from dictionary representation."""
        metrics = cls()
        metrics.schema_version = data.get("schema_version", "1.0")
        metrics.repo_name = data.get("repo_name", "")
        metrics.run_id = data.get("run_id", "")
        metrics.recorded_at = data.get("recorded_at", "")
        
        if "cost" in data:
            cost_data = data["cost"]
            metrics.cost = CostMetrics(
                total_usd=cost_data.get("total_usd", 0.0),
                by_agent=cost_data.get("by_agent", {}),
                source=cost_data.get("source", "unavailable"),
            )
        
        if "latency" in data:
            latency_data = data["latency"]
            metrics.latency = LatencyMetrics(
                total_seconds=latency_data.get("total_seconds", 0.0),
                webhook_to_pr_seconds=latency_data.get("webhook_to_pr_seconds", 0.0),
                by_agent=latency_data.get("by_agent", {}),
                source=latency_data.get("source", "unavailable"),
            )
        
        if "reliability" in data:
            reliability_data = data["reliability"]
            metrics.reliability = ReliabilityMetrics(
                agent_failure_rate=reliability_data.get("agent_failure_rate", 0.0),
                retry_rate=reliability_data.get("retry_rate", 0.0),
                doc_generation_success_rate=reliability_data.get("doc_generation_success_rate", 0.0),
                failed_agents=reliability_data.get("failed_agents", []),
                source=reliability_data.get("source", "unavailable"),
            )
        
        if "milestones" in data:
            milestones_data = data["milestones"]
            metrics.milestones = MilestoneMetrics(
                M1_task_classified=milestones_data.get("M1_task_classified", False),
                M2_kg_context_retrieved=milestones_data.get("M2_kg_context_retrieved", False),
                M3_all_agents_produced_output=milestones_data.get("M3_all_agents_produced_output", False),
                M4_qa_tier1_syntax_passed=milestones_data.get("M4_qa_tier1_syntax_passed", False),
                M5_qa_tier2_semantic_passed=milestones_data.get("M5_qa_tier2_semantic_passed", False),
                M6_pr_opened=milestones_data.get("M6_pr_opened", False),
                source=milestones_data.get("source", "unavailable"),
            )
        
        if "qa_outcomes" in data:
            qa_data = data["qa_outcomes"]
            metrics.qa_outcomes = QAOutcomes(
                qa_verifier_pass_rate=qa_data.get("qa_verifier_pass_rate", 0.0),
                tier1_pass=qa_data.get("tier1_pass", 0),
                tier2_pass=qa_data.get("tier2_pass", 0),
                tier3_pass=qa_data.get("tier3_pass", 0),
                total_artifacts=qa_data.get("total_artifacts", 0),
            )
        
        return metrics


# Fields that can be inferred from existing artifacts
INFERABLE_FROM_ARTIFACTS = {
    "doc_generation_success_rate",
    "qa_verifier_pass_rate",
    "milestones.M3",
    "milestones.M6",
}

# Fields that cannot be inferred and must be marked as unavailable
NOT_INFERABLE = {
    "cost_per_run_usd",
    "retry_rate",
    "latency_seconds",
    "agent_failure_rate",
    "milestones.M1",
    "milestones.M2",
    "milestones.M4",
    "milestones.M5",
}


def generate_run_id() -> str:
    """Generate a unique run ID for a CLEAR metrics record."""
    return str(uuid4())


def get_current_timestamp() -> str:
    """Get current timestamp in ISO 8601 format."""
    return datetime.now(timezone.utc).isoformat()
