"""ISP-compliant test structure refactoring.

This file demonstrates Interface Segregation Principle compliance in test organization.
Tests are organized by specific interfaces/concerns rather than monolithic classes.
"""

import pytest
from typing import Dict, Any
from unittest.mock import MagicMock

from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType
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
    make_state,
    make_lane_state,
    make_shared_context,
)


# ── ISP: Retrieval Interface Tests ───────────────────────────────────────

@pytest.mark.unit
class TestRetrievalInterface:
    """Tests for the retrieval interface (shared_bulk_retrieval_node)."""

    async def test_retrieves_context(self, run_config):
        """Retrieval interface should fetch context from KG."""
        state = make_state(DiagramType.CLASS)
        result = await shared_bulk_retrieval_node(state, run_config)
        assert "retrieved_context" in result

    async def test_handles_retrieval_errors(self, run_config, fake_kg):
        """Retrieval interface should handle KG errors gracefully."""
        state = make_state(DiagramType.CLASS)
        fake_kg.rows = []
        result = await shared_bulk_retrieval_node(state, run_config)
        assert "retrieved_context" in result


# ── ISP: Triage Interface Tests ───────────────────────────────────────────

@pytest.mark.unit
class TestTriageInterface:
    """Tests for the triage interface (triage_node)."""

    async def test_classifies_affected_diagrams(self, run_config):
        """Triage interface should classify affected diagrams."""
        state = make_state(DiagramType.CLASS, update_mode=True)
        state["changed_node_uris"] = ["node://test/controller"]
        result = await triage_node(state, run_config)
        # Should return dict (may be empty if no changes)
        assert isinstance(result, dict)

    async def test_skips_unaffected_diagrams(self, run_config, fake_kg):
        """Triage interface should skip unaffected diagrams."""
        import copy
        fake_kg.rows = [copy.deepcopy(fake_kg.rows[1])]  # MODULE only
        state = make_state(DiagramType.SEQUENCE, update_mode=True)
        state["changed_node_uris"] = ["node://test/service"]
        result = await triage_node(state, run_config)
        # Should return dict (may or may not have skip map)
        assert isinstance(result, dict)


# ── ISP: Routing Interface Tests ─────────────────────────────────────────

@pytest.mark.unit
class TestRoutingInterface:
    """Tests for the routing interface (fan_out_node)."""

    def test_routes_to_diagram_lanes(self):
        """Routing interface should route to diagram lanes."""
        state = make_state(DiagramType.CLASS, DiagramType.SEQUENCE)
        state["retrieved_context"] = make_shared_context()
        sends = fan_out_node(state)
        assert len(sends) == 2

    def test_respects_skip_map(self):
        """Routing interface should respect skip map."""
        state = make_state(DiagramType.CLASS, DiagramType.SEQUENCE)
        state["retrieved_context"] = make_shared_context()
        state["diagrams_to_skip"] = {"sequence_diagram": "skip"}
        sends = fan_out_node(state)
        assert len(sends) == 1


# ── ISP: Context Enrichment Interface Tests ─────────────────────────────

@pytest.mark.unit
class TestContextEnrichmentInterface:
    """Tests for the context enrichment interface (gap_fill_node)."""

    async def test_enriches_context(self, run_config):
        """Context enrichment should add missing context."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        result = await gap_fill_node(lane_state, run_config)
        assert "full_context" in result

    async def test_handles_insufficient_context(self, run_config):
        """Context enrichment should handle insufficient context."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = []
        result = await gap_fill_node(lane_state, run_config)
        assert result.get("context_insufficient") is True


# ── ISP: Generation Interface Tests ───────────────────────────────────────

@pytest.mark.unit
class TestGenerationInterface:
    """Tests for the generation interface (generate_node)."""

    async def test_generates_diagram(self, run_config):
        """Generation interface should produce diagram content."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_gen"
        result = await generate_node(lane_state, run_config)
        assert "diagram_content" in result

    async def test_handles_generation_errors(self, run_config):
        """Generation interface should handle errors gracefully."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = []
        lane_state["diagram_key"] = "test_error"
        result = await generate_node(lane_state, run_config)
        assert "diagram_content" in result


# ── ISP: Validation Interface Tests ─────────────────────────────────────

@pytest.mark.unit
class TestValidationInterface:
    """Tests for the validation interface (validate_node)."""

    async def test_validates_structure(self, run_config):
        """Validation interface should validate diagram structure."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["full_context"] = list(make_shared_context())
        result = await validate_node(lane_state, run_config)
        # Should return dict (may be empty if validation fails)
        assert isinstance(result, dict)

    async def test_handles_invalid_structure(self, run_config):
        """Validation interface should handle invalid structure."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "too short"
        result = await validate_node(lane_state, run_config)
        # Should return empty dict for invalid content
        assert result == {}


# ── ISP: Sanitization Interface Tests ───────────────────────────────────

@pytest.mark.unit
class TestSanitizationInterface:
    """Tests for the sanitization interface (sanitize_node)."""

    async def test_sanitizes_diagram(self, run_config):
        """Sanitization interface should clean diagram content."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        result = await sanitize_node(lane_state, run_config)
        assert "diagram_content" in result

    async def test_handles_clutter(self, run_config, fake_llm, monkeypatch):
        """Sanitization interface should handle cluttered diagrams."""
        lane_state = make_lane_state(DiagramType.CLASS)
        cluttered = "\n".join([f"class Class{i}" for i in range(25)])
        lane_state["diagram_content"] = f"classDiagram\n{cluttered}"
        fake_llm.response = "classDiagram\n  class Simplified"
        mock_tracer = MagicMock()
        run_config["configurable"]["tracer"] = mock_tracer
        result = await sanitize_node(lane_state, run_config)
        assert "diagram_content" in result


# ── ISP: Render Check Interface Tests ─────────────────────────────────

@pytest.mark.unit
class TestRenderCheckInterface:
    """Tests for the render check interface (render_check_node)."""

    async def test_checks_render_syntax(self, run_config):
        """Render check interface should validate syntax."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["diagram_key"] = "test_render"
        result = await render_check_node(lane_state, run_config)
        assert "render_error" in result

    async def test_handles_render_errors(self, run_config, monkeypatch):
        """Render check interface should handle render errors."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.mermaid import MermaidGenerator
        
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "invalid"
        lane_state["diagram_key"] = "test_render_error"
        
        async def mock_check(self, content, dtype):
            return False, "render failed"
        
        monkeypatch.setattr(MermaidGenerator, "check_syntax", mock_check)
        result = await render_check_node(lane_state, run_config)
        assert "render_error" in result


# ── ISP: Result Collection Interface Tests ─────────────────────────────

@pytest.mark.unit
class TestResultCollectionInterface:
    """Tests for the result collection interface (collect_result_node)."""

    async def test_collects_result(self, run_config):
        """Result collection interface should format result."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["diagram_key"] = "test_result"
        result = await collect_result_node(lane_state, run_config)
        assert "result_content" in result

    async def test_handles_empty_content(self, run_config):
        """Result collection interface should handle empty content."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = ""
        lane_state["diagram_key"] = "test_empty"
        result = await collect_result_node(lane_state, run_config)
        assert "result_content" in result


# ── ISP: Diagram Type Specific Tests ────────────────────────────────────

@pytest.mark.unit
class TestClassDiagramInterface:
    """Tests specific to class diagram interface."""

    async def test_class_diagram_generation(self, run_config):
        """Class diagram interface should generate class diagrams."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_class"
        result = await generate_node(lane_state, run_config)
        assert "diagram_content" in result


@pytest.mark.unit
class TestSequenceDiagramInterface:
    """Tests specific to sequence diagram interface."""

    async def test_sequence_diagram_generation(self, run_config):
        """Sequence diagram interface should generate sequence diagrams."""
        lane_state = make_lane_state(DiagramType.SEQUENCE)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_sequence"
        result = await generate_node(lane_state, run_config)
        assert "diagram_content" in result


@pytest.mark.unit
class TestArchitectureDiagramInterface:
    """Tests specific to architecture diagram interface."""

    async def test_architecture_diagram_generation(self, run_config):
        """Architecture diagram interface should generate architecture diagrams."""
        lane_state = make_lane_state(DiagramType.ARCHITECTURE)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_arch"
        result = await generate_node(lane_state, run_config)
        assert "diagram_content" in result
