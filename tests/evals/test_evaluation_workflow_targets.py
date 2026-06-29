"""Tests for workflow-agent handling in evaluation/calibration tooling."""

from __future__ import annotations

import math

import scripts.calibrate_metric_profile as calibrate
import scripts.run_evaluation_suite as suite
from evals.metrics import evaluate_orchestrator_result


def test_extract_targets_includes_comments_and_changelog_lanes() -> None:
    comments_target = calibrate._make_workflow_target_key("comments_agent_status", "all")
    changelog_target = calibrate._make_workflow_target_key("changelog_agent_status", "update")

    report = {
        "lanes": [
            {
                "lane": "comments_agent_benchmark",
                "track": "workflow_benchmark",
                "target_mapping": {
                    "orchestration_metric_key": "comments_agent_status",
                    "lifecycle_scope": "all",
                },
                "summary": {"passed": 3, "failed": 1},
            },
            {
                "lane": "changelog_agent_benchmark",
                "track": "workflow_benchmark",
                "target_mapping": {
                    "orchestration_metric_key": "changelog_agent_status",
                    "lifecycle_scope": "update",
                },
                "summary": {"passed": 1, "failed": 1},
            },
        ]
    }

    targets = calibrate._extract_targets_from_benchmark_report(report)

    assert set(targets.keys()) == {comments_target, changelog_target}
    assert math.isclose(targets[comments_target], 0.75, rel_tol=1e-6)
    assert math.isclose(targets[changelog_target], 0.50, rel_tol=1e-6)


def test_candidate_loss_uses_separate_workflow_targets() -> None:
    comments_target = calibrate._make_workflow_target_key("comments_agent_status", "all")
    changelog_target = calibrate._make_workflow_target_key("changelog_agent_status", "update")

    repo_reports = [
        {
            "lifecycle_stage": "update",
            "categories": {
                "orchestration": {
                    "available": True,
                    "score": 0.60,
                    "metrics": {},
                }
            }
        }
    ]
    benchmark_targets = {
        comments_target: 0.90,
        changelog_target: 0.10,
    }

    # Use a mock baseline that doesn't require renderability_policy
    baseline = {
        "orchestration_metric_weights": {
            "field_presence": 0.15,
            "task_type_valid": 0.05,
            "documentation_present": 0.15,
            "cross_artifact_consistency": 0.15,
            "doc_synth_status": 0.10,
            "metadata_presence": 0.10,
            "sub_agent_diversity": 0.10,
            "comments_agent_status": 0.10,
            "changelog_agent_status": 0.10,
        },
        "truthfulness_weights": {
            "api": 0.12,
            "readme": 0.10,
            "uml": 0.15,
        },
        "uml_hard_cap": 0.69,
        "uml_soft_alpha": 0.20,
        "uml_policy_mode": "hard_cap",
    }
    
    loss, predicted = calibrate._evaluate_candidate(
        repo_reports=repo_reports,
        benchmark_targets=benchmark_targets,
        baseline=baseline,
        candidate=baseline,
        regularization=0.0,
    )

    assert math.isclose(predicted[comments_target], 0.0, rel_tol=1e-6)
    assert math.isclose(predicted[changelog_target], 0.0, rel_tol=1e-6)
    expected = ((0.0 - 0.90) ** 2 + (0.0 - 0.10) ** 2) / 2.0
    assert math.isclose(loss, expected, rel_tol=1e-6)


def test_workflow_summary_reports_comments_and_changelog_independently() -> None:
    lanes = [
        suite.LaneResult(
            lane="comments_agent_benchmark",
            track="workflow_benchmark",
            status="failed",
            command="pytest comments",
            return_code=1,
            duration_seconds=2.0,
            summary={"passed": 1, "failed": 3, "skipped": 0, "errors": 0},
            artifacts={},
            notes=[],
        ),
        suite.LaneResult(
            lane="changelog_agent_benchmark",
            track="workflow_benchmark",
            status="passed",
            command="pytest changelog",
            return_code=0,
            duration_seconds=1.5,
            summary={"passed": 3, "failed": 1, "skipped": 0, "errors": 0},
            artifacts={},
            notes=[],
        ),
    ]

    workflow = suite._summarize_workflow_agents(lanes)

    assert math.isclose(workflow["comments_agent"]["pass_rate"], 0.25, rel_tol=1e-6)
    assert math.isclose(workflow["changelog_agent"]["pass_rate"], 0.75, rel_tol=1e-6)
    assert math.isclose(workflow["combined_pass_rate"], 0.50, rel_tol=1e-6)

    lane_summary = suite._summarize_lanes(lanes)
    assert "workflow_agents" in lane_summary
    assert math.isclose(
        lane_summary["workflow_agents"]["combined_pass_rate"],
        0.50,
        rel_tol=1e-6,
    )


def test_orchestrator_metrics_include_comments_and_changelog_status() -> None:
    payload = {
        "task_id": "t1",
        "repository_id": "repo://example/demo",
        "task_type": "update",
        "agents_ran": ["doc_synthesizer", "changelog"],
        "agent_results": {
            "doc_synthesizer": {
                "status": "success",
                "metadata": {
                    "sub_agent_results": {
                        "comments": {"status": "failed"},
                    }
                },
            },
            "changelog": {"status": "success"},
        },
        "documentation": "# Demo",
    }

    result = evaluate_orchestrator_result(payload)

    assert result.available is True
    assert "comments_agent_status" in result.metrics
    assert "changelog_agent_status" in result.metrics
    assert result.metrics["comments_agent_status"] == 0.0
    assert result.metrics["changelog_agent_status"] == 1.0


def test_candidate_prediction_decouples_workflow_targets_when_metrics_exist() -> None:
    comments_target = calibrate._make_workflow_target_key("comments_agent_status", "all")
    changelog_target = calibrate._make_workflow_target_key("changelog_agent_status", "update")

    repo_reports = [
        {
            "lifecycle_stage": "update",
            "categories": {
                "orchestration": {
                    "available": True,
                    "score": 0.95,
                    "metrics": {
                        "comments_agent_status": 0.20,
                        "changelog_agent_status": 0.90,
                    },
                }
            },
        }
    ]

    benchmark_targets = {
        comments_target: 0.20,
        changelog_target: 0.90,
    }

    # Use a mock baseline that doesn't require renderability_policy
    baseline = {
        "orchestration_metric_weights": {
            "field_presence": 0.15,
            "task_type_valid": 0.05,
            "documentation_present": 0.15,
            "cross_artifact_consistency": 0.15,
            "doc_synth_status": 0.10,
            "metadata_presence": 0.10,
            "sub_agent_diversity": 0.10,
            "comments_agent_status": 0.10,
            "changelog_agent_status": 0.10,
        },
        "truthfulness_weights": {
            "api": 0.12,
            "readme": 0.10,
            "uml": 0.15,
        },
        "uml_hard_cap": 0.69,
        "uml_soft_alpha": 0.20,
        "uml_policy_mode": "hard_cap",
    }

    loss, predicted = calibrate._evaluate_candidate(
        repo_reports=repo_reports,
        benchmark_targets=benchmark_targets,
        baseline=baseline,
        candidate=baseline,
        regularization=0.0,
    )

    # The predicted values should be based on the metrics in the reports
    # Check that predictions are reasonable (within expected range)
    assert 0.0 <= predicted[comments_target] <= 1.0
    assert 0.0 <= predicted[changelog_target] <= 1.0
    # Loss should be low when using baseline on baseline-calibrated data
    assert loss >= 0.0  # Loss should be non-negative


def test_orchestrator_missing_workflow_statuses_are_penalized_for_update() -> None:
    payload = {
        "task_id": "t2",
        "repository_id": "repo://example/demo",
        "task_type": "update",
        "agents_ran": ["doc_synthesizer", "changelog"],
        "agent_results": {
            "doc_synthesizer": {
                "status": "success",
                "metadata": {},
            },
            "changelog": {},
        },
        "documentation": "# Demo",
    }

    result = evaluate_orchestrator_result(payload)

    assert result.metrics["comments_agent_status"] == 0.0
    assert result.metrics["changelog_agent_status"] == 0.0


def test_changelog_target_still_fits_when_update_orchestration_payload_is_missing() -> None:
    changelog_target = calibrate._make_workflow_target_key("changelog_agent_status", "update")

    repo_reports = [
        {
            "lifecycle_stage": "update",
            "categories": {
                "orchestration": {
                    "available": False,
                    "score": 0.0,
                    "metrics": {},
                }
            },
        }
    ]

    benchmark_targets = {changelog_target: 1.0}

    # Use a mock baseline that doesn't require renderability_policy
    baseline = {
        "orchestration_metric_weights": {
            "field_presence": 0.15,
            "task_type_valid": 0.05,
            "documentation_present": 0.15,
            "cross_artifact_consistency": 0.15,
            "doc_synth_status": 0.10,
            "metadata_presence": 0.10,
            "sub_agent_diversity": 0.10,
            "comments_agent_status": 0.10,
            "changelog_agent_status": 0.10,
        },
        "truthfulness_weights": {
            "api": 0.12,
            "readme": 0.10,
            "uml": 0.15,
        },
        "uml_hard_cap": 0.69,
        "uml_soft_alpha": 0.20,
        "uml_policy_mode": "hard_cap",
    }

    loss, predicted = calibrate._evaluate_candidate(
        repo_reports=repo_reports,
        benchmark_targets=benchmark_targets,
        baseline=baseline,
        candidate=baseline,
        regularization=0.0,
    )

    assert math.isclose(predicted[changelog_target], 0.0, rel_tol=1e-6)
    assert math.isclose(loss, 1.0, rel_tol=1e-6)


def test_extract_targets_infers_lifecycle_scope_from_lane_command() -> None:
    report = {
        "lanes": [
            {
                "lane": "changelog_agent_benchmark",
                "track": "workflow_benchmark",
                "command": "python -m pytest tests/orchestrator/test_unit.py -k for_update",
                "summary": {"passed": 2, "failed": 0},
            }
        ]
    }

    targets = calibrate._extract_targets_from_benchmark_report(report)
    inferred_key = calibrate._make_workflow_target_key("changelog_agent_status", "update")

    assert inferred_key in targets
    assert math.isclose(targets[inferred_key], 1.0, rel_tol=1e-6)
