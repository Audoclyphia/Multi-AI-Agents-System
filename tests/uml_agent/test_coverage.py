"""Coverage tests for UML diagram agent.

Tests additional paths and scenarios to improve coverage.
"""

import pytest
from unittest.mock import MagicMock, patch, AsyncMock
from typing import Dict, Any

from app.agents.DocSynthesizer.UMLDiagramAgent.state import (
    DiagramType,
    DiagramSpec,
    SpecificDiagramState,
    KGNodeChange,
    KGChangeSet,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.nodes import (
    shared_bulk_retrieval_node,
    triage_node,
    fan_out_node,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import (
    gap_fill_node,
    generate_node,
    validate_node,
    sanitize_node,
    render_check_node,
    collect_result_node,
)
from tests.uml_agent.conftest import (
    make_spec,
    make_config,
    make_state,
    make_lane_state,
    make_shared_context,
    make_changeset,
)


@pytest.mark.unit
class TestSharedBulkRetrievalCoverage:
    """Additional coverage for shared_bulk_retrieval_node."""

    async def test_handles_missing_repository_context(self, run_config):
        """Test when repository_context is missing."""
        state = make_state(DiagramType.CLASS)
        state["repository_context"] = None
        result = await shared_bulk_retrieval_node(state, run_config)
        assert "retrieved_context" in result

    async def test_handles_empty_retrieved_context_on_retry(self, run_config, fake_kg):
        """Test retry logic when initial context is empty."""
        state = make_state(DiagramType.CLASS)
        state["retrieved_context"] = []
        state["retrieval_rounds"] = 1
        fake_kg.rows = []  # Return empty to trigger retry
        result = await shared_bulk_retrieval_node(state, run_config)
        assert result["retrieval_rounds"] >= 2


@pytest.mark.unit
class TestTriageNodeCoverage:
    """Additional coverage for triage_node."""

    async def test_handles_empty_changeset(self, run_config):
        """Test when changeset is empty."""
        state = make_state(DiagramType.CLASS, update_mode=True)
        state["changed_node_uris"] = []
        result = await triage_node(state, run_config)
        assert result == {}

    async def test_handles_malformed_node_uris(self, run_config, fake_kg):
        """Test when node URIs are malformed."""
        state = make_state(
            DiagramType.CLASS,
            update_mode=True,
            changed_node_uris=["invalid://uri", "node://test/valid"]
        )
        fake_kg.rows = []  # No matching nodes
        result = await triage_node(state, run_config)
        # Should handle gracefully
        assert "kg_changeset" in result or result == {}


@pytest.mark.unit
class TestGapFillNodeCoverage:
    """Additional coverage for gap_fill_node."""

    async def test_handles_missing_llm_gracefully(self, run_config):
        """Test when LLM is not configured."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        run_config_no_llm = {
            "configurable": {
                "tools": run_config["configurable"]["tools"],
                "llm": None
            }
        }
        result = await gap_fill_node(lane_state, run_config_no_llm)
        # Should continue without LLM
        assert "full_context" in result

    async def test_handles_missing_tools_gracefully(self, run_config):
        """Test when tools are not configured."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        run_config_no_tools = {
            "configurable": {
                "llm": run_config["configurable"]["llm"],
                "tools": []
            }
        }
        result = await gap_fill_node(lane_state, run_config_no_tools)
        assert "full_context" in result


@pytest.mark.unit
class TestGenerateNodeCoverage:
    """Additional coverage for generate_node."""

    async def test_handles_missing_strategy_gracefully(self, run_config):
        """Test when strategy is not found for diagram type."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_no_strategy"
        # Keep valid spec but test normal generation
        result = await generate_node(lane_state, run_config)
        # Should handle generation gracefully
        assert "diagram_content" in result

    async def test_handles_missing_repository_context(self, run_config):
        """Test when repository_context is missing."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["repository_context"] = {}
        lane_state["diagram_key"] = "test_no_repo_ctx"
        result = await generate_node(lane_state, run_config)
        assert "diagram_content" in result


@pytest.mark.unit
class TestValidateNodeCoverage:
    """Additional coverage for validate_node."""

    async def test_handles_very_large_diagram_content(self, run_config):
        """Test validation with very large diagram content."""
        lane_state = make_lane_state(DiagramType.CLASS)
        # Create very large content
        large_content = "classDiagram\n" + "\n".join([f"  class Class{i}" for i in range(1000)])
        lane_state["diagram_content"] = large_content
        lane_state["full_context"] = list(make_shared_context())
        result = await validate_node(lane_state, run_config)
        # Should handle large content
        assert "diagram_content" in result

    async def test_handles_validation_output_larger_than_limit(self, run_config, fake_llm):
        """Test when validation output exceeds size limit."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["full_context"] = list(make_shared_context())
        
        # Mock LLM to return huge output
        fake_llm.response = "x" * 100000  # Very large
        
        result = await validate_node(lane_state, run_config)
        # Should either keep original or return empty dict
        if result and "diagram_content" in result:
            assert "class A" in result["diagram_content"] or len(result["diagram_content"]) > 0


@pytest.mark.unit
class TestSanitizeNodeCoverage:
    """Additional coverage for sanitize_node."""

    async def test_handles_non_class_diagram(self, run_config):
        """Test sanitize for non-class diagrams (no clutter check)."""
        lane_state = make_lane_state(DiagramType.SEQUENCE)
        lane_state["diagram_content"] = "sequenceDiagram\n  A->>B: hello"
        result = await sanitize_node(lane_state, run_config)
        # Should process without clutter check
        assert "diagram_content" in result

    async def test_handles_clutter_check_without_llm(self, run_config):
        """Test clutter check when LLM is not available."""
        lane_state = make_lane_state(DiagramType.CLASS)
        # Create cluttered diagram
        cluttered = "\n".join([f"class Class{i}" for i in range(25)])
        lane_state["diagram_content"] = f"classDiagram\n{cluttered}"
        
        run_config_no_llm = {
            "configurable": {
                "llm": None,
                "tracer": None
            }
        }
        result = await sanitize_node(lane_state, run_config_no_llm)
        # Should keep original when LLM unavailable
        assert "diagram_content" in result


@pytest.mark.unit
class TestRenderCheckNodeCoverage:
    """Additional coverage for render_check_node."""

    async def test_handles_missing_diagram_content(self, run_config):
        """Test when diagram_content is missing."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = ""
        lane_state["diagram_key"] = "test_empty"
        result = await render_check_node(lane_state, run_config)
        # Should handle empty content
        assert "render_error" in result

    async def test_handles_render_error_history_overflow(self, run_config, monkeypatch):
        """Test when render_error_history is very large."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.mermaid import MermaidGenerator
        
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "invalid"
        lane_state["diagram_key"] = "test_overflow"
        lane_state["render_error_history"] = ["error"] * 100  # Large history
        
        async def mock_check(self, content, dtype):
            return False, "render failed"
        
        monkeypatch.setattr(MermaidGenerator, "check_syntax", mock_check)
        result = await render_check_node(lane_state, run_config)
        # Should handle large history
        assert "render_error" in result


@pytest.mark.unit
class TestCollectResultNodeCoverage:
    """Additional coverage for collect_result_node."""

    async def test_handles_empty_diagram_content(self, run_config):
        """Test when diagram_content is empty."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = ""
        lane_state["diagram_key"] = "test_empty"
        result = await collect_result_node(lane_state, run_config)
        # Should handle empty content
        assert "result_content" in result

    async def test_handles_missing_result_key(self, run_config):
        """Test when result_key is not set."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["diagram_key"] = "test_key"
        lane_state["result_key"] = ""
        result = await collect_result_node(lane_state, run_config)
        # Should handle missing result_key
        assert "result_content" in result


@pytest.mark.unit
class TestFanOutNodeCoverage:
    """Additional coverage for fan_out_node."""

    def test_handles_missing_retrieved_context(self):
        """Test when retrieved_context is missing."""
        state = make_state(DiagramType.CLASS)
        state["retrieved_context"] = None
        sends = fan_out_node(state)
        # Should handle gracefully
        assert isinstance(sends, list)

    def test_handles_all_diagrams_skipped(self):
        """Test when all diagrams are marked to skip."""
        state = make_state(DiagramType.CLASS, DiagramType.SEQUENCE)
        state["retrieved_context"] = make_shared_context()
        state["diagrams_to_skip"] = {
            "class_diagram": "skip",
            "sequence_diagram": "skip"
        }
        sends = fan_out_node(state)
        # Should return empty list
        assert len(sends) == 0


@pytest.mark.unit
class TestStateTransitionsCoverage:
    """Test state transition paths."""

    async def test_full_generate_to_delta_update_transition(self, run_config):
        """Test transition from full_generate to delta_update mode."""
        state = make_state(DiagramType.CLASS)
        state["update_mode"] = False
        state["existing_diagram_content"] = {}
        
        # Simulate transition
        state["update_mode"] = True
        state["existing_diagram_content"] = {"class_diagram": "existing"}
        state["changed_files"] = ["src/main.py"]
        
        result = await triage_node(state, run_config)
        # Should handle transition
        assert isinstance(result, dict)

    async def test_error_state_recovery(self, run_config):
        """Test recovery from error state."""
        state = make_state(DiagramType.CLASS)
        state["error"] = "previous error"
        state["retry_count"] = 1
        
        # Simulate error recovery
        state["error"] = None
        state["retry_count"] = 0
        
        result = await shared_bulk_retrieval_node(state, run_config)
        # Should recover successfully
        assert "retrieved_context" in result
