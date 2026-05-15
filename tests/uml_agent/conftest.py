"""Shared test fixtures for UML diagram agent tests.

Provides:
- FakeKG          — async KG client returning canned rows.
- FakeChatModel   — deterministic LLM returning valid Mermaid.
- Helper builders — make_spec, make_config, make_state, make_shared_context.
"""

import copy
import json
import os
import sys
from typing import Any, Dict, List, Optional

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

# ---------------------------------------------------------------------------
# Ensure project root is on sys.path
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from app.agents.DocSynthesizer.UMLDiagramAgent.state import (
    DiagramSpec,
    DiagramType,
    DiagramsConfig,
    UMLDiagramAgentState,
    SpecificDiagramState,
    KGNodeChange,
    KGChangeSet,
)
from app.agents.DocSynthesizer.UMLDiagramAgent.tools import create_diagram_tools
from app.agents.DocSynthesizer.state import ContextChunk

# ── Constants ────────────────────────────────────────────────────────

REPO_ID = "repo://test/project"
ALL_TYPES = list(DiagramType)

# Universal canned rows — keywords satisfy ALL three sufficiency checks:
#   class/interface/name  (class)
#   function/method/call/entry  (sequence)
#   module/component/service/file/package  (architecture)
# Also carry ``uri`` and ``file_path`` so triage_node can build KGNodeChange records.
FAKE_KG_ROWS: List[Dict[str, Any]] = [
    {
        "uri": "node://test/controller",
        "name": "AppController",
        "kind": "CLASS",
        "type": "class",
        "file": "src/controller.py",
        "file_path": "src/controller.py",
        "summary": (
            "Main entry point module. Contains the controller class "
            "with interface methods that call service functions."
        ),
    },
    {
        "uri": "node://test/service",
        "name": "DataService",
        "kind": "MODULE",
        "type": "component",
        "file": "src/service/data.py",
        "file_path": "src/service/data.py",
        "summary": "Core service package for data processing functions.",
    },
]

VALID_MERMAID = (
    "```mermaid\n"
    "classDiagram\n"
    "    class Controller {\n"
    "        +handle() void\n"
    "    }\n"
    "    class Service {\n"
    "        +process() Result\n"
    "    }\n"
    "    Controller --> Service\n"
    "```"
)


# ── Fake implementations ─────────────────────────────────────────────


class FakeKG:
    """Async KG client that records calls and returns canned rows."""

    def __init__(self, rows: Optional[List[Dict]] = None):
        self.rows = rows if rows is not None else list(FAKE_KG_ROWS)
        self.calls: List[tuple] = []

    async def execute_query(
        self, query: str, params: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        self.calls.append((query, params or {}))
        return copy.deepcopy(self.rows)


class FakeChatModel(BaseChatModel):
    """Deterministic LLM that always returns a valid Mermaid block.

    - ``bind_tools`` returns *self* so gap-fill sees no tool_calls
      and exits immediately.
    - Both sync and async generation return the same canned response.
    - Can be configured with custom response for structural validation.
    """

    response: str = VALID_MERMAID
    response_map: Optional[Dict[str, str]] = None
    call_count: int = 0

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.call_count += 1
        
        # Check if there's a response map for this call
        if self.response_map:
            # Try to match based on message content
            for pattern, response in self.response_map.items():
                if any(pattern in str(msg.content) for msg in messages):
                    return ChatResult(
                        generations=[ChatGeneration(message=AIMessage(content=response))]
                    )
        
        return ChatResult(
            generations=[ChatGeneration(message=AIMessage(content=self.response))]
        )

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        return self._generate(messages)

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        """Return self — gap-fill gets a plain text reply (no tool_calls)."""
        return self

    def reset_call_count(self) -> None:
        """Reset the call counter for testing."""
        self.call_count = 0


class StructuralValidationMockLLM(FakeChatModel):
    """Mock LLM specifically for structural validation tests.
    
    Returns pre-defined responses based on diagram type and validation scenarios.
    This avoids real LLM calls for non-critical structural validation paths.
    """

    def __init__(self, **kwargs: Any):
        super().__init__(**kwargs)
        self.response_map = {
            # Validation responses for different diagram types
            "class": "classDiagram\n  class ValidClass {\n    +validMethod()\n  }",
            "sequence": "sequenceDiagram\n  participant A\n  participant B\n  A->>B: valid call",
            "architecture": "graph TD\n  A[Component A]\n  B[Component B]\n  A-->B",
            # Error scenarios
            "invalid": "this is not valid mermaid syntax",
            "empty": "",
            # Sanitization scenarios
            "cluttered": "classDiagram\n  " + "\n  ".join([f"class C{i}" for i in range(30)]),
            "simplified": "classDiagram\n  class SimplifiedView",
        }


# ── Pytest fixtures ──────────────────────────────────────────────────


@pytest.fixture
def fake_kg():
    return FakeKG()


@pytest.fixture
def fake_llm():
    return FakeChatModel()


@pytest.fixture
def structural_validation_llm():
    """Mock LLM for structural validation tests.
    
    Returns pre-defined responses based on diagram type and validation scenarios.
    This avoids real LLM calls for non-critical structural validation paths.
    """
    return StructuralValidationMockLLM()


@pytest.fixture
def tools(fake_kg):
    """Real LangChain tools backed by the fake KG."""
    return create_diagram_tools(kg_client=fake_kg)


@pytest.fixture
def run_config(fake_llm, tools):
    """``RunnableConfig`` dict expected by node functions."""
    return {"configurable": {"llm": fake_llm, "tools": tools}}


# ── Helper builders ──────────────────────────────────────────────────


def make_spec(
    dtype: DiagramType,
    scope: str = "whole repository",
    **overrides: Any,
) -> DiagramSpec:
    """Build a minimal ``DiagramSpec``."""
    base: Dict[str, Any] = {
        "type": dtype,
        "title": f"Test {dtype.value} diagram",
        "description": f"Auto-generated {dtype.value} test diagram",
        "scope": scope,
    }
    base.update(overrides)
    return base  # type: ignore[return-value]


def make_config(*types: DiagramType) -> DiagramsConfig:
    """Build a ``DiagramsConfig`` requesting the given diagram types."""
    return {"diagrams": {f"{dt.value}_diagram": make_spec(dt) for dt in types}}


def make_state(
    *types: DiagramType,
    update_mode: bool = False,
    existing_content: Optional[Dict[str, str]] = None,
    changed_files: Optional[List[str]] = None,
    changed_node_uris: Optional[List[str]] = None,
    kg_changeset: Optional[KGChangeSet] = None,
    diagrams_to_skip: Optional[Dict[str, str]] = None,
) -> UMLDiagramAgentState:
    """Build a minimal initial ``UMLDiagramAgentState``."""
    modified_nodes = [{"uri": u} for u in (changed_node_uris or [])]

    return {
        "repository_id": REPO_ID,
        "task_id": "test-task-001",
        "config": make_config(*types),
        "messages": [],
        "retrieved_context": [],
        "retrieval_rounds": 0,
        "context_sufficient": False,
        "repository_context": {},
        "current_step": "shared_retrieval",
        "diagram_content": {},
        "diagram_files": {},
        "update_mode": update_mode,
        "existing_diagram_content": existing_content or {},
        "changed_files": changed_files,
        "modified_nodes": modified_nodes,
        "added_nodes": [],
        "deleted_nodes": [],
        "kg_changeset": kg_changeset,
        "diagrams_to_skip": diagrams_to_skip,
        "error": None,
        "retry_count": 0,
    }


def make_shared_context() -> List[ContextChunk]:
    """Pre-populated shared context that passes all sufficiency checks."""
    return [
        ContextChunk(
            source="get_repository_overview",
            query="get_repository_overview(repo_id)",
            data=json.dumps({"name": "test-project", "languages": ["Python"]}),
            relevant_sections=[],
        ),
        ContextChunk(
            source="relational",
            query="batch:module_hierarchy",
            data=json.dumps(FAKE_KG_ROWS),
            relevant_sections=[],
        ),
    ]


def make_changeset(
    kinds: List[str],
    names: Optional[List[str]] = None,
    file_paths: Optional[List[str]] = None,
) -> KGChangeSet:
    """Build a ``KGChangeSet`` for triage / is_affected_by_changes tests."""
    changes: List[KGNodeChange] = []
    for i, kind in enumerate(kinds):
        changes.append(KGNodeChange(
            uri=f"node://test/{i}",
            kind=kind,
            name=(names[i] if names and i < len(names) else f"Node{i}"),
            file_path=(file_paths[i] if file_paths and i < len(file_paths) else f"src/node{i}.py"),
        ))
    return KGChangeSet(changes=changes, changed_kinds=list(set(kinds)))


def make_lane_state(
    dtype: DiagramType,
    scope: str = "whole repository",
    change_type: str = "full_generate",
    existing_content: str = "",
) -> SpecificDiagramState:
    """Build a minimal ``SpecificDiagramState`` for diagram lane tests."""
    spec = make_spec(dtype, scope=scope)
    return SpecificDiagramState(
        repository_id=REPO_ID,
        diagram_key=f"{dtype.value}_diagram",
        spec=spec,
        shared_context=make_shared_context(),
        repository_context={},
        update_mode=bool(existing_content),
        existing_content=existing_content,
        change_type=change_type,
        changed_uris=[],
        full_context=list(make_shared_context()),
        diagram_content="",
        render_fix_attempts=0,
        render_error=None,
        result_key="",
        result_content="",
        result_error=None,
    )
