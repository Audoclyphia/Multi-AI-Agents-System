"""
test_memory_hierarchy.py
────────────────────────
Comprehensive unit tests for the hierarchical memory manager.

Tests global, user, and repo-level memory operations.
Run with: pytest tests/utils/test_memory_hierarchy.py -v
"""

import pytest

# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

from typing import Any, Dict, List
import sys
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from app.agents.DocSynthesizer.memory_manager import (
    # Global memory
    read_global_memories,
    write_global_memories,
    # User preferences
    read_user_preferences,
    write_user_preferences,
    build_user_preference_context,
    # Hierarchical reads/writes
    read_memories_hierarchical,
    write_memories_hierarchical,
    build_hierarchical_memory_context,
    # Existing functions for setup
    read_memories,
    write_memories,
)


class TestGlobalMemories:
    """Tests for global cross-repo memory functions."""

    @pytest.mark.asyncio


    async def test_read_empty_global_store(self):
        """Reading from empty global store returns empty list."""
        store: Dict = {}
        memories = await read_global_memories(store, "readme")
        assert memories == []

    @pytest.mark.asyncio


    async def test_read_global_with_none_store(self):
        """Reading with None store returns empty list."""
        memories = await read_global_memories(None, "readme")
        assert memories == []

    @pytest.mark.asyncio


    async def test_write_and_read_global_memory(self):
        """Can write and read global memories."""
        store: Dict = {}

        entries = [{
            "type": "good_section",
            "section": "installation",
            "content_preview": "Always use virtual environments for Python projects",
        }]

        written = await write_global_memories(store, "readme", entries)
        assert written == 1

        memories = await read_global_memories(store, "readme")
        assert len(memories) == 1
        assert memories[0]["type"] == "good_section"
        assert memories[0]["section"] == "installation"

    @pytest.mark.asyncio


    async def test_global_memory_deduplication(self):
        """Global memories are deduplicated."""
        store: Dict = {}

        entry = {
            "type": "good_section",
            "section": "testing",
            "content_preview": "Include pytest in dev dependencies",
        }

        await write_global_memories(store, "readme", [entry])
        await write_global_memories(store, "readme", [entry])

        memories = await read_global_memories(store, "readme")
        assert len(memories) == 1

    @pytest.mark.asyncio


    async def test_global_namespace_isolation(self):
        """Different agents have isolated global namespaces."""
        store: Dict = {}

        await write_global_memories(store, "readme", [{
            "type": "good_section",
            "content_preview": "readme global pattern",
        }])
        await write_global_memories(store, "uml", [{
            "type": "good_diagram",
            "content_preview": "uml global pattern",
        }])

        readme_memories = await read_global_memories(store, "readme")
        uml_memories = await read_global_memories(store, "uml")

        assert len(readme_memories) == 1
        assert len(uml_memories) == 1
        assert readme_memories[0]["content_preview"] == "readme global pattern"
        assert uml_memories[0]["content_preview"] == "uml global pattern"

    @pytest.mark.asyncio


    async def test_global_pool_caps(self):
        """Global memories have larger caps (50 good, 25 bad)."""
        store: Dict = {}

        # Write 55 good entries
        for i in range(55):
            await write_global_memories(store, "api", [{
                "type": "good_endpoint",
                "endpoint_pattern": f"/endpoint/{i}",
                "doc_preview": f"Global doc pattern number {i} with unique text",
            }])

        memories = await read_global_memories(store, "api")
        good_memories = [m for m in memories if m["type"] == "good_endpoint"]

        assert len(good_memories) == 50  # Capped at 50


class TestUserPreferences:
    """Tests for user preference functions."""

    @pytest.mark.asyncio


    async def test_read_empty_user_prefs(self):
        """Reading from empty user store returns empty list."""
        store: Dict = {}
        prefs = await read_user_preferences(store, "user_123")
        assert prefs == []

    @pytest.mark.asyncio


    async def test_write_and_read_user_preferences(self):
        """Can write and read user preferences."""
        store: Dict = {}

        prefs = [{
            "type": "preference",
            "category": "tone",
            "value": "professional",
            "timestamp": "2024-03-28T10:00:00",
        }]

        written = await write_user_preferences(store, "user_123", prefs)
        assert written == 1

        read_prefs = await read_user_preferences(store, "user_123")
        assert len(read_prefs) == 1
        assert read_prefs[0]["category"] == "tone"
        assert read_prefs[0]["value"] == "professional"

    @pytest.mark.asyncio


    async def test_user_prefs_deduplicate_by_category(self):
        """User prefs replace previous entry in same category."""
        store: Dict = {}

        await write_user_preferences(store, "user_123", [{
            "type": "preference",
            "category": "tone",
            "value": "casual",
            "timestamp": "2024-03-28T10:00:00",
        }])

        await write_user_preferences(store, "user_123", [{
            "type": "preference",
            "category": "tone",
            "value": "professional",
            "timestamp": "2024-03-28T11:00:00",
        }])

        prefs = await read_user_preferences(store, "user_123")
        assert len(prefs) == 1
        assert prefs[0]["value"] == "professional"

    @pytest.mark.asyncio


    async def test_user_prefs_cap_at_20(self):
        """User preferences cap at 20 entries."""
        store: Dict = {}

        for i in range(25):
            await write_user_preferences(store, "user_123", [{
                "type": "preference",
                "category": f"pref_{i}",
                "value": f"value_{i}",
                "timestamp": f"2024-03-28T{i:02d}:00:00",
            }])

        prefs = await read_user_preferences(store, "user_123")
        assert len(prefs) == 20

    @pytest.mark.asyncio


    async def test_user_isolation(self):
        """Different users have isolated preferences."""
        store: Dict = {}

        await write_user_preferences(store, "user_A", [{
            "type": "preference",
            "category": "tone",
            "value": "formal",
        }])
        await write_user_preferences(store, "user_B", [{
            "type": "preference",
            "category": "tone",
            "value": "casual",
        }])

        prefs_a = await read_user_preferences(store, "user_A")
        prefs_b = await read_user_preferences(store, "user_B")

        assert len(prefs_a) == 1
        assert len(prefs_b) == 1
        assert prefs_a[0]["value"] == "formal"
        assert prefs_b[0]["value"] == "casual"


class TestBuildUserPreferenceContext:
    """Tests for building user preference context strings."""

    @pytest.mark.asyncio


    async def test_empty_prefs_returns_empty_string(self):
        """Empty preferences return empty string."""
        ctx = build_user_preference_context([])
        assert ctx == ""

    @pytest.mark.asyncio


    async def test_build_context_with_preferences(self):
        """Can build context from preferences."""
        prefs = [
            {"category": "tone", "value": "professional"},
            {"category": "audience", "value": "developers"},
        ]

        ctx = build_user_preference_context(prefs)

        assert "User Preferences" in ctx
        assert "Tone: professional" in ctx
        assert "Audience: developers" in ctx

    @pytest.mark.asyncio


    async def test_takes_latest_value_per_category(self):
        """When multiple values for same category, takes latest."""
        prefs = [
            {"category": "tone", "value": "casual"},
            {"category": "tone", "value": "formal"},
            {"category": "tone", "value": "professional"},
        ]

        ctx = build_user_preference_context(prefs)

        assert "Tone: professional" in ctx


class TestHierarchicalReads:
    """Tests for read_memories_hierarchical function."""

    @pytest.mark.asyncio


    async def test_read_all_three_levels(self):
        """Can read from global, repo, and user levels."""
        store: Dict = {}

        # Write global memory
        await write_global_memories(store, "readme", [{
            "type": "good_section",
            "content_preview": "Global pattern",
        }])

        # Write repo memory
        await write_memories(store, "readme", "org/repo", [{
            "type": "good_section",
            "content_preview": "Repo-specific pattern",
        }])

        # Write user preferences
        await write_user_preferences(store, "user_123", [{
            "type": "preference",
            "category": "tone",
            "value": "technical",
        }])

        (global_good, global_bad), (repo_good, repo_bad), user_prefs = \
            await read_memories_hierarchical(store, "readme", "org/repo", "user_123")

        assert len(global_good) == 1
        assert len(repo_good) == 1
        assert len(user_prefs) == 1

    @pytest.mark.asyncio


    async def test_without_user_id_skips_user_level(self):
        """When user_id is None, user_prefs is empty."""
        store: Dict = {}

        await write_memories(store, "readme", "org/repo", [{
            "type": "good_section",
            "content_preview": "Repo pattern",
        }])

        (_, _), (_, _), user_prefs = \
            await read_memories_hierarchical(store, "readme", "org/repo", None)

        assert user_prefs == []

    @pytest.mark.asyncio


    async def test_respects_limits(self):
        """Can limit number of memories returned from each level."""
        store: Dict = {}

        # Write 10 global good entries
        for i in range(10):
            await write_global_memories(store, "readme", [{
                "type": "good_section",
                "section": f"section_{i}",
                "content_preview": f"Global pattern {i}",
            }])

        # Write 10 repo good entries
        for i in range(10):
            await write_memories(store, "readme", "org/repo", [{
                "type": "good_section",
                "section": f"section_{i}",
                "content_preview": f"Repo pattern {i}",
            }])

        (global_good, _), (repo_good, _), _ = await read_memories_hierarchical(
            store, "readme", "org/repo", None,
            limit_global_good=3, limit_repo_good=5
        )

        assert len(global_good) == 3
        assert len(repo_good) == 5


class TestHierarchicalWrites:
    """Tests for write_memories_hierarchical function."""

    @pytest.mark.asyncio


    async def test_write_to_global_scope(self):
        """Can write to global scope."""
        store: Dict = {}

        entries = [{"type": "good_section", "content_preview": "Global"}]
        await write_memories_hierarchical(store, "readme", "org/repo", entries, scope="global")

        global_memories = await read_global_memories(store, "readme")
        assert len(global_memories) == 1

    @pytest.mark.asyncio


    async def test_write_to_repo_scope_default(self):
        """Default scope is repo."""
        store: Dict = {}

        entries = [{"type": "good_section", "content_preview": "Repo"}]
        await write_memories_hierarchical(store, "readme", "org/repo", entries)

        repo_memories = await read_memories(store, "readme", "org/repo")
        assert len(repo_memories) == 1

    @pytest.mark.asyncio


    async def test_write_to_user_scope(self):
        """Can write to user scope."""
        store: Dict = {}

        entries = [{
            "type": "preference",
            "category": "structure",
            "value": "detailed",
        }]
        await write_memories_hierarchical(
            store, "readme", "org/repo", entries, scope="user", user_id="user_123"
        )

        user_prefs = await read_user_preferences(store, "user_123")
        assert len(user_prefs) == 1

    @pytest.mark.asyncio


    async def test_global_scope_rejects_disallowed_entry_type(self):
        """Global writes honor per-agent entry type allowlist."""
        store: Dict = {}

        entries = [{"type": "render_fix", "error": "x", "fix_applied": "y"}]
        written = await write_memories_hierarchical(
            store, "readme", "org/repo", entries, scope="global"
        )

        assert written == 0
        assert await read_global_memories(store, "readme") == []

    @pytest.mark.asyncio


    async def test_global_scope_quality_gate_for_fix_entries(self):
        """Global fix entries must include both problem signal and fix details."""
        store: Dict = {}

        invalid = [{"type": "reflection_fix", "error": "missing method", "fix_applied": ""}]
        valid = [{"type": "reflection_fix", "error": "missing method", "fix_applied": "expected=POST"}]

        wrote_invalid = await write_memories_hierarchical(
            store, "api", "org/repo", invalid, scope="global"
        )
        wrote_valid = await write_memories_hierarchical(
            store, "api", "org/repo", valid, scope="global"
        )

        assert wrote_invalid == 0
        assert wrote_valid == 1
        assert len(await read_global_memories(store, "api")) == 1


class TestBuildHierarchicalMemoryContext:
    """Tests for building hierarchical context strings."""

    @pytest.mark.asyncio


    async def test_empty_all_levels_returns_empty(self):
        """When all inputs empty, returns empty string."""
        ctx = build_hierarchical_memory_context([], [], [], [], [])
        assert ctx == ""

    @pytest.mark.asyncio


    async def test_includes_user_preferences_first(self):
        """User preferences appear first in output."""
        user_prefs = [{"category": "tone", "value": "formal"}]
        repo_good = [{"type": "good_section", "content_preview": "Repo success"}]
        global_good = [{"type": "good_section", "content_preview": "Global success"}]

        ctx = build_hierarchical_memory_context(
            global_good, [], repo_good, [], user_prefs
        )

        lines = ctx.split("\n")
        # First non-empty line should be User Preferences
        assert lines[0] == "## User Preferences"

    @pytest.mark.asyncio


    async def test_includes_repo_memories(self):
        """Repo memories appear in output with appropriate labels."""
        repo_good = [{"type": "good_section", "section": "install", "content_preview": "Use pip"}]
        repo_bad = [{"type": "bad_section", "section": "api", "failure_reason": "too vague"}]

        ctx = build_hierarchical_memory_context(
            [], [], repo_good, repo_bad, []
        )

        assert "Past successes for this repository" in ctx
        assert "Past issues to avoid in this repository" in ctx
        assert "Use pip" in ctx

    @pytest.mark.asyncio


    async def test_includes_global_memories(self):
        """Global memories appear in output with appropriate labels."""
        global_good = [{"type": "good_section", "content_preview": "Best practice"}]
        global_bad = [{"type": "bad_section", "failure_reason": "Common mistake"}]

        ctx = build_hierarchical_memory_context(
            global_good, global_bad, [], [], []
        )

        assert "General patterns that work well" in ctx
        assert "Common mistakes to avoid" in ctx

    @pytest.mark.asyncio


    async def test_combined_hierarchy(self):
        """All three levels combined in correct order."""
        user_prefs = [{"category": "audience", "value": "experts"}]
        repo_good = [{"type": "good_section", "content_preview": "Repo-specific"}]
        global_good = [{"type": "good_section", "content_preview": "Cross-repo"}]

        ctx = build_hierarchical_memory_context(
            global_good, [], repo_good, [], user_prefs
        )

        # Verify order: user prefs first, then repo, then global
        user_idx = ctx.find("User Preferences")
        repo_idx = ctx.find("this repository")
        global_idx = ctx.find("General patterns")

        assert user_idx < repo_idx < global_idx


class TestIntegrationScenario:
    """Integration tests simulating real-world scenarios."""

    @pytest.mark.asyncio


    async def test_multi_user_multi_repo_scenario(self):
        """Simulate multiple users working on multiple repos."""
        store: Dict = {}

        # User A works on repo-1 and repo-2
        # User B works on repo-2

        # Global patterns learned across all repos
        await write_global_memories(store, "readme", [{
            "type": "good_section",
            "content_preview": "Always include installation instructions",
        }])

        # Repo-1 specific memories
        await write_memories(store, "readme", "org/repo-1", [
            {"type": "good_section", "section": "title", "content_preview": "Repo1 title style"},
            {"type": "bad_section", "section": "api", "failure_reason": "Missing auth docs"},
        ])

        # Repo-2 specific memories
        await write_memories(store, "readme", "org/repo-2", [
            {"type": "good_section", "section": "title", "content_preview": "Repo2 title style"},
        ])

        # User A preferences
        await write_user_preferences(store, "user_A", [
            {"category": "tone", "value": "technical"},
            {"category": "verbosity", "value": "concise"},
        ])

        # User B preferences
        await write_user_preferences(store, "user_B", [
            {"category": "tone", "value": "friendly"},
        ])

        # Simulate User A querying repo-1
        (g_good, g_bad), (r_good, r_bad), prefs = await read_memories_hierarchical(
            store, "readme", "org/repo-1", "user_A"
        )

        ctx = build_hierarchical_memory_context(g_good, g_bad, r_good, r_bad, prefs)

        assert "User Preferences" in ctx
        assert "technical" in ctx  # User A's tone
        assert "Repo1 title style" in ctx  # Repo-1 specific
        assert "Always include installation" in ctx  # Global
        assert "friendly" not in ctx  # Not User B's preference
        assert "Repo2 title style" not in ctx  # Not repo-2's memory

        # Simulate User B querying repo-2
        (g_good, g_bad), (r_good, r_bad), prefs = await read_memories_hierarchical(
            store, "readme", "org/repo-2", "user_B"
        )

        ctx = build_hierarchical_memory_context(g_good, g_bad, r_good, r_bad, prefs)

        assert "friendly" in ctx  # User B's tone
        assert "Repo2 title style" in ctx  # Repo-2 specific
        assert "technical" not in ctx  # Not User A's preference

    @pytest.mark.asyncio


    async def test_agent_feedback_loop(self):
        """Simulate storing feedback at different hierarchy levels."""
        store: Dict = {}

        # Successful run - store at repo level
        await write_memories_hierarchical(
            store, "readme", "org/myrepo",
            [{"type": "good_section", "content_preview": "Successful README generated"}],
            scope="repo"
        )

        # Pattern that applies to all repos - store globally
        await write_memories_hierarchical(
            store, "readme", "org/myrepo",
            [{"type": "good_section", "content_preview": "Cross-repo best practice"}],
            scope="global"
        )

        # User feedback on style
        await write_memories_hierarchical(
            store, "readme", "org/myrepo",
            [{"type": "preference", "category": "formatting", "value": "markdown_tables"}],
            scope="user", user_id="user_123"
        )

        # Read back all levels
        (g_good, _), (r_good, _), prefs = await read_memories_hierarchical(
            store, "readme", "org/myrepo", "user_123"
        )

        assert len(g_good) == 1
        assert len(r_good) == 1
        assert len(prefs) == 1

        # Verify content
        assert g_good[0]["content_preview"] == "Cross-repo best practice"
        assert r_good[0]["content_preview"] == "Successful README generated"
        assert prefs[0]["value"] == "markdown_tables"
