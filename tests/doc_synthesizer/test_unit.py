"""DocSynthesizer — unit tests.

All tests use mocked sub-agents (no LLM calls, no network).
Tests target:
  - Node functions in isolation (plan, execute, bind, assemble)
  - Per-agent invokers (_invoke_readme, _invoke_diagrams, etc.)
  - Helper utilities (build_placeholders, _should_run_agent)
  - Public API (generate / update)

Run:
    pytest tests/doc_synthesizer/test_unit.py -v
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from tests.doc_synthesizer.conftest import (
    _base_state,
    make_mock_readme_agent,
    make_mock_diagrams_agent,
    make_mock_api_agent,
    make_mock_comments_agent,
)


# ===========================================================================
# 1.  Utility helpers
# ===========================================================================

class TestBuildPlaceholders:
    def test_basic_slugs(self):
        from app.agents.DocSynthesizer.doc_synthesizer_agent import build_placeholders
        from app.agents.DocSynthesizer.state import DiagramSpec
        specs = [
            DiagramSpec(diagram_type="sequence", label="Auth Flow", description=""),
            DiagramSpec(diagram_type="class", label="Domain Models", description=""),
        ]
        placeholders = build_placeholders(specs)
        assert len(placeholders) == 2
        keys = [p["key"] for p in placeholders]
        assert keys[0] == "sequence_auth_flow"
        assert keys[1] == "class_domain_models"

    def test_duplicate_types_get_numeric_suffix(self):
        from app.agents.DocSynthesizer.doc_synthesizer_agent import build_placeholders
        from app.agents.DocSynthesizer.state import DiagramSpec
        specs = [
            DiagramSpec(diagram_type="class", label="Core", description=""),
            DiagramSpec(diagram_type="class", label="Core", description=""),
        ]
        placeholders = build_placeholders(specs)
        assert placeholders[0]["key"] == "class_core"
        assert placeholders[1]["key"] == "class_core_2"

    def test_markdown_ref_uses_path(self):
        from app.agents.DocSynthesizer.doc_synthesizer_agent import build_placeholders
        from app.agents.DocSynthesizer.state import DiagramSpec
        specs = [DiagramSpec(diagram_type="architecture", label="Overview", description="")]
        ph = build_placeholders(specs)[0]
        assert ph["path"].endswith(".png")
        assert ph["path"] in ph["markdown"]

    def test_custom_docs_dir(self):
        from app.agents.DocSynthesizer.doc_synthesizer_agent import build_placeholders
        from app.agents.DocSynthesizer.state import DiagramSpec
        specs = [DiagramSpec(diagram_type="flowchart", label="Flow", description="")]
        ph = build_placeholders(specs, docs_dir="assets")[0]
        assert ph["path"].startswith("assets/")


# ===========================================================================
# 2.  _should_run_agent
# ===========================================================================

class TestShouldRunAgent:
    def test_api_skipped_when_no_api(self, doc_synthesizer):
        result = doc_synthesizer._should_run_agent("api", {"has_api": False})
        assert result is False

    def test_api_allowed_when_has_api(self, doc_synthesizer):
        result = doc_synthesizer._should_run_agent("api", {"has_api": True})
        assert result is True

    def test_api_defaults_true_when_unknown(self, doc_synthesizer):
        # If has_api key is missing, default to True (don't skip API docs)
        result = doc_synthesizer._should_run_agent("api", {})
        assert result is True

    def test_other_agents_always_run(self, doc_synthesizer):
        for name in ("readme", "diagrams", "comments"):
            assert doc_synthesizer._should_run_agent(name, {"has_api": False}) is True

    def test_unknown_agent_always_runs(self, doc_synthesizer):
        # Future agents not yet in the rules default to True
        assert doc_synthesizer._should_run_agent("qa_verifier", {}) is True


# ===========================================================================
# 3.  _plan_node
# ===========================================================================

class TestPlanNode:
    async def test_all_agents_planned_for_api_repo(self, doc_synthesizer, state_init):
        result = await doc_synthesizer._plan_node(state_init)
        assert "readme" in result["planned_agents"]
        assert "diagrams" in result["planned_agents"]
        assert "api" in result["planned_agents"]
        assert "comments" in result["planned_agents"]

    async def test_api_skipped_for_no_api_repo(self, doc_synthesizer, state_no_api):
        result = await doc_synthesizer._plan_node(state_no_api)
        assert "api" not in result["planned_agents"]
        assert "readme" in result["planned_agents"]

    async def test_unregistered_agent_not_planned(self):
        """An agent in CANONICAL_ORDER but not in sub_agents is skipped."""
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        llm = MagicMock()
        llm.ainvoke = AsyncMock(return_value=MagicMock(content="[]"))
        # Only readme registered
        agent = DocSynthesizerAgent(
            llm=llm,
            sub_agents={"readme": make_mock_readme_agent()},
        )
        state = _base_state()
        result = await agent._plan_node(state)
        assert result["planned_agents"] == ["readme"]

    async def test_placeholders_injected_when_specs_provided(self, doc_synthesizer):
        from app.agents.DocSynthesizer.state import DiagramSpec
        state = _base_state()
        state["diagram_specs"] = [
            DiagramSpec(diagram_type="architecture", label="Overview", description=""),
        ]
        result = await doc_synthesizer._plan_node(state)
        assert len(result["diagram_placeholders"]) == 1
        # Injected into readme's agent config
        readme_cfg = result["agent_configs"].get("readme", {})
        assert "diagram_placeholders" in readme_cfg

    async def test_no_placeholders_without_both_readme_and_diagrams(self):
        """Placeholders only created when BOTH readme and diagrams are planned."""
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        from app.agents.DocSynthesizer.state import DiagramSpec
        llm = MagicMock()
        llm.ainvoke = AsyncMock(return_value=MagicMock(content="[]"))
        # Only readme, no diagrams
        agent = DocSynthesizerAgent(
            llm=llm,
            sub_agents={"readme": make_mock_readme_agent()},
        )
        state = _base_state()
        state["diagram_specs"] = [
            DiagramSpec(diagram_type="class", label="Core", description="")
        ]
        result = await agent._plan_node(state)
        assert result["diagram_placeholders"] == []


# ===========================================================================
# 4.  Per-agent invokers
# ===========================================================================

class TestInvokeReadme:
    async def test_calls_generate_for_initialize(self, doc_synthesizer, state_init):
        state_init["planned_agents"] = ["readme"]
        readme = doc_synthesizer.sub_agents["readme"]
        result = await doc_synthesizer._invoke_readme(readme, state_init)
        assert result["content"]
        readme.generate.assert_awaited_once()

    async def test_calls_update_for_update_task(self, doc_synthesizer, state_update):
        state_update["planned_agents"] = ["readme"]
        readme = doc_synthesizer.sub_agents["readme"]
        result = await doc_synthesizer._invoke_readme(readme, state_update)
        assert result["content"]
        readme.update.assert_awaited_once()
        # Existing docs are passed to update
        call_args = readme.update.call_args
        assert "Old README" in str(call_args)

    async def test_changed_files_extracted_from_state(self, doc_synthesizer, state_update):
        readme = doc_synthesizer.sub_agents["readme"]
        await doc_synthesizer._invoke_readme(readme, state_update)
        call_args = readme.update.call_args
        # Second positional or keyword arg should be the existing readme
        args, kwargs = call_args
        # Check changed files were passed (3rd positional or 'changed_files' kwarg)
        all_args = list(args) + list(kwargs.values())
        paths = ["src/auth.py", "src/models.py"]
        assert any(p in str(a) for p in paths for a in all_args)


class TestInvokeDiagrams:
    async def test_returns_content_and_diagrams_dict(self, doc_synthesizer, state_init):
        diagrams = doc_synthesizer.sub_agents["diagrams"]
        result = await doc_synthesizer._invoke_diagrams(diagrams, state_init)
        assert result["content"]
        # Content should be a JSON string
        parsed = json.loads(result["content"])
        assert isinstance(parsed, dict)
        assert "diagrams" in result
        assert isinstance(result["diagrams"], dict)

    async def test_calls_update_in_update_mode(self, doc_synthesizer, state_update):
        from unittest.mock import AsyncMock as AM, MagicMock as MM
        from app.agents.base.agent import AgentResult
        diagrams_mock = MM()
        diagrams_mock.update = AM(return_value=AgentResult(
            content='{"arch": "graph LR\\n  A-->B"}',
            metadata={"diagrams_generated": ["arch"]},
            status="success",
        ))
        state_update["existing_docs"]["diagrams"] = '{"arch": "old"}'
        result = await doc_synthesizer._invoke_diagrams(diagrams_mock, state_update)
        diagrams_mock.update.assert_awaited_once()

    async def test_handles_json_string_existing_diagram(self, doc_synthesizer, state_update):
        """existing_docs["diagrams"] may be a JSON string — should be parsed."""
        from unittest.mock import AsyncMock as AM, MagicMock as MM
        from app.agents.base.agent import AgentResult
        diagrams_mock = MM()
        diagrams_mock.update = AM(return_value=AgentResult(
            content='{"arch": "graph LR\\n  A-->B"}',
            metadata={"diagrams_generated": ["arch"]},
            status="success",
        ))
        state_update["existing_docs"]["diagrams"] = '{"arch": "old content"}'
        await doc_synthesizer._invoke_diagrams(diagrams_mock, state_update)
        _, kwargs = diagrams_mock.update.call_args
        # The existing_diagram_content argument should be a dict, not a string
        existing = diagrams_mock.update.call_args[0][2]  # 3rd positional
        assert isinstance(existing, dict)


class TestInvokeApi:
    async def test_calls_handle_orchestrator_request(self, doc_synthesizer, state_init):
        api = doc_synthesizer.sub_agents["api"]
        result = await doc_synthesizer._invoke_api(api, state_init)
        api.handle_orchestrator_request.assert_awaited_once()
        assert "content" in result

    async def test_result_serialised_to_json_string(self, doc_synthesizer, state_init):
        api = doc_synthesizer.sub_agents["api"]
        result = await doc_synthesizer._invoke_api(api, state_init)
        # Content should be a JSON-serialisable string
        _ = json.loads(result["content"])  # must not raise


class TestInvokeComments:
    async def test_skips_without_node_uris(self, doc_synthesizer, state_init):
        """CommentAgent must not be called when input_node_uris is absent."""
        comments = doc_synthesizer.sub_agents["comments"]
        comments.generate.reset_mock()
        result = await doc_synthesizer._invoke_comments(comments, state_init)
        assert result["content"] == ""
        comments.generate.assert_not_awaited()

    async def test_calls_generate_with_node_uris(self, doc_synthesizer, state_init):
        state_init["agent_configs"]["comments"] = {
            "input_node_uris": ["uri:file:src/main.py", "uri:func:main"]
        }
        comments = doc_synthesizer.sub_agents["comments"]
        comments.generate.reset_mock()
        result = await doc_synthesizer._invoke_comments(comments, state_init)
        comments.generate.assert_awaited_once()
        assert "2 files" in result["content"] or "files" in result["content"]

    async def test_content_is_summary_string(self, doc_synthesizer, state_init):
        state_init["agent_configs"]["comments"] = {
            "input_node_uris": ["uri:file:src/main.py"]
        }
        result = await doc_synthesizer._invoke_comments(
            doc_synthesizer.sub_agents["comments"], state_init
        )
        assert isinstance(result["content"], str)
        assert "comments" in result["content"].lower()


# ===========================================================================
# 5.  _run_single_agent dispatch
# ===========================================================================

class TestRunSingleAgent:
    async def test_dispatches_to_registered_invoker(self, doc_synthesizer, state_init):
        """readme triggers _invoke_readme, not the generic fallback."""
        readme = doc_synthesizer.sub_agents["readme"]
        readme.generate.reset_mock()
        await doc_synthesizer._run_single_agent("readme", readme, state_init)
        readme.generate.assert_awaited_once()

    async def test_generic_fallback_for_unknown_name(self, doc_synthesizer, state_init):
        """An unrecognised name falls back to agent.generate(repo_id, task_id)."""
        unknown_agent = MagicMock()
        unknown_agent.generate = AsyncMock(return_value="fallback content")
        result = await doc_synthesizer._run_single_agent("future_agent", unknown_agent, state_init)
        unknown_agent.generate.assert_awaited_once()
        assert result["content"] == "fallback content"


# ===========================================================================
# 6.  _execute_all_parallel_node
# ===========================================================================

class TestExecuteAllParallel:
    async def test_all_planned_agents_run(self, doc_synthesizer, state_init):
        state_init["planned_agents"] = ["readme", "diagrams", "comments"]
        state_init["agent_configs"]["comments"] = {"input_node_uris": ["uri:file:f.py"]}
        # Reset mocks
        for name in ("readme", "diagrams", "comments"):
            doc_synthesizer.sub_agents[name].generate.reset_mock()

        result = await doc_synthesizer._execute_all_parallel_node(state_init)
        assert "readme" in result["sub_agent_results"]
        assert "diagrams" in result["sub_agent_results"]
        assert "comments" in result["sub_agent_results"]

    async def test_error_is_captured_not_raised(self, mock_llm):
        """A crashing sub-agent must not propagate the exception."""
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent

        failing_readme = MagicMock()
        failing_readme.generate = AsyncMock(side_effect=RuntimeError("KG timeout"))

        agent = DocSynthesizerAgent(
            llm=mock_llm,
            sub_agents={"readme": failing_readme},
        )
        state = _base_state()
        state["planned_agents"] = ["readme"]

        result = await agent._execute_all_parallel_node(state)
        assert result["sub_agent_results"]["readme"]["status"] == "failed"
        assert "KG timeout" in result["sub_agent_results"]["readme"]["error"]

    async def test_agents_run_concurrently(self, mock_llm):
        """Two slow agents should finish in ~max(t1,t2), not t1+t2."""
        import asyncio
        DELAY = 0.3

        async def slow_agent(repo_id, task_id, config=None):
            await asyncio.sleep(DELAY)
            return "content"

        readme = MagicMock()
        readme.generate = slow_agent
        diagrams = make_mock_diagrams_agent(delay=DELAY)

        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        agent = DocSynthesizerAgent(
            llm=mock_llm,
            sub_agents={"readme": readme, "diagrams": diagrams},
        )
        state = _base_state()
        state["planned_agents"] = ["readme", "diagrams"]

        t0 = time.perf_counter()
        await agent._execute_all_parallel_node(state)
        elapsed = time.perf_counter() - t0

        # Should finish near DELAY (parallel), not 2*DELAY (sequential)
        assert elapsed < DELAY * 1.8, (
            f"Agents appear sequential: took {elapsed:.3f}s "
            f"(expected < {DELAY * 1.8:.3f}s for parallel execution)"
        )

    async def test_succeeding_agents_not_blocked_by_failing_one(self, mock_llm):
        """A failing agent must not block the others from completing."""
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent

        readme = make_mock_readme_agent()
        failing = MagicMock()
        failing.generate = AsyncMock(side_effect=ValueError("bad"))

        agent = DocSynthesizerAgent(
            llm=mock_llm,
            sub_agents={"readme": readme, "diagrams": failing},
        )
        state = _base_state()
        state["planned_agents"] = ["readme", "diagrams"]
        result = await agent._execute_all_parallel_node(state)

        assert result["sub_agent_results"]["readme"]["status"] == "success"
        assert result["sub_agent_results"]["diagrams"]["status"] == "failed"


# ===========================================================================
# 7.  _bind_diagrams_node
# ===========================================================================

class TestBindDiagrams:
    async def test_patches_placeholder_path(self, doc_synthesizer):
        state = _base_state()
        state["documentation_sections"] = {
            "readme": "# Repo\n\n![Overview](docs/architecture_overview.png)\n"
        }
        state["diagram_placeholders"] = [{
            "key": "architecture_overview",
            "markdown": "![Overview](docs/architecture_overview.png)",
            "path": "docs/architecture_overview.png",
        }]
        # Actual generated path differs from placeholder
        state["generated_diagrams"] = {"architecture_overview": "docs/generated/arch.png"}

        result = await doc_synthesizer._bind_diagrams_node(state)
        assert "docs/generated/arch.png" in result["documentation_sections"]["readme"]
        assert "docs/architecture_overview.png" not in result["documentation_sections"]["readme"]

    async def test_no_change_when_paths_match(self, doc_synthesizer):
        state = _base_state()
        state["documentation_sections"] = {"readme": "![A](docs/arch.png)"}
        state["diagram_placeholders"] = [
            {"key": "arch", "markdown": "![A](docs/arch.png)", "path": "docs/arch.png"}
        ]
        state["generated_diagrams"] = {"arch": "docs/arch.png"}  # same path
        result = await doc_synthesizer._bind_diagrams_node(state)
        assert result == {}  # no update needed

    async def test_empty_state_returns_empty(self, doc_synthesizer):
        state = _base_state()  # no sections, no diagrams
        result = await doc_synthesizer._bind_diagrams_node(state)
        assert result == {}


# ===========================================================================
# 8.  _assemble_node
# ===========================================================================

class TestAssembleNode:
    async def test_sections_joined_in_canonical_order(self, doc_synthesizer):
        state = _base_state()
        state["documentation_sections"] = {
            "api":     "## API\n\ncontent",
            "readme":  "# Title\n\ncontent",
            "comments": "<!-- comments -->",
        }
        state["sub_agent_results"] = {
            "readme":  {"status": "success"},
            "api":     {"status": "success"},
            "comments": {"status": "success"},
        }
        result = await doc_synthesizer._assemble_node(state)
        final = result["final_documentation"]
        # readme comes before api in CANONICAL_ORDER
        assert final.index("# Title") < final.index("## API")

    async def test_success_and_failure_counts(self, doc_synthesizer):
        state = _base_state()
        state["documentation_sections"] = {"readme": "content"}
        state["sub_agent_results"] = {
            "readme":  {"status": "success"},
            "diagrams": {"status": "failed"},
        }
        result = await doc_synthesizer._assemble_node(state)
        assert "readme" in result["metadata"]["agents_succeeded"]
        assert "diagrams" in result["metadata"]["agents_failed"]

    async def test_empty_sections_skipped(self, doc_synthesizer):
        state = _base_state()
        state["documentation_sections"] = {"readme": "# Doc", "api": ""}
        state["sub_agent_results"] = {}
        result = await doc_synthesizer._assemble_node(state)
        assert "# Doc" in result["final_documentation"]
        # Empty API section not in output
        assert result["final_documentation"].strip() == "# Doc"


# ===========================================================================
# 9.  Public API (generate / update) — end-to-end with mocks
# ===========================================================================

class TestPublicAPI:
    async def test_generate_returns_non_empty_string(self, doc_synthesizer):
        content = await doc_synthesizer.generate(
            repository_id="repo://test/repo",
            task_id="api-test-generate",
            repository_context={"has_api": True, "language": "Python"},
        )
        assert isinstance(content, str)
        assert len(content) > 0

    async def test_update_returns_non_empty_string(self, doc_synthesizer):
        content = await doc_synthesizer.update(
            repository_id="repo://test/repo",
            task_id="api-test-update",
            existing_docs={"readme": "# Old README"},
            file_changes=[{"path": "src/changed.py"}],
        )
        assert isinstance(content, str)
        assert len(content) > 0

    async def test_generate_uses_initialize_task_type(self, doc_synthesizer, mock_sub_agents):
        """generate() must call sub-agent.generate(), not update()."""
        readme = mock_sub_agents["readme"]
        readme.generate.reset_mock()
        readme.update.reset_mock()
        await doc_synthesizer.generate("repo://test/repo", "task-gen")
        readme.generate.assert_awaited()
        readme.update.assert_not_awaited()

    async def test_update_uses_update_task_type(self, doc_synthesizer, mock_sub_agents):
        """update() must call sub-agent.update(), not generate()."""
        readme = mock_sub_agents["readme"]
        readme.generate.reset_mock()
        readme.update.reset_mock()
        await doc_synthesizer.update(
            "repo://test/repo", "task-upd",
            existing_docs={"readme": "# Old"},
        )
        readme.update.assert_awaited()
        readme.generate.assert_not_awaited()
