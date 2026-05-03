"""Unit tests for per-type diagram strategies (generators/).

Covers:
- Strategy registry completeness (all 4 fields, including is_affected_by_changes)
- Retrieval calls (whole-repo vs. scoped, architecture named-subsystem scope)
- Context sufficiency checks (pass / fail)
- is_affected_by_changes (kind-level + per-instance scope filtering)
"""

import pytest

# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType, KGChangeSet
from app.agents.DocSynthesizer.UMLDiagramAgent.generators import STRATEGY_REGISTRY
from app.agents.DocSynthesizer.state import ContextChunk
from app.infrastructure.knowledge_graph import queries as kg_queries

from .conftest import make_spec, make_changeset, REPO_ID, ALL_TYPES


# ── Strategy registry ────────────────────────────────────────────────


class TestStrategyRegistry:
    """All diagram types are registered with well-formed strategies."""

    def test_all_types_registered(self):
        for dt in ALL_TYPES:
            assert dt in STRATEGY_REGISTRY, f"{dt.value} missing from registry"

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    def test_all_four_fields_present_and_callable(self, dtype):
        s = STRATEGY_REGISTRY[dtype]
        assert callable(s.get_retrieval_calls)
        assert callable(s.is_context_sufficient)
        assert callable(s.is_affected_by_changes)
        assert isinstance(s.generation_guidance, str) and len(s.generation_guidance) > 50


# ── Retrieval calls ──────────────────────────────────────────────────


class TestRetrievalCalls:
    """get_retrieval_calls returns correct (label, tool, args) tuples."""

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    def test_whole_repo_returns_at_least_one_call(self, dtype):
        calls = STRATEGY_REGISTRY[dtype].get_retrieval_calls(
            REPO_ID, make_spec(dtype),
        )
        assert len(calls) >= 1
        for label, tool_name, args in calls:
            assert isinstance(label, str)
            assert isinstance(tool_name, str)
            assert isinstance(args, dict)

    def test_class_specific_scope_adds_relationships(self):
        calls = STRATEGY_REGISTRY[DiagramType.CLASS].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.CLASS, scope="UserService"),
        )
        tool_names = [c[1] for c in calls]
        assert "get_class_relationships" in tool_names

    def test_class_whole_repo_no_relationships_call(self):
        calls = STRATEGY_REGISTRY[DiagramType.CLASS].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.CLASS, scope="whole repository"),
        )
        tool_names = [c[1] for c in calls]
        assert "get_class_relationships" not in tool_names

    def test_class_includes_module_hierarchy_query(self):
        calls = STRATEGY_REGISTRY[DiagramType.CLASS].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.CLASS),
        )
        labels = [c[0] for c in calls]
        assert "module_hierarchy" in labels

    def test_sequence_specific_scope_adds_call_chain(self):
        calls = STRATEGY_REGISTRY[DiagramType.SEQUENCE].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.SEQUENCE, scope="process_request"),
        )
        tool_names = [c[1] for c in calls]
        assert "get_call_chain" in tool_names

    def test_sequence_scope_uses_repo_name_resolution_contract(self):
        calls = STRATEGY_REGISTRY[DiagramType.SEQUENCE].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.SEQUENCE, scope="process_request"),
        )
        by_label = {label: (tool, args) for label, tool, args in calls}

        scope_tool, scope_args = by_label["scope_function_body"]
        assert scope_tool == "cypher_query"
        assert scope_args["query"].strip() == kg_queries.function_body_by_name().strip()

        chain_tool, chain_args = by_label["call_chain"]
        assert chain_tool == "get_call_chain"
        assert chain_args["repo_id"] == REPO_ID
        assert chain_args["function_name"] == "process_request"
        assert chain_args["direction"] == "outbound"

    def test_sequence_whole_repo_no_call_chain(self):
        calls = STRATEGY_REGISTRY[DiagramType.SEQUENCE].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.SEQUENCE),
        )
        tool_names = [c[1] for c in calls]
        assert "get_call_chain" not in tool_names

    def test_architecture_always_fetches_components(self):
        calls = STRATEGY_REGISTRY[DiagramType.ARCHITECTURE].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.ARCHITECTURE),
        )
        tool_names = [c[1] for c in calls]
        assert "get_architecture_components" in tool_names

    def test_architecture_includes_module_hierarchy_query(self):
        calls = STRATEGY_REGISTRY[DiagramType.ARCHITECTURE].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.ARCHITECTURE),
        )
        labels = [c[0] for c in calls]
        assert "module_hierarchy" in labels

    def test_architecture_named_subsystem_adds_scoped_query(self):
        """A non-conceptual scope (e.g. 'messaging layer') should trigger
        an extra ``scoped_architecture_components`` cypher query."""
        calls = STRATEGY_REGISTRY[DiagramType.ARCHITECTURE].get_retrieval_calls(
            REPO_ID, make_spec(DiagramType.ARCHITECTURE, scope="messaging layer"),
        )
        labels = [c[0] for c in calls]
        assert "scoped_components" in labels

    def test_architecture_conceptual_scope_no_scoped_query(self):
        """Conceptual view types (c4container, deployment, etc.) must NOT
        trigger the extra scoped-components query."""
        for scope in ("c4container", "deployment view", "logical", "whole repo"):
            calls = STRATEGY_REGISTRY[DiagramType.ARCHITECTURE].get_retrieval_calls(
                REPO_ID, make_spec(DiagramType.ARCHITECTURE, scope=scope),
            )
            labels = [c[0] for c in calls]
            assert "scoped_components" not in labels, (
                f"Unexpected scoped_components call for conceptual scope '{scope}'"
            )


# ── Context sufficiency ──────────────────────────────────────────────


def _chunks(text: str) -> list:
    """Wrap a single text string as a one-element context chunk list."""
    return [ContextChunk(source="test", query="q", data=text, relevant_sections=[])]


class TestContextSufficiency:
    """is_context_sufficient correctly classifies good vs. bad context."""

    @pytest.mark.parametrize(
        "dtype,text",
        [
            (DiagramType.CLASS, "Found 3 class definitions and 1 interface"),
            (DiagramType.SEQUENCE, "entry point function with method call chain"),
            (DiagramType.ARCHITECTURE, "module structure: service components, file layout"),
        ],
        ids=["class", "sequence", "architecture"],
    )
    def test_sufficient(self, dtype, text):
        ok, reason = STRATEGY_REGISTRY[dtype].is_context_sufficient(_chunks(text))
        assert ok is True
        assert reason == ""

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    def test_empty_context_fails(self, dtype):
        ok, reason = STRATEGY_REGISTRY[dtype].is_context_sufficient([])
        assert ok is False
        assert len(reason) > 0

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    def test_irrelevant_data_fails(self, dtype):
        ok, _ = STRATEGY_REGISTRY[dtype].is_context_sufficient(
            _chunks("nothing useful xyz 12345"),
        )
        assert ok is False


# ── is_affected_by_changes ───────────────────────────────────────────


class TestIsAffectedByChanges:
    """Per-type is_affected_by_changes: kind-level + per-instance scope check."""

    # -- Architecture (kind-level only) --

    def test_arch_affected_when_module_changed(self):
        cs = make_changeset(["MODULE"])
        assert STRATEGY_REGISTRY[DiagramType.ARCHITECTURE].is_affected_by_changes(
            cs, make_spec(DiagramType.ARCHITECTURE),
        )

    def test_arch_affected_when_class_changed(self):
        cs = make_changeset(["CLASS"])
        assert STRATEGY_REGISTRY[DiagramType.ARCHITECTURE].is_affected_by_changes(
            cs, make_spec(DiagramType.ARCHITECTURE),
        )

    def test_arch_not_affected_by_empty_changeset(self):
        cs = KGChangeSet(changes=[], changed_kinds=[])
        assert not STRATEGY_REGISTRY[DiagramType.ARCHITECTURE].is_affected_by_changes(
            cs, make_spec(DiagramType.ARCHITECTURE),
        )

    def test_arch_affected_regardless_of_scope_keyword(self):
        """Architecture diagrams don't do scope narrowing — any relevant kind
        triggers regeneration even for named scopes."""
        cs = make_changeset(["MODULE"])
        for scope in ("messaging layer", "auth service", "c4container"):
            assert STRATEGY_REGISTRY[DiagramType.ARCHITECTURE].is_affected_by_changes(
                cs, make_spec(DiagramType.ARCHITECTURE, scope=scope),
            ), f"Expected affected for scope='{scope}'"

    # -- Class (kind + scope) --

    def test_class_affected_whole_repo_when_class_changed(self):
        cs = make_changeset(["CLASS"])
        assert STRATEGY_REGISTRY[DiagramType.CLASS].is_affected_by_changes(
            cs, make_spec(DiagramType.CLASS),
        )

    def test_class_not_affected_when_only_module_changed(self):
        cs = make_changeset(["MODULE"])
        assert not STRATEGY_REGISTRY[DiagramType.CLASS].is_affected_by_changes(
            cs, make_spec(DiagramType.CLASS),
        )

    def test_class_scoped_affected_when_scope_in_name(self):
        cs = make_changeset(["CLASS"], names=["UserService"])
        assert STRATEGY_REGISTRY[DiagramType.CLASS].is_affected_by_changes(
            cs, make_spec(DiagramType.CLASS, scope="UserService"),
        )

    def test_class_scoped_not_affected_when_scope_not_in_changes(self):
        cs = make_changeset(["CLASS"], names=["AppController"], file_paths=["src/ctrl.py"])
        assert not STRATEGY_REGISTRY[DiagramType.CLASS].is_affected_by_changes(
            cs, make_spec(DiagramType.CLASS, scope="UserService"),
        )

    def test_class_scoped_affected_via_file_path_match(self):
        cs = make_changeset(["CLASS"], names=["Foo"], file_paths=["src/userservice/core.py"])
        assert STRATEGY_REGISTRY[DiagramType.CLASS].is_affected_by_changes(
            cs, make_spec(DiagramType.CLASS, scope="userservice"),
        )

    # -- Sequence (kind + scope) --

    def test_seq_affected_whole_repo_when_function_changed(self):
        cs = make_changeset(["FUNCTION"])
        assert STRATEGY_REGISTRY[DiagramType.SEQUENCE].is_affected_by_changes(
            cs, make_spec(DiagramType.SEQUENCE),
        )

    def test_seq_not_affected_when_only_module_changed(self):
        cs = make_changeset(["MODULE"])
        assert not STRATEGY_REGISTRY[DiagramType.SEQUENCE].is_affected_by_changes(
            cs, make_spec(DiagramType.SEQUENCE),
        )

    def test_seq_scoped_affected_when_scope_in_name(self):
        cs = make_changeset(["FUNCTION"], names=["process_request"])
        assert STRATEGY_REGISTRY[DiagramType.SEQUENCE].is_affected_by_changes(
            cs, make_spec(DiagramType.SEQUENCE, scope="process_request"),
        )

    def test_seq_scoped_not_affected_when_scope_not_in_changes(self):
        cs = make_changeset(["FUNCTION"], names=["handle_login"])
        assert not STRATEGY_REGISTRY[DiagramType.SEQUENCE].is_affected_by_changes(
            cs, make_spec(DiagramType.SEQUENCE, scope="process_request"),
        )

    def test_mixed_kinds_only_relevant_kind_triggers(self):
        """class diagram: MODULE change alone → False; CLASS + MODULE → True."""
        cs_module_only = make_changeset(["MODULE"])
        cs_mixed = make_changeset(["MODULE", "CLASS"])
        strategy = STRATEGY_REGISTRY[DiagramType.CLASS]
        spec = make_spec(DiagramType.CLASS)
        assert not strategy.is_affected_by_changes(cs_module_only, spec)
        assert strategy.is_affected_by_changes(cs_mixed, spec)

