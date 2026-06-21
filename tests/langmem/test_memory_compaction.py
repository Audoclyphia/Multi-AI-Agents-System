"""Unit tests for memory manager compaction, merging, and hierarchical APIs.

Runs with:
    pytest tests/test_memory_compaction.py
"""

import pytest
from app.agents.DocSynthesizer import memory_manager

def test_entry_scope_key():
    # Test readme agent keys
    readme_entry = {"type": "good_section", "section": "installation"}
    key = memory_manager._entry_scope_key(readme_entry, "readme")
    assert key == ("readme", "good_section", "installation")

    # Test uml agent keys
    uml_entry = {"type": "render_fix", "diagram_type": "sequence"}
    key = memory_manager._entry_scope_key(uml_entry, "uml")
    assert key == ("uml", "render_fix", "sequence")

    # Test api agent keys
    api_entry = {"type": "good_endpoint", "endpoint_pattern": "/users/{id}"}
    key = memory_manager._entry_scope_key(api_entry, "api")
    assert key == ("api", "good_endpoint", "/users/{id}")

    # Test comment agent keys
    comment_entry = {"type": "good_example", "kind": "FUNCTION", "language": "python"}
    key = memory_manager._entry_scope_key(comment_entry, "comment")
    assert key == ("comment", "good_example", "FUNCTION", "python")

    # Test changelog agent keys
    changelog_entry = {"type": "good_entry", "category": "Added"}
    key = memory_manager._entry_scope_key(changelog_entry, "changelog")
    assert key == ("changelog", "good_entry", "Added")

    # Test fallback
    invalid_entry = {"type": "unknown"}
    key = memory_manager._entry_scope_key(invalid_entry, "readme")
    assert key is None


def test_merge_entries():
    # Test merging identical fields
    old_entry = {
        "type": "good_example",
        "kind": "FUNCTION",
        "language": "python",
        "comment": "Initial comment.",
        "purpose": "Define function.",
    }
    new_entry = {
        "type": "good_example",
        "kind": "FUNCTION",
        "language": "python",
        "comment": "Initial comment.",
        "purpose": "Define helper.",
    }
    
    merged = memory_manager._merge_entries(old_entry, new_entry)
    assert merged["comment"] == "Initial comment."
    assert merged["purpose"] == "Define function.; Define helper."

    # Test merging with empty/missing fields
    old_entry = {"type": "good_section", "section": "usage", "content_preview": ""}
    new_entry = {"type": "good_section", "section": "usage", "content_preview": "Use pip."}
    merged = memory_manager._merge_entries(old_entry, new_entry)
    assert merged["content_preview"] == "Use pip."


def test_compact_pool():
    existing = [
        {
            "type": "good_example",
            "kind": "FUNCTION",
            "language": "python",
            "comment": "Old comment.",
            "purpose": "Old purpose.",
        }
    ]
    new_entries = [
        {
            "type": "good_example",
            "kind": "FUNCTION",
            "language": "python",
            "comment": "New comment.",
            "purpose": "New purpose.",
        },
        {
            "type": "good_example",
            "kind": "CLASS",
            "language": "python",
            "comment": "Class comment.",
            "purpose": "Class purpose.",
        }
    ]

    compacted = memory_manager._compact_pool(existing, new_entries, "comment")
    # Should have 2 entries: one for FUNCTION (merged), one for CLASS
    assert len(compacted) == 2
    
    function_entry = next(e for e in compacted if e.get("kind") == "FUNCTION")
    class_entry = next(e for e in compacted if e.get("kind") == "CLASS")

    assert "Old comment." in function_entry["comment"]
    assert "New comment." in function_entry["comment"]
    assert "Old purpose.; New purpose." in function_entry["purpose"]
    assert class_entry["comment"] == "Class comment."


@pytest.mark.asyncio
async def test_write_memories_with_compaction():
    store = {}
    repo = "test/repo"
    
    # Write initial entries
    entries = [
        {
            "type": "good_example",
            "kind": "FUNCTION",
            "language": "python",
            "comment": "Comment A",
            "purpose": "Purpose A",
        }
    ]
    
    await memory_manager.write_memories(store, "comment", repo, entries)
    
    # Write a new overlapping entry
    new_entries = [
        {
            "type": "good_example",
            "kind": "FUNCTION",
            "language": "python",
            "comment": "Comment B",
            "purpose": "Purpose B",
        }
    ]
    
    await memory_manager.write_memories(store, "comment", repo, new_entries)
    
    stored = await memory_manager.read_memories(store, "comment", repo)
    assert len(stored) == 1
    assert "Comment A" in stored[0]["comment"]
    assert "Comment B" in stored[0]["comment"]


@pytest.mark.asyncio
async def test_write_global_memories():
    store = {}
    
    # Candidate entries must pass the allowlist and quality gate
    # global write allowlist for comments accepts: "good_example", "failure_pattern"
    entries = [
        {
            "type": "good_example",
            "kind": "FUNCTION",
            "language": "python",
            "comment": "Highly descriptive comment that meets the quality gate length requirements.",
            "purpose": "Ensure quality gate passes.",
        }
    ]
    
    written = await memory_manager.write_global_memories(store, "comment", entries)
    assert written == 1
    
    stored = await memory_manager.read_global_memories(store, "comment")
    assert len(stored) == 1
    assert "quality gate" in stored[0]["comment"]


@pytest.mark.asyncio
async def test_write_user_preferences():
    store = {}
    user_id = "user123"
    
    prefs = [
        {"type": "preference", "category": "tone", "value": "concise"},
        {"type": "preference", "category": "audience", "value": "developers"},
    ]
    
    written = await memory_manager.write_user_preferences(store, user_id, prefs)
    assert written == 2
    
    stored = await memory_manager.read_user_preferences(store, user_id)
    assert len(stored) == 2
    
    # Overwrite category "tone"
    new_prefs = [
        {"type": "preference", "category": "tone", "value": "elaborate"},
    ]
    await memory_manager.write_user_preferences(store, user_id, new_prefs)
    
    updated = await memory_manager.read_user_preferences(store, user_id)
    assert len(updated) == 2
    tone_pref = next(p for p in updated if p["category"] == "tone")
    assert tone_pref["value"] == "elaborate"
