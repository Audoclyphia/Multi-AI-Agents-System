import pytest
from unittest.mock import patch, AsyncMock, MagicMock

@pytest.mark.asyncio
async def test_build_context_node_adds_cross_repo_topology():
    """The context-building node must store cross_repo_topology in state."""
    from app.agents.DocSynthesizer.nodes import shared_retrieval_node

    fake_topology = {"outbound": [{"remote_repo_id": "owner/svc-b", "call_type": "HTTP",
                                    "sample_endpoints": ["/api"], "remote_summaries": ["Does X"]}],
                     "inbound": []}

    with patch(
        "app.agents.DocSynthesizer.nodes.fetch_cross_repo_topology",
        new=AsyncMock(return_value=fake_topology),
    ), patch("app.infrastructure.knowledge_graph.neo4j.Neo4jKG"):
        state = {
            "repository_id": "owner/svc-a",
            "task_id": "t1",
        }
        config = {"configurable": {"tools": [], "llm": None}}
        result = await shared_retrieval_node(state, config)

    assert "cross_repo_topology" in result
    assert result["cross_repo_topology"]["outbound"][0]["remote_repo_id"] == "owner/svc-b"
