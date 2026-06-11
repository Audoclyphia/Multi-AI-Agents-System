"""Unit tests for UML bugfix helper functions and changed behaviours.

Task 3.6 — validates Requirements 2.1, 2.2, 2.3, 2.4, 2.5, 2.6
"""

import json
import os
import sys
from unittest.mock import AsyncMock, patch

import pytest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

pytestmark = pytest.mark.unit

from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
    _humanize_chunk_label,
    _build_context_data_block,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import _label_to_heading
from app.agents.DocSynthesizer.tool_utils import build_context_digest, is_empty_or_error_chunk_data
from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType


# ---------------------------------------------------------------------------
# _humanize_chunk_label
# ---------------------------------------------------------------------------

class TestHumanizeChunkLabel:
    """Validates Requirement 2.1 — human-readable headings replace raw query labels."""

    @pytest.mark.parametrize("source,query,expected", [
        # Exact source matches
        ("get_repository_overview", "get_repository_overview(repo_id)", "Repository Overview"),
        ("get_cluster_summaries", "get_cluster_summaries(repo_id)", "Cluster Summaries"),
        # type_specific prefix
        ("relational", "type_specific:architecture_components", "Architecture Components"),
        ("relational", "type_specific:file_summaries", "File Summaries"),
        ("relational", "type_specific:class_relationships", "Class Relationships"),
        ("relational", "type_specific:sequence_calls", "Sequence Calls"),
        # batch prefix
        ("relational", "batch:added_nodes", "Batch: Added Nodes"),
        ("relational", "batch:changed_files_detail", "Batch: Changed Files Detail"),
        # delta prefix
        ("relational", "delta:changed_node_neighborhood", "Delta: Changed Node Neighborhood"),
        # generic fallback — source in title case
        ("explore_node_neighbourhood", "explore_node_neighbourhood(main.py)", "Explore Node Neighbourhood"),
        ("cypher_query", "cypher_query({...})", "Cypher Query"),
    ])
    def test_known_patterns(self, source, query, expected):
        result = _humanize_chunk_label(source, query)
        assert result == expected, (
            f"_humanize_chunk_label({source!r}, {query!r}) = {result!r}, expected {expected!r}"
        )

    def test_no_raw_tool_call_syntax_in_result(self):
        """The output must never contain 'type_specific:', 'batch:', 'delta:', 'get_', etc."""
        bad_inputs = [
            ("relational", "type_specific:architecture_components"),
            ("relational", "batch:added_nodes"),
            ("relational", "delta:changed_node_neighborhood"),
            ("get_repository_overview", "get_repository_overview(repo_id)"),
        ]
        for source, query in bad_inputs:
            result = _humanize_chunk_label(source, query)
            assert "type_specific:" not in result
            assert "batch:" not in result
            assert "delta:" not in result
            assert "get_" not in result.lower() or "get" not in result


# ---------------------------------------------------------------------------
# _label_to_heading
# ---------------------------------------------------------------------------

class TestLabelToHeading:
    """Validates Requirement 2.4 — type_retrieval_node uses human-readable labels."""

    @pytest.mark.parametrize("label,expected", [
        ("architecture_components", "Architecture Components"),
        ("file_summaries", "File Summaries"),
        ("class_relationships", "Class Relationships"),
        ("sequence_calls", "Sequence Calls"),
        ("api_endpoints", "Api Endpoints"),
        ("module_hierarchy", "Module Hierarchy"),
    ])
    def test_known_labels(self, label, expected):
        assert _label_to_heading(label) == expected


# ---------------------------------------------------------------------------
# _is_empty_or_error_data
# ---------------------------------------------------------------------------

class TestIsEmptyOrErrorData:
    def test_empty_list(self):
        assert is_empty_or_error_chunk_data([]) is True

    def test_non_empty_list(self):
        assert is_empty_or_error_chunk_data([{"name": "X"}]) is False

    def test_empty_dict(self):
        assert is_empty_or_error_chunk_data({}) is True

    def test_error_only_dict(self):
        assert is_empty_or_error_chunk_data({"error": "timeout"}) is True

    def test_dict_with_error_and_other_keys(self):
        # any dict with "error" key is filtered, regardless of other keys
        assert is_empty_or_error_chunk_data({"error": "x", "rows": []}) is True

    def test_non_empty_dict(self):
        assert is_empty_or_error_chunk_data({"rows": [{"a": 1}]}) is False

    def test_non_collection_returns_false(self):
        assert is_empty_or_error_chunk_data("some string") is False
        assert is_empty_or_error_chunk_data(42) is False


# ---------------------------------------------------------------------------
# _build_context_data_block
# ---------------------------------------------------------------------------

class TestBuildContextDataBlock:
    """Validates Requirements 2.1, 2.2, 3.1."""

    def test_empty_input_returns_placeholder(self):
        assert _build_context_data_block([]) == "(No additional context data available.)"

    def test_all_empty_chunks_returns_placeholder(self):
        chunks = [
            {"source": "relational", "query": "batch:added_nodes", "data": "[]"},
            {"source": "relational", "query": "type_specific:foo", "data": "{}"},
        ]
        result = _build_context_data_block(chunks)
        assert result == "(No additional context data available.)"

    def test_empty_list_chunk_skipped(self):
        chunks = [{"source": "relational", "query": "batch:added_nodes", "data": "[]"}]
        result = _build_context_data_block(chunks)
        assert "batch:added_nodes" not in result
        assert result == "(No additional context data available.)"

    def test_empty_dict_chunk_skipped(self):
        chunks = [{"source": "relational", "query": "type_specific:foo", "data": "{}"}]
        result = _build_context_data_block(chunks)
        assert "type_specific:foo" not in result
        assert result == "(No additional context data available.)"

    def test_error_dict_chunk_skipped(self):
        chunks = [{"source": "relational", "query": "batch:x", "data": '{"error": "timeout"}'}]
        result = _build_context_data_block(chunks)
        assert "batch:x" not in result
        assert result == "(No additional context data available.)"

    def test_valid_chunk_included(self):
        chunks = [
            {
                "source": "relational",
                "query": "type_specific:architecture_components",
                "data": '[{"name": "UserService"}]',
            }
        ]
        result = _build_context_data_block(chunks)
        # Raw label must NOT appear
        assert "type_specific:architecture_components" not in result
        # Human-readable heading must appear
        assert "Architecture Components" in result
        # The actual data must appear
        assert "UserService" in result

    def test_raw_query_label_never_in_output(self):
        """No internal tool-call syntax should ever leak into the rendered block."""
        chunks = [
            {"source": "relational", "query": "type_specific:class_relationships",
             "data": '[{"from": "A", "to": "B"}]'},
            {"source": "get_repository_overview", "query": "get_repository_overview(repo_id)",
             "data": '{"name": "my-repo"}'},
        ]
        result = _build_context_data_block(chunks)
        assert "type_specific:" not in result
        assert "get_repository_overview(repo_id)" not in result

    def test_mixed_valid_and_empty_chunks(self):
        chunks = [
            {"source": "relational", "query": "batch:empty", "data": "[]"},
            {"source": "relational", "query": "type_specific:file_summaries",
             "data": '[{"file": "main.py"}]'},
            {"source": "relational", "query": "type_specific:empty", "data": "{}"},
        ]
        result = _build_context_data_block(chunks)
        # Only the valid chunk should appear
        assert "File Summaries" in result
        assert "main.py" in result
        assert "batch:empty" not in result
        assert "type_specific:empty" not in result

    def test_valid_chunk_index_starts_at_1(self):
        """After skipping empty chunks, the displayed index must start at 1."""
        chunks = [
            {"source": "relational", "query": "batch:skip", "data": "[]"},
            {"source": "relational", "query": "type_specific:file_summaries",
             "data": '[{"file": "app.py"}]'},
        ]
        result = _build_context_data_block(chunks)
        assert "Context #1" in result
        assert "Context #0" not in result


# ---------------------------------------------------------------------------
# build_context_digest
# ---------------------------------------------------------------------------

class TestBuildContextDigest:
    """Validates Requirement 2.3 — empty/error chunks filtered from digest."""

    def test_empty_input(self):
        assert build_context_digest([]) == "(No context collected yet.)"

    def test_all_empty_error_chunks_filtered(self):
        chunks = [
            {"source": "relational", "query": "type_specific:class_relationships", "data": "{}"},
            {"source": "relational", "query": "batch:added_nodes", "data": "[]"},
            {"source": "relational", "query": "batch:error", "data": '{"error": "fail"}'},
        ]
        result = build_context_digest(chunks)
        # No raw query labels should appear
        assert "type_specific:class_relationships" not in result
        assert "batch:added_nodes" not in result
        assert "batch:error" not in result

    def test_valid_chunk_appears_in_digest(self):
        chunks = [
            {"source": "relational", "query": "class_relationships",
             "data": '[{"from": "A", "to": "B"}]'},
        ]
        result = build_context_digest(chunks)
        assert "class_relationships" in result
        assert "records" in result

    def test_mixed_valid_and_empty_chunks(self):
        chunks = [
            {"source": "relational", "query": "batch:empty", "data": "[]"},
            {"source": "relational", "query": "valid_query",
             "data": '[{"name": "Service"}]'},
            {"source": "relational", "query": "type_specific:error",
             "data": '{"error": "not found"}'},
        ]
        result = build_context_digest(chunks)
        # Only the valid chunk should appear
        assert "valid_query" in result
        assert "batch:empty" not in result
        assert "type_specific:error" not in result

    def test_digest_shorter_after_filtering(self):
        """Filtered digest must be ≤ length of unfiltered (filtering only shrinks)."""
        all_valid = [
            {"source": "s", "query": "q1", "data": '[{"a": 1}]'},
            {"source": "s", "query": "q2", "data": '[{"b": 2}]'},
        ]
        mixed = [
            {"source": "s", "query": "q1", "data": '[{"a": 1}]'},
            {"source": "s", "query": "q_empty", "data": "[]"},
            {"source": "s", "query": "q2", "data": '[{"b": 2}]'},
        ]
        result_valid = build_context_digest(all_valid)
        result_mixed = build_context_digest(mixed)
        assert len(result_mixed) <= len(result_valid)


# ---------------------------------------------------------------------------
# collect_result_node — ELK frontmatter gating
# ---------------------------------------------------------------------------

class TestCollectResultNodeELKFrontmatter:
    """Validates Requirements 2.5, 2.6, 3.7."""

    def _make_state(self, diagram_type: DiagramType, content: str) -> dict:
        return {
            "repository_id": "repo://test",
            "diagram_key": f"{diagram_type.value}_diagram",
            "spec": {
                "type": diagram_type,
                "title": "Test",
                "scope": "whole repository",
            },
            "full_context": [],
            "diagram_content": content,
            "render_fix_attempts": 0,
            "render_error": None,
            "render_error_history": [],
            "result_key": "",
            "result_content": "",
            "result_error": None,
            "context_insufficient": False,
        }

    @pytest.mark.asyncio
    async def test_class_diagram_gets_elk_frontmatter(self):
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import collect_result_node

        state = self._make_state(DiagramType.CLASS, "classDiagram\n  class Foo")
        with patch(
            "app.agents.DocSynthesizer.langmem_manager.record_episodic_memory",
            new=AsyncMock(return_value=None),
        ):
            result = await collect_result_node(state, {"configurable": {"store": None}})

        content = result["result_content"]
        assert content.startswith("---\nconfig:\n  layout: elk\n---\n"), (
            f"classDiagram should have ELK frontmatter. Got: {repr(content[:80])}"
        )

    @pytest.mark.asyncio
    async def test_sequence_diagram_no_elk_frontmatter(self):
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import collect_result_node

        state = self._make_state(DiagramType.SEQUENCE, "sequenceDiagram\nAlice->>Bob: Hi")
        with patch(
            "app.agents.DocSynthesizer.langmem_manager.record_episodic_memory",
            new=AsyncMock(return_value=None),
        ):
            result = await collect_result_node(state, {"configurable": {"store": None}})

        content = result["result_content"]
        assert not content.startswith("---"), (
            f"sequenceDiagram must NOT have ELK frontmatter. Got: {repr(content[:80])}"
        )

    @pytest.mark.asyncio
    async def test_architecture_diagram_no_elk_frontmatter(self):
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import collect_result_node

        state = self._make_state(DiagramType.ARCHITECTURE, "flowchart TB\n  A-->B")
        with patch(
            "app.agents.DocSynthesizer.langmem_manager.record_episodic_memory",
            new=AsyncMock(return_value=None),
        ):
            result = await collect_result_node(state, {"configurable": {"store": None}})

        content = result["result_content"]
        assert not content.startswith("---"), (
            f"architecture diagram must NOT have ELK frontmatter. Got: {repr(content[:80])}"
        )

    @pytest.mark.asyncio
    async def test_class_diagram_already_has_frontmatter_not_duplicated(self):
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import collect_result_node

        existing_fm = "---\nconfig:\n  layout: elk\n---\nclassDiagram\n  class X"
        state = self._make_state(DiagramType.CLASS, existing_fm)
        with patch(
            "app.agents.DocSynthesizer.langmem_manager.record_episodic_memory",
            new=AsyncMock(return_value=None),
        ):
            result = await collect_result_node(state, {"configurable": {"store": None}})

        content = result["result_content"]
        # Should not double-prepend
        assert content.count("---\nconfig:\n  layout: elk\n---\n") == 1
