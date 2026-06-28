"""Unit tests for Changelog Composer tools (tools.py).

Targets the deterministic, non-LLM tool classes so no live model is required:
  - ChangelogFormatterTool  (pure string formatting — the biggest coverage gap)
  - DuplicateCheckerTool    (SHA / description match + JSON parsing)
  - CommitCategorizerTool   (rule-based categorization fallback)

These cover the formatting and deduplication paths that the LLM-dependent
generation nodes do not exercise.
"""

from __future__ import annotations

from typing import Any, Dict

import pytest

from app.agents.changelogComposer.tools import (
    ChangelogFormatterTool,
    DuplicateCheckerTool,
    CommitCategorizerTool,
)
from app.agents.changelogComposer.state import (
    ChangelogEntry,
    FormatStyle,
)


# ============================================================================
# Fixtures
# ============================================================================

def _entry(**overrides) -> ChangelogEntry:
    base: ChangelogEntry = {
        "commit_sha": "abc1234567",
        "description": "Added user login endpoint",
        "category": "Added",
        "affected_areas": ["auth", "api"],
        "is_breaking": False,
        "worth_documenting": True,
    }
    base.update(overrides)  # type: ignore[arg-type]
    return base


# ============================================================================
# ChangelogFormatterTool
# ============================================================================

class TestChangelogFormatterTool:
    def test_format_keepachangelog_groups_by_category(self):
        tool = ChangelogFormatterTool()
        entries = [
            _entry(description="Add login", category="Added", affected_areas=["auth"]),
            _entry(description="Fix crash", category="Fixed", affected_areas=["db"]),
        ]
        out = tool.format_changelog(entries, version="1.0.0", format_style=FormatStyle.KEEPACHANGELOG)
        assert "### Added" in out
        assert "### Fixed" in out
        assert "Add login" in out
        assert "Fix crash" in out
        # version header present
        assert "[1.0.0]" in out

    def test_format_keepachangelog_unreleased_when_no_version(self):
        tool = ChangelogFormatterTool()
        out = tool.format_changelog([_entry()], version=None, format_style=FormatStyle.KEEPACHANGELOG)
        assert "## [Unreleased]" in out

    def test_format_keepachangelog_includes_sha_and_areas(self):
        tool = ChangelogFormatterTool()
        out = tool.format_changelog(
            [_entry(description="X", affected_areas=["a", "b"], commit_sha="0123456789")],
            version="1.0.0",
            format_style=FormatStyle.KEEPACHANGELOG,
        )
        assert "[01234567]" in out   # first 8 chars of sha
        assert "(a, b)" in out       # first 2 areas

    def test_format_conventional_style(self):
        tool = ChangelogFormatterTool()
        entries = [_entry(description="Add thing", category="added", affected_areas=["core"])]
        out = tool.format_changelog(entries, version="2.0.0", format_style=FormatStyle.CONVENTIONAL)
        assert "2.0.0" in out
        assert "add" in out.lower()
        assert "(core)" in out  # scope from first area

    def test_format_conventional_unreleased(self):
        tool = ChangelogFormatterTool()
        out = tool.format_changelog([_entry()], version=None, format_style=FormatStyle.CONVENTIONAL)
        assert "Unreleased" in out

    def test_format_simple_style(self):
        tool = ChangelogFormatterTool()
        out = tool.format_changelog([_entry(description="Did X")], version="3.1.0", format_style=FormatStyle.SIMPLE)
        assert "v3.1.0" in out
        assert "- Did X" in out

    def test_format_simple_no_version_uses_changes_header(self):
        tool = ChangelogFormatterTool()
        out = tool.format_changelog([_entry(description="Y")], version=None, format_style=FormatStyle.SIMPLE)
        assert "## Changes" in out
        assert "- Y" in out

    def test_unknown_style_defaults_to_openapi_path(self):
        # Any unrecognized style -> _format_simple (else branch)
        tool = ChangelogFormatterTool()
        out = tool.format_changelog([_entry(description="Z")], version="1.0.0", format_style="weird")  # type: ignore[arg-type]
        assert "Z" in out

    def test_creates_new_changelog_header_when_no_existing(self):
        tool = ChangelogFormatterTool()
        out = tool.format_changelog([_entry()], version="1.0.0",
                                    format_style=FormatStyle.KEEPACHANGELOG, existing_content="")
        assert out.startswith("# Changelog")
        assert "Keep a Changelog" in out

    def test_inserts_section_into_existing_keepachangelog(self):
        tool = ChangelogFormatterTool()
        existing = "# Changelog\n\n## [Unreleased]\n\n### Fixed\n\n- old fix\n"
        out = tool.format_changelog(
            [_entry(description="New add", category="Added")],
            version=None,
            format_style=FormatStyle.KEEPACHANGELOG,
            existing_content=existing,
        )
        # new entry merged in, old content preserved
        assert "New add" in out
        assert "old fix" in out

    def test_inserts_versioned_section_before_existing_release(self):
        tool = ChangelogFormatterTool()
        existing = "# Changelog\n\n## [1.0.0] - 2024-01-01\n\n- old\n"
        out = tool.format_changelog(
            [_entry(description="fresh")],
            version="1.1.0",
            format_style=FormatStyle.KEEPACHANGELOG,
            existing_content=existing,
        )
        assert "fresh" in out
        assert "old" in out


# ============================================================================
# DuplicateCheckerTool
# ============================================================================

class TestDuplicateCheckerTool:
    @pytest.mark.asyncio
    async def test_exact_sha_match_detected(self):
        tool = DuplicateCheckerTool(llm=None)
        entry = {"sha": "abc12345", "description": "something"}
        existing = "... abc12345 ...\n"
        result = await tool.check_duplicate(entry, existing)
        assert result["is_duplicate"] is True
        assert "SHA" in result["reason"]

    @pytest.mark.asyncio
    async def test_exact_description_match_detected(self):
        tool = DuplicateCheckerTool(llm=None)
        entry = {"sha": "zzz", "description": "Added login"}
        existing = "some content Added login more content"
        result = await tool.check_duplicate(entry, existing)
        assert result["is_duplicate"] is True
        assert result["reason"] == "Exact description match"

    @pytest.mark.asyncio
    async def test_no_llm_returns_not_duplicate(self):
        tool = DuplicateCheckerTool(llm=None)
        entry = {"sha": "new", "description": "fresh"}
        result = await tool.check_duplicate(entry, "existing content")
        assert result["is_duplicate"] is False
        assert "No LLM" in result["reason"]

    @pytest.mark.asyncio
    async def test_empty_changelog_returns_not_duplicate(self):
        tool = DuplicateCheckerTool(llm=None)
        result = await tool.check_duplicate({"sha": "x", "description": "y"}, "")
        assert result["is_duplicate"] is False

    def test_parse_json_response_extracts_from_code_fence(self):
        tool = DuplicateCheckerTool(llm=None)
        content = '```json\n{"is_duplicate": true, "similarity": 0.9}\n```'
        parsed = tool._parse_json_response(content, {"is_duplicate": False})
        assert parsed["is_duplicate"] is True
        assert parsed["similarity"] == 0.9

    def test_parse_json_response_plain_json(self):
        tool = DuplicateCheckerTool(llm=None)
        content = '{"is_duplicate": false, "reason": "ok"}'
        parsed = tool._parse_json_response(content, {"is_duplicate": True})
        assert parsed["is_duplicate"] is False

    def test_parse_json_response_malformed_returns_default(self):
        tool = DuplicateCheckerTool(llm=None)
        parsed = tool._parse_json_response("not json at all", {"is_duplicate": False, "default": True})
        assert parsed["default"] is True

    @pytest.mark.asyncio
    async def test_llm_path_uses_parsed_response(self):
        class FakeLLM:
            async def ainvoke(self, messages):
                return type("R", (), {"content": '```json\n{"is_duplicate": true, "similarity": 0.95, "reason": "match", "matching_entry": "x"}\n```'})()
        tool = DuplicateCheckerTool(llm=FakeLLM())  # type: ignore[arg-type]
        result = await tool.check_duplicate({"sha": "uniq1", "description": "uniq desc"}, "different content")
        assert result["is_duplicate"] is True
        assert result["similarity"] == 0.95


# ============================================================================
# CommitCategorizerTool (rule-based fallback when no LLM)
# ============================================================================

class TestCommitCategorizerTool:
    def test_categorizer_constructs_without_llm(self):
        tool = CommitCategorizerTool(llm=None)
        assert tool.llm is None

    def test_heuristic_categorize_feat_prefix(self):
        tool = CommitCategorizerTool(llm=None)
        commit = {"message": "feat: add new login feature", "sha": "x"}
        result = tool._heuristic_categorize(commit, {})
        # feat: prefix -> Added group
        assert result is not None
        cats = [g["category"] for g in result["change_groups"]]
        assert any("add" in c.lower() for c in cats)

    def test_heuristic_categorize_refactor_prefix(self):
        tool = CommitCategorizerTool(llm=None)
        commit = {"message": "refactor: restructure auth module", "sha": "y"}
        result = tool._heuristic_categorize(commit, {})
        assert result is not None
        cats = [g["category"] for g in result["change_groups"]]
        assert any("chang" in c.lower() for c in cats)

    def test_heuristic_categorize_uses_file_statuses(self):
        tool = CommitCategorizerTool(llm=None)
        commit = {"message": "misc change", "sha": "z"}
        kg_context = {
            "f1": {"status": "ADDED", "name": "a.py"},
            "f2": {"status": "DELETED", "name": "b.py"},
        }
        result = tool._heuristic_categorize(commit, kg_context)
        assert result is not None
        cats = [g["category"] for g in result["change_groups"]]
        assert any("add" in c.lower() for c in cats)
        assert any("remov" in c.lower() for c in cats)

    def test_heuristic_categorize_returns_none_when_no_signal(self):
        tool = CommitCategorizerTool(llm=None)
        # No keyword match, no files -> None
        result = tool._heuristic_categorize({"message": "???", "sha": "q"}, {})
        assert result is None
