"""Unit tests for UML agent prompt builders.

Covers:
- build_system_prompt (type-specific syntax, guidance injection, scope hints)
- build_generation_prompt / build_update_generation_prompt
- build_validation_prompt
"""

import pytest

# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType
from app.agents.DocSynthesizer.UMLDiagramAgent.prompts import (
    build_system_prompt,
    build_generation_prompt,
    build_update_generation_prompt,
    build_validation_prompt,
)

from .conftest import make_spec, ALL_TYPES


# ── System prompt ────────────────────────────────────────────────────


class TestSystemPrompt:

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    def test_includes_mermaid_keyword(self, dtype):
        prompt = build_system_prompt(make_spec(dtype))
        assert "mermaid" in prompt.lower()

    def test_injects_generation_guidance(self):
        prompt = build_system_prompt(
            make_spec(DiagramType.CLASS),
            generation_guidance="## Custom Guidance\nExtract classes.",
        )
        assert "Custom Guidance" in prompt

    def test_includes_scope_hint(self):
        prompt = build_system_prompt(
            make_spec(DiagramType.CLASS, scope="UserModule"),
        )
        assert "UserModule" in prompt

    def test_no_guidance_still_valid(self):
        prompt = build_system_prompt(make_spec(DiagramType.SEQUENCE))
        assert "UML Diagram Agent" in prompt


# ── Generation prompt ────────────────────────────────────────────────


class TestGenerationPrompt:

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    def test_contains_repo_name_and_type(self, dtype):
        prompt = build_generation_prompt(
            spec=make_spec(dtype),
            repository_context={"name": "my-repo"},
        )
        assert "my-repo" in prompt
        assert dtype.value in prompt

    def test_update_prompt_includes_existing_diagram(self):
        existing = "classDiagram\n  class Foo"
        prompt = build_update_generation_prompt(
            spec=make_spec(DiagramType.CLASS),
            repository_context={},
            context_data=[],
            existing_content=existing,
        )
        assert existing in prompt
        assert "update" in prompt.lower()


# ── Validation prompt ────────────────────────────────────────────────


class TestValidationPrompt:

    def test_contains_draft_and_review_instruction(self):
        draft = "graph TD\n  A-->B"
        prompt = build_validation_prompt(
            spec=make_spec(DiagramType.ARCHITECTURE),
            diagram_content=draft,
        )
        assert draft in prompt
        assert "correct" in prompt.lower()
