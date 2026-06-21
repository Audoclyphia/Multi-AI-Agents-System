import pytest
from unittest.mock import AsyncMock

@pytest.mark.asyncio
async def test_fetch_cross_repo_topology_empty_when_no_edges():
    from app.agents.DocSynthesizer.graph_tools import fetch_cross_repo_topology

    async def fake_invoke(tool_map, tool_name, params):
        return "[]"   # Neo4j returns empty list → no edges

    tool_map = {"cypher_query": object()}  # value doesn't matter, invoke is mocked
    result = await fetch_cross_repo_topology(tool_map, "owner/repo", _invoke=fake_invoke)
    assert result == {"outbound": [], "inbound": []}

@pytest.mark.asyncio
async def test_fetch_cross_repo_topology_normalizes_rows():
    from app.agents.DocSynthesizer.graph_tools import fetch_cross_repo_topology
    import json

    rows = [
        {
            "direction": "outbound",
            "remote_repo_id": "owner/payments",
            "call_type": "HTTP",
            "sample_endpoints": ["/pay", "/refund"],
            "remote_summaries": ["Handles payments"],
        },
        {
            "direction": "inbound",
            "remote_repo_id": "owner/gateway",
            "call_type": "HTTP",
            "sample_endpoints": ["/users"],
            "remote_summaries": ["API gateway"],
        },
    ]

    async def fake_invoke(tool_map, tool_name, params):
        return json.dumps(rows)

    tool_map = {"cypher_query": object()}
    result = await fetch_cross_repo_topology(tool_map, "owner/repo", _invoke=fake_invoke)
    assert len(result["outbound"]) == 1
    assert result["outbound"][0]["remote_repo_id"] == "owner/payments"
    assert len(result["inbound"]) == 1
    assert result["inbound"][0]["remote_repo_id"] == "owner/gateway"

@pytest.mark.asyncio
async def test_fetch_cross_repo_topology_returns_empty_on_exception():
    from app.agents.DocSynthesizer.graph_tools import fetch_cross_repo_topology

    async def boom(tool_map, tool_name, params):
        raise RuntimeError("Neo4j connection error")

    tool_map = {"cypher_query": object()}
    result = await fetch_cross_repo_topology(tool_map, "owner/repo", _invoke=boom)
    assert result == {"outbound": [], "inbound": []}
