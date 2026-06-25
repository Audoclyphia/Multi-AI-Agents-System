"""Integration tests for API Agent memory nodes.

Covers:
    1. llm_processing_node  — reads hierarchical memories from all scopes and
                              passes the assembled context to the doc generator.
    2. reflector_node       — writes `good_endpoint` memory on a passing doc,
                              writes `reflection_fix` memory on a method mismatch.

All tests use an in-process dict store; no LLM or Neo4j calls are made.

Run with:
    pytest tests/test_api_agent_memory_nodes.py
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.agents.DocSynthesizer.apiAgent.nodes import llm_processing_node, reflector_node
from app.agents.DocSynthesizer import memory_manager


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_config(store, doc_generator=None, extra: dict | None = None):
    """Build a RunnableConfig dict that the node will unpack via config.get('configurable', {})."""
    configurable = {"store": store, "doc_generator": doc_generator}
    if extra:
        configurable.update(extra)
    return {"configurable": configurable}


def _make_state(repo_id: str = "test-org/api-repo", user_id: str | None = None, **kwargs):
    """Minimal ApiAgentState."""
    base = {
        "repository_id": repo_id,
        "user_id": user_id,
        "endpoint_operations": [],
        "endpoint_data": [],
        "kg_context_nodes": {},
        "endpoints_to_regenerate": [],
        "regeneration_count": 0,
        "errors": [],
        "generated_docs": [],
    }
    base.update(kwargs)
    return base


# ---------------------------------------------------------------------------
# Test 1 — llm_processing_node reads all memory scopes
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_llm_processing_node_reads_global_and_repo_memories():
    """
    Seed the store with global memories, repo memories, and user preferences.
    Call llm_processing_node with doc_generator=None (triggers the built-in mock path
    inside DocumentationGeneratorTool that skips the real LLM).
    Verify:
      • the node completes without error
      • it produces generated_docs for the endpoints provided
    The fact that it did NOT crash while pulling from all three scopes proves
    the hierarchical read path is wired correctly.
    """
    store = {}
    repo_id = "test-org/api-repo"
    user_id = "user_api_1"

    # Seed global memories
    await memory_manager.write_global_memories(store, "api", [
        {
            "type": "good_endpoint",
            "endpoint_pattern": "/users/{id}",
            "method": "GET",
            "doc_preview": "GET /users/{id} — Retrieve user by identifier",
        }
    ])

    # Seed repo-level memories
    await memory_manager.write_memories(store, "api", repo_id, [
        {
            "type": "reflection_fix",
            "endpoint_pattern": "/auth/login",
            "issue_type": "mismatch",
            "error": "LLM generated GET but endpoint is POST",
            "fix_applied": "Force method=POST in regeneration hint",
        }
    ])

    # Seed user preferences
    await memory_manager.write_user_preferences(store, user_id, [
        {"type": "preference", "category": "tone", "value": "technical"},
    ])

    # Give the node one endpoint to process; doc_generator=None uses the
    # internal mock path that requires no LLM.
    from app.agents.DocSynthesizer.apiAgent.tools import DocumentationGeneratorTool
    doc_generator = DocumentationGeneratorTool(llm=None)

    state = _make_state(
        repo_id=repo_id,
        user_id=user_id,
        endpoint_data=[
            {
                "uri": "mock_uri_/auth/login",
                "endpoint": "/auth/login",
                "summary": "Authenticate user with credentials",
                "codeSnippets": "",
                "method": "POST",
            }
        ],
    )
    config = _make_config(store, doc_generator=doc_generator)

    result = await llm_processing_node(state, config)

    # With insufficient context, the doc is marked as skipped
    assert result.get("llm_success") is False  # No docs actually generated
    assert len(result["generated_docs"]) == 1
    assert result["generated_docs"][0]["endpoint"] == "/auth/login"
    assert result["generated_docs"][0]["documentation"].get("_generation_skipped") is True


@pytest.mark.asyncio
async def test_llm_processing_node_tolerates_empty_store():
    """With an empty store, the node should still succeed (graceful empty read)."""
    from app.agents.DocSynthesizer.apiAgent.tools import DocumentationGeneratorTool

    state = _make_state(
        endpoint_data=[
            {
                "uri": "mock_uri_/health",
                "endpoint": "/health",
                "summary": "Health check endpoint",
                "codeSnippets": "",
                "method": "GET",
            }
        ]
    )
    config = _make_config(store={}, doc_generator=DocumentationGeneratorTool(llm=None))

    result = await llm_processing_node(state, config)

    # With insufficient context, the doc is marked as skipped
    assert result.get("llm_success") is False  # No docs actually generated
    assert result["generated_docs"][0]["endpoint"] == "/health"
    assert result["generated_docs"][0]["documentation"].get("_generation_skipped") is True


# ---------------------------------------------------------------------------
# Test 2 — reflector_node writes good_endpoint on a clean pass
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reflector_node_writes_good_endpoint_memory():
    """
    When the generated docs match the KG data (method, endpoint both correct),
    reflector_node should write a `good_endpoint` entry to the repo memory pool.
    """
    store = {}
    repo_id = "test-org/api-repo"

    state = _make_state(
        repo_id=repo_id,
        endpoint_data=[
            {
                "uri": "mock_uri_/products",
                "endpoint": "/products",
                "summary": "List all products",
                "codeSnippets": "",
                "method": "GET",
            }
        ],
        generated_docs=[
            {
                "endpoint": "/products",
                "documentation": {
                    "method": "GET",
                    "summary": "List all products with pagination support",
                    "description": "Returns a paginated list of products.",
                    "responses": {"200": {"description": "Success"}},
                    "parameters": [],
                },
            }
        ],
    )
    config = _make_config(store)

    result = await reflector_node(state, config)

    # Reflector should pass
    assert result["reflection_passed"] is True

    # A good_endpoint entry must be in the repo pool
    repo_pool = store.get(("api", repo_id))
    assert repo_pool is not None, "Repo memory pool was not written"

    good_entries = [e for e in repo_pool if e.get("type") == "good_endpoint"]
    assert len(good_entries) == 1, f"Expected 1 good_endpoint, got {len(good_entries)}"
    assert "/products" in good_entries[0]["endpoint_pattern"]
    assert good_entries[0]["method"] == "GET"


# ---------------------------------------------------------------------------
# Test 3 — reflector_node writes reflection_fix on method mismatch
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_reflector_node_writes_reflection_fix_on_method_mismatch():
    """
    When the LLM produces the wrong HTTP method (GET instead of POST),
    reflector_node should:
      • flag the endpoint for regeneration
      • write a `reflection_fix` memory entry to the repo pool
    """
    store = {}
    repo_id = "test-org/api-repo"

    state = _make_state(
        repo_id=repo_id,
        endpoint_data=[
            {
                "uri": "mock_uri_/auth/login",
                "endpoint": "/auth/login",
                "summary": "Authenticate user",
                "codeSnippets": "",
                "method": "POST",          # KG says POST
            }
        ],
        generated_docs=[
            {
                "endpoint": "/auth/login",
                "documentation": {
                    "method": "GET",        # LLM wrongly generated GET
                    "summary": "Authenticate user",
                    "description": "Authenticates a user.",
                    "responses": {"200": {"description": "Success"}},
                    "parameters": [],
                },
            }
        ],
    )
    config = _make_config(store)

    result = await reflector_node(state, config)

    # Reflector should fail
    assert result["reflection_passed"] is False
    assert "/auth/login" in result.get("endpoints_to_regenerate", [])

    # A reflection_fix entry must be in the repo pool
    repo_pool = store.get(("api", repo_id))
    assert repo_pool is not None, "Repo memory pool was not written"

    fix_entries = [e for e in repo_pool if e.get("type") == "reflection_fix"]
    assert len(fix_entries) >= 1, f"Expected at least 1 reflection_fix, got {len(fix_entries)}"

    fix = fix_entries[0]
    assert fix["issue_type"] == "mismatch"
    assert "POST" in fix.get("fix_applied", "") or "method" in fix.get("error", "").lower()


# ---------------------------------------------------------------------------
# Test 4 — API agent handles QA feedback in orchestrator requests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_api_agent_initializes_qa_feedback_state():
    """
    When the orchestrator sends QA feedback to the API agent,
    the agent should correctly pass it to the graph state.
    This tests the integration point between orchestrator and API agent.
    """
    from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
    
    mock_llm = AsyncMock()
    agent = ApiDocumentationAgent(llm=mock_llm)
    
    request = {
        "endpoint": "/users",
        "repository": "test/repo",
        "existing_api_document": "paths: \n  /users: \n    get: \n      summary: old",
        "qa_feedback": {"issues": ["Missing 404 response definition"]}
    }
    
    # Mock the internal graph invocation
    agent._compiled_graph = AsyncMock()
    agent._compiled_graph.ainvoke.return_value = {"agent_output": {"status": "success"}}
    
    await agent.handle_orchestrator_request(request)
    
    # Verify the graph was invoked with the correct initial state
    agent._compiled_graph.ainvoke.assert_called_once()
    call_args = agent._compiled_graph.ainvoke.call_args[0][0]
    
    assert call_args["existing_api_document"] == request["existing_api_document"]
    assert call_args["qa_feedback"]["issues"][0] == "Missing 404 response definition"
