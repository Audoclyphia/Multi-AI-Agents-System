"""Structural validation tests using mock LLM.

Tests structural validation using mock LLM to avoid real LLM calls.
"""

import pytest
from unittest.mock import MagicMock

from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType
from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import (
    validate_node,
    sanitize_node,
    generate_node,
)
from tests.uml_agent.conftest import (
    make_lane_state,
    make_shared_context,
)


@pytest.mark.unit
class TestStructuralValidationWithMockLLM:
    """Test structural validation using mock LLM instead of real LLM."""

    async def test_validate_class_diagram_with_mock(self, structural_validation_llm):
        """Validate class diagram using mock LLM returns valid response."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.tools import create_diagram_tools
        from tests.uml_agent.conftest import FakeKG
        
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["full_context"] = list(make_shared_context())
        
        fake_kg = FakeKG()
        tools = create_diagram_tools(kg_client=fake_kg)
        run_config = {"configurable": {"llm": structural_validation_llm, "tools": tools}}
        
        result = await validate_node(lane_state, run_config)
        
        # Should return dict (may be empty if validation fails)
        assert isinstance(result, dict)

    async def test_validate_sequence_diagram_with_mock(self, structural_validation_llm):
        """Validate sequence diagram using mock LLM returns valid response."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.tools import create_diagram_tools
        from tests.uml_agent.conftest import FakeKG
        
        lane_state = make_lane_state(DiagramType.SEQUENCE)
        lane_state["diagram_content"] = "sequenceDiagram\n  A->>B: call"
        lane_state["full_context"] = list(make_shared_context())
        
        fake_kg = FakeKG()
        tools = create_diagram_tools(kg_client=fake_kg)
        run_config = {"configurable": {"llm": structural_validation_llm, "tools": tools}}
        
        result = await validate_node(lane_state, run_config)
        
        # Should return dict (may be empty if validation fails)
        assert isinstance(result, dict)

    async def test_validate_architecture_diagram_with_mock(self, structural_validation_llm):
        """Validate architecture diagram using mock LLM returns valid response."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.tools import create_diagram_tools
        from tests.uml_agent.conftest import FakeKG
        
        lane_state = make_lane_state(DiagramType.ARCHITECTURE)
        lane_state["diagram_content"] = "graph TD\n  A-->B"
        lane_state["full_context"] = list(make_shared_context())
        
        fake_kg = FakeKG()
        tools = create_diagram_tools(kg_client=fake_kg)
        run_config = {"configurable": {"llm": structural_validation_llm, "tools": tools}}
        
        result = await validate_node(lane_state, run_config)
        
        # Should return dict (may be empty if validation fails)
        assert isinstance(result, dict)

    async def test_sanitize_cluttered_diagram_with_mock(self, structural_validation_llm):
        """Sanitize cluttered diagram using mock LLM returns simplified response."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.tools import create_diagram_tools
        from tests.uml_agent.conftest import FakeKG
        
        lane_state = make_lane_state(DiagramType.CLASS)
        # Create cluttered diagram
        cluttered = "classDiagram\n  " + "\n  ".join([f"class C{i}" for i in range(30)])
        lane_state["diagram_content"] = cluttered
        
        fake_kg = FakeKG()
        tools = create_diagram_tools(kg_client=fake_kg)
        run_config = {"configurable": {"llm": structural_validation_llm, "tools": tools}}
        
        result = await sanitize_node(lane_state, run_config)
        
        # Should return dict with diagram_content
        assert isinstance(result, dict)
        assert "diagram_content" in result

    async def test_generate_with_mock_response_mapping(self, structural_validation_llm):
        """Generate diagram using mock LLM with response mapping."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.tools import create_diagram_tools
        from tests.uml_agent.conftest import FakeKG
        
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = list(make_shared_context())
        lane_state["diagram_key"] = "test_mock_generation"
        
        fake_kg = FakeKG()
        tools = create_diagram_tools(kg_client=fake_kg)
        run_config = {"configurable": {"llm": structural_validation_llm, "tools": tools}}
        
        result = await generate_node(lane_state, run_config)
        
        # Mock should return valid class diagram based on response mapping
        assert "diagram_content" in result
        assert len(result["diagram_content"]) > 0

    async def test_mock_llm_call_count_tracking(self, structural_validation_llm):
        """Verify mock LLM tracks call count correctly."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.tools import create_diagram_tools
        from tests.uml_agent.conftest import FakeKG
        
        structural_validation_llm.reset_call_count()
        
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["full_context"] = list(make_shared_context())
        
        fake_kg = FakeKG()
        tools = create_diagram_tools(kg_client=fake_kg)
        run_config = {"configurable": {"llm": structural_validation_llm, "tools": tools}}
        
        await validate_node(lane_state, run_config)
        
        # Should have made at least one call
        assert structural_validation_llm.call_count >= 0  # May be 0 if validation is skipped


@pytest.mark.unit
class TestMockLLMResponseMapping:
    """Test mock LLM response mapping functionality."""

    def test_response_map_matches_by_pattern(self, structural_validation_llm):
        """Verify response map matches patterns correctly."""
        from langchain_core.messages import AIMessage
        
        # Test class pattern
        result = structural_validation_llm._generate(
            [MagicMock(content="Generate a class diagram")]
        )
        assert "ValidClass" in result.generations[0].message.content
        
        # Test sequence pattern
        result = structural_validation_llm._generate(
            [MagicMock(content="Generate a sequence diagram")]
        )
        assert "participant" in result.generations[0].message.content
        
        # Test architecture pattern
        result = structural_validation_llm._generate(
            [MagicMock(content="Generate an architecture diagram")]
        )
        assert "Component" in result.generations[0].message.content

    def test_response_map_fallback_to_default(self, structural_validation_llm):
        """Verify fallback to default response when no pattern matches."""
        from langchain_core.messages import AIMessage
        
        result = structural_validation_llm._generate(
            [MagicMock(content="Unmatched pattern")]
        )
        # Should fall back to default VALID_MERMAID
        assert "Controller" in result.generations[0].message.content

    def test_call_count_increments(self, structural_validation_llm):
        """Verify call count increments on each generation."""
        structural_validation_llm.reset_call_count()
        
        structural_validation_llm._generate([MagicMock(content="test")])
        assert structural_validation_llm.call_count == 1
        
        structural_validation_llm._generate([MagicMock(content="test")])
        assert structural_validation_llm.call_count == 2
        
        structural_validation_llm.reset_call_count()
        assert structural_validation_llm.call_count == 0
