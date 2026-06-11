"""Unit tests for UML diagram agent node functions.

Tests each node in isolation with fake KG + deterministic LLM.
"""

import pytest
import json
from unittest.mock import MagicMock


# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

import json

from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType
from app.agents.DocSynthesizer.UMLDiagramAgent.nodes import (
    shared_bulk_retrieval_node,
    triage_node,
    fan_out_node,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import (
    gap_fill_node,
    validate_node,
    sanitize_node,
    render_check_node,
    render_fix_node,
    collect_result_node,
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
    async def test_produces_valid_mermaid_output(self, dtype, run_config):
        """Consolidated test: verifies lane produces output that looks like valid Mermaid."""
        lane_state = make_lane_state(dtype)
        result = await diagram_lane_node(lane_state, run_config)

        key = f"{dtype.value}_diagram"
        assert key in result["diagram_content"], f"Missing key {key} in result"
        
        content = result["diagram_content"][key]
        assert len(content) > 20, f"Content too short: {len(content)} chars"
        
        # Verify it looks like Mermaid
        content_lower = content.lower()
        assert any(
            kw in content_lower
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

        assert "sequence_diagram" in result["diagram_content"]
        assert len(result["diagram_content"]["sequence_diagram"]) > 20

@pytest.mark.unit
class TestGenerateNode:
    async def test_generate_node_two_turns(self, run_config, fake_llm):
        """Verifies generate_node runs both extraction and rendering turns."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes import generate_node
        from unittest.mock import MagicMock, patch
        
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = [{"source": "test", "data": "dummy data"}]
        lane_state["diagram_key"] = "test_class_diagram"
        
        call_count = 0
        
        async def mock_ainvoke(messages, *args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                # First turn: extraction
                return MagicMock(content="EXTRACTED: class A, class B", tool_calls=None)
            elif call_count == 2:
                # Second turn: rendering - no tool calls to exit validation loop immediately
                return MagicMock(content="classDiagram\n  class A\n  class B", tool_calls=None)
            # Fallback for any additional calls (should not happen with correct mock)
            return MagicMock(content="", tool_calls=None)
            
        with patch.object(type(fake_llm), "ainvoke", side_effect=mock_ainvoke):
            result = await generate_node(lane_state, run_config)
        
        # Should be exactly 2 calls: extraction + rendering (no validation loop iterations)
        assert call_count == 2, f"Expected 2 LLM calls (extraction + rendering), got {call_count}"
        assert "diagram_content" in result
        assert result["diagram_content"] == "classDiagram\n  class A\n  class B"
        assert result.get("result_error") is None

@pytest.mark.unit
class TestBugFixes:
    async def test_bug1_gap_fill_insufficient_context(self, run_config):
        # Setup lane state with NO context chunks (will fail sufficiency)
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["full_context"] = [] 
        
        result = await gap_fill_node(lane_state, run_config)
        
        assert result.get("context_insufficient") is True
        assert "Insufficient context" in result.get("result_error", "")
        assert result.get("diagram_content") == ""

    async def test_bug2_validate_node_empty_guard(self, run_config):
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "too short"
        
        result = await validate_node(lane_state, run_config)
        
        # Should return empty dict (no changes to state)
        assert result == {}

    async def test_bug2_validate_node_structural_check(self, run_config, fake_llm, monkeypatch):
        # Test that validate_node rejects LLM output if it breaks structure
        lane_state = make_lane_state(DiagramType.CLASS)
        # Needs to be > 50 chars to pass the guard
        lane_state["diagram_content"] = "classDiagram\n  class AppController {\n    +handle() void\n  }\n" 

        
        # Mock LLM to return a broken diagram (no class keyword, etc.)
        fake_llm.response = "this is not mermaid"
        
        # Mock _check_structural: original is OK, validated is NOT
        def mock_check(raw, dtype):
            if "classDiagram" in raw: return True, ""
            return False, "broken structure"
        
        monkeypatch.setattr("app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes.check_structural", mock_check)
        
        result = await validate_node(lane_state, run_config)
    
        # Should discard 'validated' and keep original
        assert "class AppController" in result["diagram_content"]


    async def test_bug3_collect_result_elk_injection(self, run_config):
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["diagram_key"] = "cls"
        
        result = await collect_result_node(lane_state, run_config)
        
        content = result.get("result_content", "")
        assert content.startswith("---\nconfig:\n  layout: elk\n---\n")

    async def test_bug3_sanitize_node_no_elk_injection(self, run_config):
        # Sanitize node should NO LONGER inject ELK
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["diagram_content"] = "classDiagram\n  class A"
        
        result = await sanitize_node(lane_state, run_config)
        
        content = result.get("diagram_content", "")
        assert not content.startswith("---")

    async def test_design6_memory_fix_moved_to_render_check(self, run_config, monkeypatch):
        from unittest.mock import AsyncMock

        recorded_calls = []

        async def mock_record_episodic(store, project_id, repo_id, content, metadata=None):
            recorded_calls.append({"content": content, "metadata": metadata or {}})

        monkeypatch.setattr(
            "app.agents.DocSynthesizer.UMLDiagramAgent.generators.nodes.langmem_manager.record_episodic_memory",
            mock_record_episodic,
        )

        # Case: render_check_node success after attempt > 0
        lane_state = make_lane_state(DiagramType.CLASS)
        lane_state["render_fix_attempts"] = 1
        lane_state["render_error_history"] = ["error 1"]
        lane_state["diagram_content"] = "classDiagram\n  class A"
        lane_state["diagram_key"] = "cls"

        # Mock successful syntax check
        from app.agents.DocSynthesizer.UMLDiagramAgent.generators.mermaid import MermaidGenerator
        async def mock_check(self, content, dtype): return True, ""
        monkeypatch.setattr(MermaidGenerator, "check_syntax", mock_check)

        await render_check_node(lane_state, run_config)
        assert len(recorded_calls) == 1
        assert "render_fix" in recorded_calls[0]["metadata"].get("event", "")

    async def test_design8_clutter_check_triggers_llm(self, run_config, fake_llm, monkeypatch):
        lane_state = make_lane_state(DiagramType.CLASS)
        # 21 classes to trigger clutter check (> 20)
        lane_state["diagram_content"] = "\n".join([f"class Class{i}" for i in range(21)])
        lane_state["diagram_key"] = "cls"
        
        # Mock LLM to return a simplified diagram
        fake_llm.response = "classDiagram\n  class Simplified"
        
        # Mock tracer
        mock_tracer = MagicMock()
        run_config["configurable"]["tracer"] = mock_tracer
        
        result = await sanitize_node(lane_state, run_config)
        assert "Simplified" in result["diagram_content"]
        assert mock_tracer.llm_prompt.called
        assert mock_tracer.llm_response.called

def test_check_structural_is_importable_as_public():
    """check_structural must be importable without underscore prefix."""
    from app.agents.DocSynthesizer.UMLDiagramAgent.checker import check_structural
    ok, err = check_structural("classDiagram\n  class A", "class")
    assert isinstance(ok, bool)
    assert isinstance(err, str)

def test_check_structural_private_name_gone():
    """The private _check_structural name must no longer exist."""
    import app.agents.DocSynthesizer.UMLDiagramAgent.checker as checker_mod
    assert not hasattr(checker_mod, "_check_structural"), (
        "_check_structural should be renamed to check_structural"
    )
