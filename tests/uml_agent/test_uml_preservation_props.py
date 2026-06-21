"""Preservation property tests — UML Diagram Context Contamination Fix

Task 2 / 3.9 — These tests assert that valid context chunks are rendered
identically before and after the fix, and that classDiagram still gets
ELK frontmatter.

These tests PASS on both unfixed and fixed code (baseline preservation).

Validates: Requirements 3.1, 3.2, 3.3, 3.5, 3.6, 3.7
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
    _build_context_data_block,
)
from app.agents.DocSynthesizer.tool_utils import build_context_digest
from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType


_VALID_CHUNKS = [
    {
        "source": "relational",
        "query": "class_relationships",
        "data": '[{"from": "UserService", "to": "UserRepo"}]',
    },
    {
        "source": "relational",
        "query": "file_summaries",
        "data": '[{"file": "app.py", "summary": "entry point"}]',
    },
    {
        "source": "get_repository_overview",
        "query": "get_repository_overview(repo_id)",
        "data": '{"name": "my-repo", "description": "demo"}',
    },
]


class TestValidChunkPreservation:
    """Valid (non-empty, non-error) chunks must still appear in rendered output."""

    def test_valid_chunks_present_in_block(self):
        result = _build_context_data_block(_VALID_CHUNKS)
        # Data values must still be present
        assert "UserService" in result
        assert "app.py" in result
        assert "my-repo" in result

    def test_valid_chunk_count_in_block(self):
        """All three valid chunks should produce exactly 3 numbered sections."""
        result = _build_context_data_block(_VALID_CHUNKS)
        assert "Context #1" in result
        assert "Context #2" in result
        assert "Context #3" in result
        assert "Context #4" not in result

    def test_mixed_valid_and_empty_preserves_valid(self):
        chunks = [
            {"source": "relational", "query": "batch:empty", "data": "[]"},
            *_VALID_CHUNKS,
            {"source": "relational", "query": "type_specific:err", "data": '{"error": "x"}'},
        ]
        result = _build_context_data_block(chunks)
        assert "UserService" in result
        assert "app.py" in result

    def test_digest_includes_valid_chunks(self):
        result = build_context_digest(_VALID_CHUNKS)
        assert "class_relationships" in result
        assert "file_summaries" in result

    def test_digest_length_with_mixed_input(self):
        """Adding empty/error chunks to a valid list must not lengthen the digest."""
        result_valid = build_context_digest(_VALID_CHUNKS)
        mixed = [
            {"source": "relational", "query": "batch:empty", "data": "[]"},
            *_VALID_CHUNKS,
            {"source": "relational", "query": "type_specific:err", "data": '{"error": "x"}'},
        ]
        result_mixed = build_context_digest(mixed)
        assert len(result_mixed) <= len(result_valid) + 5  # +5 tolerance for numbering offset


class TestClassDiagramFrontmatterPreservation:
    """classDiagram must still receive ELK frontmatter after the fix (Req 3.7)."""

    @pytest.mark.asyncio
    async def test_class_diagram_still_gets_elk_frontmatter(self):
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import collect_result_node

        state = {
            "repository_id": "repo://test",
            "diagram_key": "class_diagram",
            "spec": {
                "type": DiagramType.CLASS,
                "title": "Preservation Test",
                "scope": "whole repository",
            },
            "full_context": [],
            "diagram_content": "classDiagram\n  class Foo\n  class Bar\n  Foo --> Bar",
            "render_fix_attempts": 0,
            "render_error": None,
            "render_error_history": [],
            "result_key": "",
            "result_content": "",
            "result_error": None,
            "context_insufficient": False,
        }
        with patch(
            "app.agents.DocSynthesizer.langmem_manager.record_episodic_memory",
            new=AsyncMock(return_value=None),
        ):
            result = await collect_result_node(state, {"configurable": {"store": None}})

        content = result["result_content"]
        assert content.startswith("---\nconfig:\n  layout: elk\n---\n"), (
            f"classDiagram preservation failed — ELK frontmatter missing. "
            f"Got: {repr(content[:80])}"
        )
        assert "classDiagram" in content
        assert "Foo" in content


class TestFrontmatterCheckerPreservation:
    """Structural checker must still strip frontmatter before type detection (Req 3.10)."""

    def test_checker_strips_frontmatter_for_type_detection(self):
        from app.agents.DocSynthesizer.UMLDiagramAgent.checker import (
            _infer_diagram_type,
            check_structural,
        )

        diagram_with_fm = (
            "---\nconfig:\n  layout: elk\n---\n"
            "classDiagram\n  class Foo\n  class Bar\n  Foo --> Bar"
        )
        # _infer_diagram_type must see "class" despite the frontmatter
        dtype = _infer_diagram_type(diagram_with_fm)
        assert dtype == "class", (
            f"_infer_diagram_type failed to strip frontmatter — got {dtype!r}"
        )

        # check_structural must also produce no false-positive errors
        ok, err = check_structural(diagram_with_fm, "class")
        # A simple valid class diagram should pass
        assert ok, f"check_structural raised false errors with frontmatter: {err}"
