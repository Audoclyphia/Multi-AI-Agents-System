"""Integration test for end-to-end PR review feedback flow."""
import sys
import types

import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from uuid import uuid4

from app.domain.entities.repository import Repository
from app.domain.entities.task import DocumentationTask, TaskMetadata
from app.domain.enums.task_type import TaskStatus, TaskType
from app.infrastructure.messaging.protobuf.generated import documentation_service_pb2 as pb
from app.infrastructure.messaging.protobuf.mapper import ProtobufMapper


@pytest.fixture(autouse=True)
def stub_langchain_neo4j(monkeypatch):
    """Keep optional Neo4j imports lightweight in this integration test."""
    if "langchain_neo4j" in sys.modules:
        return

    stub_module = types.ModuleType("langchain_neo4j")

    class _StubNeo4jGraph:
        def __init__(self, *args, **kwargs):
            pass

    stub_module.Neo4jGraph = _StubNeo4jGraph
    monkeypatch.setitem(sys.modules, "langchain_neo4j", stub_module)


@pytest.mark.asyncio
async def test_end_to_end_feedback_flow_from_protobuf_to_orchestrator(monkeypatch):
    """
    Test the complete feedback flow:
    1. Github-Integration-Service creates UpdateTask with feedback in metadata.labels
    2. Protobuf mapper extracts feedback to task.config
    3. Main.py validates and passes feedback to orchestrator
    4. Orchestrator receives feedback and processes it
    """
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Step 1: Simulate Github-Integration-Service creating UpdateTask with feedback
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"
    
    pb_task = wrapper.update_task
    
    # Set up repository
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"
    
    # Set up metadata with feedback labels (as sent by Github-Integration-Service)
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.REGENERATE
    pb_task.metadata.labels["feedback"] = "Fix the UML diagram syntax error in architecture diagram"
    pb_task.metadata.labels["prNumber"] = "123"
    pb_task.metadata.labels["originalCommitSha"] = "abc123def456"
    pb_task.metadata.labels["isRejection"] = "True"
    
    # Add minimal required fields
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"
    
    # Step 2: Protobuf mapper extracts feedback to task.config
    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")
    
    # Verify feedback was extracted
    assert task.config["agent_feedback"] is not None
    assert task.config["agent_feedback"]["feedback"] == "Fix the UML diagram syntax error in architecture diagram"
    assert task.config["pr_review_comments"] is not None
    assert task.config["pr_review_comments"][0]["body"] == "Fix the UML diagram syntax error in architecture diagram"
    assert task.config["pr_review_comments"][0]["pr_number"] == "123"
    assert task.config["is_rejection"] is True
    
    # Step 3: Main.py validates and passes feedback to orchestrator
    runtime = WorkflowRuntime()
    
    # Mock orchestrator to avoid loading embedding models
    mock_orchestrator = MagicMock()
    captured_orchestrator_params = {}
    
    async def mock_run(task_id, repository_id, task_type, task_data, user_id, agent_feedback, pr_review_comments):
        captured_orchestrator_params.update({
            "task_id": task_id,
            "repository_id": repository_id,
            "task_type": task_type,
            "task_data": task_data,
            "user_id": user_id,
            "agent_feedback": agent_feedback,
            "pr_review_comments": pr_review_comments,
        })
        return {"final_output": {}}
    
    mock_orchestrator.run = mock_run
    
    # Mock _build_task_data_async to return minimal task_data
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    # Run the task through main.py
    await runtime._run_task_async(task)
    
    # Step 4: Verify orchestrator received feedback
    assert captured_orchestrator_params["agent_feedback"] is not None
    assert captured_orchestrator_params["agent_feedback"]["feedback"] == "Fix the UML diagram syntax error in architecture diagram"
    assert captured_orchestrator_params["pr_review_comments"] is not None
    assert captured_orchestrator_params["pr_review_comments"][0]["body"] == "Fix the UML diagram syntax error in architecture diagram"
    
    # Verify feedback was also added to task_data
    assert "agent_feedback" in captured_orchestrator_params["task_data"]
    assert captured_orchestrator_params["task_data"]["agent_feedback"]["feedback"] == "Fix the UML diagram syntax error in architecture diagram"
    assert "pr_review_comments" in captured_orchestrator_params["task_data"]


@pytest.mark.asyncio
async def test_end_to_end_feedback_flow_with_silent_rejection(monkeypatch):
    """
    Test feedback flow for silent rejection (PR closed without comments).
    Github-Integration-Service generates generic feedback message.
    """
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Simulate silent rejection with generic feedback
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"
    
    pb_task = wrapper.update_task
    
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"
    
    # Silent rejection: generic feedback message
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.REGENERATE
    pb_task.metadata.labels["feedback"] = "PR was closed without merge. Please review and regenerate documentation."
    pb_task.metadata.labels["prNumber"] = "456"
    pb_task.metadata.labels["isRejection"] = "True"
    
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"
    
    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")
    
    # Verify generic feedback was extracted
    assert task.config["agent_feedback"] is not None
    assert "PR was closed without merge" in task.config["agent_feedback"]["feedback"]
    assert task.config["is_rejection"] is True
    
    # Run through main.py
    runtime = WorkflowRuntime()
    
    mock_orchestrator = MagicMock()
    captured_orchestrator_params = {}
    
    async def mock_run(task_id, repository_id, task_type, task_data, user_id, agent_feedback, pr_review_comments):
        captured_orchestrator_params.update({
            "agent_feedback": agent_feedback,
            "pr_review_comments": pr_review_comments,
        })
        return {"final_output": {}}
    
    mock_orchestrator.run = mock_run
    
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    await runtime._run_task_async(task)
    
    # Verify orchestrator received the generic feedback
    assert captured_orchestrator_params["agent_feedback"] is not None
    assert "PR was closed without merge" in captured_orchestrator_params["agent_feedback"]["feedback"]


@pytest.mark.asyncio
async def test_end_to_end_feedback_flow_with_changes_requested(monkeypatch):
    """
    Test feedback flow for PR with changes_requested review state.
    """
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Simulate changes_requested with specific feedback
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"
    
    pb_task = wrapper.update_task
    
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"
    
    # Changes requested with specific feedback
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.REGENERATE
    pb_task.metadata.labels["feedback"] = "The API documentation is missing the authentication section. Please add it."
    pb_task.metadata.labels["prNumber"] = "789"
    pb_task.metadata.labels["originalCommitSha"] = "xyz789abc123"
    pb_task.metadata.labels["isRejection"] = "False"  # Not a rejection, just changes requested
    
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"
    
    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")
    
    # Verify feedback was extracted
    assert task.config["agent_feedback"] is not None
    assert "API documentation" in task.config["agent_feedback"]["feedback"]
    assert task.config["is_rejection"] is False  # Changes requested, not rejection
    
    # Run through main.py
    runtime = WorkflowRuntime()
    
    mock_orchestrator = MagicMock()
    captured_orchestrator_params = {}
    
    async def mock_run(task_id, repository_id, task_type, task_data, user_id, agent_feedback, pr_review_comments):
        captured_orchestrator_params.update({
            "agent_feedback": agent_feedback,
            "pr_review_comments": pr_review_comments,
        })
        return {"final_output": {}}
    
    mock_orchestrator.run = mock_run
    
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    await runtime._run_task_async(task)
    
    # Verify orchestrator received the feedback
    assert captured_orchestrator_params["agent_feedback"] is not None
    assert "API documentation" in captured_orchestrator_params["agent_feedback"]["feedback"]
    assert captured_orchestrator_params["pr_review_comments"][0]["is_rejection"] is False


@pytest.mark.asyncio
async def test_end_to_end_feedback_flow_missing_feedback_logs_warning(monkeypatch):
    """
    Test that missing feedback in REGENERATE task logs a warning.
    This simulates the bug scenario where feedback was lost.
    """
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Simulate REGENERATE task WITHOUT feedback (bug scenario)
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"
    
    pb_task = wrapper.update_task
    
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"
    
    # Metadata WITHOUT feedback labels (simulating the bug)
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.REGENERATE
    # No feedback label set
    
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"
    
    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")
    
    # Verify feedback is None
    assert task.config["agent_feedback"] is None
    assert task.config["pr_review_comments"] is None
    
    # Run through main.py
    runtime = WorkflowRuntime()
    
    mock_orchestrator = MagicMock()
    mock_orchestrator.run = AsyncMock(return_value={"final_output": {}})
    
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    # Mock logger to capture warning
    with patch("app.main.logger") as mock_logger:
        await runtime._run_task_async(task)
        
        # Verify warning was logged
        assert mock_logger.warning.called
        warning_call = mock_logger.warning.call_args
        assert "REGENERATE task received without feedback data" in warning_call[0][0]
        assert "data transmission issue" in warning_call[0][0]
