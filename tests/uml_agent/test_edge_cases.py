"""Edge case tests for UML diagram agent.

Tests error scenarios, boundary conditions, and edge cases.
"""

import pytest
import asyncio
from unittest.mock import MagicMock, AsyncMock, patch
from typing import Dict, Any

from app.agents.DocSynthesizer.UMLDiagramAgent.state import (
    DiagramType,
    DiagramSpec,
    SpecificDiagramState,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import (
    generate_node,
    validate_node,
    sanitize_node,
    render_check_node,
)
from tests.uml_agent.conftest import (
    make_spec,
    make_lane_state,
    make_shared_context,
)


@pytest.mark.edge_case
@pytest.mark.unit
class TestLLMTimeout:
    """Test LLM timeout scenarios."""

    async def test_generate_node_handles_llm_timeout(self, run_config):
        """Generate node should handle LLM timeout gracefully."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import generate_node
        
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_timeout_diagram"
        
        call_count = 0
        
        async def mock_ainvoke_timeout(messages, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # First call: extraction
                return MagicMock(content="EXTRACTED: class A", tool_calls=None)
            # Second call: timeout
            raise asyncio.TimeoutError("LLM request timed out")
        
        fake_llm = run_config["configurable"]["llm"]
        with patch.object(type(fake_llm), "ainvoke", side_effect=mock_ainvoke_timeout):
            result = await generate_node(lane_state, run_config)
        
        assert result.get("result_error") is not None
        assert "timeout" in result.get("result_error", "").lower() or "timed out" in result.get("result_error", "").lower()

    async def test_validate_node_handles_llm_timeout(self, run_config):
        """Validate node should handle LLM timeout gracefully."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["diagram_key"] = "test_validate_timeout"
        lane_state["full_context"] = list(make_shared_context())
        
        fake_llm = run_config["configurable"]["llm"]
        
        async def mock_ainvoke_timeout(messages, *args, **kwargs):
            raise asyncio.TimeoutError("LLM validation timed out")
        
        with patch.object(type(fake_llm), "ainvoke", side_effect=mock_ainvoke_timeout):
            result = await validate_node(lane_state, run_config)
        
        # Should return original content unchanged on timeout, or empty dict if validation fails
        if result:
            assert result.get("diagram_content") == "classDiagram\n  class A"


@pytest.mark.edge_case
@pytest.mark.unit
class TestKGPartialFailure:
    """Test KG partial failure scenarios."""

    async def test_generate_node_handles_empty_context(self, run_config):
        """Generate node should handle empty context gracefully."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = []  # Empty context
        lane_state["diagram_key"] = "test_empty_context_diagram"
        
        result = await generate_node(lane_state, run_config)
        
        # Should either fail or produce minimal output
        assert "diagram_content" in result

    async def test_generate_node_handles_malformed_context(self, run_config):
        """Generate node should handle malformed context data."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = [
            {"source": "test", "data": "{invalid json}", "query": "test"}
        ]
        lane_state["diagram_key"] = "test_malformed_context"
        
        result = await generate_node(lane_state, run_config)
        
        # Should not crash, may fail gracefully
        assert "diagram_content" in result


@pytest.mark.edge_case
@pytest.mark.unit
class TestNetworkInterruption:
    """Test network interruption scenarios."""

    async def test_generate_node_handles_connection_error(self, run_config):
        """Generate node should handle connection errors."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_connection_error"
        
        fake_llm = run_config["configurable"]["llm"]
        
        async def mock_ainvoke_connection_error(messages, *args, **kwargs):
            raise ConnectionError("Network connection failed")
        
        with patch.object(type(fake_llm), "ainvoke", side_effect=mock_ainvoke_connection_error):
            result = await generate_node(lane_state, run_config)
        
        assert result.get("result_error") is not None


@pytest.mark.edge_case
@pytest.mark.unit
class TestBoundaryConditions:
    """Test boundary conditions and edge values."""

    async def test_generate_node_handles_very_long_context(self, run_config):
        """Generate node should handle very large context."""
        lane_state = make_lane_state(DiagramType.CLASS)
        # Create large context
        large_context = [
            {"source": f"test_{i}", "data": f"data_{i}" * 1000, "query": f"query_{i}"}
            for i in range(100)
        ]
        lane_state["full_context"] = large_context
        lane_state["diagram_key"] = "test_large_context"
        
        result = await generate_node(lane_state, run_config)
        
        # Should not crash
        assert "diagram_content" in result

    async def test_generate_node_handles_empty_diagram_spec(self, run_config):
        """Generate node should handle minimal diagram spec."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_minimal_spec"
        lane_state["spec"] = {"type": DiagramType.CLASS}  # Minimal spec
        
        result = await generate_node(lane_state, run_config)
        
        # Should produce some output
        assert "diagram_content" in result


@pytest.mark.edge_case
@pytest.mark.unit
class TestRaceConditions:
    """Test concurrent diagram generation scenarios."""

    async def test_concurrent_diagram_generation(self, run_config):
        """Test that concurrent diagram generation doesn't cause conflicts."""
        lane_state1 = make_lane_state(DiagramType.CLASS)
        lane_state1["full_context"] = list(make_shared_context())
        lane_state1["diagram_key"] = "concurrent_class_1"
        
        lane_state2 = make_lane_state(DiagramType.SEQUENCE)
        lane_state2["full_context"] = list(make_shared_context())
        lane_state2["diagram_key"] = "concurrent_sequence_1"
        
        # Run both concurrently
        results = await asyncio.gather(
            generate_node(lane_state1, run_config),
            generate_node(lane_state2, run_config),
            return_exceptions=True
        )
        
        # Both should succeed without exceptions
        assert all(isinstance(r, dict) for r in results)
        assert all("diagram_content" in r for r in results)


@pytest.mark.edge_case
@pytest.mark.unit
class TestErrorRecovery:
    """Test error recovery and retry logic."""

    async def test_render_check_max_retries_exceeded(self, run_config, monkeypatch):
        """Test that render check stops after max retries."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.mermaid import MermaidGenerator

        async def _always_fail(self, diagram_content, diagram_type):
            return False, "forced syntax error for test"

        monkeypatch.setattr(MermaidGenerator, "check_syntax", _always_fail)

        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "invalid mermaid"
        lane_state["diagram_key"] = "test_max_retries"
        lane_state["render_fix_attempts"] = 10  # Exceed max
        lane_state["render_error_history"] = ["Error 1", "Error 2"]

        result = await render_check_node(lane_state, run_config)

        # Should stop retrying and return error
        assert result["render_error"] is None  # Cleared to stop retries
        assert result.get("result_error") is not None

    async def test_sanitize_node_handles_clutter_beyond_limits(self, run_config):
        """Test sanitize node handles extreme clutter."""
        lane_state = make_lane_state(DiagramType.CLASS)
        # Create extremely cluttered diagram
        cluttered = "classDiagram\n"
        for i in range(1000):
            cluttered += f"  class Class{i} {{\n    +method{i}()\n  }}\n"
        lane_state["diagram_content"] = cluttered
        lane_state["diagram_key"] = "test_extreme_clutter"
        
        result = await sanitize_node(lane_state, run_config)
        
        # Should simplify or keep original
        assert "diagram_content" in result
