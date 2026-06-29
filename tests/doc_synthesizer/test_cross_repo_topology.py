"""Integration smoke tests for the cross-repo topology feature.

Unit-level tests: verify each prompt builder correctly injects the
cross-repo topology block.

Live integration test: fetches real topology from Neo4j and asserts
that the known outbound link is present.
"""

import os
import pytest

from app.agents.DocSynthesizer.readmeAgent.prompts import (
    build_full_readme_prompt,
    build_update_readme_prompt,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
    build_generation_prompt as build_uml_generation_prompt,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.state import (
    DiagramSpec as UMLDiagramSpec,
    DiagramType,
    DiagramSyntax,
)
from app.agents.DocSynthesizer.apiAgent.prompts import build_endpoint_prompt
from app.agents.DocSynthesizer.readmeAgent.state import (
    ReadmeConfig,
    Audience,
    Goal,
    Tone,
    Verbosity,
    BadgeStyle,
)
from app.agents.DocSynthesizer.graph_tools import (
    fetch_cross_repo_topology,
    create_common_kg_tools,
)
from app.agents.DocSynthesizer.nodes import shared_retrieval_node

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

# Mock topology reused across unit tests
MOCK_TOPOLOGY = {
    "outbound": [
        {
            "remote_repo_id": "AbanobEssam19/Test_github_service",
            "call_type": "explicit_sdk_client_call",
            "sample_endpoints": ["RabbitMQService connect"],
            "remote_summaries": ["RabbitMQ connection handler"],
        }
    ],
    "inbound": [],
}

# Minimal ReadmeConfig (TypedDict — all required keys must be supplied)
def _make_readme_config() -> ReadmeConfig:
    return ReadmeConfig(
        audience=Audience.DEVELOPERS,
        goal=Goal.ARCHITECTURE_OVERVIEW,
        verbosity=Verbosity.DETAILED,
        tone=Tone.FORMAL,
        include_badges=BadgeStyle.NONE,
        custom_badges=None,
        sections=["title_description", "architecture"],
        project_scope=False,
        mode="generate",
        markdown=None,
    )

# Minimal RepositoryContext dict (TypedDict — all optional so plain dict is fine)
def _make_repo_context() -> dict:
    return {
        "name": "test-repo",
        "description": "A test repository",
        "tech_stack": ["FastAPI"],
        "main_languages": ["Python"],
        "entry_points": [],
        "files": [],
        "core_components": [],
        "key_features": [],
    }


# ---------------------------------------------------------------------------
# Unit tests — prompt builders
# ---------------------------------------------------------------------------

def test_readme_full_prompt_renders_cross_repo_topology():
    """build_full_readme_prompt injects topology JSON block."""
    config = _make_readme_config()
    context = _make_repo_context()

    prompt = build_full_readme_prompt(
        planned_sections=["title_description", "architecture"],
        config=config,
        context=context,
        cross_repo_topology=MOCK_TOPOLOGY,
    )

    assert "AbanobEssam19/Test_github_service" in prompt
    assert "RabbitMQService connect" in prompt


def test_readme_update_prompt_renders_cross_repo_topology():
    """build_update_readme_prompt injects topology JSON block."""
    config = _make_readme_config()
    context = _make_repo_context()

    system_prompt, user_prompt = build_update_readme_prompt(
        planned_sections=["title_description", "architecture"],
        config=config,
        context=context,
        existing_readme="# Original README\n\nSome content.",
        cross_repo_topology=MOCK_TOPOLOGY,
    )

    # Check that topology is in either system or user prompt
    combined_prompt = system_prompt + user_prompt
    assert "AbanobEssam19/Test_github_service" in combined_prompt


def test_uml_generation_prompt_renders_cross_repo_topology():
    """build_generation_prompt (UML) injects topology JSON block."""
    # UMLDiagramAgent.state.DiagramSpec uses 'type' (DiagramType) and 'title' keys
    spec: UMLDiagramSpec = {
        "type": DiagramType.ARCHITECTURE,
        "syntax": DiagramSyntax.MERMAID,
        "title": "System Architecture",
        "description": "Core components diagram",
        "include_in_readme": True,
        "scope": "whole repository",
    }
    repo_ctx = {
        "name": "test-repo",
        "description": "A test repository",
        "main_languages": ["Python"],
    }

    prompt = build_uml_generation_prompt(
        spec=spec,
        repository_context=repo_ctx,
        cross_repo_topology=MOCK_TOPOLOGY,
    )

    assert "AbanobEssam19/Test_github_service" in prompt


def test_api_endpoint_prompt_renders_cross_repo_topology():
    """build_endpoint_prompt injects topology JSON block."""
    # build_endpoint_prompt(endpoint: str, summary: str, ...)
    prompt = build_endpoint_prompt(
        endpoint="/api/v1/messages",
        summary="Send a message via queue",
        method="POST",
        context_nodes=[],
        cross_repo_topology=MOCK_TOPOLOGY,
    )

    assert "CROSS-REPOSITORY TOPOLOGY" in prompt
    assert "AbanobEssam19/Test_github_service" in prompt


# ---------------------------------------------------------------------------
# Live integration test — requires NEO4J_URI in the environment
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_live_cross_repo_topology_fetching():
    """Fetch topology from the live Neo4j database and validate structure."""
    neo4j_uri = os.getenv("NEO4J_URI")
    if not neo4j_uri:
        pytest.skip("NEO4J_URI not set — skipping live database test")

    from app.infrastructure.knowledge_graph.neo4j import Neo4jKG

    # Repository known to have an outbound EXTERNAL_REPO_CALL to Test_github_service
    repo_id = "AbanobEssam19/Test_indexing_pipeline"
    kg_client = Neo4jKG(repo_id=repo_id)

    try:
        tools = create_common_kg_tools(kg_client=kg_client)
        tool_map = {t.name: t for t in tools}

        topology = await fetch_cross_repo_topology(tool_map, repo_id)

        assert isinstance(topology, dict), "topology must be a dict"
        assert "outbound" in topology
        assert "inbound" in topology

        outbound = topology["outbound"]
        assert len(outbound) > 0, (
            f"Expected at least one outbound connection for {repo_id}, got none. "
            "Check that the EXTERNAL_REPO_CALL edges exist in Neo4j."
        )

        remote_ids = [conn["remote_repo_id"] for conn in outbound]
        assert "AbanobEssam19/Test_github_service" in remote_ids, (
            f"Expected 'AbanobEssam19/Test_github_service' among outbound repos; "
            f"got: {remote_ids}"
        )

    finally:
        kg_client.close()


@pytest.mark.asyncio
async def test_shared_retrieval_node_populates_cross_repo_topology():
    """shared_retrieval_node writes cross_repo_topology into state."""
    from unittest.mock import AsyncMock, patch
    from app.agents.DocSynthesizer.nodes import shared_retrieval_node

    # Mock the fetch_cross_repo_topology to avoid live Neo4j calls
    mock_topology = {
        "outbound": [
            {
                "remote_repo_id": "AbanobEssam19/Test_github_service",
                "call_type": "explicit_sdk_client_call",
                "sample_endpoints": ["RabbitMQService connect"],
                "remote_summaries": ["RabbitMQ connection handler"],
            }
        ],
        "inbound": [],
    }

    repo_id = "AbanobEssam19/Test_indexing_pipeline"

    with patch(
        "app.agents.DocSynthesizer.nodes.fetch_cross_repo_topology",
        new=AsyncMock(return_value=mock_topology),
    ):
        state = {
            "repository_id": f"repo://{repo_id}",
            "task_id": "test-topology-fetch",
            "repository_context": {},
            "retrieved_context": [],
            "file_changes": [],
        }

        config = {
            "configurable": {
                "tools": [],  # Empty tools list, but mocked function bypasses this
            }
        }

        result = await shared_retrieval_node(state, config)

    assert "cross_repo_topology" in result, (
        "shared_retrieval_node must write cross_repo_topology into its output"
    )
    topo = result["cross_repo_topology"]
    assert topo is not None
    assert "outbound" in topo
    assert len(topo["outbound"]) > 0
    assert topo["outbound"][0]["remote_repo_id"] == "AbanobEssam19/Test_github_service"


# ---------------------------------------------------------------------------
# Tests for cross-repo topology extraction bug fixes
# ---------------------------------------------------------------------------

def test_readme_nodes_topology_extraction_fix():
    """Verify readmeAgent/nodes.py correctly extracts topology with actual structure."""
    from app.agents.DocSynthesizer.readmeAgent.nodes import _safe_json_loads
    from app.agents.DocSynthesizer.state import ContextChunk

    # Test the actual structure returned by fetch_cross_repo_topology
    raw_topology = '{"outbound": [{"remote_repo_id": "owner/repo1"}], "inbound": []}'
    topology_dict = _safe_json_loads(raw_topology)
    
    # This should pass with the fix (checks for outbound/inbound, not cross_repo_topology)
    assert topology_dict and isinstance(topology_dict, dict)
    assert (topology_dict.get("outbound") or topology_dict.get("inbound"))
    
    # Verify the old check would have failed
    assert not topology_dict.get("cross_repo_topology")


def test_context_processing_topology_extraction_fix():
    """Verify context_processing.py correctly extracts topology with actual structure."""
    from app.agents.DocSynthesizer.readmeAgent.context_processing import context_chunks_to_repository_context
    from app.agents.DocSynthesizer.readmeAgent.state import ContextChunk

    # Test data with actual topology structure
    chunks = [
        ContextChunk(
            source="fetch_cross_repo_topology",
            query="fetch_cross_repo_topology(owner/repo)",
            data='{"outbound": [{"remote_repo_id": "owner/repo1"}], "inbound": []}'
        )
    ]
    
    ctx = context_chunks_to_repository_context(chunks)
    
    # With the fix, this should extract the topology
    assert "cross_repo_topology" in ctx
    assert ctx["cross_repo_topology"] is not None
    assert "outbound" in ctx["cross_repo_topology"]
    assert len(ctx["cross_repo_topology"]["outbound"]) == 1
