"""Integration tests for CommentAgent memory and preference workflow nodes.

Runs with:
    pytest tests/test_comment_agent_memory_nodes.py
"""

import pytest
from app.agents.DocSynthesizer.CommentAgent.nodes import (
    retrieve_memories_node,
    update_memories_node,
    build_prompt_node,
)
from app.agents.DocSynthesizer.CommentAgent.state import CommentVerbosity

@pytest.mark.asyncio
async def test_retrieve_memories_node():
    store = {}
    repo_id = "test/repo"
    user_id = "user123"

    # Populate store with mock hierarchical data
    # Repo namespace: ("comment", repo_id)
    store[("comment", repo_id)] = [
        {"type": "good_example", "kind": "FUNCTION", "language": "python", "comment": "Repo Success"}
    ]
    # Global namespace: ("_global_", "comment")
    store[("_global_", "comment")] = [
        {"type": "good_example", "kind": "FUNCTION", "language": "python", "comment": "Global Success"}
    ]
    # User namespace: ("_user_", user_id)
    store[("_user_", user_id)] = [
        {"type": "preference", "category": "tone", "value": "concise"}
    ]

    state = {
        "repository_id": repo_id,
        "user_id": user_id,
        "config": {"store": store},
    }

    result = await retrieve_memories_node(state)

    # Check results
    assert "memories" in result
    assert "user_preferences" in result
    assert len(result["user_preferences"]) == 1
    assert result["user_preferences"][0]["value"] == "concise"

    # Flat memories should include both global and repo entries
    comments = [m.get("comment") for m in result["memories"]]
    assert "Repo Success" in comments
    assert "Global Success" in comments


@pytest.mark.asyncio
async def test_update_memories_node():
    store = {}
    repo_id = "test/repo"
    
    memory_entries = [
        {
            "type": "good_example",
            "kind": "FUNCTION",
            "language": "python",
            "comment": "Fully descriptive comment for a function.",
            "purpose": "A neat helper.",
        }
    ]

    state = {
        "repository_id": repo_id,
        "config": {"store": store},
        "memory_entries": memory_entries,
    }

    result = await update_memories_node(state)
    assert result["current_step"] == "complete"

    # Verify both repository and global memory pools updated
    repo_pool = store.get(("comment", repo_id))
    global_pool = store.get(("_global_", "comment"))

    assert repo_pool is not None
    assert len(repo_pool) == 1
    assert repo_pool[0]["comment"] == "Fully descriptive comment for a function."

    assert global_pool is not None
    assert len(global_pool) == 1
    assert global_pool[0]["comment"] == "Fully descriptive comment for a function."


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
