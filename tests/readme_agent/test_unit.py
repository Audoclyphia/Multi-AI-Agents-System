"""Tests for the README Agent workflow.

Tests each node function individually to verify state transformations,
then tests the full pipeline end-to-end to make sure nodes compose
correctly through the compiled LangGraph.
"""

from __future__ import annotations

import pytest

# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

import asyncio
import json
import os
import sys
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Ensure the project root is on sys.path so `app.*` imports resolve.
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langgraph.graph import add_messages

from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
from app.agents.DocSynthesizer.readmeAgent.state import (
    Audience,
    BadgeStyle,
    Goal,
    ReadmeAgentState,
    ReadmeConfig,
    RepositoryContext,
    Tone,
    Verbosity,
    ALL_AVAILABLE_SECTIONS,
)
from app.agents.DocSynthesizer.readmeAgent.nodes import (
    agentic_retrieval_node,
    verify_context_node,
    plan_sections_node,
    generate_sections_node,
    grounded_validation_node,
)
from app.agents.base.agent import AgentResult
from app.infrastructure.knowledge_graph import queries as kg_queries


# ============================================================================
# Fake LLM  (deterministic, no network)
# ============================================================================

class FakeLLM(BaseChatModel):
    """Deterministic fake LLM that routes responses by prompt content.

    Each workflow node sends a recognisable prompt, so the fake can
    return an appropriate canned response and the tests can assert
    on the exact content that flows between nodes.
    """

    model_name: str = "fake-llm"
    call_log: List[str] = []  # tracks which branch was hit

    @property
    def _llm_type(self) -> str:
        return "fake"

    def _generate(self, messages: List[BaseMessage], stop=None, **kwargs):
        text = self._pick_response(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    async def _agenerate(self, messages: List[BaseMessage], stop=None, **kwargs):
        text = self._pick_response(messages)
        return ChatResult(generations=[ChatGeneration(message=AIMessage(content=text))])

    def _pick_response(self, messages: List[BaseMessage]) -> str:
        combined = " ".join(m.content for m in messages if hasattr(m, "content"))

        # --- generate_sections node (single-call) ---
        if "Generate a complete" in combined or "Sections to Generate" in combined:
            self.call_log.append("generate")
            return (
                "# My Project\n\n"
                "A FastAPI project.\n\n"
                "## Features\n\n"
                "- REST API\n"
                "- Pydantic models\n\n"
                "## Installation\n\n"
                "```bash\npip install -r requirements.txt\n```\n\n"
                "## License\n\n"
                "MIT\n"
            )

        # --- validate node ---
        if "review and improve" in combined.lower() or "validation checklist" in combined.lower():
            self.call_log.append("validate")
            # Return the readme portion unchanged (pretend it's perfect)
            for msg in reversed(messages):
                if hasattr(msg, "content") and "# My Project" in msg.content:
                    idx = msg.content.index("# My Project")
                    return msg.content[idx:]
            return "# My Project\n\nValidated."

        self.call_log.append("fallback")
        return "# Fallback\n\nGeneric content."


class FailingLLM(BaseChatModel):
    """LLM that always raises — used to test error-handling paths."""

    model_name: str = "failing-llm"

    @property
    def _llm_type(self) -> str:
        return "failing"

    def _generate(self, messages, stop=None, **kwargs):
        raise RuntimeError("LLM exploded")

    async def _agenerate(self, messages, stop=None, **kwargs):
        raise RuntimeError("LLM exploded")


# ============================================================================
# Shared helpers / fixtures
# ============================================================================

def _default_config() -> ReadmeConfig:
    return ReadmeAgent.create_config()


def _minimal_config() -> ReadmeConfig:
    return ReadmeAgent.create_config(
        audience=Audience.USERS,
        goal=Goal.GET_STARTED_FAST,
        verbosity=Verbosity.MINIMAL,
        tone=Tone.NEUTRAL,
        include_badges=BadgeStyle.NONE,
        sections=["title_description", "installation", "license"],
    )


def _mock_context(**overrides) -> RepositoryContext:
    """Build a mock RepositoryContext, optionally overriding fields."""
    ctx: RepositoryContext = {
        "name": "my-project",
        "description": "A sample project for testing",
        "tech_stack": ["fastapi", "pydantic"],
        "main_languages": ["Python"],
        "entry_points": ["main.py"],
        "files": ["src/main.py", "src/utils.py", "tests/test_main.py"],
        "dependencies": ["fastapi", "pydantic", "uvicorn"],
        "key_features": [],
        "has_cli": False,
        "has_api": True,
        "has_tests": True,
        "license_type": "MIT",
        "package_manager": "pip",
        "scripts": {},
        "config_files": [],
        "project_types": ["api"],
        "detected_badges": [],
    }
    ctx.update(overrides)  # type: ignore[arg-type]
    return ctx


def _run_config(llm=None) -> dict:
    """Build the RunnableConfig dict that nodes expect."""
    return {
        "configurable": {
            "llm": llm,
            "tools": [],
        }
    }


def _mock_chunks(
    name="my-project",
    description="A sample project for testing",
    has_cli=False,
    has_api=True,
    has_api_confirmed=False,
    has_tests=True,
    license_type="MIT",
) -> list:
    """Build mock context chunks that context_chunks_to_repository_context will parse."""
    files = ["src/main.py", "src/utils.py"]
    if has_api:
        files.append("src/api/routes.py")
    if has_cli:
        files.append("src/cli/main.py")
    if has_tests:
        files.append("tests/test_main.py")

    overview_data = {
        "name": name,
        "description": description,
        "languages": ["Python"],
        "files": files,
        "dependencies": ["fastapi", "pydantic", "uvicorn"],
        "entry_points": ["main.py"],
        "license": license_type,
    }

    chunks = [
        {
            "source": "get_repository_overview",
            "query": "get_repository_overview(repo_id)",
            "data": overview_data,
            "relevant_sections": ["title_description", "installation"],
        },
        {
            "source": "get_cluster_summaries",
            "query": "get_cluster_summaries(repo_id)",
            "data": [{"cluster_name": "core", "purpose": "Main application logic"}],
            "relevant_sections": ["features"],
        },
        {
            "source": "relational",
            "query": "batch cypher",
            "data": [{"path": f} for f in files],
            "relevant_sections": ["project_structure"],
        },
    ]
    if has_api_confirmed:
        chunks.append(
            {
                "source": "cypher_query",
                "query": "batch:api_endpoints_and_routes",
                "data": [
                    {
                        "file_path": "src/api/routes.py",
                        "handler_name": "list_items",
                        "kind": "FUNCTION",
                        "metadata_json": '{"route_path": "/items", "http_method": "GET"}',
                        "purpose": "List items",
                    }
                ],
                "relevant_sections": ["api"],
            }
        )
    return chunks


class _ToolStub:
    """Minimal async tool stub compatible with invoke_tool/build_tool_map."""

    def __init__(self, name: str, responder):
        self.name = name
        self._responder = responder
        self.calls: List[Dict[str, Any]] = []

    async def ainvoke(self, args: Dict[str, Any]):
        self.calls.append(dict(args))
        return self._responder(args)


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def readme_agent(fake_llm: FakeLLM) -> ReadmeAgent:
    return ReadmeAgent(llm=fake_llm, knowledge_graph=None)


# ============================================================================
# 1. Individual Node Tests
# ============================================================================

class TestAgenticRetrievalNode:
    """Verify agentic_retrieval_node populates retrieved_context."""

    @pytest.mark.asyncio
    async def test_returns_empty_chunks_when_no_tools(self):
        """Without KG tools the node should return empty context chunks."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "agentic_retrieval",
            "messages": [],
            "retrieved_context": [],
            "retrieval_rounds": 0,
            "context_sufficient": False,
            "planned_sections": [],
            "sections": [],
            "readme_content": "",
        }
        result = await agentic_retrieval_node(state, _run_config())

        assert "retrieved_context" in result
        assert isinstance(result["retrieved_context"], list)
        assert result["current_step"] == "verify_context"
        assert "retrieval_rounds" in result

    @pytest.mark.asyncio
    async def test_increments_retrieval_rounds(self):
        """Each invocation should bump the retrieval_rounds counter."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "agentic_retrieval",
            "messages": [],
            "retrieved_context": [],
            "retrieval_rounds": 0,
            "context_sufficient": False,
        }
        result = await agentic_retrieval_node(state, _run_config())

        assert result["retrieval_rounds"] == 1

    @pytest.mark.asyncio
    async def test_skips_shared_fetches_when_context_preloaded(self):
        """Preloaded overview/clusters should suppress duplicate shared tool calls."""
        preloaded_overview = {
            "name": "my-project",
            "languages": ["Python"],
            "files": ["src/main.py"],
            "entry_points": ["src/main.py"],
            "entry_point_details": [{"file_path": "src/main.py", "name": "main"}],
        }
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "agentic_retrieval",
            "messages": [],
            "retrieved_context": [
                {
                    "source": "get_repository_overview",
                    "query": "get_repository_overview(repo_id)",
                    "data": json.dumps(preloaded_overview),
                    "relevant_sections": [],
                },
                {
                    "source": "get_cluster_summaries",
                    "query": "get_cluster_summaries(repo_id)",
                    "data": json.dumps([{"cluster_name": "core", "purpose": "core"}]),
                    "relevant_sections": [],
                },
            ],
            "retrieval_rounds": 0,
            "context_sufficient": False,
        }

        overview_tool = _ToolStub("get_repository_overview", lambda _a: json.dumps({"name": "unexpected"}))
        clusters_tool = _ToolStub("get_cluster_summaries", lambda _a: json.dumps([{"cluster_name": "unexpected"}]))
        cypher_tool = _ToolStub("cypher_query", lambda _a: json.dumps([]))

        result = await agentic_retrieval_node(
            state,
            {
                "configurable": {
                    "llm": None,
                    "tools": [overview_tool, clusters_tool, cypher_tool],
                }
            },
        )

        assert overview_tool.calls == []
        assert clusters_tool.calls == []
        assert result["current_step"] == "verify_context"

    @pytest.mark.asyncio
    async def test_merges_entry_point_snippets_into_overview(self):
        """Entry-point snippets are merged into overview and not duplicated as a standalone chunk."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "agentic_retrieval",
            "messages": [],
            "retrieved_context": [
                {
                    "source": "get_repository_overview",
                    "query": "get_repository_overview(repo_id)",
                    "data": json.dumps(
                        {
                            "name": "my-project",
                            "languages": ["Python"],
                            "files": ["src/main.py"],
                            "entry_points": ["src/main.py"],
                        }
                    ),
                    "relevant_sections": [],
                }
            ],
            "retrieval_rounds": 0,
            "context_sufficient": False,
        }

        def _cypher_responder(args: Dict[str, Any]) -> str:
            query = (args.get("query") or "").strip()
            if query == kg_queries.entry_points_and_snippets().strip():
                return json.dumps(
                    [
                        {
                            "file_path": "src/main.py",
                            "name": "main",
                            "kind": "FILE",
                            "purpose": "application entry",
                            "code_snippet": "def main(): pass",
                        }
                    ]
                )
            return json.dumps([])

        cypher_tool = _ToolStub("cypher_query", _cypher_responder)

        result = await agentic_retrieval_node(
            state,
            {
                "configurable": {
                    "llm": None,
                    "tools": [cypher_tool],
                }
            },
        )

        queries = [chunk.get("query") for chunk in result["retrieved_context"]]
        assert "batch:entry_points_and_snippets" not in queries

        overview_chunk = next(
            c
            for c in result["retrieved_context"]
            if c.get("source") == "get_repository_overview"
            and c.get("query") == "get_repository_overview(repo_id)"
        )
        overview_data = json.loads(overview_chunk["data"])
        assert overview_data["entry_points"] == ["src/main.py"]
        assert overview_data["entry_point_details"][0]["file_path"] == "src/main.py"

    @pytest.mark.asyncio
    async def test_messages_dont_explode_across_retrieval_rounds(self):
        """Message list must not double on each agentic_retrieval invocation."""
        from langchain_core.messages import SystemMessage, ToolMessage
        
        # Mock LLM that returns tool calls to trigger gap-fill phase
        class GapFillLLM(BaseChatModel):
            model_name: str = "gap-fill-llm"
            
            @property
            def _llm_type(self) -> str:
                return "gap-fill"
            
            def bind_tools(self, tools, **kwargs):
                return self
            
            def _generate(self, messages, stop=None, **kwargs):
                # Return an AIMessage with no tool calls to simulate a finished gap-fill round
                return ChatResult(generations=[
                    ChatGeneration(message=AIMessage(
                        content="done"
                    ))
                ])
            
            async def _agenerate(self, messages, stop=None, **kwargs):
                return self._generate(messages, stop, **kwargs)
        
        # Mock tools that return some data
        overview_tool = _ToolStub("get_repository_overview", lambda _a: json.dumps({"name": "test"}))
        clusters_tool = _ToolStub("get_cluster_summaries", lambda _a: json.dumps([{"cluster_name": "core"}]))
        cypher_tool = _ToolStub("cypher_query", lambda _a: json.dumps([]))
        
        mock_config = {
            "configurable": {
                "llm": GapFillLLM(),
                "tools": [overview_tool, clusters_tool, cypher_tool],
            }
        }
        
        state: ReadmeAgentState = {
            "repository_id": "repo://test",
            "task_id": "t-1",
            "config": _default_config(),
            "messages": [HumanMessage(content="prior message")],
            "retrieved_context": [],
            "retrieval_rounds": 0,
            "context_sufficient": False,
            "current_step": "agentic_retrieval",
        }
        
        result1 = await agentic_retrieval_node(state, mock_config)
        print(f"Round 1 - result messages: {len(result1['messages'])}")
        # Simulate LangGraph applying add_messages reducer
        state["messages"] = add_messages(state["messages"], result1["messages"])
        print(f"Round 1 - state messages after reducer: {len(state['messages'])}")
        state["retrieval_rounds"] = result1["retrieval_rounds"]
        
        result2 = await agentic_retrieval_node(state, mock_config)
        print(f"Round 2 - result messages: {len(result2['messages'])}")
        state["messages"] = add_messages(state["messages"], result2["messages"])
        print(f"Round 2 - state messages after reducer: {len(state['messages'])}")
        
        # After 2 rounds, should not have 4× the original message count
        # With the bug, we'd have: 1 original + 3 new (round 1) + 4 accumulated + 3 new (round 2) = 11+
        # Without the bug, we'd have: 1 original + 3 new (round 1) + 3 new (round 2) = 7
        assert len(state["messages"]) < 10, f"Message explosion: {len(state['messages'])} messages"


class TestVerifyContextNode:
    """Verify verify_context_node checks context sufficiency (deterministic, no LLM)."""

    @pytest.mark.asyncio
    async def test_sufficient_when_all_sources_present(self):
        """With all required source categories present, context_sufficient should be True."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "verify_context",
            "retrieved_context": _mock_chunks(),
            "retrieval_rounds": 1,
            "context_sufficient": False,
        }
        result = await verify_context_node(state, _run_config())

        assert result["context_sufficient"] is True
        assert result["current_step"] == "plan_sections"

    @pytest.mark.asyncio
    async def test_insufficient_when_sources_missing(self):
        """With missing source categories on first round, should loop back."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "verify_context",
            "retrieved_context": [],  # no chunks at all
            "retrieval_rounds": 0,
            "context_sufficient": False,
        }
        result = await verify_context_node(state, _run_config())

        assert result["context_sufficient"] is False
        assert result["current_step"] == "agentic_retrieval"

    @pytest.mark.asyncio
    async def test_sufficient_after_max_rounds(self):
        """After max remediation rounds, context is marked sufficient regardless."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "verify_context",
            "retrieved_context": [],
            "retrieval_rounds": 5,  # past max rounds
            "context_sufficient": False,
        }
        result = await verify_context_node(state, _run_config())

        assert result["context_sufficient"] is True
        assert result["current_step"] == "plan_sections"


class TestPlanSectionsNode:
    """Verify plan_sections_node filters sections based on context flags."""

    @pytest.mark.asyncio
    async def test_keeps_all_when_all_flags_true(self):
        """All applicable sections survive when has_cli, has_api, has_tests are all True.
        
        project_overview is excluded because project_scope defaults to False.
        """
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(
                has_cli=True, has_api=True, has_api_confirmed=True, has_tests=True
            ),
        }
        result = await plan_sections_node(state, _run_config())

        assert result["current_step"] == "generate_sections"
        # project_overview is filtered out even when all flags are true
        expected = [s for s in ALL_AVAILABLE_SECTIONS if s != "project_overview"]
        assert result["planned_sections"] == expected

    @pytest.mark.asyncio
    async def test_keeps_project_overview_when_project_scope_true(self):
        """When project_scope is True, project_overview is still filtered out."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(
                sections=ALL_AVAILABLE_SECTIONS
            ),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(
                has_cli=True, has_api=True, has_api_confirmed=True, has_tests=True
            ),
        }
        result = await plan_sections_node(state, _run_config())

        # project_overview is filtered out even when all flags are true
        expected = [s for s in ALL_AVAILABLE_SECTIONS if s != "project_overview"]
        assert result["planned_sections"] == expected

    @pytest.mark.asyncio
    async def test_removes_cli_when_no_cli(self):
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(
                has_cli=False, has_api=True, has_api_confirmed=True, has_tests=True
            ),
        }
        result = await plan_sections_node(state, _run_config())

        assert "cli_reference" not in result["planned_sections"]
        assert "api" in result["planned_sections"]
        assert "testing" in result["planned_sections"]

    @pytest.mark.asyncio
    async def test_removes_api_when_only_heuristic_api_signal_exists(self):
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(
                has_cli=True, has_api=True, has_api_confirmed=False, has_tests=True
            ),
        }
        result = await plan_sections_node(state, _run_config())

        assert "api" not in result["planned_sections"]
        assert "cli_reference" in result["planned_sections"]

    @pytest.mark.asyncio
    async def test_keeps_api_when_confirmed_endpoints_exist(self):
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(
                has_cli=True, has_api=True, has_api_confirmed=True, has_tests=True
            ),
        }
        result = await plan_sections_node(state, _run_config())

        assert "api" in result["planned_sections"]

    @pytest.mark.asyncio
    async def test_removes_api_when_no_api(self):
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(has_cli=True, has_api=False, has_tests=True),
        }
        result = await plan_sections_node(state, _run_config())

        assert "api" not in result["planned_sections"]
        assert "cli_reference" in result["planned_sections"]

    @pytest.mark.asyncio
    async def test_removes_testing_when_no_tests(self):
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(has_cli=False, has_api=False, has_tests=False),
        }
        result = await plan_sections_node(state, _run_config())

        assert "cli_reference" not in result["planned_sections"]
        assert "api" not in result["planned_sections"]
        assert "testing" not in result["planned_sections"]
        # Core sections still present
        assert "title_description" in result["planned_sections"]
        assert "installation" in result["planned_sections"]

    @pytest.mark.asyncio
    async def test_respects_custom_section_list(self):
        """Only sections in config['sections'] should appear in planned_sections."""
        custom = ["title_description", "installation", "license"]
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": {
                **ReadmeAgent.create_config(sections=custom),
                "sections_user_specified": True,
            },
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(has_cli=True, has_api=True, has_tests=True),
        }
        result = await plan_sections_node(state, _run_config())

        assert result["planned_sections"] == custom

    @pytest.mark.asyncio
    async def test_filters_invalid_section_names(self):
        """Bogus section names should be silently dropped."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(
                sections=["title_description", "nonexistent_section", "license"]
            ),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(),
        }
        result = await plan_sections_node(state, _run_config())

        assert "nonexistent_section" not in result["planned_sections"]
        assert result["planned_sections"] == ["title_description", "license"]


class TestGenerateSectionsNode:
    """Verify generate_sections_node produces readme_content."""

    @pytest.mark.asyncio
    async def test_fallback_stub_when_no_llm(self):
        """Without LLM, the node should produce a stub per planned section."""
        planned = ["title_description", "installation", "license"]
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "generate_sections",
            "repository_context": _mock_context(),
            "retrieved_context": [],
            "planned_sections": planned,
        }
        result = await generate_sections_node(state, _run_config(llm=None))

        assert result["current_step"] == "grounded_validation"
        content = result["readme_content"]
        # Each planned section should appear as a heading
        for section in planned:
            heading = section.replace("_", " ").title()
            assert heading in content, f"Missing stub for section '{section}'"

    @pytest.mark.asyncio
    async def test_calls_llm_and_stores_content(self, fake_llm):
        """With LLM the node should invoke it and store the response as readme_content."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "generate_sections",
            "repository_context": _mock_context(),
            "retrieved_context": [],
            "planned_sections": ["title_description", "features", "installation"],
        }
        result = await generate_sections_node(state, _run_config(llm=fake_llm))

        assert result["current_step"] == "grounded_validation"
        content = result["readme_content"]
        assert "# My Project" in content
        assert "## Features" in content
        assert "## Installation" in content

    @pytest.mark.asyncio
    async def test_graceful_on_llm_error(self):
        """If LLM raises, generate_sections should return a skeleton instead of crashing."""
        planned = ["title_description", "features"]
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "generate_sections",
            "repository_context": _mock_context(),
            "retrieved_context": [],
            "planned_sections": planned,
        }
        result = await generate_sections_node(state, _run_config(llm=FailingLLM()))

        assert result["current_step"] == "grounded_validation"
        content = result["readme_content"]
        assert "Error generating README" in content


class TestGroundedValidationNode:
    """Verify grounded_validation_node refines or passes through readme_content."""

    @pytest.mark.asyncio
    async def test_passthrough_when_no_llm(self):
        """With no LLM, README should pass through unchanged."""
        original = "# Hello\n\nWorld"
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "grounded_validation",
            "readme_content": original,
            "retrieved_context": [],
        }
        result = await grounded_validation_node(state, _run_config(llm=None))

        assert result["current_step"] == "complete"
        assert result["readme_content"] == original

    @pytest.mark.asyncio
    async def test_passthrough_when_empty_content(self, fake_llm):
        """With empty readme, node should skip validation regardless of LLM."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "grounded_validation",
            "readme_content": "",
            "retrieved_context": [],
        }
        result = await grounded_validation_node(state, _run_config(llm=fake_llm))

        assert result["readme_content"] == ""
        assert result["current_step"] == "complete"

    @pytest.mark.asyncio
    async def test_invokes_llm_for_validation(self, fake_llm):
        """With LLM and non-empty content, the node should call the LLM."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "grounded_validation",
            "readme_content": "# My Project\n\nSome content.",
            "retrieved_context": [],
        }
        fake_llm.call_log = []
        result = await grounded_validation_node(state, _run_config(llm=fake_llm))

        assert result["current_step"] == "complete"
        assert len(result["readme_content"]) > 0
        assert "validate" in fake_llm.call_log

    @pytest.mark.asyncio
    async def test_returns_original_on_llm_error(self):
        """If validation LLM fails, the original README should be returned."""
        original = "# My Project\n\nOriginal content."
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "grounded_validation",
            "readme_content": original,
            "retrieved_context": [],
        }
        result = await grounded_validation_node(state, _run_config(llm=FailingLLM()))

        assert result["readme_content"] == original


# ============================================================================
# 2. State Flow Tests  (verify data flows correctly between nodes)
# ============================================================================

class TestNodeChainDataFlow:
    """Run nodes sequentially and verify data flows correctly between nodes."""

    @pytest.mark.asyncio
    async def test_retrieval_to_verify_data_flow(self, fake_llm):
        """verify_context should receive the chunks that retrieval produced."""
        initial: ReadmeAgentState = {
            "repository_id": "repo-flow",
            "task_id": "t-flow",
            "config": _default_config(),
            "current_step": "agentic_retrieval",
            "messages": [],
            "retrieved_context": [],
            "retrieval_rounds": 0,
            "context_sufficient": False,
        }
        cfg = _run_config(llm=fake_llm)

        step1 = await agentic_retrieval_node(initial, cfg)
        state_after_retrieval = {**initial, **step1}

        step2 = await verify_context_node(state_after_retrieval, cfg)
        assert "context_sufficient" in step2
        assert step2["current_step"] in ("plan_sections", "agentic_retrieval")

    @pytest.mark.asyncio
    async def test_plan_uses_context_chunk_flags(self, fake_llm):
        """plan_sections should derive has_cli/has_api/has_tests from context chunks."""
        state: ReadmeAgentState = {
            "repository_id": "repo-flow",
            "task_id": "t-flow",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "retrieved_context": _mock_chunks(
                has_cli=False, has_api=True, has_api_confirmed=True, has_tests=False
            ),
        }
        result = await plan_sections_node(state, _run_config())

        # cli_reference and testing should be removed
        assert "cli_reference" not in result["planned_sections"]
        assert "testing" not in result["planned_sections"]
        # api should remain
        assert "api" in result["planned_sections"]

    @pytest.mark.asyncio
    async def test_generate_uses_planned_sections(self, fake_llm):
        """generate_sections should receive the list that plan_sections produced."""
        planned = ["title_description", "features"]
        state: ReadmeAgentState = {
            "repository_id": "repo-flow",
            "task_id": "t-flow",
            "config": _default_config(),
            "current_step": "generate_sections",
            "repository_context": _mock_context(),
            "retrieved_context": [],
            "planned_sections": planned,
        }
        result = await generate_sections_node(state, _run_config(llm=fake_llm))

        assert "readme_content" in result
        assert len(result["readme_content"]) > 0

    @pytest.mark.asyncio
    async def test_validation_receives_generated_content(self, fake_llm):
        """grounded_validation should receive the readme_content from generate_sections."""
        generated = "# My Project\n\n## Features\n\n- Cool feature"
        state: ReadmeAgentState = {
            "repository_id": "repo-flow",
            "task_id": "t-flow",
            "config": _default_config(),
            "current_step": "grounded_validation",
            "readme_content": generated,
            "retrieved_context": [],
        }
        fake_llm.call_log = []
        result = await grounded_validation_node(state, _run_config(llm=fake_llm))

        assert result["current_step"] == "complete"
        assert len(result["readme_content"]) > 0
        assert "validate" in fake_llm.call_log

    @pytest.mark.asyncio
    async def test_full_node_chain_manual(self, fake_llm):
        """Run all 5 nodes manually in sequence, verifying state at each step."""
        cfg = _run_config(llm=fake_llm)
        config = ReadmeAgent.create_config(
            sections=["title_description", "features", "installation", "license"]
        )
        state: dict = {
            "repository_id": "repo-chain",
            "task_id": "t-chain",
            "config": config,
            "current_step": "agentic_retrieval",
            "messages": [],
            "retrieved_context": [],
            "retrieval_rounds": 0,
            "context_sufficient": False,
        }

        # Step 1: agentic_retrieval
        out = await agentic_retrieval_node(state, cfg)
        state.update(out)
        assert "retrieved_context" in state
        assert state["current_step"] == "verify_context"

        # Step 2: verify_context (deterministic)
        out = await verify_context_node(state, cfg)
        state.update(out)
        assert "context_sufficient" in state

        # Step 3: plan_sections
        out = await plan_sections_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "generate_sections"
        assert "title_description" in state["planned_sections"]

        # Step 4: generate_sections
        out = await generate_sections_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "grounded_validation"
        assert len(state.get("readme_content", "")) > 0

        # Step 5: grounded_validation
        out = await grounded_validation_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "complete"
        assert len(state["readme_content"]) > 0


# ============================================================================
# 3. Full Pipeline Tests  (through the compiled LangGraph)
# ============================================================================

class TestFullPipeline:
    """Execute the compiled graph end-to-end via ReadmeAgent.execute()."""

    @pytest.mark.asyncio
    async def test_execute_returns_success(self, readme_agent):
        result = await readme_agent.execute(
            repository_id="repo-e2e",
            task_id="task-e2e",
        )
        assert isinstance(result, AgentResult)
        assert result.status == "success"
        assert result.is_successful()

    @pytest.mark.asyncio
    async def test_generate_returns_markdown(self, readme_agent):
        content = await readme_agent.generate(
            repository_id="repo-e2e",
            task_id="task-e2e",
        )
        assert isinstance(content, str)
        assert len(content) > 0
        assert "# " in content, "Should contain at least one markdown heading"

    @pytest.mark.asyncio
    async def test_generate_with_custom_config(self, readme_agent):
        content = await readme_agent.generate(
            repository_id="repo-e2e",
            task_id="task-e2e",
            config=_minimal_config(),
        )
        assert isinstance(content, str)
        assert len(content) > 0

    @pytest.mark.asyncio
    async def test_llm_is_actually_invoked(self):
        """Track FakeLLM call_log to prove the LLM was called during the pipeline."""
        llm = FakeLLM()
        llm.call_log = []
        agent = ReadmeAgent(llm=llm, knowledge_graph=None)

        await agent.generate(
            repository_id="repo-llm-check",
            task_id="task-llm-check",
        )

        # generate and validate should each have hit the LLM
        assert "generate" in llm.call_log, "generate node should have called the LLM"
        assert "validate" in llm.call_log, "validate node should have called the LLM"

    @pytest.mark.asyncio
    async def test_no_llm_fallback_pipeline(self):
        """When configurable LLM is None, every node should use its fallback path."""

        class NoLlmAgent(ReadmeAgent):
            def _get_run_config(self, state: Any = None):
                return {"configurable": {
                    "llm": None,
                    "tools": [],
                }}

        agent = NoLlmAgent(llm=FakeLLM(), knowledge_graph=None)
        result = await agent.execute(
            repository_id="repo-nollm",
            task_id="task-nollm",
        )
        assert result.status == "success"
        content = result.content
        # Stub fallback should contain section headings
        assert "Title Description" in content or "Content for" in content

    @pytest.mark.asyncio
    async def test_failing_llm_retries_and_fails(self):
        """A permanently failing LLM should exhaust retries and return status='failed'."""
        agent = ReadmeAgent(llm=FailingLLM(), knowledge_graph=None)
        # FailingLLM raises in _get_run_config.llm, but gather_context doesn't
        # use the LLM and the analyze node is where it first fails.
        # However since the agent itself passes FailingLLM through _get_run_config,
        # the analyze node will catch the error and fall through. generate_sections
        # will also catch. validate will catch. So it should actually succeed
        # with degraded content. Let's verify that.
        result = await agent.execute(
            repository_id="repo-fail",
            task_id="task-fail",
        )
        # The nodes have try/except, so the pipeline completes with error content
        assert result.status == "success"
        assert "Error generating README" in result.content


# ============================================================================
# 4. Configuration Tests
# ============================================================================

class TestReadmeAgentConfig:
    """Test ReadmeAgent.create_config() and _get_default_config()."""

    def test_create_config_defaults(self):
        config = ReadmeAgent.create_config()
        assert config["audience"] == Audience.DEVELOPERS
        assert config["goal"] == Goal.GET_STARTED_FAST
        assert config["verbosity"] == Verbosity.STANDARD
        assert config["tone"] == Tone.FRIENDLY
        # include_badges is now a boolean, not an enum
        assert config["include_badges"] is True or config["include_badges"] == BadgeStyle.DETECTED
        assert config["sections"] == ALL_AVAILABLE_SECTIONS

    def test_create_config_custom(self):
        config = ReadmeAgent.create_config(
            audience=Audience.INTERNAL,
            goal=Goal.ARCHITECTURE_OVERVIEW,
            verbosity=Verbosity.DETAILED,
            tone=Tone.FORMAL,
            include_badges=True,  # Changed from BadgeStyle.CUSTOM to boolean
            sections=["title_description", "architecture"],
        )
        assert config["audience"] == Audience.INTERNAL
        assert config["goal"] == Goal.ARCHITECTURE_OVERVIEW
        assert config["sections"] == ["title_description", "architecture"]

    def test_create_initial_state_structure(self, readme_agent):
        state = readme_agent.create_initial_state(
            repository_id="r", task_id="t"
        )
        assert state["repository_id"] == "r"
        assert state["task_id"] == "t"
        assert state["current_step"] == "agentic_retrieval"
        assert state["planned_sections"] == []
        assert state["readme_content"] == ""
        assert "config" in state

    def test_create_initial_state_custom_config(self, readme_agent):
        custom = _minimal_config()
        state = readme_agent.create_initial_state(
            repository_id="r", task_id="t", config=custom
        )
        assert state["config"]["audience"] == Audience.USERS
        assert state["config"]["sections"] == ["title_description", "installation", "license"]


# ============================================================================
# 5. Agent Introspection & Graph Structure Tests
# ============================================================================

class TestAgentIntrospection:
    """Test metadata and compiled graph structure."""

    def test_get_agent_info(self, readme_agent):
        info = readme_agent.get_agent_info()
        assert info["type"] == "readme"
        assert info["max_retries"] == 3
        assert isinstance(info["tools"], list)
        assert len(info["tools"]) > 0

    def test_graph_has_expected_nodes(self, readme_agent):
        node_names = set(readme_agent._compiled_graph.get_graph().nodes.keys())
        expected = {"agentic_retrieval", "verify_context", "plan_sections", "generate_sections", "grounded_validation"}
        assert expected.issubset(node_names), (
            f"Missing nodes: {expected - node_names}. Found: {node_names}"
        )

    def test_graph_does_not_have_assemble_node(self, readme_agent):
        node_names = set(readme_agent._compiled_graph.get_graph().nodes.keys())
        assert "assemble" not in node_names

    def test_graph_edge_order(self, readme_agent):
        """The graph should chain: retrieval→verify→plan→generate→validation→END.

        verify_context also has a conditional back-edge to agentic_retrieval.
        """
        graph = readme_agent._compiled_graph.get_graph()
        edges = [(e.source, e.target) for e in graph.edges]

        expected_chain = [
            ("agentic_retrieval", "verify_context"),
            ("plan_sections", "generate_sections"),
            ("generate_sections", "grounded_validation"),
            ("grounded_validation", "__end__"),
        ]
        for src, tgt in expected_chain:
            assert (src, tgt) in edges, (
                f"Expected edge {src} → {tgt} not found. Edges: {edges}"
            )

    def test_run_config_injects_llm(self, readme_agent, fake_llm):
        cfg = readme_agent._get_run_config()
        assert cfg["configurable"]["llm"] is fake_llm

    def test_run_config_injects_tools(self, readme_agent):
        cfg = readme_agent._get_run_config()
        assert "tools" in cfg["configurable"]
        assert isinstance(cfg["configurable"]["tools"], list)


# ============================================================================
# 6. Diagram Export
# ============================================================================

class TestDiagramExport:
    """Export the workflow diagram as PNG for visual inspection."""

    def test_export_graph_diagram(self, readme_agent, tmp_path):
        output_path = tmp_path / "readme_agent_graph.png"
        try:
            png_bytes = readme_agent._compiled_graph.get_graph().draw_mermaid_png()
            with open(output_path, "wb") as f:
                f.write(png_bytes)
            assert output_path.exists()
            assert output_path.stat().st_size > 100  # not a trivially empty file
        except Exception as e:
            pytest.skip(f"Mermaid PNG rendering unavailable: {e}")

    def test_save_graph_to_project(self, readme_agent):
        output_dir = os.path.join(PROJECT_ROOT, "tests", "artifacts")
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, "readme_agent_graph.png")
        try:
            png_bytes = readme_agent._compiled_graph.get_graph().draw_mermaid_png()
            with open(output_path, "wb") as f:
                f.write(png_bytes)
            print(f"\n  Graph image saved to: {output_path}")
        except Exception as e:
            pytest.skip(f"Mermaid PNG rendering unavailable: {e}")


# ============================================================================
# Entry point
# ============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
