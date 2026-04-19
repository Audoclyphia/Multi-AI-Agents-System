"""Tests for UML agent node functions.

Covers:
- shared_bulk_retrieval_node — context collection (shared by all lanes)
- triage_node — delta-update change classification (no-op / skip / pass-through)
- fan_out_node — routing function producing Send() objects
- diagram_lane_node — per-diagram generation pipeline (each diagram type)
"""

import json

import pytest

from app.agents.DocSynthesizer.UMLDiagramAgent.state import (
    DiagramType,
    KGChangeSet,
    SpecificDiagramState,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.nodes import (
    shared_bulk_retrieval_node,
    triage_node,
    fan_out_node,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.generators.lane_graph import (
    diagram_lane_node,
)

from .conftest import (
    make_state,
    make_shared_context,
    make_changeset,
    make_lane_state,
    ALL_TYPES,
)


# ── Shared bulk retrieval ────────────────────────────────────────────


class TestSharedBulkRetrieval:
    """shared_bulk_retrieval_node collects universal KG context."""

    async def test_collects_context_chunks(self, run_config):
        state = make_state(DiagramType.CLASS)
        result = await shared_bulk_retrieval_node(state, run_config)

        assert len(result["retrieved_context"]) >= 2
        assert result["retrieval_rounds"] == 1
        assert result["current_step"] == "fan_out"

    async def test_update_mode_queries_changed_files(self, run_config, fake_kg):
        state = make_state(
            DiagramType.CLASS,
            update_mode=True,
            changed_files=["src/main.py"],
        )
        await shared_bulk_retrieval_node(state, run_config)

        # Update mode triggers an extra query for changed file details
        assert len(fake_kg.calls) >= 3

    async def test_increments_retrieval_rounds(self, run_config):
        state = make_state(DiagramType.ARCHITECTURE)
        state["retrieval_rounds"] = 2
        result = await shared_bulk_retrieval_node(state, run_config)
        assert result["retrieval_rounds"] == 3

    async def test_retries_preloaded_error_chunks(self, run_config, fake_kg):
        state = make_state(
            DiagramType.CLASS,
            update_mode=True,
            changed_files=["src/main.py"],
        )
        state["retrieved_context"] = [
            {
                "source": "get_repository_overview",
                "query": "get_repository_overview(repo_id)",
                "data": json.dumps({"error": "overview failed"}),
                "relevant_sections": [],
            },
            {
                "source": "get_cluster_summaries",
                "query": "get_cluster_summaries(repo_id)",
                "data": json.dumps({"error": "clusters failed"}),
                "relevant_sections": [],
            },
            {
                "source": "relational",
                "query": "batch:changed_files_detail",
                "data": json.dumps({"status": "error", "message": "query failed"}),
                "relevant_sections": [],
            },
        ]

        await shared_bulk_retrieval_node(state, run_config)

        assert len(fake_kg.calls) >= 3


# ── Triage node ──────────────────────────────────────────────────────


class TestTriageNode:
    """triage_node correctly classifies diagrams in delta-update mode."""

    async def test_noop_in_generate_mode(self, run_config):
        """No changed_node_uris → returns empty dict immediately."""
        state = make_state(DiagramType.CLASS, update_mode=False)
        result = await triage_node(state, run_config)
        assert result == {}

    async def test_noop_without_changed_uris(self, run_config):
        """update_mode=True but no changed_node_uris → no-op."""
        state = make_state(DiagramType.CLASS, update_mode=True)
        result = await triage_node(state, run_config)
        assert result == {}

    async def test_builds_kg_changeset(self, run_config):
        """When changed_node_uris are supplied, triage resolves them and
        builds a ``KGChangeSet`` with ``changes`` and ``changed_kinds``."""
        state = make_state(
            DiagramType.CLASS,
            update_mode=True,
            changed_node_uris=["node://test/controller", "node://test/service"],
        )
        result = await triage_node(state, run_config)

        changeset = result.get("kg_changeset", {})
        assert "changed_kinds" in changeset
        assert "changes" in changeset
        assert len(changeset["changed_kinds"]) >= 1

    async def test_skips_unaffected_diagram_by_kind(self, run_config, fake_kg):
        """A sequence diagram is skipped when only MODULE nodes changed
        (MODULE is not in _SEQ_SENSITIVE_KINDS)."""
        # Override fake_kg to return only MODULE-kind rows.
        import copy
        fake_kg.rows = [copy.deepcopy(fake_kg.rows[1])]  # DataService — kind=MODULE

        state = make_state(
            DiagramType.SEQUENCE,
            update_mode=True,
            changed_node_uris=["node://test/service"],
        )
        result = await triage_node(state, run_config)

        skip_map = result.get("diagrams_to_skip", {})
        assert "sequence_diagram" in skip_map

    async def test_does_not_skip_affected_diagram(self, run_config, fake_kg):
        """A class diagram is NOT skipped when CLASS nodes changed."""
        import copy
        fake_kg.rows = [copy.deepcopy(fake_kg.rows[0])]  # AppController — kind=CLASS

        state = make_state(
            DiagramType.CLASS,
            update_mode=True,
            changed_node_uris=["node://test/controller"],
        )
        result = await triage_node(state, run_config)

        skip_map = result.get("diagrams_to_skip") or {}
        assert "class_diagram" not in skip_map

    async def test_prefills_existing_content_for_skipped(self, run_config, fake_kg):
        """Skipped diagrams have their existing content written to diagram_content."""
        import copy
        fake_kg.rows = [copy.deepcopy(fake_kg.rows[1])]  # MODULE only

        existing_mermaid = "```mermaid\nsequenceDiagram\n  A->>B: hi\n```"
        state = make_state(
            DiagramType.SEQUENCE,
            update_mode=True,
            existing_content={"sequence_diagram": existing_mermaid},
            changed_node_uris=["node://test/service"],
        )
        result = await triage_node(state, run_config)

        assert result.get("diagram_content", {}).get("sequence_diagram") == existing_mermaid

    async def test_scoped_class_skip_when_scope_not_in_changes(self, run_config, fake_kg):
        """A scoped class diagram is skipped when changed node's name/path
        doesn't match the diagram's scope."""
        import copy
        # CLASS kind matches, but node name is "AppController", not "UserService"
        fake_kg.rows = [copy.deepcopy(fake_kg.rows[0])]  # AppController

        from .conftest import make_spec, REPO_ID
        state = make_state(update_mode=True, changed_node_uris=["node://test/controller"])
        # Replace config with a scoped class diagram
        state["config"] = {"diagrams": {"cls_user": make_spec(DiagramType.CLASS, scope="UserService")}}

        result = await triage_node(state, run_config)
        skip_map = result.get("diagrams_to_skip") or {}
        assert "cls_user" in skip_map


# ── Fan-out routing ──────────────────────────────────────────────────


class TestFanOutRouting:
    """fan_out_node is a sync routing function that returns List[Send]."""

    def test_one_send_per_diagram(self):
        state = make_state(DiagramType.CLASS, DiagramType.SEQUENCE)
        state["retrieved_context"] = make_shared_context()
        sends = fan_out_node(state)
        assert len(sends) == 2

    def test_three_types_three_sends(self):
        state = make_state(*ALL_TYPES)
        state["retrieved_context"] = make_shared_context()
        sends = fan_out_node(state)
        assert len(sends) == 3

    def test_empty_config_returns_empty_list(self):
        state = make_state()
        state["config"] = {"diagrams": {}}
        sends = fan_out_node(state)
        assert sends == []

    def test_skipped_diagrams_omitted_from_sends(self):
        state = make_state(DiagramType.CLASS, DiagramType.SEQUENCE)
        state["retrieved_context"] = make_shared_context()
        state["diagrams_to_skip"] = {"sequence_diagram": "no relevant changes"}
        sends = fan_out_node(state)
        assert len(sends) == 1
        # The remaining send should target the class diagram lane
        assert sends[0].arg["diagram_key"] == "class_diagram"

    def test_delta_mode_sets_change_type(self):
        changeset = make_changeset(["CLASS"])
        state = make_state(DiagramType.CLASS, update_mode=True, kg_changeset=changeset)
        state["retrieved_context"] = make_shared_context()
        sends = fan_out_node(state)
        assert sends[0].arg["change_type"] == "delta_update"

    def test_full_generate_mode_sets_change_type(self):
        state = make_state(DiagramType.ARCHITECTURE)
        state["retrieved_context"] = make_shared_context()
        sends = fan_out_node(state)
        assert sends[0].arg["change_type"] == "full_generate"

    def test_send_carries_correct_diagram_key(self):
        from .conftest import make_spec
        state = make_state()
        state["config"] = {"diagrams": {"my_arch": make_spec(DiagramType.ARCHITECTURE)}}
        state["retrieved_context"] = make_shared_context()
        sends = fan_out_node(state)
        assert len(sends) == 1
        assert sends[0].arg["diagram_key"] == "my_arch"


# ── Diagram lane (per-diagram generation) ───────────────────────────


class TestDiagramLane:
    """diagram_lane_node runs the full per-diagram pipeline for each type."""

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    async def test_produces_mermaid_output(self, dtype, run_config):
        lane_state = make_lane_state(dtype)
        result = await diagram_lane_node(lane_state, run_config)

        assert "diagram_content" in result
        key = f"{dtype.value}_diagram"
        assert key in result["diagram_content"]
        assert len(result["diagram_content"][key]) > 20

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    async def test_output_looks_like_mermaid(self, dtype, run_config):
        lane_state = make_lane_state(dtype)
        result = await diagram_lane_node(lane_state, run_config)

        content = result["diagram_content"][f"{dtype.value}_diagram"].lower()
        assert any(
            kw in content
            for kw in ("classdiagram", "sequencediagram", "graph",
                       "flowchart", "c4context", "architecture", "class ")
        ), f"{dtype.value} output doesn't look like Mermaid: {content[:100]}"

    async def test_delta_update_mode_succeeds(self, run_config):
        """A lane in delta_update mode also produces valid output."""
        lane_state = make_lane_state(
            DiagramType.CLASS,
            change_type="delta_update",
            existing_content="```mermaid\nclassDiagram\n  class Foo\n```",
        )
        result = await diagram_lane_node(lane_state, run_config)
        assert "class_diagram" in result["diagram_content"]

    async def test_uses_custom_diagram_key(self, run_config):
        """The lane honours the diagram_key set by fan_out_node."""
        from .conftest import make_spec
        lane_state = make_lane_state(DiagramType.ARCHITECTURE)
        lane_state["diagram_key"] = "my_arch_overview"
        result = await diagram_lane_node(lane_state, run_config)
        assert "my_arch_overview" in result["diagram_content"]

    async def test_render_failure_keeps_last_content(self, run_config, monkeypatch):
        """Even after max render-fix retries, lane output should be preserved."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.mermaid import MermaidGenerator

        async def _always_fail_render(self, diagram_content, diagram_type):
            return False, "forced render failure for test"

        monkeypatch.setattr(MermaidGenerator, "check_syntax", _always_fail_render)

        lane_state = make_lane_state(DiagramType.SEQUENCE)
        result = await diagram_lane_node(lane_state, run_config)

        assert "diagram_content" in result
        assert "sequence_diagram" in result["diagram_content"]
        assert len(result["diagram_content"]["sequence_diagram"]) > 20
