"""Integration tests for CommentAgent memory and preference workflow nodes."""

import json
import pytest
from unittest.mock import AsyncMock, MagicMock

from app.agents.DocSynthesizer import langmem_manager
from app.agents.DocSynthesizer.langmem_manager import ProceduralRule


def _comment_nodes():
    pytest.importorskip("langchain_neo4j")
    from app.agents.DocSynthesizer.CommentAgent import nodes as comment_nodes
    return comment_nodes


@pytest.mark.asyncio
async def test_retrieve_memories_node_reads_langmem_episodic_and_procedural():
    comment_nodes = _comment_nodes()
    store = {}
    repo_id = "test/repo"
    project_id = repo_id
    user_id = "user123"

    await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content=(
            "[Quality check failure] FUNCTION 'calcTotal': "
            "Comment is not semantically relevant. Bad comment: Adds numbers."
        ),
        metadata={
            "agent": "comment",
            "kind": "FUNCTION",
            "language": "python",
            "purpose": "Calculate the sum of invoice line items.",
            "bad_comment": "Adds numbers.",
        },
    )
    await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content="[QA failure] Agent: comment. Reason: Overall bad comment style",
        metadata={
            "agent": "comment",
            "source": "qa_verifier",
            "purpose": "QA verifier failure correction",
        },
    )
    store[("audoclyphia", project_id, "procedural")] = [
        {
            "rule": "Semantic relevance",
            "context": "python comments",
            "instruction": "Describe behavior, not the function name.",
        }
    ]
    store[("_user_", user_id)] = [
        {"type": "preference", "category": "tone", "value": "concise"}
    ]

    state = {
        "repository_id": repo_id,
        "project_id": project_id,
        "user_id": user_id,
        "config": {"store": store, "language": "python"},
    }

    result = await comment_nodes.retrieve_memories_node(state)

    assert len(result["user_preferences"]) == 1
    assert result["user_preferences"][0]["value"] == "concise"
    assert len(result["procedural_rules"]) == 1
    assert result["procedural_rules"][0]["rule"] == "Semantic relevance"

    memories = result["memories"]
    assert len(memories) == 2
    purposes = {m.get("purpose") for m in memories}
    assert "Calculate the sum of invoice line items." in purposes
    assert "QA verifier failure correction" in purposes
    failure = next(
        m for m in memories
        if m["type"] == "failure_pattern" and "semantic" in m["failure_reason"].lower()
    )
    assert failure["bad_comment"] == "Adds numbers."


@pytest.mark.asyncio
async def test_update_memories_node_consolidates_episodic_into_procedural(monkeypatch):
    comment_nodes = _comment_nodes()
    store = {}
    repo_id = "test/repo"
    project_id = repo_id

    await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content="[Quality check failure] FUNCTION 'foo': not relevant",
        metadata={"agent": "comment", "purpose": "Validate user input"},
    )

    mock_mgr = AsyncMock()
    mock_mgr.ainvoke = AsyncMock(return_value={
        "memories": [
            ProceduralRule(
                rule="Stay relevant",
                context="python FUNCTION comments",
                instruction="Match comment semantics to code purpose.",
            )
        ]
    })
    
    # Mock the LLM to return a JSON response with procedural rules
    mock_llm = AsyncMock()
    mock_llm.ainvoke = AsyncMock()
    mock_llm.ainvoke.return_value = AsyncMock()
    mock_llm.ainvoke.return_value.content = json.dumps([
        {
            "rule": "Stay relevant",
            "context": "python FUNCTION comments",
            "instruction": "Match comment semantics to code purpose."
        }
    ])
    
    monkeypatch.setattr(
        "app.agents.DocSynthesizer.langmem_manager._get_consolidation_llm",
        MagicMock(return_value=mock_llm),
    )

    state = {
        "repository_id": repo_id,
        "project_id": project_id,
        "config": {"store": store},
    }

    result = await comment_nodes.update_memories_node(state)
    assert result["current_step"] == "complete"

    rules = store[("audoclyphia", project_id, "procedural")]
    assert len(rules) == 1
    assert rules[0]["rule"] == "Stay relevant"


@pytest.mark.asyncio
async def test_build_prompt_node_includes_episodic_failure_with_purpose():
    comment_nodes = _comment_nodes()
    from app.agents.DocSynthesizer.CommentAgent.state import CommentVerbosity

    node = {
        "name": "calc_total",
        "kind": "FUNCTION",
        "uri": "repo://test/repo#calc_total",
        "summary": {"purpose": "Calculate sum total of prices."},
    }

    memories = [
        {
            "type": "failure_pattern",
            "kind": "FUNCTION",
            "language": "python",
            "purpose": "Calculate sum total of prices.",
            "failure_reason": "Comment is not semantically relevant",
            "bad_comment": "Adds numbers together",
        }
    ]

    state = {
        "current_node": node,
        "memories": memories,
        "config": {
            "language": "python",
            "verbosity": CommentVerbosity.STANDARD,
        },
    }

    result = await comment_nodes.build_prompt_node(state)
    prompt = result["current_prompt"]

    assert "What NOT to do" in prompt
    assert "semantically relevant" in prompt
    assert "Adds numbers together" in prompt


@pytest.mark.asyncio
async def test_build_prompt_node_with_user_preferences():
    comment_nodes = _comment_nodes()
    from app.agents.DocSynthesizer.CommentAgent.state import CommentVerbosity

    node = {
        "name": "calc_total",
        "kind": "FUNCTION",
        "uri": "repo://test/repo#calc_total",
        "summary": {"purpose": "Calculate sum total of prices."},
    }

    user_prefs = [
        {"type": "preference", "category": "tone", "value": "concise and neat"},
        {"type": "preference", "category": "audience", "value": "beginners"},
    ]

    state = {
        "current_node": node,
        "user_preferences": user_prefs,
        "config": {
            "language": "python",
            "verbosity": CommentVerbosity.STANDARD,
        },
    }

    result = await comment_nodes.build_prompt_node(state)
    prompt = result["current_prompt"]

    assert "## User Preferences" in prompt
    assert "Tone: concise and neat" in prompt
    assert "Audience: beginners" in prompt
