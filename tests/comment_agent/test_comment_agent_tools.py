"""Unit tests for Comment Agent tools (tools.py).

Covers the deterministic, non-LLM tool classes with a mocked knowledge-graph
client so no live Neo4j is required:
  - CommentKGTool        (delegates to a fake KG client)
  - CommentDecisionEngine (pure rule-based filtering)
  - CommentStyleResolver  (pure comment formatting)
  - PatchApplicator       (pure string patching)
  - DiffApplicator        (pure unified-diff application)
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

import pytest

from app.agents.DocSynthesizer.CommentAgent.tools import (
    CommentKGTool,
    CommentDecisionEngine,
    CommentStyleResolver,
    PatchApplicator,
    DiffApplicator,
    create_comment_tools,
)
from app.agents.DocSynthesizer.CommentAgent.state import (
    CommentConfig,
    CommentStyle,
    KGNodeData,
    CommentPatch,
)


# ============================================================================
# Fake KG client — mirrors the Neo4jKG.query() interface used by CommentKGTool
# ============================================================================

class FakeKGClient:
    """Records queries and returns canned rows, so we can assert on Cypher/args."""

    def __init__(self, rows_by_query: Optional[Dict[str, List[Dict[str, Any]]]] = None,
                 default_rows: Optional[List[Dict[str, Any]]] = None):
        self.calls: List[tuple] = []           # (query, params)
        self._rows_by_query = rows_by_query or {}
        self._default = default_rows or []

    def query(self, q: str, params: Optional[Dict[str, Any]] = None):
        self.calls.append((q, params))
        # Match by which queries.* function was used (heuristic on content)
        for key, rows in self._rows_by_query.items():
            if key in q:
                return list(rows)
        return list(self._default)


def _config(**overrides) -> CommentConfig:
    base: CommentConfig = {
        "comment_style": CommentStyle.AUTO,
        "verbosity": "standard",
        "complexity_threshold": 5,
        "comment_public_only": False,
        "max_retries": 2,
        "language": "python",
    }
    base.update(overrides)  # type: ignore[arg-type]
    return base


def _node(**overrides) -> KGNodeData:
    base: KGNodeData = {
        "uri": "repo://x/a.py#foo",
        "name": "foo",
        "kind": "FUNCTION",
        "file_path": "a.py",
        "language": "python",
        "code_snippet": "def foo():\n    pass\n",
        "summary": {"purpose": "Does something useful", "feature_domain": "Auth"},
        "metadata": {
            "start_line": 1,
            "end_line": 2,
            "is_public": True,
            "complexity_cyclomatic": 3,
            "has_existing_comment": False,
            "is_modified": True,
        },
    }
    base.update(overrides)  # type: ignore[arg-type]
    return base


# ============================================================================
# CommentKGTool
# ============================================================================

class TestCommentKGTool:
    def test_returns_mock_repository_when_no_kg_client(self):
        tool = CommentKGTool(kg_client=None)
        repo = tool.get_repository("org/repo")
        assert repo is not None
        assert repo["uri"] == "repo://org/repo"
        assert repo["kind"] == "REPOSITORY"

    def test_get_repository_returns_first_row_from_kg(self):
        rows = [{"uri": "repo://org/repo", "name": "repo", "language": "python"}]
        kg = FakeKGClient(default_rows=rows)
        tool = CommentKGTool(kg_client=kg)
        repo = tool.get_repository("org/repo")
        assert repo == rows[0]
        assert kg.calls and kg.calls[0][1] == {"repo_uri": "repo://org/repo"}

    def test_get_repository_returns_none_when_kg_empty(self):
        tool = CommentKGTool(kg_client=FakeKGClient(default_rows=[]))
        assert tool.get_repository("org/repo") is None

    def test_get_repository_returns_none_on_kg_exception(self):
        class BoomKG:
            def query(self, *a, **k):
                raise RuntimeError("boom")
        tool = CommentKGTool(kg_client=BoomKG())  # type: ignore[arg-type]
        assert tool.get_repository("org/repo") is None

    def test_get_node_by_uri_normalizes_row(self):
        row = {
            "uri": "repo://x/a.py#foo", "name": "foo", "kind": "FUNCTION",
            "file_path": "a.py", "language": "python", "code_snippet": "x",
            "code_hash": "h", "summary_purpose": "P", "summary_feature_domain": "D",
            "summary_complexity_score": 2, "metadata_json": '{"start_line": 5}',
        }
        tool = CommentKGTool(kg_client=FakeKGClient(default_rows=[row]))
        node = tool.get_node_by_uri("repo://x/a.py#foo")
        assert node is not None
        assert node["name"] == "foo"
        assert node["summary"]["purpose"] == "P"
        assert node["metadata"]["start_line"] == 5  # parsed from JSON string

    def test_get_node_by_uri_returns_none_when_not_found(self):
        tool = CommentKGTool(kg_client=FakeKGClient(default_rows=[]))
        assert tool.get_node_by_uri("repo://x/missing") is None

    def test_get_nodes_by_uris_empty_returns_empty_list(self):
        tool = CommentKGTool(kg_client=FakeKGClient())
        assert tool.get_nodes_by_uris("r", []) == []

    def test_get_nodes_by_uris_batch_normalizes(self):
        rows = [
            {"uri": "u1", "name": "a", "kind": "FUNCTION", "language": "python"},
            {"uri": "u2", "name": "b", "kind": "CLASS", "language": "python"},
        ]
        tool = CommentKGTool(kg_client=FakeKGClient(default_rows=rows))
        nodes = tool.get_nodes_by_uris("r", ["u1", "u2"])
        assert len(nodes) == 2
        assert {n["uri"] for n in nodes} == {"u1", "u2"}

    # def test_get_modified_files_passes_repo_prefix(self):
    #     rows = [{"file_path": "src/a.py"}, {"file_path": "src/b.py"}]
    #     kg = FakeKGClient(default_rows=rows)
    #     tool = CommentKGTool(kg_client=kg)
    #     files = tool.get_modified_files("org/repo")
    #     assert files == ["src/a.py", "src/b.py"]
    #     # repo_prefix was passed through
    #     assert kg.calls[0][1]["repo_prefix"] == "repo://org/repo/"

    def test_get_nodes_for_file_sorts_by_start_line(self):
        rows = [
            {"uri": "u2", "metadata_json": '{"start_line": 20}', "language": "python"},
            {"uri": "u1", "metadata_json": '{"start_line": 5}', "language": "python"},
        ]
        tool = CommentKGTool(kg_client=FakeKGClient(default_rows=rows))
        nodes = tool.get_nodes_for_file("r", "a.py")
        assert [n["uri"] for n in nodes] == ["u1", "u2"]  # ascending

    def test_get_file_content_returns_content_string(self):
        rows = [{"content": "print('hi')\n"}]
        tool = CommentKGTool(kg_client=FakeKGClient(default_rows=rows))
        assert tool.get_file_content("r", "a.py") == "print('hi')\n"

    def test_get_file_content_returns_empty_when_missing(self):
        tool = CommentKGTool(kg_client=FakeKGClient(default_rows=[]))
        assert tool.get_file_content("r", "a.py") == ""

    # def test_mock_fallback_path(self):
    #     # No KG client -> uses internal mock data
    #     tool = CommentKGTool(kg_client=None)
    #     files = tool.get_modified_files("r")
    #     assert files == ["src/auth.py"]
    #     nodes = tool.get_nodes_for_file("r", "src/auth.py")
    #     assert nodes and nodes[0]["name"] == "login"
    #     assert tool.get_file_content("r", "src/auth.py").startswith("# auth module")


# ============================================================================
# CommentDecisionEngine
# ============================================================================

class TestCommentDecisionEngine:
    def test_complex_above_threshold_needs_comment(self):
        engine = CommentDecisionEngine()
        node = _node(summary={"purpose": "foo", "complexity_score": 8})
        assert engine.needs_comment(node, _config(complexity_threshold=5)) is True

    def test_name_not_in_purpose_needs_comment(self):
        engine = CommentDecisionEngine()
        node = _node(name="foo", summary={"purpose": "Authenticates the user", "complexity_score": 1})
        assert engine.needs_comment(node, _config(complexity_threshold=5)) is True

    def test_simple_matching_name_skipped(self):
        engine = CommentDecisionEngine()
        node = _node(name="authenticate", summary={"purpose": "authenticate", "complexity_score": 1})
        assert engine.needs_comment(node, _config(complexity_threshold=5)) is False

    def test_filter_and_sort_returns_descending_by_start_line(self):
        engine = CommentDecisionEngine()
        nodes = [
            _node(uri="n1", metadata={"start_line": 10}, summary={"purpose": "complex", "complexity_score": 9}),
            _node(uri="n2", metadata={"start_line": 50}, summary={"purpose": "complex", "complexity_score": 9}),
        ]
        cfg = _config(complexity_threshold=5)
        out = engine.filter_and_sort(nodes, cfg)
        # sorted DESC by start_line -> n2 first
        assert [n["uri"] for n in out] == ["n2", "n1"]


# ============================================================================
# CommentStyleResolver
# ============================================================================

class TestCommentStyleResolver:
    def test_resolve_style_respects_explicit_config(self):
        resolver = CommentStyleResolver()
        node = _node(kind="FUNCTION")
        assert resolver.resolve_style(node, _config(comment_style=CommentStyle.INLINE)) == "inline"

    def test_resolve_style_auto_maps_function_to_docstring(self):
        resolver = CommentStyleResolver()
        node = _node(kind="FUNCTION")
        assert resolver.resolve_style(node, _config(comment_style=CommentStyle.AUTO)) == "docstring"

    def test_resolve_style_auto_falls_back_to_inline_for_unknown_kind(self):
        resolver = CommentStyleResolver()
        node = _node(kind="VARIABLE")
        assert resolver.resolve_style(node, _config(comment_style=CommentStyle.AUTO)) == "inline"

    def test_format_python_docstring_single_line(self):
        resolver = CommentStyleResolver()
        out = resolver.format_comment("Does the thing.", "docstring", "python")
        assert out == '"""Does the thing."""'

    def test_format_python_docstring_multiline(self):
        resolver = CommentStyleResolver()
        out = resolver.format_comment("Line one\nLine two", "docstring", "python")
        assert out.startswith('"""') and out.endswith('"""')
        assert "Line one" in out and "Line two" in out

    def test_format_js_javadoc_block(self):
        resolver = CommentStyleResolver()
        out = resolver.format_comment("First\nSecond", "docstring", "javascript")
        assert out.startswith("/**") and out.endswith(" */")
        assert " * First" in out and " * Second" in out

    def test_format_unknown_language_falls_back_to_python(self):
        resolver = CommentStyleResolver()
        out = resolver.format_comment("Hello", "docstring", "klingon")
        assert out == '"""Hello"""'

    def test_format_inline_line_comment_for_go(self):
        resolver = CommentStyleResolver()
        out = resolver.format_comment("note", "inline", "go")
        # go uses // prefix
        assert out.startswith("//")

    def test_format_applies_indent_to_each_line(self):
        resolver = CommentStyleResolver()
        out = resolver.format_comment("a\nb", "docstring", "python", indent="    ")
        for line in out.split("\n"):
            assert line.startswith("    ")


# ============================================================================
# PatchApplicator
# ============================================================================

class TestPatchApplicator:
    def _patch(self, **overrides) -> CommentPatch:
        base: CommentPatch = {
            "node_uri": "u",
            "file_path": "a.py",
            "insert_at_line": 2,
            "comment_text": '"""hello"""',
            "comment_style": "docstring",
            "replaced_existing": False,
        }
        base.update(overrides)  # type: ignore[arg-type]
        return base

    def test_apply_inline_patch_appends_to_target_line(self):
        pa = PatchApplicator()
        content = "def foo():\n    return 1\n"
        patch = self._patch(insert_at_line=1, comment_text="// note", comment_style="inline")
        out = pa.apply_patch(content, patch)
        lines = out.split("\n")
        assert "def foo():" in lines[0]
        assert lines[0].endswith("  // note")

    def test_apply_inline_strips_existing_trailing_comment(self):
        pa = PatchApplicator()
        content = "x = 1  // old\n"
        patch = self._patch(insert_at_line=1, comment_text="// new", comment_style="inline")
        out = pa.apply_patch(content, patch)
        assert "old" not in out
        assert "// new" in out

    def test_apply_docstring_inserts_before_target(self):
        pa = PatchApplicator()
        content = "import os\n\ndef foo():\n    pass\n"
        patch = self._patch(insert_at_line=3, comment_text='"""docs"""')
        out = pa.apply_patch(content, patch)
        lines = out.split("\n")
        # docstring now appears immediately before def foo (indented to body level)
        foo_idx = next(i for i, l in enumerate(lines) if "def foo" in l)
        assert lines[foo_idx - 1].strip() == '"""docs"""'

    def test_apply_c_javadoc_block_trims_blank_insertion_lines(self):
        pa = PatchApplicator()
        content = "public class A {\n\n    void m() {}\n}\n"
        patch = self._patch(insert_at_line=2, comment_text="/** doc */", comment_style="docstring")
        out = pa.apply_patch(content, patch)
        assert "/** doc */" in out

    def test_apply_patch_clamps_out_of_range_line(self):
        pa = PatchApplicator()
        content = "only line\n"
        # insert_at_line far beyond file length -> clamps, no crash
        patch = self._patch(insert_at_line=999, comment_text='"""x"""')
        out = pa.apply_patch(content, patch)
        assert '"""x"""' in out

    def test_replace_range_swaps_lines(self):
        pa = PatchApplicator()
        content = "a\nb\nc\nd\n"
        out = pa.replace_range(content, start_line=2, end_line=3, new_text="B\nC")
        assert out.split("\n")[:4] == ["a", "B", "C", "d"]

    def test_replace_range_noop_when_start_after_end(self):
        pa = PatchApplicator()
        content = "a\nb\n"
        # start beyond file -> returned unchanged
        out = pa.replace_range(content, start_line=99, end_line=99, new_text="z")
        assert out == content

    def test_apply_patches_applies_multiple_bottom_to_top(self):
        pa = PatchApplicator()
        content = "l1\nl2\nl3\n"
        patches = [
            self._patch(insert_at_line=3, comment_text='# c3', comment_style="inline"),
            self._patch(insert_at_line=1, comment_text='# c1', comment_style="inline"),
        ]
        out = pa.apply_patches(content, patches)
        assert "# c3" in out and "# c1" in out

    def test_scan_existing_inline_on_own_line(self):
        pa = PatchApplicator()
        content = "x = 1  // existing\n"
        found = pa.scan_existing_comment(content, start_line=1, end_line=None,
                                         style="inline", language="python")
        assert found is not None
        assert found["inline"] is True
        assert found["existing_start"] == 1

    def test_scan_existing_returns_none_when_absent(self):
        pa = PatchApplicator()
        content = "x = 1\n"
        found = pa.scan_existing_comment(content, start_line=1, end_line=1,
                                         style="inline", language="python")
        assert found is None

    def test_scan_existing_python_docstring_inside_body(self):
        pa = PatchApplicator()
        content = "def foo():\n    \"\"\"already here\"\"\"\n    return 1\n"
        found = pa.scan_existing_comment(content, start_line=1, end_line=3,
                                         style="docstring", language="python")
        assert found is not None
        assert found["inline"] is False

    def test_scan_existing_javadoc_above_element(self):
        pa = PatchApplicator()
        content = "/**\n * old\n */\npublic void m() {}\n"
        found = pa.scan_existing_comment(content, start_line=4, end_line=4,
                                         style="docstring", language="java")
        assert found is not None
        assert found["existing_start"] == 1


# ============================================================================
# DiffApplicator
# ============================================================================

class TestDiffApplicator:
    def test_apply_simple_addition_diff(self):
        da = DiffApplicator()
        original = "line1\nline2\nline3\n"
        diff = "@@ -1,3 +1,4 @@\n line1\n+inserted\n line2\n line3\n"
        out = da.apply_diff(original, diff)
        assert out is not None
        assert "inserted" in out.split("\n")

    def test_apply_removal_diff(self):
        da = DiffApplicator()
        original = "a\nb\nc\n"
        diff = "@@ -1,3 +1,2 @@\n a\n-b\n c\n"
        out = da.apply_diff(original, diff)
        assert out is not None
        assert "b" not in out.split("\n")

    def test_apply_diff_returns_none_for_empty(self):
        da = DiffApplicator()
        assert da.apply_diff("x\n", "") is None
        assert da.apply_diff("x\n", "   \n") is None

    def test_apply_diff_strips_markdown_fences(self):
        da = DiffApplicator()
        original = "a\nb\n"
        diff = "```diff\n@@ -1,1 +1,2 @@\n a\n+new\n```\n"
        out = da.apply_diff(original, diff)
        assert out is not None and "new" in out

    def test_apply_diff_no_hunks_returns_none(self):
        da = DiffApplicator()
        out = da.apply_diff("a\n", "just prose, no hunks here")
        assert out is None

    def test_apply_diff_preserves_no_trailing_newline(self):
        da = DiffApplicator()
        original = "a\nb"  # no trailing newline
        diff = "@@ -1,2 +1,3 @@\n a\n b\n+c\n"
        out = da.apply_diff(original, diff)
        assert out is not None
        assert out.endswith("c")  # trailing newline not re-added


# ============================================================================
# Factory
# ============================================================================

class TestCreateCommentTools:
    def test_factory_returns_all_tool_instances(self):
        tools = create_comment_tools(kg_client=None)
        assert isinstance(tools["kg_tool"], CommentKGTool)
        assert isinstance(tools["decision_engine"], CommentDecisionEngine)
        assert isinstance(tools["style_resolver"], CommentStyleResolver)
        assert isinstance(tools["patch_applicator"], PatchApplicator)
        assert isinstance(tools["diff_applicator"], DiffApplicator)

    def test_factory_wires_kg_client_into_kg_tool(self):
        kg = FakeKGClient(default_rows=[{"uri": "r"}])
        tools = create_comment_tools(kg_client=kg)  # type: ignore[arg-type]
        assert tools["kg_tool"].kg_client is kg
