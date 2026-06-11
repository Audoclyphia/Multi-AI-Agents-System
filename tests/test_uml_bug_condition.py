"""Bug Condition Exploration Tests — UML Diagram Context Contamination Fix

Task 1: Write bug condition exploration test (bugfix spec)

These tests assert the CORRECT (fixed) behavior.
They are run on UNFIXED code, so they are EXPECTED TO FAIL.
Failure confirms the bugs exist. They will pass once the fix is implemented.

Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5, 1.6
"""

import json
import sys
import os
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

# ---------------------------------------------------------------------------
# Ensure project root is on sys.path
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

pytestmark = pytest.mark.unit

from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
    _build_context_data_block,
)
from app.agents.DocSynthesizer.tool_utils import build_context_digest
from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType


# ---------------------------------------------------------------------------
# Case 1: type_specific query label must NOT appear verbatim in rendered output
# ---------------------------------------------------------------------------

class TestCase1TypeSpecificLabelContamination:
    """Bug 1.1 / 1.2 — raw type_specific: query labels pollute the LLM prompt.

    _build_context_data_block should replace the internal query label
    'type_specific:architecture_components' with a human-readable heading.
    On unfixed code this FAILS because the label is emitted verbatim.

    Validates: Requirements 1.1, 1.2
    """

    def test_type_specific_label_not_in_output(self):
        """The string 'type_specific:architecture_components' must NOT appear
        in the rendered context block.

        Expected outcome on unfixed code: FAIL
        (The label appears verbatim as ``Query: `type_specific:architecture_components` ``).
        """
        chunks = [
            {
                "source": "relational",
                "query": "type_specific:architecture_components",
                "data": '[{"name": "UserService"}]',
            }
        ]
        result = _build_context_data_block(chunks)

        # Assert the raw internal query label does NOT appear in the output
        assert "type_specific:architecture_components" not in result, (
            f"BUG CONFIRMED: raw tool-call query label 'type_specific:architecture_components' "
            f"appears verbatim in the rendered context block.\n"
            f"Actual output:\n{result}"
        )


# ---------------------------------------------------------------------------
# Case 2: Empty data chunk must NOT be rendered at all
# ---------------------------------------------------------------------------

class TestCase2EmptyChunkFiltering:
    """Bug 1.3 — empty data chunks still render, leaking tool-call labels.

    When a chunk's data field is an empty list '[]', the chunk should be
    completely skipped. On unfixed code this FAILS because an empty block
    is still rendered with the 'batch:added_nodes' header.

    Validates: Requirement 1.3
    """

    def test_empty_data_chunk_not_rendered(self):
        """No section should be rendered for a chunk with empty list data.

        Expected outcome on unfixed code: FAIL
        (An empty block still appears with a 'Query: `batch:added_nodes`' header).
        """
        chunks = [
            {
                "source": "relational",
                "query": "batch:added_nodes",
                "data": "[]",
            }
        ]
        result = _build_context_data_block(chunks)

        # When all chunks are empty/error, the function should return the
        # no-context placeholder string (not a block with the query label).
        assert "batch:added_nodes" not in result, (
            f"BUG CONFIRMED: empty data chunk still rendered with query label "
            f"'batch:added_nodes'.\n"
            f"Actual output:\n{result}"
        )

        # The output should be the empty-context placeholder, not a real block
        assert result.strip() == "(No additional context data available.)", (
            f"BUG CONFIRMED: expected empty-context placeholder but got a rendered block.\n"
            f"Actual output:\n{result}"
        )


# ---------------------------------------------------------------------------
# Case 3: build_context_digest must NOT expose raw type_specific labels
# ---------------------------------------------------------------------------

class TestCase3DigestContamination:
    """Bug 1.4 — build_context_digest exposes raw query labels even for empty/error data.

    When build_context_digest processes a chunk whose data is an empty dict '{}',
    it must NOT include the raw 'type_specific:class_relationships' label in the
    output. On unfixed code this FAILS because the label is emitted directly.

    Validates: Requirement 1.4
    """

    def test_empty_dict_chunk_not_in_digest(self):
        """The string 'type_specific:class_relationships' must NOT appear in
        the digest output when the chunk data is an empty dict.

        Expected outcome on unfixed code: FAIL
        (The label appears as: '1. [relational] type_specific:class_relationships → dict with keys: ...'
        or '1. [relational] type_specific:class_relationships → 0 records' depending on parse).
        """
        chunks = [
            {
                "source": "relational",
                "query": "type_specific:class_relationships",
                "data": "{}",
            }
        ]
        result = build_context_digest(chunks)

        assert "type_specific:class_relationships" not in result, (
            f"BUG CONFIRMED: raw tool-call query label 'type_specific:class_relationships' "
            f"appears in the context digest for an empty-dict chunk.\n"
            f"Actual digest output:\n{result}"
        )


# ---------------------------------------------------------------------------
# Case 4: ELK frontmatter must NOT be prepended to sequence diagrams
# ---------------------------------------------------------------------------

class TestCase4ELKFrontmatterSequence:
    """Bug 1.5 / 1.6 — ELK frontmatter unconditionally prepended to all diagram types.

    collect_result_node prepends ELK frontmatter to every MermaidGenerator diagram
    regardless of type. For sequenceDiagram this causes a Mermaid parse error.
    On unfixed code this FAILS because the '---' header is prepended.

    Validates: Requirements 1.5, 1.6
    """

    @pytest.mark.asyncio
    async def test_sequence_diagram_no_elk_frontmatter(self):
        """collect_result_node must NOT prepend ELK frontmatter to a sequenceDiagram.

        Expected outcome on unfixed code: FAIL
        (The diagram_content is prefixed with '---\\nconfig:\\n  layout: elk\\n---\\n').
        """
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import (
            collect_result_node,
        )

        sequence_content = "sequenceDiagram\nAlice->>Bob: Hello"

        # Build a minimal SpecificDiagramState for a SEQUENCE diagram
        state = {
            "repository_id": "repo://test/project",
            "diagram_key": "sequence_diagram",
            "spec": {
                "type": DiagramType.SEQUENCE,
                "title": "Test Sequence Diagram",
                "scope": "whole repository",
            },
            "full_context": [],
            "diagram_content": sequence_content,
            "render_fix_attempts": 0,
            "render_error": None,
            "render_error_history": [],
            "result_key": "",
            "result_content": "",
            "result_error": None,
            "context_insufficient": False,
        }

        # Mock langmem_manager.record_episodic_memory to avoid needing a real store
        with patch(
            "app.agents.DocSynthesizer.langmem_manager.record_episodic_memory",
            new=AsyncMock(return_value=None),
        ):
            # Run with a minimal config (no real store needed)
            config = {"configurable": {"store": None}}
            result = await collect_result_node(state, config)

        result_content = result.get("result_content", "")

        assert not result_content.startswith("---"), (
            f"BUG CONFIRMED: ELK frontmatter was prepended to a sequenceDiagram.\n"
            f"result_content starts with: {repr(result_content[:80])}\n"
            f"Full result_content:\n{result_content}"
        )
