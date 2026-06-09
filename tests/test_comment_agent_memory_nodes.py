"""Integration tests for CommentAgent memory and preference workflow nodes.

Runs with:
    pytest tests/test_comment_agent_memory_nodes.py
"""

import pytest
from unittest.mock import AsyncMock

from app.agents.DocSynthesizer.CommentAgent.nodes import (
    retrieve_memories_node,
    update_memories_node,
    build_prompt_node,
    reflect_node,
)
from app.agents.DocSynthesizer.CommentAgent.state import CommentVerbosity


@pytest.mark.asyncio
async def test_retrieve_memories_node_langmem_namespaces():
    store = {}
    repo_id = "test/repo"
    user_id = "user123"
    project_id = repo_id

    store[("audoclyphia", project_id, repo_id, "episodic")] = [
        {
            "content": "[Quality check success] FUNCTION 'foo' passed all checks. Good comment: Repo Success",
            "metadata": {"kind": "FUNCTION", "language": "python"},
        }
    ]
    store[("audoclyphia", "skills", "comment", "python")] = [
        {"rule": "Global rule", "instruction": "Global Success", "context": "comment"},
    ]
    store[("_user_", user_id)] = [
        {"type": "preference", "category": "tone", "value": "concise"}
    ]

    state = {
        "repository_id": repo_id,
        "user_id": user_id,
        "config": {"store": store, "language": "python"},
    }

    result = await retrieve_memories_node(state)

    assert "memories" in result
    assert "user_preferences" in result
    assert len(result["user_preferences"]) == 1
    assert result["user_preferences"][0]["value"] == "concise"

    memory_types = [m.get("type") for m in result["memories"]]
    assert "good_example" in memory_types
    comments = [m.get("comment", "") for m in result["memories"]]
    assert any("Repo Success" in c for c in comments)
    assert len(result.get("procedural_rules", [])) >= 1


@pytest.mark.asyncio
async def test_reflect_node_failure_records_episodic_memory():
    store = {}
    repo_id = "test/repo"

    state = {
        "generated_comment": "",
        "current_node": {
            "kind": "METHOD",
            "name": "perimeter",
            "uri": "repo://test/repo#perimeter",
            "summary": {"purpose": "Compute perimeter"},
            "language": "python",
        },
        "config": {"store": store, "max_retries": 2, "language": "python"},
        "repository_id": repo_id,
        "current_retry_count": 0,
        "memory_entries": [],
    }

    result = await reflect_node(state)

    namespace = ("audoclyphia", repo_id, repo_id, "episodic")
    episodic = store.get(namespace, [])
    assert len(episodic) >= 1
    assert "[Quality check failure]" in episodic[0]["content"]
    assert result.get("memory_entries")
    assert any(e.get("type") == "failure_pattern" for e in result["memory_entries"])


@pytest.mark.asyncio
async def test_update_memories_node_triggers_consolidation(monkeypatch):
    store = {}
    repo_id = "test/repo"
    project_id = repo_id

    from app.agents.DocSynthesizer import langmem_manager

    await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content="[Quality check failure] METHOD 'x': Comment is empty",
        metadata={"agent": "comment", "source": "reflect_node"},
    )

    mock_consolidate = AsyncMock(return_value=True)
    monkeypatch.setattr(
        "app.agents.DocSynthesizer.CommentAgent.nodes.langmem_manager.trigger_memory_consolidation",
        mock_consolidate,
    )

    state = {
        "repository_id": repo_id,
        "config": {"store": store},
    }

    result = await update_memories_node(state)
    assert result["current_step"] == "complete"
    mock_consolidate.assert_awaited_once()


@pytest.mark.asyncio
async def test_build_prompt_node_with_user_preferences():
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

    result = await build_prompt_node(state)

    assert "current_prompt" in result
    prompt = result["current_prompt"]

    assert "## User Preferences" in prompt
    assert "Tone: concise and neat" in prompt
    assert "Audience: beginners" in prompt
