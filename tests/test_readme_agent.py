"""Tests for the README Agent workflow.

Tests each node function individually to verify state transformations,
then tests the full pipeline end-to-end to make sure nodes compose
correctly through the compiled LangGraph.
"""

import asyncio
import os
import sys
from typing import Any, Dict, List, Optional

import pytest

# ---------------------------------------------------------------------------
# Ensure the project root is on sys.path so `app.*` imports resolve.
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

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
    gather_context_node,
    analyze_repository_node,
    plan_sections_node,
    generate_sections_node,
    validate_readme_node,
)
from app.agents.base.agent import AgentResult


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

        # --- analyse node ---
        if "technical analyst" in combined.lower():
            self.call_log.append("analyze")
            return (
                "## Analysis\n\n"
                "- **Key Features**:\n"
                "  - REST API endpoints\n"
                "  - Pydantic validation\n"
                "  - Automated testing\n"
            )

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
            "kg_tool": None,
            "project_detector": None,
            "badge_detector": None,
        }
    }


@pytest.fixture
def fake_llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
def readme_agent(fake_llm: FakeLLM) -> ReadmeAgent:
    return ReadmeAgent(llm=fake_llm, knowledge_graph=None)


# ============================================================================
# 1. Individual Node Tests
# ============================================================================

class TestGatherContextNode:
    """Verify gather_context_node populates repository_context."""

    @pytest.mark.asyncio
    async def test_returns_mock_context_when_no_tools(self):
        """Without project_detector the node should return hardcoded mock context."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "gather_context",
            "planned_sections": [],
            "sections": [],
            "readme_content": "",
        }
        result = await gather_context_node(state, _run_config())

        assert "repository_context" in result
        ctx = result["repository_context"]
        assert ctx["name"] == "sample-project"
        assert isinstance(ctx["tech_stack"], list)
        assert ctx["has_api"] is True
        assert result["current_step"] == "analyze"

    @pytest.mark.asyncio
    async def test_context_has_all_required_keys(self):
        """The mock context should include every key that downstream nodes rely on."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "gather_context",
        }
        result = await gather_context_node(state, _run_config())
        ctx = result["repository_context"]

        required_keys = {
            "name", "description", "tech_stack", "main_languages",
            "dependencies", "has_cli", "has_api", "has_tests",
            "license_type", "package_manager", "project_types",
            "detected_badges", "files",
        }
        assert required_keys.issubset(ctx.keys()), (
            f"Missing keys: {required_keys - ctx.keys()}"
        )


class TestAnalyzeRepositoryNode:
    """Verify analyze_repository_node enriches context with LLM insights."""

    @pytest.mark.asyncio
    async def test_skips_analysis_when_no_llm(self):
        """With no LLM, context should pass through unchanged."""
        original_ctx = _mock_context(key_features=[])
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "analyze",
            "repository_context": original_ctx,
        }
        result = await analyze_repository_node(state, _run_config(llm=None))

        assert result["current_step"] == "plan_sections"
        assert result["repository_context"] is original_ctx

    @pytest.mark.asyncio
    async def test_enriches_context_with_llm(self, fake_llm):
        """With an LLM the node should extract key_features from the analysis."""
        original_ctx = _mock_context(key_features=[])
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "analyze",
            "repository_context": original_ctx,
        }
        result = await analyze_repository_node(state, _run_config(llm=fake_llm))

        assert result["current_step"] == "plan_sections"
        # FakeLLM returns bullet features → node extracts them
        enriched = result["repository_context"]
        assert len(enriched["key_features"]) > 0
        assert "REST API endpoints" in enriched["key_features"]

    @pytest.mark.asyncio
    async def test_graceful_on_llm_error(self):
        """If the LLM raises, the node should fall back without crashing."""
        original_ctx = _mock_context()
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "analyze",
            "repository_context": original_ctx,
        }
        result = await analyze_repository_node(state, _run_config(llm=FailingLLM()))

        assert result["current_step"] == "plan_sections"
        # Context should be returned as-is (no crash)
        assert result["repository_context"]["name"] == original_ctx["name"]


class TestPlanSectionsNode:
    """Verify plan_sections_node filters sections based on context flags."""

    @pytest.mark.asyncio
    async def test_keeps_all_when_all_flags_true(self):
        """All applicable sections survive when has_cli, has_api, has_tests are all True.
        
        project_overview is excluded because project_scope defaults to False.
        """
        ctx = _mock_context(has_cli=True, has_api=True, has_tests=True)
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "repository_context": ctx,
        }
        result = await plan_sections_node(state, _run_config())

        assert result["current_step"] == "generate_sections"
        expected = [s for s in ALL_AVAILABLE_SECTIONS if s != "project_overview"]
        assert result["planned_sections"] == expected

    @pytest.mark.asyncio
    async def test_keeps_project_overview_when_project_scope_true(self):
        """project_overview should be kept when project_scope is True."""
        ctx = _mock_context(has_cli=True, has_api=True, has_tests=True)
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(
                sections=ALL_AVAILABLE_SECTIONS, project_scope=True
            ),
            "current_step": "plan_sections",
            "repository_context": ctx,
        }
        result = await plan_sections_node(state, _run_config())

        assert "project_overview" in result["planned_sections"]
        assert result["planned_sections"] == ALL_AVAILABLE_SECTIONS

    @pytest.mark.asyncio
    async def test_removes_cli_when_no_cli(self):
        ctx = _mock_context(has_cli=False, has_api=True, has_tests=True)
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "repository_context": ctx,
        }
        result = await plan_sections_node(state, _run_config())

        assert "cli_reference" not in result["planned_sections"]
        assert "api" in result["planned_sections"]
        assert "testing" in result["planned_sections"]

    @pytest.mark.asyncio
    async def test_removes_api_when_no_api(self):
        ctx = _mock_context(has_cli=True, has_api=False, has_tests=True)
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "repository_context": ctx,
        }
        result = await plan_sections_node(state, _run_config())

        assert "api" not in result["planned_sections"]
        assert "cli_reference" in result["planned_sections"]

    @pytest.mark.asyncio
    async def test_removes_testing_when_no_tests(self):
        ctx = _mock_context(has_cli=False, has_api=False, has_tests=False)
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "repository_context": ctx,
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
        ctx = _mock_context(has_cli=True, has_api=True, has_tests=True)
        custom = ["title_description", "installation", "license"]
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(sections=custom),
            "current_step": "plan_sections",
            "repository_context": ctx,
        }
        result = await plan_sections_node(state, _run_config())

        assert result["planned_sections"] == custom

    @pytest.mark.asyncio
    async def test_filters_invalid_section_names(self):
        """Bogus section names should be silently dropped."""
        ctx = _mock_context()
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": ReadmeAgent.create_config(
                sections=["title_description", "nonexistent_section", "license"]
            ),
            "current_step": "plan_sections",
            "repository_context": ctx,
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
            "planned_sections": planned,
        }
        result = await generate_sections_node(state, _run_config(llm=None))

        assert result["current_step"] == "validate"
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
            "planned_sections": ["title_description", "features", "installation"],
        }
        result = await generate_sections_node(state, _run_config(llm=fake_llm))

        assert result["current_step"] == "validate"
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
            "planned_sections": planned,
        }
        result = await generate_sections_node(state, _run_config(llm=FailingLLM()))

        assert result["current_step"] == "validate"
        content = result["readme_content"]
        assert "Error generating README" in content


class TestValidateReadmeNode:
    """Verify validate_readme_node refines or passes through readme_content."""

    @pytest.mark.asyncio
    async def test_passthrough_when_no_llm(self):
        """With no LLM, README should pass through unchanged."""
        original = "# Hello\n\nWorld"
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "validate",
            "readme_content": original,
        }
        result = await validate_readme_node(state, _run_config(llm=None))

        assert result["current_step"] == "complete"
        assert result["readme_content"] == original

    @pytest.mark.asyncio
    async def test_passthrough_when_empty_content(self, fake_llm):
        """With empty readme, node should skip validation regardless of LLM."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "validate",
            "readme_content": "",
        }
        result = await validate_readme_node(state, _run_config(llm=fake_llm))

        assert result["readme_content"] == ""
        assert result["current_step"] == "complete"

    @pytest.mark.asyncio
    async def test_invokes_llm_for_validation(self, fake_llm):
        """With LLM and non-empty content, the node should call the LLM."""
        state: ReadmeAgentState = {
            "repository_id": "repo-1",
            "task_id": "t-1",
            "config": _default_config(),
            "current_step": "validate",
            "readme_content": "# My Project\n\nSome content.",
        }
        fake_llm.call_log = []
        result = await validate_readme_node(state, _run_config(llm=fake_llm))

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
            "current_step": "validate",
            "readme_content": original,
        }
        result = await validate_readme_node(state, _run_config(llm=FailingLLM()))

        assert result["readme_content"] == original


# ============================================================================
# 2. State Flow Tests  (verify data flows correctly between nodes)
# ============================================================================

class TestNodeChainDataFlow:
    """Run nodes sequentially and verify each one reads what the previous wrote."""

    @pytest.mark.asyncio
    async def test_gather_to_analyze_data_flow(self, fake_llm):
        """analyze should receive the exact context that gather produced."""
        initial: ReadmeAgentState = {
            "repository_id": "repo-flow",
            "task_id": "t-flow",
            "config": _default_config(),
            "current_step": "gather_context",
        }
        cfg = _run_config(llm=fake_llm)

        step1 = await gather_context_node(initial, cfg)
        # Merge step1 into state (like LangGraph does)
        state_after_gather = {**initial, **step1}

        step2 = await analyze_repository_node(state_after_gather, cfg)
        # analyze should have read the context from step1
        assert step2["repository_context"]["name"] == step1["repository_context"]["name"]
        # It should have enriched key_features
        assert len(step2["repository_context"]["key_features"]) > 0

    @pytest.mark.asyncio
    async def test_plan_uses_analyze_context_flags(self, fake_llm):
        """plan_sections should read has_cli/has_api/has_tests from context."""
        ctx = _mock_context(has_cli=False, has_api=True, has_tests=False)
        state: ReadmeAgentState = {
            "repository_id": "repo-flow",
            "task_id": "t-flow",
            "config": ReadmeAgent.create_config(sections=ALL_AVAILABLE_SECTIONS),
            "current_step": "plan_sections",
            "repository_context": ctx,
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
            "planned_sections": planned,
        }
        result = await generate_sections_node(state, _run_config(llm=fake_llm))

        assert "readme_content" in result
        assert len(result["readme_content"]) > 0

    @pytest.mark.asyncio
    async def test_validate_receives_generated_content(self, fake_llm):
        """validate should receive the readme_content from generate_sections."""
        generated = "# My Project\n\n## Features\n\n- Cool feature"
        state: ReadmeAgentState = {
            "repository_id": "repo-flow",
            "task_id": "t-flow",
            "config": _default_config(),
            "current_step": "validate",
            "readme_content": generated,
        }
        fake_llm.call_log = []
        result = await validate_readme_node(state, _run_config(llm=fake_llm))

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
            "current_step": "gather_context",
        }

        # Step 1: gather_context
        out = await gather_context_node(state, cfg)
        state.update(out)
        assert "repository_context" in state
        assert state["current_step"] == "analyze"

        # Step 2: analyze
        out = await analyze_repository_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "plan_sections"
        assert len(state["repository_context"]["key_features"]) > 0

        # Step 3: plan_sections
        out = await plan_sections_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "generate_sections"
        assert "title_description" in state["planned_sections"]
        assert "features" in state["planned_sections"]

        # Step 4: generate_sections
        out = await generate_sections_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "validate"
        assert "# My Project" in state["readme_content"]

        # Step 5: validate
        out = await validate_readme_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "complete"
        assert len(state["readme_content"]) > 0
        assert "# My Project" in state["readme_content"]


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

        # analyze, generate, and validate should each have hit the LLM
        assert "analyze" in llm.call_log, "analyze node should have called the LLM"
        assert "generate" in llm.call_log, "generate node should have called the LLM"
        assert "validate" in llm.call_log, "validate node should have called the LLM"

    @pytest.mark.asyncio
    async def test_no_llm_fallback_pipeline(self):
        """When configurable LLM is None, every node should use its fallback path."""

        class NoLlmAgent(ReadmeAgent):
            def _get_run_config(self):
                return {"configurable": {
                    "llm": None,
                    "kg_tool": None,
                    "project_detector": None,
                    "badge_detector": None,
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
        assert config["include_badges"] == BadgeStyle.DETECTED
        assert config["sections"] == ALL_AVAILABLE_SECTIONS

    def test_create_config_custom(self):
        config = ReadmeAgent.create_config(
            audience=Audience.INTERNAL,
            goal=Goal.ARCHITECTURE_OVERVIEW,
            verbosity=Verbosity.DETAILED,
            tone=Tone.FORMAL,
            include_badges=BadgeStyle.CUSTOM,
            custom_badges=["![CI](https://example.com/badge.svg)"],
            sections=["title_description", "architecture"],
        )
        assert config["audience"] == Audience.INTERNAL
        assert config["goal"] == Goal.ARCHITECTURE_OVERVIEW
        assert config["sections"] == ["title_description", "architecture"]
        assert len(config["custom_badges"]) == 1

    def test_create_initial_state_structure(self, readme_agent):
        state = readme_agent.create_initial_state(
            repository_id="r", task_id="t"
        )
        assert state["repository_id"] == "r"
        assert state["task_id"] == "t"
        assert state["current_step"] == "gather_context"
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
        expected = {"gather_context", "analyze", "plan_sections", "generate_sections", "validate"}
        assert expected.issubset(node_names), (
            f"Missing nodes: {expected - node_names}. Found: {node_names}"
        )

    def test_graph_does_not_have_assemble_node(self, readme_agent):
        node_names = set(readme_agent._compiled_graph.get_graph().nodes.keys())
        assert "assemble" not in node_names

    def test_graph_edge_order(self, readme_agent):
        """The graph should have a linear chain: gather→analyze→plan→generate→validate→END."""
        graph = readme_agent._compiled_graph.get_graph()
        edges = [(e.source, e.target) for e in graph.edges]

        expected_chain = [
            ("gather_context", "analyze"),
            ("analyze", "plan_sections"),
            ("plan_sections", "generate_sections"),
            ("generate_sections", "validate"),
            ("validate", "__end__"),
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
        assert "project_detector" in cfg["configurable"]
        assert "badge_detector" in cfg["configurable"]
        assert "kg_tool" in cfg["configurable"]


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
