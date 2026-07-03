"""Unit tests for main.py feedback handling logic."""
import pytest
from unittest.mock import MagicMock, AsyncMock, patch
from uuid import uuid4

from app.domain.entities.repository import Repository
from app.domain.entities.task import DocumentationTask, TaskMetadata
from app.domain.enums.task_type import TaskStatus, TaskType


@pytest.mark.asyncio
async def test_regenerate_task_with_feedback_passed_to_orchestrator(monkeypatch):
    """
    Verify that when a REGENERATE task is executed with specific revision feedback, 
    the runtime correctly parses and propagates the feedback comments (including 
    pull request review comments) to the coordinating orchestrator.
    
    This confirms that the orchestrator can use this feedback to guide the updates 
    for the documentation files.
    """
    pytest.importorskip("langchain_neo4j")
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Create a REGENERATE task with feedback
    task = DocumentationTask(
        metadata=TaskMetadata(
            task_id=uuid4(),
            task_type=TaskType.REGENERATE,
            priority=8
        ),
        repository=Repository(
            name="repo",
            owner="owner",
            full_name="owner/repo",
            clone_url="https://example.com/owner/repo.git",
            html_url="https://example.com/owner/repo",
            default_branch="main",
        ),
        installation_id="inst-123",
        config={
            "repo_id": "owner/repo",
            "agent_feedback": {"feedback": "Fix the UML diagram"},
            "pr_review_comments": [{"body": "Fix the UML diagram", "pr_number": "123"}],
            "pr_number": "123",
            "is_rejection": True,
        },
        status=TaskStatus.PENDING,
    )
    
    runtime = WorkflowRuntime()
    
    # Mock orchestrator to avoid loading embedding models
    mock_orchestrator = MagicMock()
    captured_params = {}
    
    async def mock_run(task_id, repository_id, task_type, task_data, user_id, agent_feedback, pr_review_comments):
        captured_params.update({
            "agent_feedback": agent_feedback,
            "pr_review_comments": pr_review_comments,
            "task_data": task_data,
        })
        return {"final_output": {}}
    
    mock_orchestrator.run = mock_run
    
    # Mock _build_task_data_async to return minimal task_data
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    await runtime._run_task_async(task)
    
    # Verify feedback was passed to orchestrator
    assert captured_params["agent_feedback"] is not None
    assert captured_params["agent_feedback"]["feedback"] == "Fix the UML diagram"
    assert captured_params["pr_review_comments"] is not None
    assert captured_params["pr_review_comments"][0]["body"] == "Fix the UML diagram"
    # Verify feedback was also added to task_data
    assert "agent_feedback" in captured_params["task_data"]
    assert captured_params["task_data"]["agent_feedback"]["feedback"] == "Fix the UML diagram"


@pytest.mark.asyncio
async def test_regenerate_task_without_feedback_passed_to_orchestrator(monkeypatch):
    """
    Verify that when a REGENERATE task is executed without any specific revision 
    feedback, the runtime correctly propagates None to the coordinating orchestrator.
    
    This ensures that the orchestrator is not supplied with empty or dummy feedback 
    properties.
    """
    pytest.importorskip("langchain_neo4j")
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Create a REGENERATE task WITHOUT feedback
    task = DocumentationTask(
        metadata=TaskMetadata(
            task_id=uuid4(),
            task_type=TaskType.REGENERATE,
            priority=8
        ),
        repository=Repository(
            name="repo",
            owner="owner",
            full_name="owner/repo",
            clone_url="https://example.com/owner/repo.git",
            html_url="https://example.com/owner/repo",
            default_branch="main",
        ),
        installation_id="inst-123",
        config={
            "repo_id": "owner/repo",
            "agent_feedback": None,
            "pr_review_comments": None,
            "is_rejection": True,
        },
        status=TaskStatus.PENDING,
    )
    
    runtime = WorkflowRuntime()
    
    # Mock orchestrator to avoid loading embedding models
    mock_orchestrator = MagicMock()
    captured_params = {}
    
    async def mock_run(task_id, repository_id, task_type, task_data, user_id, agent_feedback, pr_review_comments):
        captured_params.update({
            "agent_feedback": agent_feedback,
            "pr_review_comments": pr_review_comments,
            "task_data": task_data,
        })
        return {"final_output": {}}
    
    mock_orchestrator.run = mock_run
    
    # Mock _build_task_data_async to return minimal task_data
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    await runtime._run_task_async(task)
    
    # Verify None feedback was passed to orchestrator
    assert captured_params["agent_feedback"] is None
    assert captured_params["pr_review_comments"] is None
    # Verify feedback was NOT added to task_data when missing
    assert "agent_feedback" not in captured_params["task_data"]
    assert "pr_review_comments" not in captured_params["task_data"]


@pytest.mark.asyncio
async def test_update_task_feedback_handling(monkeypatch):
    """
    Verify that for normal UPDATE tasks (which are triggered by code modifications 
    rather than explicit feedback-driven regeneration requests), the runtime 
    ensures that feedback and pull request review comment fields are passed as None 
    to the coordinating orchestrator.
    """
    pytest.importorskip("langchain_neo4j")
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Create an UPDATE task (not REGENERATE)
    task = DocumentationTask(
        metadata=TaskMetadata(
            task_id=uuid4(),
            task_type=TaskType.UPDATE,
            priority=5
        ),
        repository=Repository(
            name="repo",
            owner="owner",
            full_name="owner/repo",
            clone_url="https://example.com/owner/repo.git",
            html_url="https://example.com/owner/repo",
            default_branch="main",
        ),
        installation_id="inst-123",
        config={
            "repo_id": "owner/repo",
            "agent_feedback": None,
            "pr_review_comments": None,
        },
        status=TaskStatus.PENDING,
    )
    
    runtime = WorkflowRuntime()
    
    # Mock orchestrator to avoid loading embedding models
    mock_orchestrator = MagicMock()
    captured_params = {}
    
    async def mock_run(task_id, repository_id, task_type, task_data, user_id, agent_feedback, pr_review_comments):
        captured_params.update({
            "agent_feedback": agent_feedback,
            "pr_review_comments": pr_review_comments,
            "task_data": task_data,
        })
        return {"final_output": {}}
    
    mock_orchestrator.run = mock_run
    
    # Mock _build_task_data_async to return minimal task_data
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    await runtime._run_task_async(task)
    
    # Verify None feedback was passed to orchestrator for UPDATE task
    assert captured_params["agent_feedback"] is None
    assert captured_params["pr_review_comments"] is None
    # Verify feedback was NOT added to task_data when missing
    assert "agent_feedback" not in captured_params["task_data"]
    assert "pr_review_comments" not in captured_params["task_data"]


@pytest.mark.asyncio
async def test_feedback_added_to_task_data(monkeypatch):
    """
    Verify that when revision feedback is present in a documentation task, the 
    runtime correctly appends both the agent feedback and review comments directly 
    to the internal task context data structure.
    
    This makes the comments accessible to sub-agents during their execution.
    """
    pytest.importorskip("langchain_neo4j")
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Create a task with feedback
    task = DocumentationTask(
        metadata=TaskMetadata(
            task_id=uuid4(),
            task_type=TaskType.REGENERATE,
            priority=8
        ),
        repository=Repository(
            name="repo",
            owner="owner",
            full_name="owner/repo",
            clone_url="https://example.com/owner/repo.git",
            html_url="https://example.com/owner/repo",
            default_branch="main",
        ),
        installation_id="inst-123",
        config={
            "repo_id": "owner/repo",
            "agent_feedback": {"feedback": "Fix the diagram"},
            "pr_review_comments": [{"body": "Fix the diagram"}],
        },
        status=TaskStatus.PENDING,
    )
    
    runtime = WorkflowRuntime()
    
    # Mock orchestrator to avoid loading embedding models
    mock_orchestrator = MagicMock()
    captured_task_data = {}
    
    async def mock_run(task_id, repository_id, task_type, task_data, user_id, agent_feedback, pr_review_comments):
        captured_task_data.update(task_data)
        return {"final_output": {}}
    
    mock_orchestrator.run = mock_run
    
    # Mock _build_task_data_async to return minimal task_data
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    await runtime._run_task_async(task)
    
    # Verify feedback was added to task_data
    assert "agent_feedback" in captured_task_data
    assert captured_task_data["agent_feedback"]["feedback"] == "Fix the diagram"
    assert "pr_review_comments" in captured_task_data
    assert captured_task_data["pr_review_comments"][0]["body"] == "Fix the diagram"


@pytest.mark.asyncio
async def test_feedback_not_added_to_task_data_when_missing(monkeypatch):
    """
    Verify that when a documentation task does not contain any revision feedback, 
    the runtime does not add any feedback-related keys to the internal task context 
    data structure.
    """
    pytest.importorskip("langchain_neo4j")
    pytest.importorskip("aio_pika")
    
    from app.main import WorkflowRuntime
    
    # Mock dependencies
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))
    
    # Create a task without feedback
    task = DocumentationTask(
        metadata=TaskMetadata(
            task_id=uuid4(),
            task_type=TaskType.UPDATE,
            priority=5
        ),
        repository=Repository(
            name="repo",
            owner="owner",
            full_name="owner/repo",
            clone_url="https://example.com/owner/repo.git",
            html_url="https://example.com/owner/repo",
            default_branch="main",
        ),
        installation_id="inst-123",
        config={
            "repo_id": "owner/repo",
            "agent_feedback": None,
            "pr_review_comments": None,
        },
        status=TaskStatus.PENDING,
    )
    
    runtime = WorkflowRuntime()
    
    # Mock orchestrator to avoid loading embedding models
    mock_orchestrator = MagicMock()
    captured_task_data = {}
    
    async def mock_run(task_id, repository_id, task_type, task_data, user_id, agent_feedback, pr_review_comments):
        captured_task_data.update(task_data)
        return {"final_output": {}}
    
    mock_orchestrator.run = mock_run
    
    # Mock _build_task_data_async to return minimal task_data
    async def mock_build_task_data(task):
        return {"files": [], "kg": MagicMock()}
    
    runtime._build_task_data_async = mock_build_task_data
    runtime._get_orchestrator = AsyncMock(return_value=mock_orchestrator)
    
    await runtime._run_task_async(task)
    
    # Verify feedback was NOT added to task_data when missing
    assert "agent_feedback" not in captured_task_data
    assert "pr_review_comments" not in captured_task_data
