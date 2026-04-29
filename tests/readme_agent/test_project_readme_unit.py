import pytest
import json
from unittest.mock import AsyncMock, MagicMock
from langchain_core.messages import AIMessage, SystemMessage, HumanMessage
from langchain_core.runnables import RunnableConfig

from app.agents.DocSynthesizer.readmeAgent.nodes import (
    generate_project_readme_node,
    diff_and_patch_project_readme_node,
    extract_edge_snapshot
)
from app.agents.DocSynthesizer.readmeAgent.state import ReadmeAgentState


@pytest.mark.asyncio
async def test_extract_edge_snapshot_empty():
    topology = {}
    snapshot = extract_edge_snapshot(topology)
    assert snapshot == []

@pytest.mark.asyncio
async def test_extract_edge_snapshot_parsing():
    topology = {
        "cross_repo_topology": {
            "outbound": [
                {"from": "repoA", "target_repo": "repoB", "call_type": "HTTP"}
            ],
            "inbound": [
                {"source_repo": "repoC", "to": "repoA", "call_type": "RPC"}
            ]
        }
    }
    snapshot = extract_edge_snapshot(topology)
    assert snapshot == ["repoA->repoB:HTTP", "repoC->repoA:RPC"]

@pytest.mark.asyncio
async def test_generate_project_readme_node_no_context():
    state = ReadmeAgentState(project_context={})
    config = RunnableConfig(configurable={"llm": None})
    
    result = await generate_project_readme_node(state, config)
    assert result == {}

@pytest.mark.asyncio
async def test_generate_project_readme_node_success():
    state = ReadmeAgentState(
        project_context={"name": "test-project", "topology": {"cross_repo_topology": {"outbound": [{"from": "a", "target_repo": "b", "call_type": "REST"}]}}}
    )
    
    mock_llm = AsyncMock()
    mock_llm.ainvoke.return_value = AIMessage(content="# Test Project \n\nArchitecture...")
    
    config = RunnableConfig(configurable={"llm": mock_llm})
    
    result = await generate_project_readme_node(state, config)
    
    assert "project_readme" in result
    assert result["project_readme"] == "# Test Project \n\nArchitecture..."
    assert result["topology_edge_snapshot"] == ["a->b:REST"]
    
    # Assert LLM was called with correct context
    mock_llm.ainvoke.assert_called_once()
    args = mock_llm.ainvoke.call_args[0][0]
    assert isinstance(args[0], SystemMessage)
    assert isinstance(args[1], HumanMessage)
    assert "test-project" in args[1].content


@pytest.mark.asyncio
async def test_diff_and_patch_project_readme_node_empty_diff():
    state = ReadmeAgentState(
        project_context={"topology": {"cross_repo_topology": {"outbound": [{"from": "a", "target_repo": "b", "call_type": "REST"}]}}},
        topology_edge_snapshot=["a->b:REST"],
        project_readme="# Old Readme"
    )
    config = RunnableConfig()
    
    result = await diff_and_patch_project_readme_node(state, config)
    
    assert result["project_readme"] == "# Old Readme"


@pytest.mark.asyncio
async def test_diff_and_patch_project_readme_node_needs_patch():
    state = ReadmeAgentState(
        project_context={"topology": {"cross_repo_topology": {
            "outbound": [{"from": "a", "target_repo": "b", "call_type": "REST"}, {"from": "a", "target_repo": "c", "call_type": "RPC"}]
        }}},
        topology_edge_snapshot=["a->b:REST"],
        project_readme="# Old Readme"
    )
    
    mock_llm = AsyncMock()
    mock_llm.ainvoke.return_value = AIMessage(content="# New Patched Readme")
    
    config = RunnableConfig(configurable={"llm": mock_llm})
    
    result = await diff_and_patch_project_readme_node(state, config)
    
    assert "project_readme" in result
    assert result["project_readme"] == "# New Patched Readme"
    assert set(result["topology_edge_snapshot"]) == {"a->b:REST", "a->c:RPC"}
    
    mock_llm.ainvoke.assert_called_once()
    args = mock_llm.ainvoke.call_args[0][0]
    assert "Original Project README:\n# Old Readme" in args[1].content
