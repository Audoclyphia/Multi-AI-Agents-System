import pytest
from unittest.mock import AsyncMock, MagicMock
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.DocSynthesizer.state import DocSynthesizerState

@pytest.mark.asyncio
async def test_post_process_with_project_readme():
    agent = DocSynthesizerAgent(llm=MagicMock())
    final_state = DocSynthesizerState(
        final_documentation="# Repo Doc",
        metadata={"key": "val"},
        repository_context={"project_id": "proj-123"},
        sub_agent_results={
            "readme": {
                "metadata": {
                    "project_readme": "# Project Readme",
                    "topology_edge_snapshot": ["a->b:REST"]
                }
            }
        },
        intermediate_results=[]
    )
    
    result = await agent._post_process(final_state)
    assert result["content"] == "# Repo Doc"
    assert result["metadata"]["key"] == "val"
    assert result["metadata"]["project_readme"] == "# Project Readme"
    assert result["metadata"]["topology_edge_snapshot"] == ["a->b:REST"]

@pytest.mark.asyncio
async def test_post_process_without_project_readme():
    agent = DocSynthesizerAgent(llm=MagicMock())
    final_state = DocSynthesizerState(
        final_documentation="# Repo Doc",
        metadata={"key": "val"},
        repository_context={"project_id": "proj-123"},
        sub_agent_results={
            "readme": {
                "metadata": {}
            }
        },
        intermediate_results=[]
    )
    result = await agent._post_process(final_state)
    assert result["content"] == "# Repo Doc"
    assert result["metadata"]["key"] == "val"
    assert "project_readme" not in result["metadata"]

