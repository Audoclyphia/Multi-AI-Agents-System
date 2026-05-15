"""Performance regression tests for UML diagram agent.

Tests performance characteristics with timing assertions.
"""

import pytest
import time
import asyncio
from typing import Dict, Any

from app.agents.DocSynthesizer.UMLDiagramAgent.state import (
    DiagramType,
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
from app.agents.DocSynthesizer.UMLDiagramAgent.generators.lane_graph import (
    diagram_lane_node,
)
from tests.uml_agent.conftest import (
    make_state,
    make_lane_state,
    make_shared_context,
)


@pytest.mark.slow
@pytest.mark.unit
class TestNodePerformance:
    """Performance tests for individual node functions."""

    async def test_shared_bulk_retrieval_performance(self, run_config):
        """Shared bulk retrieval should complete within reasonable time."""
        state = make_state(DiagramType.CLASS)
        
        start = time.time()
        result = await shared_bulk_retrieval_node(state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 5 seconds with fake KG
        assert elapsed < 5.0, f"shared_bulk_retrieval took {elapsed:.2f}s, expected <5s"
        assert "retrieved_context" in result

    async def test_triage_node_performance(self, run_config):
        """Triage node should complete within reasonable time."""
        state = make_state(DiagramType.CLASS, update_mode=True)
        state["changed_node_uris"] = ["node://test/controller"]
        
        start = time.time()
        result = await triage_node(state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 1 second
        assert elapsed < 1.0, f"triage_node took {elapsed:.2f}s, expected <1s"

    def test_fan_out_node_performance(self):
        """Fan out node should complete within reasonable time."""
        state = make_state(DiagramType.CLASS, DiagramType.SEQUENCE)
        state["retrieved_context"] = make_shared_context()
        
        start = time.time()
        sends = fan_out_node(state)
        elapsed = time.time() - start
        
        # Should complete in under 0.1 seconds (it's synchronous)
        assert elapsed < 0.1, f"fan_out_node took {elapsed:.3f}s, expected <0.1s"

    async def test_gap_fill_node_performance(self, run_config):
        """Gap fill node should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        
        start = time.time()
        result = await gap_fill_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 2 seconds with fake LLM
        assert elapsed < 2.0, f"gap_fill_node took {elapsed:.2f}s, expected <2s"

    async def test_generate_node_performance(self, run_config):
        """Generate node should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        
        start = time.time()
        result = await generate_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 3 seconds with fake LLM
        assert elapsed < 3.0, f"generate_node took {elapsed:.2f}s, expected <3s"

    async def test_validate_node_performance(self, run_config):
        """Validate node should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["full_context"] = list(make_shared_context())
        
        start = time.time()
        result = await validate_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 2 seconds with fake LLM
        assert elapsed < 2.0, f"validate_node took {elapsed:.2f}s, expected <2s"

    async def test_sanitize_node_performance(self, run_config):
        """Sanitize node should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        
        start = time.time()
        result = await sanitize_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 1 second (mostly string operations)
        assert elapsed < 1.0, f"sanitize_node took {elapsed:.2f}s, expected <1s"

    async def test_render_check_node_performance(self, run_config):
        """Render check node should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        
        start = time.time()
        result = await render_check_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 5 seconds (syntax check)
        assert elapsed < 5.0, f"render_check_node took {elapsed:.2f}s, expected <5s"

    async def test_collect_result_node_performance(self, run_config):
        """Collect result node should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        
        start = time.time()
        result = await collect_result_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 0.5 seconds (string formatting)
        assert elapsed < 0.5, f"collect_result_node took {elapsed:.2f}s, expected <0.5s"


@pytest.mark.slow
@pytest.mark.unit
class TestDiagramLanePerformance:
    """Performance tests for full diagram lane execution."""

    async def test_class_diagram_lane_performance(self, run_config):
        """Class diagram lane should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.CLASS)
        
        start = time.time()
        result = await diagram_lane_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 10 seconds for full lane
        assert elapsed < 10.0, f"class diagram lane took {elapsed:.2f}s, expected <10s"
        assert "diagram_content" in result

    async def test_sequence_diagram_lane_performance(self, run_config):
        """Sequence diagram lane should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.SEQUENCE)
        
        start = time.time()
        result = await diagram_lane_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 10 seconds for full lane
        assert elapsed < 10.0, f"sequence diagram lane took {elapsed:.2f}s, expected <10s"

    async def test_architecture_diagram_lane_performance(self, run_config):
        """Architecture diagram lane should complete within reasonable time."""
        lane_state = make_lane_state(DiagramType.ARCHITECTURE)
        
        start = time.time()
        result = await diagram_lane_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should complete in under 10 seconds for full lane
        assert elapsed < 10.0, f"architecture diagram lane took {elapsed:.2f}s, expected <10s"


@pytest.mark.slow
@pytest.mark.unit
class TestConcurrentPerformance:
    """Performance tests for concurrent operations."""

    async def test_concurrent_diagram_generation_performance(self, run_config):
        """Concurrent diagram generation should be faster than sequential."""
        lane_state1 = make_lane_state(DiagramType.CLASS)
        lane_state1["full_context"] = list(make_shared_context())
        lane_state1["diagram_key"] = "concurrent_class_1"
        
        lane_state2 = make_lane_state(DiagramType.SEQUENCE)
        lane_state2["full_context"] = list(make_shared_context())
        lane_state2["diagram_key"] = "concurrent_sequence_1"
        
        # Concurrent execution
        start = time.time()
        results = await asyncio.gather(
            diagram_lane_node(lane_state1, run_config),
            diagram_lane_node(lane_state2, run_config),
        )
        elapsed_concurrent = time.time() - start
        
        # Sequential execution (for comparison)
        start = time.time()
        result1 = await diagram_lane_node(lane_state1, run_config)
        result2 = await diagram_lane_node(lane_state2, run_config)
        elapsed_sequential = time.time() - start
        
        # Concurrent should be faster (or at least not significantly slower)
        # Allow 20% overhead for asyncio overhead
        assert elapsed_concurrent < elapsed_sequential * 1.2, (
            f"Concurrent {elapsed_concurrent:.2f}s vs sequential {elapsed_sequential:.2f}s"
        )


@pytest.mark.slow
@pytest.mark.unit
class TestMemoryPerformance:
    """Performance tests related to memory usage."""

    async def test_large_context_handling_performance(self, run_config):
        """Large context should not cause significant performance degradation."""
        lane_state = make_lane_state(DiagramType.CLASS)
        # Create large context (100 chunks)
        large_context = [
            {"source": f"test_{i}", "data": f"data_{i}" * 100, "query": f"query_{i}"}
            for i in range(100)
        ]
        lane_state["full_context"] = large_context
        
        start = time.time()
        result = await generate_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should still complete in reasonable time despite large context
        assert elapsed < 5.0, f"Large context took {elapsed:.2f}s, expected <5s"

    async def test_large_diagram_handling_performance(self, run_config):
        """Large diagram should not cause significant performance degradation."""
        lane_state = make_lane_state(DiagramType.CLASS)
        # Create large diagram (100 classes)
        large_diagram = "classDiagram\n"
        for i in range(100):
            large_diagram += f"  class Class{i} {{\n    +method{i}()\n  }}\n"
        lane_state["diagram_content"] = large_diagram
        
        start = time.time()
        result = await sanitize_node(lane_state, run_config)
        elapsed = time.time() - start
        
        # Should still complete in reasonable time despite large diagram
        assert elapsed < 2.0, f"Large diagram took {elapsed:.2f}s, expected <2s"
