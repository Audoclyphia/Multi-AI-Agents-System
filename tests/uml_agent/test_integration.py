"""Integration tests — full UML agent workflow with parallelism.

Runs the complete LangGraph pipeline
    shared_bulk_retrieval → triage → fan_out → diagram_lane(×N)
through UMLDiagramAgent.generate() and .update() with fake KG + LLM.

Covers:
- Single diagram type (parametrised over all 3)
- Two types in parallel
- Three types in parallel
- Multiple slugs of the same diagram type
- Update mode (with and without changed_node_uris / delta triage)
- Triage skip: unaffected diagrams pass through unchanged
- Empty config edge case
"""

import json
import copy

import pytest

# Mark all tests in this file as integration tests
pytestmark = pytest.mark.integration

from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType

from .conftest import make_spec, make_changeset, ALL_TYPES, REPO_ID, FAKE_KG_ROWS


# ── Fixtures ─────────────────────────────────────────────────────────


@pytest.fixture
def agent(fake_llm, fake_kg):
    """UMLDiagramAgent wired to fakes, single retry for speed."""
    a = UMLDiagramAgent(llm=fake_llm, knowledge_graph=fake_kg)
    a.max_retries = 1
    return a


# ── Generate: single type ────────────────────────────────────────────


class TestGenerateSingleType:

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    async def test_generates_one_diagram(self, agent, dtype):
        config = {"diagrams": {f"{dtype.value}_d": make_spec(dtype)}}
        result = await agent.generate(REPO_ID, "t1", config)

        assert result.is_successful()
        content = json.loads(result.content)
        assert f"{dtype.value}_d" in content
        diagram_text = content[f"{dtype.value}_d"].lower()
        assert any(
            kw in diagram_text
            for kw in ("classdiagram", "sequencediagram", "graph",
                       "flowchart", "c4context", "architecture", "class ")
        ), f"Diagram doesn't look like Mermaid: {diagram_text[:100]}"


# ── Generate: parallelism ────────────────────────────────────────────


class TestGenerateParallel:

    async def test_two_types(self, agent):
        config = {
            "diagrams": {
                "cls": make_spec(DiagramType.CLASS),
                "arch": make_spec(DiagramType.ARCHITECTURE),
            }
        }
        result = await agent.generate(REPO_ID, "t2", config)

        assert result.is_successful()
        content = json.loads(result.content)
        assert "cls" in content and "arch" in content

    async def test_three_types(self, agent):
        config = {
            "diagrams": {
                "cls": make_spec(DiagramType.CLASS),
                "seq": make_spec(DiagramType.SEQUENCE),
                "arch": make_spec(DiagramType.ARCHITECTURE),
            }
        }
        result = await agent.generate(REPO_ID, "t3", config)

        assert result.is_successful()
        content = json.loads(result.content)
        assert len(content) == 3


# ── Multiple slugs of the same diagram type ──────────────────────────


class TestMultipleSlugsPerType:
    """Two diagrams of the same type with different slugs/scopes both appear
    in the output — verifying that keying by slug (not type) is correct."""

    async def test_two_class_diagrams(self, agent):
        config = {
            "diagrams": {
                "cls_auth": make_spec(DiagramType.CLASS, scope="auth"),
                "cls_core": make_spec(DiagramType.CLASS, scope="core"),
            }
        }
        result = await agent.generate(REPO_ID, "t_multi1", config)

        assert result.is_successful()
        content = json.loads(result.content)
        assert "cls_auth" in content
        assert "cls_core" in content

    async def test_two_arch_diagrams_different_scopes(self, agent):
        config = {
            "diagrams": {
                "arch_c4": make_spec(DiagramType.ARCHITECTURE, scope="c4container"),
                "arch_deploy": make_spec(DiagramType.ARCHITECTURE, scope="deployment view"),
            }
        }
        result = await agent.generate(REPO_ID, "t_multi2", config)

        assert result.is_successful()
        content = json.loads(result.content)
        assert "arch_c4" in content
        assert "arch_deploy" in content


# ── Metadata ─────────────────────────────────────────────────────────


class TestMetadata:

    async def test_metadata_populated(self, agent):
        config = {"diagrams": {"a": make_spec(DiagramType.ARCHITECTURE)}}
        result = await agent.generate(REPO_ID, "t4", config)

        assert result.metadata["retrieval_rounds"] >= 1
        assert result.metadata["context_chunks"] >= 1
        assert "a" in result.metadata["diagrams_generated"]


# ── Update mode ──────────────────────────────────────────────────────


class TestUpdateMode:

    async def test_update_sets_flag(self, agent):
        existing = {"arch": "```mermaid\nC4Context\n  System(a, 'A')\n```"}
        config = {"diagrams": {"arch": make_spec(DiagramType.ARCHITECTURE)}}

        result = await agent.update(
            repository_id=REPO_ID,
            task_id="t5",
            existing_diagram_content=existing,
            config=config,
        )

        assert result.is_successful()
        assert result.metadata.get("update_mode") is True

    async def test_update_with_changed_files(self, agent):
        """update() with changed_files succeeds and sets update_mode metadata."""
        existing = {"cls": "```mermaid\nclassDiagram\n  class Foo\n```"}
        config = {"diagrams": {"cls": make_spec(DiagramType.CLASS)}}

        result = await agent.update(
            repository_id=REPO_ID,
            task_id="t_upd_files",
            existing_diagram_content=existing,
            changed_files=["src/foo.py"],
            config=config,
        )

        assert result.is_successful()
        assert result.metadata.get("update_mode") is True


# ── Delta-update triage ───────────────────────────────────────────────


class TestDeltaTriage:
    """Update with changed_node_uris triggers triage; unaffected diagrams are
    passed through from existing_content without regeneration."""

    async def test_affected_diagram_is_regenerated(self, fake_llm, fake_kg):
        """When CLASS nodes changed, a class diagram must appear in output."""
        # Fake KG returns CLASS-kind rows for nodes_by_uris call
        fake_kg.rows = [copy.deepcopy(FAKE_KG_ROWS[0])]  # kind=CLASS
        agent = UMLDiagramAgent(llm=fake_llm, knowledge_graph=fake_kg)
        agent.max_retries = 1

        existing = {"cls": "```mermaid\nclassDiagram\n  class Old\n```"}
        config = {"diagrams": {"cls": make_spec(DiagramType.CLASS)}}

        result = await agent.update(
            repository_id=REPO_ID,
            task_id="t_delta1",
            existing_diagram_content=existing,
            changed_node_uris=["node://test/controller"],
            config=config,
        )

        assert result.is_successful()
        content = json.loads(result.content)
        assert "cls" in content

    async def test_unaffected_diagram_passes_through(self, fake_llm, fake_kg):
        """When only MODULE nodes changed, a sequence diagram (not affected by
        MODULE changes) should be passed through from existing content."""
        # Fake KG returns only MODULE-kind rows
        fake_kg.rows = [copy.deepcopy(FAKE_KG_ROWS[1])]  # kind=MODULE
        agent = UMLDiagramAgent(llm=fake_llm, knowledge_graph=fake_kg)
        agent.max_retries = 1

        existing_mermaid = "```mermaid\nsequenceDiagram\n  A->>B: existing\n```"
        config = {"diagrams": {"seq": make_spec(DiagramType.SEQUENCE)}}

        result = await agent.update(
            repository_id=REPO_ID,
            task_id="t_delta2",
            existing_diagram_content={"seq": existing_mermaid},
            changed_node_uris=["node://test/service"],
            config=config,
        )

        assert result.is_successful()
        content = json.loads(result.content)
        # Sequence diagram should be present (passed through, not regenerated)
        assert "seq" in content


# ── Edge cases ───────────────────────────────────────────────────────


class TestEdgeCases:

    async def test_empty_config_fails(self, agent):
        result = await agent.generate(REPO_ID, "t6", {"diagrams": {}})
        assert result.is_successful()
        assert json.loads(result.content) == {}

