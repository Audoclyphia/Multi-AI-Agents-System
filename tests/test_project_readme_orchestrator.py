import pytest
from unittest.mock import Mock, patch, AsyncMock
from typing import Dict, Any, Optional
import json
from datetime import datetime, timezone, timedelta

from app.agents.orchestrator.state import OrchestratorState
from app.agents.orchestrator.nodes import _run_doc_synthesizer
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent

@pytest.fixture
def mock_agent():
    agent = Mock(spec=DocSynthesizerAgent)
    mock_result = Mock()
    mock_result.content = "repo readme content"
    mock_result.metadata = {
        "project_readme": "New Project README",
        "topology_edge_snapshot": ["edge1"]
    }
    agent.execute = AsyncMock(return_value=mock_result)
    return agent

@pytest.mark.asyncio
@patch("app.agents.orchestrator.nodes.DocumentStore")
@patch("app.agents.orchestrator.nodes.RepositoryStore")
async def test_run_doc_synthesizer_debounce_skips_project_readme(
    mock_repo_store, mock_doc_store, mock_agent
):
    mock_repo_store.get_repository.return_value = {"project_id": "proj-123"}
    
    # 1 minute ago, within 10 min window!
    meta = {"content": "Old project readme", "topology_edge_snapshot": ["old_edge"]}
    now = datetime.now(timezone.utc)
    generated_dt = now - timedelta(minutes=1)
    
    mock_doc_store.get_latest_project_document.return_value = {
        "generated_at": generated_dt.isoformat(),
        "metadata": meta
    }
    
    state = OrchestratorState(
        task_type="initialize",
        repository_id="repo-123",
        task_id="task-123",
        task_data={"repository": {"project_id": "proj-123"}, "files": []}
    )
    
    result = await _run_doc_synthesizer(mock_agent, state)
    
    # Verify execute was called
    assert mock_agent.execute.called
    call_kwargs = mock_agent.execute.call_args.kwargs
    
    repo_ctx = call_kwargs["repository_context"]
    assert "sibling_repositories" not in repo_ctx  # skipped!
    
    agent_configs = call_kwargs["agent_configs"]
    assert agent_configs["readme"]["config"]["skip_project_readme"] is True
    
    # Verify save wasn't called because we passed skip_project_readme
    mock_doc_store.save_project_document.assert_not_called()

@pytest.mark.asyncio
@patch("app.agents.orchestrator.nodes.DocumentStore")
@patch("app.agents.orchestrator.nodes.RepositoryStore")
async def test_run_doc_synthesizer_generates_and_saves_project_readme(
    mock_repo_store, mock_doc_store, mock_agent
):
    mock_repo_store.get_project_repositories.return_value = [
        {"id": "repo-456", "name": "sibling-repo"}
    ]
    
    # 20 minutes ago, OUTSIDE 10 min window!
    meta = {"content": "Old project readme content", "topology_edge_snapshot": ["old_edge"]}
    now = datetime.now(timezone.utc)
    generated_dt = now - timedelta(minutes=20)
    
    mock_doc_store.get_latest_project_document.return_value = {
        "generated_at": generated_dt.isoformat(),
        "metadata": meta
    }
    
    state = OrchestratorState(
        task_type="initialize",
        repository_id="repo-123",
        task_id="task-123",
        task_data={"repository": {"project_id": "proj-123"}, "files": []}
    )
    
    result = await _run_doc_synthesizer(mock_agent, state)
    
    assert mock_agent.execute.called
    call_kwargs = mock_agent.execute.call_args.kwargs
    
    repo_ctx = call_kwargs["repository_context"]
    assert "sibling_repositories" in repo_ctx
    assert repo_ctx["sibling_repositories"][0]["id"] == "repo-456"
    assert repo_ctx["project_readme"] == "Old project readme content"
    assert repo_ctx["topology_edge_snapshot"] == ["old_edge"]
    
    # Check save was called!
    mock_doc_store.save_project_document.assert_called_once()
    save_kwargs = mock_doc_store.save_project_document.call_args.kwargs
    assert save_kwargs["project_id"] == "proj-123"
    assert save_kwargs["doc_type"] == "PROJECT_README"
    assert save_kwargs["metadata"]["content"] == "New Project README"
    assert save_kwargs["metadata"]["topology_edge_snapshot"] == ["edge1"]