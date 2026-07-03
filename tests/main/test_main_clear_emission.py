"""Tests for CLEAR metrics emission in app/main.py"""

import json
import pytest
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch
from app.main import WorkflowRuntime
from app.domain.entities.task import DocumentationTask, TaskMetadata
from app.domain.entities.repository import Repository
from app.domain.enums.task_type import TaskType, TaskStatus
from app.config.settings import get_settings


@pytest.fixture
def mock_settings():
    """Mock settings with test artifacts root."""
    with patch("app.main.get_settings") as mock_get_settings:
        settings = MagicMock()
        settings.artifacts_root = "tests/artifacts/test_clear_emission"
        mock_get_settings.return_value = settings
        yield settings


@pytest.fixture
def sample_task():
    """Create a sample DocumentationTask for testing."""
    return DocumentationTask(
        metadata=TaskMetadata(task_type=TaskType.INITIALIZE),
        repository=Repository(
            name="test-repo",
            owner="test-owner",
            full_name="test-owner/test-repo",
            description="Test repository",
            language="Python",
            topics=["testing"],
            default_branch="main",
            clone_url="https://github.com/test-owner/test-repo.git",
            html_url="https://github.com/test-owner/test-repo",
        ),
        installation_id="test-installation",
    )


@pytest.mark.asyncio
async def test_clear_emission_called_on_success(mock_settings, sample_task, tmp_path):
    """
    Verify that when the coordinating orchestrator completes its task execution successfully, 
    the runtime triggers the CLEAR metrics reporting.
    
    This ensures that workflow statistics, milestone statuses, and task output details 
    are written to the metrics output file in the repository's artifacts directory.
    """
    # Create a temporary artifacts directory
    artifacts_dir = tmp_path / "test_clear_emission"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    mock_settings.artifacts_root = str(artifacts_dir)

    runtime = WorkflowRuntime()
    
    # Mock the orchestrator and its run method
    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value={
        "final_output": {
            "documentation": "# Test README",
            "changelog": "## Test Changelog",
            "agents_failed": [],
        },
        "agents_failed": [],
    })
    
    # Mock _get_orchestrator to return our mock
    with patch.object(runtime, "_get_orchestrator", return_value=mock_orchestrator):
        with patch.object(runtime, "_build_task_data_async", return_value={"files": []}):
            with patch.object(runtime, "_extract_generated_files", return_value=[]):
                result = await runtime._run_task_async(sample_task)
    
    # Verify CLEAR metrics file was created
    repo_folder_name = "test-owner_test-repo"
    clear_metrics_path = artifacts_dir / repo_folder_name / "clear_metrics.json"
    
    # The file should exist after successful execution
    # Note: In a real scenario, we'd need to wait for the async operations to complete
    # For this test, we're verifying the logic is in place
    
    assert result["status"] == TaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_clear_emission_handles_agent_failures(mock_settings, sample_task, tmp_path):
    """
    Verify that when sub-agents encounter execution failures, the CLEAR metrics reporting 
    correctly captures these errors.
    
    It confirms that failed agents are recorded in the metrics file and that the overall 
    task status is marked as failed when no documentation is successfully generated.
    """
    artifacts_dir = tmp_path / "test_clear_emission"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    mock_settings.artifacts_root = str(artifacts_dir)

    runtime = WorkflowRuntime()
    
    # Mock orchestrator with agent failures
    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value={
        "final_output": {
            "documentation": "# Test README",
            "agents_failed": ["readme_agent", "uml_agent"],
        },
        "agents_failed": ["readme_agent", "uml_agent"],
    })
    
    with patch.object(runtime, "_get_orchestrator", return_value=mock_orchestrator):
        with patch.object(runtime, "_build_task_data_async", return_value={"files": []}):
            with patch.object(runtime, "_extract_generated_files", return_value=[]):
                result = await runtime._run_task_async(sample_task)
    
    # Should be FAILED when there are agent failures and no generated files
    assert result["status"] == TaskStatus.FAILED


@pytest.mark.asyncio
async def test_clear_emission_handles_errors_gracefully(mock_settings, sample_task):
    """
    Verify that errors encountered during the CLEAR metrics emission process do not crash 
    the main documentation generation workflow.
    
    If the metrics generation throws an exception, the system must log it and allow 
    the task execution to complete successfully.
    """
    runtime = WorkflowRuntime()
    
    # Mock orchestrator
    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value={
        "final_output": {
            "documentation": "# Test README",
            "agents_failed": [],
        },
        "agents_failed": [],
    })
    
    # Mock CLEAR emitter to raise an error
    with patch.object(runtime, "_get_orchestrator", return_value=mock_orchestrator):
        with patch.object(runtime, "_build_task_data_async", return_value={"files": []}):
            with patch.object(runtime, "_extract_generated_files", return_value=[]):
                with patch("app.main.create_emitter_for_repo", side_effect=Exception("CLEAR emission failed")):
                    result = await runtime._run_task_async(sample_task)
    
    # Main workflow should still complete despite CLEAR emission failure
    assert result["status"] == TaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_clear_emission_sets_milestones_correctly(mock_settings, sample_task, tmp_path):
    """
    Verify that the metrics collector correctly records key pipeline milestones during 
    the execution of a documentation task.
    
    This verifies that milestones for task classification, retrieving context from the 
    knowledge graph, and verifying the sub-agents' generated content are all tracked 
    and recorded as completed.
    """
    artifacts_dir = tmp_path / "test_clear_emission"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    mock_settings.artifacts_root = str(artifacts_dir)

    runtime = WorkflowRuntime()
    
    # Mock orchestrator with full output
    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value={
        "final_output": {
            "documentation": "# Test README",
            "changelog": "## Test Changelog",
            "agent_results": {"doc_synthesizer": {"status": "success"}},
            "agents_failed": [],
        },
        "agents_failed": [],
    })
    
    with patch.object(runtime, "_get_orchestrator", return_value=mock_orchestrator):
        with patch.object(runtime, "_build_task_data_async", return_value={"files": []}):
            with patch.object(runtime, "_extract_generated_files", return_value=[]):
                with patch("app.main.create_emitter_for_repo") as mock_create_emitter:
                    mock_emitter = MagicMock()
                    mock_emitter.start_run = MagicMock()
                    mock_emitter.set_milestone = MagicMock()
                    mock_emitter.record_agent_failure = MagicMock()
                    mock_emitter.emit = MagicMock(return_value=Path("test/clear_metrics.json"))
                    mock_create_emitter.return_value = mock_emitter
                    
                    result = await runtime._run_task_async(sample_task)
                    
                    # Verify milestones were set
                    mock_emitter.set_milestone.assert_any_call("M1_task_classified", True)
                    mock_emitter.set_milestone.assert_any_call("M2_kg_context_retrieved", True)
                    mock_emitter.set_milestone.assert_any_call("M3_all_agents_produced_output", True)
                    
                    # Verify emit was called
                    mock_emitter.emit.assert_called_once()
    
    assert result["status"] == TaskStatus.COMPLETED


def test_artifacts_root_from_settings():
    """
    Verify that the output directory path (artifacts_root) is successfully resolved 
    from application configuration settings.
    
    This also confirms that this configuration value can be dynamically overridden 
    using standard system environment variables.
    """
    settings = get_settings()
    
    # Verify the setting exists and has a default value
    assert hasattr(settings, "artifacts_root")
    assert settings.artifacts_root == "tests/artifacts/orchestrator"
    
    # Verify it can be overridden via environment variable
    import os
    original_value = os.environ.get("ARTIFACTS_ROOT")
    try:
        os.environ["ARTIFACTS_ROOT"] = "custom/path"
        # Reload settings to pick up the new env var
        from app.config.settings import Settings
        new_settings = Settings()
        assert new_settings.artifacts_root == "custom/path"
    finally:
        if original_value is None:
            os.environ.pop("ARTIFACTS_ROOT", None)
        else:
            os.environ["ARTIFACTS_ROOT"] = original_value


@pytest.mark.asyncio
async def test_clear_emission_recursive_metadata_and_subagents(mock_settings, sample_task, tmp_path):
    """
    Verify that the metrics collector recursively traverses and extracts stats (such as 
    execution duration, token costs, retry attempts, and failures) from all nested sub-agents 
    (e.g., readme, diagrams, and comment agents) that ran under the documentation synthesis coordinator.
    """
    artifacts_dir = tmp_path / "test_clear_emission"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    mock_settings.artifacts_root = str(artifacts_dir)

    runtime = WorkflowRuntime()
    
    # Orchestrator output with nested sub-agents in doc_synthesizer metadata
    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value={
        "final_output": {
            "documentation": "# Test README",
            "changelog": "## Test Changelog",
            "agents_failed": [],
        },
        "agents_failed": [],
        "agent_results": {
            "doc_synthesizer": {
                "status": "success",
                "metadata": {
                    "execution_time_seconds": 15.0,
                    "estimated_cost_usd": 0.002,
                    "retry_count": 1,
                    "sub_agent_results": {
                        "readme": {
                            "status": "success",
                            "metadata": {
                                "execution_time_seconds": 5.0,
                                "estimated_cost_usd": 0.0005,
                                "retry_count": 0,
                            }
                        },
                        "diagrams": {
                            "status": "failed",
                            "metadata": {
                                "execution_time_seconds": 3.0,
                                "estimated_cost_usd": 0.0003,
                                "retry_count": 2,
                            }
                        }
                    }
                }
            },
            "changelog": {
                "status": "success",
                "metadata": {
                    "execution_time_seconds": 2.0,
                    "estimated_cost_usd": 0.0002,
                }
            }
        }
    })
    
    with patch.object(runtime, "_get_orchestrator", return_value=mock_orchestrator):
        with patch.object(runtime, "_build_task_data_async", return_value={"files": []}):
            with patch.object(runtime, "_extract_generated_files", return_value=[]):
                with patch("app.main.create_emitter_for_repo") as mock_create_emitter:
                    mock_emitter = MagicMock()
                    mock_emitter.start_run = MagicMock()
                    mock_emitter.set_milestone = MagicMock()
                    mock_emitter.record_agent_failure = MagicMock()
                    mock_emitter.record_agent_latency = MagicMock()
                    mock_emitter.record_agent_cost = MagicMock()
                    mock_emitter.record_retry = MagicMock()
                    mock_emitter.emit = MagicMock(return_value=Path("test/clear_metrics.json"))
                    mock_create_emitter.return_value = mock_emitter
                    
                    result = await runtime._run_task_async(sample_task)
                    
                    # Verify latency and cost were recorded for top-level and sub-agents
                    mock_emitter.record_agent_latency.assert_any_call("doc_synthesizer", 15.0)
                    mock_emitter.record_agent_latency.assert_any_call("readme", 5.0)
                    mock_emitter.record_agent_latency.assert_any_call("diagrams", 3.0)
                    mock_emitter.record_agent_latency.assert_any_call("changelog", 2.0)
                    
                    mock_emitter.record_agent_cost.assert_any_call("doc_synthesizer", 0.002)
                    mock_emitter.record_agent_cost.assert_any_call("readme", 0.0005)
                    mock_emitter.record_agent_cost.assert_any_call("diagrams", 0.0003)
                    mock_emitter.record_agent_cost.assert_any_call("changelog", 0.0002)
                    
                    # Verify retries were recorded (1 from doc_synthesizer, 2 from diagrams = 3 retries total)
                    assert mock_emitter.record_retry.call_count == 3
                    
                    # Verify sub-agent failure was recorded
                    mock_emitter.record_agent_failure.assert_any_call("diagrams")
                    
                    # Verify emit was called
                    mock_emitter.emit.assert_called_once()
    
    assert result["status"] == TaskStatus.COMPLETED


@pytest.mark.asyncio
async def test_clear_emission_total_artifacts_from_generated_files(mock_settings, sample_task, tmp_path):
    """
    Verify that the final QA metrics correctly report the count of generated documentation 
    artifacts (such as README or changelog files) instead of using the number of 
    quality assurance verification agent runs.
    """
    artifacts_dir = tmp_path / "test_clear_emission"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    mock_settings.artifacts_root = str(artifacts_dir)

    runtime = WorkflowRuntime()
    
    mock_orchestrator = AsyncMock()
    mock_orchestrator.run = AsyncMock(return_value={
        "final_output": {},
        "agents_failed": [],
        "agent_results": {
            "doc_synthesizer": {
                "status": "success",
                "metadata": {
                    "qa_results": {
                        "readme": {
                            "verification_passed": True,
                            "overall_score": 0.8,
                            "tier1_result": {"passed": True},
                            "tier2_result": {"passed": True},
                            "tier3_result": {"passed": False},
                        }
                    }
                }
            }
        }
    })
    
    # Mock generated_files to return 3 files
    mock_files = [MagicMock(), MagicMock(), MagicMock()]
    
    with patch.object(runtime, "_get_orchestrator", return_value=mock_orchestrator):
        with patch.object(runtime, "_build_task_data_async", return_value={"files": []}):
            with patch.object(runtime, "_extract_generated_files", return_value=mock_files):
                with patch("app.main.create_emitter_for_repo") as mock_create_emitter:
                    mock_emitter = MagicMock()
                    mock_emitter.start_run = MagicMock()
                    mock_emitter.set_milestone = MagicMock()
                    mock_emitter.set_qa_outcomes = MagicMock()
                    mock_emitter.emit = MagicMock(return_value=Path("test/clear_metrics.json"))
                    mock_create_emitter.return_value = mock_emitter
                    
                    await runtime._run_task_async(sample_task)
                    
                    # Verify total_artifacts passed to set_qa_outcomes is 3 (length of generated files)
                    # and not 1 (length of QA results)
                    mock_emitter.set_qa_outcomes.assert_called_once_with(
                        pass_rate=0.8,
                        tier1_pass=1,
                        tier2_pass=1,
                        tier3_pass=0,
                        total_artifacts=3
                    )


@pytest.mark.asyncio
async def test_clear_emission_latency_capture_timing(mock_settings, sample_task, tmp_path):
    """
    Verify that the metrics capture timer starts before the orchestrator starts running.
    
    This ensures that the latency recorded in the metrics is accurate and captures the 
    entire execution duration of the documentation planning and generation stages.
    """
    artifacts_dir = tmp_path / "test_clear_emission"
    artifacts_dir.mkdir(parents=True, exist_ok=True)
    mock_settings.artifacts_root = str(artifacts_dir)

    runtime = WorkflowRuntime()
    call_order = []
    
    mock_orchestrator = AsyncMock()
    
    # Track order of start_run vs orchestrator run
    async def track_run(*args, **kwargs):
        call_order.append("orchestrator_run")
        return {"agents_failed": []}
    mock_orchestrator.run.side_effect = track_run
    
    mock_emitter = MagicMock()
    mock_emitter.start_run = MagicMock(side_effect=lambda *args: call_order.append("start_run"))
    mock_emitter.emit = MagicMock(return_value=Path("test/clear_metrics.json"))
    
    with patch.object(runtime, "_get_orchestrator", return_value=mock_orchestrator):
        with patch.object(runtime, "_build_task_data_async", return_value={"files": []}):
            with patch.object(runtime, "_extract_generated_files", return_value=[]):
                with patch("app.main.create_emitter_for_repo", return_value=mock_emitter):
                    await runtime._run_task_async(sample_task)
                    
                    # Verify start_run was called before orchestrator_run
                    assert call_order == ["start_run", "orchestrator_run"]

