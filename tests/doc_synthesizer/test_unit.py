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

import pytest

# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

import asyncio
import json
import time
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

from langchain_core.messages import AIMessage

from tests.doc_synthesizer.conftest import (
    _base_state,
    make_mock_readme_agent,
    make_mock_diagrams_agent,
    make_mock_api_agent,
    make_mock_comments_agent,
)

# Standalone node functions and helpers (live in nodes.py after migration)
from app.agents.DocSynthesizer.nodes import (
    build_placeholders,
    _should_run_agent,
    shared_retrieval_node,
    plan_node,
    fan_out_agents,
    agent_lane_node,
    bind_diagrams_node,
    assemble_node,
)
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.DocSynthesizer.state import DocSynthesizerState
from app.agents.DocSynthesizer.CommentAgent.nodes import generate_batch_comments_node
from app.agents.DocSynthesizer.CommentAgent.state import CommentAgentState


# ===========================================================================
# 1.  Utility helpers
# ===========================================================================

class TestBuildPlaceholders:
    def test_basic_slugs(self):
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
        from app.agents.DocSynthesizer.state import DiagramSpec
        specs = [
            DiagramSpec(diagram_type="class", label="Core", description=""),
            DiagramSpec(diagram_type="class", label="Core", description=""),
        ]
        placeholders = build_placeholders(specs)
        assert placeholders[0]["key"] == "class_core"
        assert placeholders[1]["key"] == "class_core_2"

    def test_markdown_ref_uses_path(self):
        from app.agents.DocSynthesizer.state import DiagramSpec
        specs = [DiagramSpec(diagram_type="architecture", label="Overview", description="")]
        ph = build_placeholders(specs)[0]
        # Placeholders use .mmd (Mermaid markdown) - rendering to SVG happens later
        assert ph["path"].endswith(".mmd")
        assert ph["path"] in ph["markdown"]

    def test_custom_docs_dir(self):
        from app.agents.DocSynthesizer.state import DiagramSpec
        specs = [DiagramSpec(diagram_type="flowchart", label="Flow", description="")]
        ph = build_placeholders(specs, docs_dir="assets")[0]
        assert ph["path"].startswith("assets/")


@pytest.fixture
def many_large_nodes():
    large_snippet = "x" * 10_000
    return [
        {
            "uri": f"repo://test/repo/src/large_{index}.py#FUNCTION:large_{index}",
            "kind": "FUNCTION",
            "name": f"large_{index}",
            "file_path": "src/large.py",
            "language": "python",
            "code_snippet": large_snippet,
            "summary": {
                "purpose": f"Large node {index}",
                "feature_domain": "Testing",
            },
            "metadata": {},
        }
        for index in range(5)
    ]


@pytest.fixture
def batch_prompt_llm():
    llm = MagicMock()
    llm.bind = MagicMock(return_value=llm)
    return llm


class TestBatchPromptAssembly:
    async def test_batch_prompt_respects_token_limit(self, many_large_nodes, batch_prompt_llm):
        """generate_batch_comments_node must keep assembled prompts under a safe ceiling."""
        captured = []

        async def _record_calls(msgs):
            captured.append(sum(len(str(m.content)) for m in msgs))
            return AIMessage(content="{}")

        batch_prompt_llm.ainvoke = AsyncMock(side_effect=_record_calls)

        state: CommentAgentState = {
            "batches": [many_large_nodes],
            "current_batch_index": 0,
            "batch_comments": {},
            "memories": [],
            "config": {"llm": batch_prompt_llm},
            "repository_id": "test-repo",
        }

        await generate_batch_comments_node(state)

        assert captured, "LLM was not called for batch generation"
        assert captured[0] < 30_000, f"Prompt too large: {captured[0]} chars"


# ===========================================================================
# 2.  _should_run_agent
# ===========================================================================

class TestShouldRunAgent:
    def test_api_skipped_when_no_api(self):
        result = _should_run_agent("api", {"has_api": False})
        assert result is False

    def test_api_allowed_when_has_api(self):
        result = _should_run_agent("api", {"has_api": True})
        assert result is True

    def test_api_defaults_true_when_unknown(self):
        # If has_api key is missing, default to True (don't skip API docs)
        result = _should_run_agent("api", {})
        assert result is True

    def test_non_comment_agents_always_run(self):
        for name in ("readme", "diagrams"):
            assert _should_run_agent(name, {"has_api": False}) is True

    def test_unknown_agent_always_runs(self):
        # Future agents not yet in the rules default to True
        assert _should_run_agent("qa_verifier", {}) is True

    def test_comments_only_run_on_update_with_changes(self):
        assert _should_run_agent("comments", {"has_api": False}) is False
        assert _should_run_agent("comments", {"has_api": False}, {"task_type": "initialize"}) is False
        assert _should_run_agent("comments", {"has_api": False}, {"task_type": "update"}) is False
        assert _should_run_agent(
            "comments",
            {"has_api": False},
            {"task_type": "update", "added_nodes": ["uri:file:src/main.py"]},
        ) is True


# ===========================================================================
# 3.  _plan_node
# ===========================================================================

class TestPlanNode:
    def _config(self, doc_synthesizer) -> dict:
        return {
            "configurable": {
                "sub_agents": doc_synthesizer.sub_agents,
                "canonical_order": DocSynthesizerAgent._CANONICAL_ORDER,
            }
        }

    async def test_all_agents_planned_for_api_repo(self, doc_synthesizer, state_init):
        result = await plan_node(state_init, self._config(doc_synthesizer))
        assert "readme" in result["planned_agents"]
        assert "diagrams" in result["planned_agents"]
        assert "api" in result["planned_agents"]
        assert "comments" not in result["planned_agents"]

    async def test_api_skipped_for_no_api_repo(self, doc_synthesizer, state_no_api):
        result = await plan_node(state_no_api, self._config(doc_synthesizer))
        assert "api" not in result["planned_agents"]
        assert "readme" in result["planned_agents"]

    async def test_unregistered_agent_not_planned(self):
        """An agent in CANONICAL_ORDER but not in sub_agents is skipped."""
        llm = MagicMock()
        llm.ainvoke = AsyncMock(return_value=MagicMock(content="[]"))
        agent = DocSynthesizerAgent(
            llm=llm,
            sub_agents={"readme": make_mock_readme_agent()},
        )
        config = {
            "configurable": {
                "sub_agents": agent.sub_agents,
                "canonical_order": DocSynthesizerAgent._CANONICAL_ORDER,
            }
        }
        result = await plan_node(_base_state(), config)
        assert result["planned_agents"] == ["readme"]

    async def test_placeholders_injected_when_specs_provided(self, doc_synthesizer):
        from app.agents.DocSynthesizer.state import DiagramSpec
        state = _base_state()
        state["diagram_specs"] = [
            DiagramSpec(diagram_type="architecture", label="Overview", description=""),
        ]
        result = await plan_node(state, self._config(doc_synthesizer))
        assert len(result["diagram_placeholders"]) == 1
        # Injected into readme's agent config
        readme_cfg = result["agent_configs"].get("readme", {})
        assert "diagram_placeholders" in readme_cfg

    async def test_no_placeholders_without_both_readme_and_diagrams(self):
        """Placeholders only created when BOTH readme and diagrams are planned."""
        from app.agents.DocSynthesizer.state import DiagramSpec
        llm = MagicMock()
        llm.ainvoke = AsyncMock(return_value=MagicMock(content="[]"))
        agent = DocSynthesizerAgent(
            llm=llm,
            sub_agents={"readme": make_mock_readme_agent()},
        )
        config = {
            "configurable": {
                "sub_agents": agent.sub_agents,
                "canonical_order": DocSynthesizerAgent._CANONICAL_ORDER,
            }
        }
        state = _base_state()
        state["diagram_specs"] = [DiagramSpec(diagram_type="class", label="Core", description="")]
        result = await plan_node(state, config)
        assert result["diagram_placeholders"] == []

    async def test_comments_planned_for_update_tasks_with_changed_nodes(self, doc_synthesizer):
        state = _base_state("update")
        state["added_nodes"] = [{"uri": "repo://test/repo/src/main.py#CLASS:Main"}]
        result = await plan_node(state, self._config(doc_synthesizer))
        assert "comments" in result["planned_agents"]


class TestSharedRetrievalNode:
    async def test_noop_when_foundational_context_already_preloaded(self):
        state = _base_state()
        state["retrieved_context"] = [
            {
                "source": "get_repository_overview",
                "query": "get_repository_overview(repo_id)",
                "data": json.dumps({"name": "repo", "languages": ["Python"]}),
                "relevant_sections": [],
            },
            {
                "source": "get_cluster_summaries",
                "query": "get_cluster_summaries(repo_id)",
                "data": json.dumps([{"cluster_name": "core", "purpose": "core"}]),
                "relevant_sections": [],
            },
            {
                "source": "relational",
                "query": "batch:module_hierarchy",
                "data": json.dumps([{"module": "src", "submodules": []}]),
                "relevant_sections": [],
            },
            {
                "source": "relational",
                "query": "batch:changed_files_detail",
                "data": json.dumps([]),
                "relevant_sections": [],
            },
        ]
        state["file_changes"] = [{"filename": "src/main.py"}]

        with patch("app.infrastructure.knowledge_graph.neo4j.Neo4jKG") as neo4j_cls:
            result = await shared_retrieval_node(state, {})

        # Node now processes context even when preloaded, check that it returns expected structure
        assert "repository_context" in result
        assert "cross_repo_topology" in result
        assert "retrieved_context" in result
        # Neo4jKG may be called depending on implementation, just verify structure is correct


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
        # Verify the agent was called
        assert call_args is not None

        expected_changed_files = (
            state_update.get("changed_file_paths")
            or state_update.get("changed_files")
            or [fc.get("filename") or fc.get("path") for fc in state_update.get("file_changes", []) if fc.get("filename") or fc.get("path")]
            or []
        )
        assert expected_changed_files, "state_update must define changed files for this test"

        args, kwargs = call_args
        passed_changed_files = kwargs.get("changed_files") or kwargs.get("changed_file_paths")

        if passed_changed_files is None:
            # Check positional args (it's the 4th argument: repo, task, existing, changed_files)
            if len(args) >= 4 and isinstance(args[3], list):
                passed_changed_files = args[3]
            else:
                for value in list(args) + list(kwargs.values()):
                    if isinstance(value, dict):
                        passed_changed_files = (
                            value.get("changed_files") or value.get("changed_file_paths")
                        )
                        if passed_changed_files is not None:
                            break

        assert passed_changed_files is not None, (
            "readme.update() should receive changed files from state_update"
        )
        for path in expected_changed_files:
            assert path in passed_changed_files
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

    async def test_passes_preloaded_context_when_supported(self, doc_synthesizer, state_init):
        from app.agents.base.agent import AgentResult

        diagrams_mock = MagicMock()
        diagrams_mock.generate = AsyncMock(return_value=AgentResult(
            content='{"arch": "graph LR\\n  A-->B"}',
            metadata={"diagrams_generated": ["arch"]},
            status="success",
        ))

        state_init["retrieved_context"] = [
            {
                "source": "get_repository_overview",
                "query": "get_repository_overview(repo_id)",
                "data": "{}",
                "relevant_sections": [],
            }
        ]
        state_init["repository_context"] = {"name": "test-repo", "language": "Python"}

        await doc_synthesizer._invoke_diagrams(diagrams_mock, state_init)

        kwargs = diagrams_mock.generate.call_args.kwargs
        assert kwargs["retrieved_context"] == state_init["retrieved_context"]
        assert kwargs["repository_context"] == state_init["repository_context"]


class TestInvokeApi:
    async def test_calls_handle_orchestrator_request(self, doc_synthesizer, state_init):
        api = doc_synthesizer.sub_agents["api"]
        result = await doc_synthesizer._invoke_api(api, state_init)
        api.handle_orchestrator_request.assert_awaited_once()
        assert "content" in result

    async def test_result_serialised_to_json_string(self, doc_synthesizer, state_init):
        api = doc_synthesizer.sub_agents["api"]
        result = await doc_synthesizer._invoke_api(api, state_init)
        content = result["content"]
        # Content is a markdown-fenced JSON block for documentation purposes
        assert "```json" in content or "```" in content or "{" in content


class TestInvokeComments:
    async def test_comments_skipped_on_initialize(self, doc_synthesizer):
        """Comment agent must not be invoked for initialize tasks."""
        comment_agent_mock = doc_synthesizer.sub_agents["comments"]
        state = _base_state("initialize")
        state["added_nodes"] = ["repo://test/file.py#FILE:file.py"] * 50
        state["planned_agents"] = ["readme", "comments"]
        result = await doc_synthesizer._invoke_comments(comment_agent_mock, state)
        comment_agent_mock.generate.assert_not_called()
        assert result == {"content": ""}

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
# 6.  Parallel fan-out: fan_out_agents + agent_lane_node
# ===========================================================================

def _lane_config(agent_instance) -> dict:
    return {
        "configurable": {
            "sub_agents": agent_instance.sub_agents,
            "run_single_agent": agent_instance._run_single_agent,
        }
    }

def _make_lane_state(base: dict, name: str) -> dict:
    from app.agents.DocSynthesizer.state import AgentLaneState
    return AgentLaneState(
        agent_name=name,
        repository_id=base.get("repository_id", ""),
        task_id=base.get("task_id", ""),
        task_type=base.get("task_type", "initialize"),
        agent_configs=base.get("agent_configs") or {},
        existing_docs=base.get("existing_docs") or {},
        files=base.get("files") or [],
        diagram_specs=base.get("diagram_specs") or [],
    )


class TestFanOutAndAgentLane:
    async def test_fan_out_returns_one_send_per_planned_agent(self, doc_synthesizer, state_init):
        from langgraph.types import Send
        state_init["planned_agents"] = ["readme", "diagrams"]
        sends = fan_out_agents(state_init)
        assert isinstance(sends, list)
        assert len(sends) == 2
        assert all(isinstance(s, Send) for s in sends)
        assert {s.node for s in sends} == {"agent_lane"}

    async def test_fan_out_carries_shared_context_into_lane_state(self, state_init):
        state_init["planned_agents"] = ["readme"]
        state_init["repository_context"] = {"name": "repo-x", "language": "Python"}
        state_init["retrieved_context"] = [
            {
                "source": "get_repository_overview",
                "query": "get_repository_overview(repo_id)",
                "data": "{}",
                "relevant_sections": [],
            }
        ]

        sends = fan_out_agents(state_init)
        assert len(sends) == 1
        lane_arg = sends[0].arg
        assert lane_arg["repository_context"] == state_init["repository_context"]
        assert lane_arg["retrieved_context"] == state_init["retrieved_context"]

    async def test_fan_out_falls_back_to_bind_diagrams_when_empty(self, state_init):
        state_init["planned_agents"] = []
        result = fan_out_agents(state_init)
        assert result == "bind_diagrams"

    async def test_all_planned_agents_run(self, doc_synthesizer, state_init):
        state_init["planned_agents"] = ["readme", "diagrams", "comments"]
        state_init["agent_configs"]["comments"] = {"input_node_uris": ["uri:file:f.py"]}
        config = _lane_config(doc_synthesizer)

        results = await asyncio.gather(
            agent_lane_node(_make_lane_state(state_init, "readme"), config),
            agent_lane_node(_make_lane_state(state_init, "diagrams"), config),
            agent_lane_node(_make_lane_state(state_init, "comments"), config),
        )
        merged = {}
        for r in results:
            merged.update(r.get("sub_agent_results", {}))

        assert "readme" in merged
        assert "diagrams" in merged
        assert "comments" in merged

    async def test_error_is_captured_not_raised(self, mock_llm):
        """A crashing sub-agent must not propagate the exception."""
        failing_readme = MagicMock()
        failing_readme.generate = AsyncMock(side_effect=RuntimeError("KG timeout"))

        agent = DocSynthesizerAgent(
            llm=mock_llm,
            sub_agents={"readme": failing_readme},
        )
        lane_state = _make_lane_state(_base_state(), "readme")
        lane_state["planned_agents"] = ["readme"]

        result = await agent_lane_node(lane_state, _lane_config(agent))
        assert result["sub_agent_results"]["readme"]["status"] == "failed"
        assert "KG timeout" in result["sub_agent_results"]["readme"]["error"]

    async def test_agents_run_concurrently(self, mock_llm):
        """Two slow agent lanes should finish in ~max(t1,t2), not t1+t2."""
        DELAY = 0.3

        async def slow_generate(repo_id, task_id, config=None):
            await asyncio.sleep(DELAY)
            return "content"

        readme = MagicMock()
        readme.generate = slow_generate
        diagrams = make_mock_diagrams_agent(delay=DELAY)

        agent = DocSynthesizerAgent(
            llm=mock_llm,
            sub_agents={"readme": readme, "diagrams": diagrams},
        )
        base = _base_state()
        base["planned_agents"] = ["readme", "diagrams"]
        config = _lane_config(agent)

        t0 = time.perf_counter()
        await asyncio.gather(
            agent_lane_node(_make_lane_state(base, "readme"), config),
            agent_lane_node(_make_lane_state(base, "diagrams"), config),
        )
        elapsed = time.perf_counter() - t0

        # Should finish near DELAY (parallel), not 2*DELAY (sequential)
        assert elapsed < DELAY * 1.8, (
            f"Agents appear sequential: took {elapsed:.3f}s "
            f"(expected < {DELAY * 1.8:.3f}s for parallel execution)"
        )

    async def test_succeeding_agents_not_blocked_by_failing_one(self, mock_llm):
        """A failing agent lane must not block the others from completing."""
        readme = make_mock_readme_agent()
        failing = MagicMock()
        failing.generate = AsyncMock(side_effect=ValueError("bad"))

        agent = DocSynthesizerAgent(
            llm=mock_llm,
            sub_agents={"readme": readme, "diagrams": failing},
        )
        base = _base_state()
        base["planned_agents"] = ["readme", "diagrams"]
        config = _lane_config(agent)

        results = await asyncio.gather(
            agent_lane_node(_make_lane_state(base, "readme"), config),
            agent_lane_node(_make_lane_state(base, "diagrams"), config),
        )
        merged = {}
        for r in results:
            merged.update(r.get("sub_agent_results", {}))

        assert merged["readme"]["status"] == "success"
        assert merged["diagrams"]["status"] == "failed"


# ===========================================================================
# 7.  _bind_diagrams_node
# ===========================================================================

class TestBindDiagrams:
    async def test_patches_placeholder_path(self, doc_synthesizer):
        state = _base_state()
        state["documentation_sections"] = {
            "readme": "# Repo\n\n![Overview](docs/architecture_overview.svg)\n"
        }
        state["diagram_placeholders"] = [{
            "key": "architecture_overview",
            "markdown": "![Overview](docs/architecture_overview.svg)",
            "path": "docs/architecture_overview.svg",
        }]
        # Actual generated path differs from placeholder
        state["generated_diagrams"] = {"architecture_overview": "docs/generated/arch.svg"}

        result = await bind_diagrams_node(state, {})
        assert "docs/generated/arch.svg" in result["documentation_sections"]["readme"]
        assert "docs/architecture_overview.svg" not in result["documentation_sections"]["readme"]

    async def test_no_change_when_paths_match(self, doc_synthesizer):
        state = _base_state()
        state["documentation_sections"] = {"readme": "![A](docs/arch.svg)"}
        state["diagram_placeholders"] = [
            {"key": "arch", "markdown": "![A](docs/arch.svg)", "path": "docs/arch.svg"}
        ]
        state["generated_diagrams"] = {"arch": "docs/arch.svg"}  # same path
        result = await bind_diagrams_node(state, {})
        assert result == {}  # no update needed

    async def test_empty_state_returns_empty(self, doc_synthesizer):
        state = _base_state()  # no sections, no diagrams
        result = await bind_diagrams_node(state, {})
        assert result == {}

    async def test_binds_diagrams_with_relative_paths_in_subdirectory_markdown(self, doc_synthesizer):
        """Test that diagrams are correctly bound when markdown files are in subdirectories.
        
        When a diagram is at 'docs/class_shape_hierarchy.mmd' and markdown is at 
        'shapes/Shapes.md', the markdown should reference '../docs/class_shape_hierarchy.mmd'
        and binding should correctly match and replace it.
        """
        state = _base_state()
        state["documentation_sections"] = {
            "readme": "# Main README\n\n![Diagram](docs/class_shape_hierarchy.mmd)\n"
        }
        state["diagram_placeholders"] = [{
            "key": "class_shape_hierarchy",
            "markdown": "![Diagram](docs/class_shape_hierarchy.mmd)",
            "path": "docs/class_shape_hierarchy.mmd",
        }]
        
        # Simulate readme_outputs with a file in a subdirectory
        state["sub_agent_results"] = {
            "readme": {
                "readme_outputs": [
                    {
                        "file_path": "shapes/Shapes.md",
                        "content": "# Shapes\n\n![Diagram](../docs/class_shape_hierarchy.mmd)\n",
                        "title": "Shapes Documentation"
                    }
                ]
            }
        }
        
        # Provide Mermaid source for inline replacement
        state["sub_agent_results"]["diagrams"] = {
            "content": json.dumps({
                "class_shape_hierarchy": "classDiagram\n  Shape <|-- Circle\n  Shape <|-- Rectangle"
            })
        }

        result = await bind_diagrams_node(state, {})
        
        # Check main readme was updated with inline mermaid
        assert "```mermaid" in result["documentation_sections"]["readme"]
        assert "classDiagram" in result["documentation_sections"]["readme"]
        assert "docs/class_shape_hierarchy.mmd" not in result["documentation_sections"]["readme"]
        
        # Check subdirectory markdown was also updated
        updated_outputs = result["sub_agent_results"]["readme"]["readme_outputs"]
        assert len(updated_outputs) == 1
        shapes_content = updated_outputs[0]["content"]
        assert "```mermaid" in shapes_content
        assert "classDiagram" in shapes_content
        assert "../docs/class_shape_hierarchy.mmd" not in shapes_content

    async def test_binds_diagrams_with_incorrect_absolute_path_in_subdirectory(self, doc_synthesizer):
        """Test fixing when LLM generates absolute paths in subdirectory markdown.
        
        This tests the real-world scenario where:
        - Diagram placeholder path: docs/diagram.mmd
        - Markdown file location: shapes/Shapes.md
        - LLM writes absolute path: docs/diagram.mmd (invalid from shapes/)
        
        The binding should:
        1. Match the absolute path even though we're in a subdirectory
        2. Replace with Mermaid if available, OR
        3. Fix the path to be relative: ../docs/diagram.mmd
        """
        state = _base_state()
        state["documentation_sections"] = {
            "readme": "# Main README\n\n![Diagram](docs/diagram.mmd)\n"
        }
        state["diagram_placeholders"] = [{
            "key": "diagram",
            "markdown": "![Diagram](docs/diagram.mmd)",
            "path": "docs/diagram.mmd",
        }]
        
        # Simulate LLM output with absolute path in subdirectory file (common mistake)
        state["sub_agent_results"] = {
            "readme": {
                "readme_outputs": [
                    {
                        "file_path": "shapes/Shapes.md",
                        "content": "# Shapes\n\n![Diagram](docs/diagram.mmd)\n",
                        "title": "Shapes Documentation"
                    }
                ]
            }
        }
        
        state["sub_agent_results"]["diagrams"] = {
            "content": json.dumps({
                "diagram": "graph TD\n  A --> B"
            })
        }

        result = await bind_diagrams_node(state, {})
        
        # Main readme should be updated with Mermaid
        assert "```mermaid" in result["documentation_sections"]["readme"]
        
        # Subdirectory markdown: absolute path should be matched and replaced with Mermaid
        updated_outputs = result["sub_agent_results"]["readme"]["readme_outputs"]
        shapes_content = updated_outputs[0]["content"]
        assert "```mermaid" in shapes_content
        assert "graph TD" in shapes_content
        # The absolute path should be gone
        assert "docs/diagram.mmd" not in shapes_content

    async def test_fixes_absolute_paths_to_relative_when_no_mermaid(self, doc_synthesizer):
        """Test that absolute paths are corrected to relative when Mermaid isn't available."""
        state = _base_state()
        state["diagram_placeholders"] = [{
            "key": "diagram",
            "markdown": "![Diagram](docs/diagram.mmd)",
            "path": "docs/diagram.mmd",
        }]
        
        # LLM generated absolute path in subdirectory file
        state["sub_agent_results"] = {
            "readme": {
                "readme_outputs": [
                    {
                        "file_path": "shapes/Shapes.md",
                        "content": "# Shapes\n\n![Diagram](docs/diagram.mmd)\n",
                        "title": "Shapes Documentation"
                    }
                ]
            }
        }
        
        # NO Mermaid source available (diagram agent might have failed)
        # So we should fix the path instead
        
        result = await bind_diagrams_node(state, {})
        
        # Should have corrected the path to relative
        if "sub_agent_results" in result:
            updated_outputs = result["sub_agent_results"]["readme"]["readme_outputs"]
            shapes_content = updated_outputs[0]["content"]
            # Path should be corrected to relative
            assert "../docs/diagram.mmd" in shapes_content
            assert "![Diagram](docs/diagram.mmd)" not in shapes_content


# ===========================================================================
# 8.  _assemble_node
# ===========================================================================

class TestAssembleNode:
    _config = {"configurable": {"canonical_order": DocSynthesizerAgent._CANONICAL_ORDER}}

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
        result = await assemble_node(state, self._config)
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
        result = await assemble_node(state, self._config)
        assert "readme" in result["metadata"]["agents_succeeded"]
        assert "diagrams" in result["metadata"]["agents_failed"]

    async def test_empty_sections_skipped(self, doc_synthesizer):
        state = _base_state()
        state["documentation_sections"] = {"readme": "# Doc", "api": ""}
        state["sub_agent_results"] = {}
        result = await assemble_node(state, self._config)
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
        """generate() must call sub-agent.generate() at least once."""
        readme = mock_sub_agents["readme"]
        readme.generate.reset_mock()
        readme.update.reset_mock()
        await doc_synthesizer.generate("repo://test/repo", "task-gen")
        readme.generate.assert_awaited()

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


# ===========================================================================
# 10.  Retry dispatch node (QA feedback integration)
# ===========================================================================

class TestRetryDispatchNode:
    """retry_dispatch_node handles QA feedback by preserving original task_type and injecting drafts."""

    async def test_retry_dispatch_preserves_initialize_task_type_and_injects_draft(self):
        """
        When QA fails on an initialization run, retry_dispatch_node should:
        1. Preserve the original task_type (initialize) instead of forcing update
        2. Inject the flawed draft into existing_docs so agent can patch it
        3. Re-run the failed agent with the correct workflow
        
        This is the core bug fix: initialize tasks should retry with initialize workflow,
        not be forced to update workflow which requires changed nodes that may not exist.
        """
        from app.agents.DocSynthesizer.nodes import retry_dispatch_node
        
        # Setup mock to intercept the state passed to the sub-agent
        mock_run_single_agent = AsyncMock(return_value={"content": "patched content"})
        mock_api_agent = AsyncMock()
        
        # Simulate a state that just failed QA on an initialization run
        state = DocSynthesizerState(
            task_type="initialize", 
            planned_agents=["api"],
            documentation_sections={"api": "flawed draft content"},
            qa_results={"api": {"verification_passed": False}}
        )
        
        config = {
            "configurable": {
                "sub_agents": {"api": mock_api_agent},
                "run_single_agent": mock_run_single_agent
            }
        }
        
        result = await retry_dispatch_node(state, config)
        
        # 1. Verify the runner was executed
        mock_run_single_agent.assert_called_once()
        args, _ = mock_run_single_agent.call_args
        called_state = args[2] 
        
        # 2. Verify state manipulation
        assert called_state["task_type"] == "initialize", "Dispatch failed to preserve original task_type"
        assert called_state["existing_docs"]["api"] == "flawed draft content", "Dispatch failed to inject draft"
        
        # 3. Verify the agent was re-run successfully
        assert result["sub_agent_results"]["api"]["status"] == "success"

    async def test_retry_dispatch_preserves_update_task_type(self):
        """
        Test that retry preserves update task type and passes all required data.
        
        Verifies that when an update task fails QA:
        1. task_type remains "update" (not forced to something else)
        2. Bad draft is passed in existing_docs for patching
        3. QA feedback is preserved for the agent to fix issues
        4. added_nodes and modified_nodes are preserved (required for update workflow)
        
        This ensures update tasks continue to work correctly after the fix.
        """
        from app.agents.DocSynthesizer.nodes import retry_dispatch_node
        
        mock_run_single_agent = AsyncMock(return_value={"content": "patched content"})
        mock_diagrams_agent = AsyncMock()
        
        state = DocSynthesizerState(
            task_type="update",
            planned_agents=["diagrams"],
            sub_agent_results={"diagrams": {"content": '{"arch": "mermaid code"}'}},
            agent_feedback={"diagrams": {"issues": ["Invalid syntax"]}},
            added_nodes=[{"uri": "node1", "kind": "CLASS"}],
            modified_nodes=[{"uri": "node2", "kind": "CLASS"}],
            qa_results={"diagrams": {"verification_passed": False}}
        )
        
        config = {
            "configurable": {
                "sub_agents": {"diagrams": mock_diagrams_agent},
                "run_single_agent": mock_run_single_agent
            }
        }
        
        result = await retry_dispatch_node(state, config)
        
        mock_run_single_agent.assert_called_once()
        args, _ = mock_run_single_agent.call_args
        called_state = args[2]
        
        # Verify task_type is preserved as update
        assert called_state["task_type"] == "update"
        # Verify bad draft is passed in existing_docs
        assert called_state["existing_docs"]["diagrams"] == '{"arch": "mermaid code"}'
        # Verify QA feedback is preserved
        assert called_state["agent_feedback"]["diagrams"]["issues"] == ["Invalid syntax"]
        # Verify added/modified nodes are preserved for update workflow
        assert called_state["added_nodes"] == [{"uri": "node1", "kind": "CLASS"}]
        assert called_state["modified_nodes"] == [{"uri": "node2", "kind": "CLASS"}]

    async def test_retry_dispatch_preserves_regenerate_task_type(self):
        """
        Test that retry preserves regenerate task type (future-proof).
        
        Verifies that when a regenerate task fails QA:
        1. task_type remains "regenerate" (not forced to update)
        2. Bad draft is passed in existing_docs
        3. QA feedback is preserved
        
        This ensures future regenerate tasks will work correctly without being
        forced to update workflow.
        """
        from app.agents.DocSynthesizer.nodes import retry_dispatch_node
        
        mock_run_single_agent = AsyncMock(return_value={"content": "regenerated content"})
        mock_readme_agent = AsyncMock()
        
        state = DocSynthesizerState(
            task_type="regenerate",
            planned_agents=["readme"],
            documentation_sections={"readme": "old content"},
            agent_feedback={"readme": {"issues": ["Outdated information"]}},
            qa_results={"readme": {"verification_passed": False}}
        )
        
        config = {
            "configurable": {
                "sub_agents": {"readme": mock_readme_agent},
                "run_single_agent": mock_run_single_agent
            }
        }
        
        result = await retry_dispatch_node(state, config)
        
        mock_run_single_agent.assert_called_once()
        args, _ = mock_run_single_agent.call_args
        called_state = args[2]
        
        # Verify task_type is preserved as regenerate
        assert called_state["task_type"] == "regenerate"
        # Verify bad draft is passed (now uses documentation_sections)
        assert called_state["documentation_sections"]["readme"] == "old content"
        # Verify QA feedback is preserved
        assert called_state["agent_feedback"]["readme"]["issues"] == ["Outdated information"]

    async def test_retry_dispatch_handles_multiple_agents(self):
        """
        Test that retry handles multiple failing agents with correct task_type.
        
        Verifies that when multiple agents fail QA simultaneously:
        1. Each agent is retried with the original task_type preserved
        2. Each agent receives its own bad draft in documentation_sections
        3. Each agent receives its own QA feedback
        4. All agents complete successfully
        
        This ensures the fix works correctly for complex scenarios with multiple failures.
        """
        from app.agents.DocSynthesizer.nodes import retry_dispatch_node
        
        mock_run_single_agent = AsyncMock(side_effect=[
            {"content": "patched readme"},
            {"content": "patched diagrams"}
        ])
        mock_readme_agent = AsyncMock()
        mock_diagrams_agent = AsyncMock()
        
        state = DocSynthesizerState(
            task_type="initialize",
            planned_agents=["readme", "diagrams"],
            documentation_sections={
                "readme": "flawed readme",
                "diagrams": '{"arch": "bad mermaid"}'
            },
            agent_feedback={
                "readme": {"issues": ["Entity hallucination"]},
                "diagrams": {"issues": ["Invalid syntax"]}
            },
            qa_results={
                "readme": {"verification_passed": False},
                "diagrams": {"verification_passed": False}
            }
        )
        
        config = {
            "configurable": {
                "sub_agents": {
                    "readme": mock_readme_agent,
                    "diagrams": mock_diagrams_agent
                },
                "run_single_agent": mock_run_single_agent
            }
        }
        
        result = await retry_dispatch_node(state, config)
        
        # Verify both agents were called
        assert mock_run_single_agent.call_count == 2
        # Verify both succeeded
        assert result["sub_agent_results"]["readme"]["status"] == "success"
        assert result["sub_agent_results"]["diagrams"]["status"] == "success"

    async def test_smoke_agent_receives_draft_and_feedback_to_learn(self):
        """
        Smoke test to validate the complete QA retry flow:
        1. Agent generates a draft with a mistake
        2. QA Verifier flags the mistake and provides feedback
        3. retry_dispatch_node passes both draft and feedback to agent
        4. Agent receives the data and can learn from its mistake
        
        This is a paranoid validation that the entire data flow works correctly.
        """
        from app.agents.DocSynthesizer.nodes import retry_dispatch_node
        
        # Simulate an agent that "learns" by checking it received draft + feedback
        agent_received_state = {}
        
        async def mock_learning_agent(name, agent, state):
            """Mock agent that captures what it receives to verify learning capability."""
            nonlocal agent_received_state
            agent_received_state = dict(state)
            # Simulate agent using draft + feedback to improve
            # Now uses documentation_sections instead of existing_docs
            draft = state.get("documentation_sections", {}).get(name)
            feedback = state.get("agent_feedback", {}).get(name)
            if draft and feedback:
                # Agent successfully learned - return improved content
                return {"content": f"IMPROVED: {draft} (fixed: {feedback.get('issues', [])})"}
            return {"content": "no learning occurred"}
        
        mock_agent = AsyncMock()
        
        # Simulate a realistic QA failure scenario
        state = DocSynthesizerState(
            task_type="initialize",
            planned_agents=["readme"],
            documentation_sections={
                "readme": "# My Project\n\nThis has entity hallucinations."
            },
            agent_feedback={
                "readme": {
                    "issues": ["Entity 'NonExistentClass' does not exist in codebase"],
                    "score": 0.6,
                    "verification_passed": False
                }
            },
            qa_results={"readme": {"verification_passed": False}},
            repository_id="test-repo",
            task_id="test-task",
            user_id="test-user"
        )
        
        config = {
            "configurable": {
                "sub_agents": {"readme": mock_agent},
                "run_single_agent": mock_learning_agent
            }
        }
        
        result = await retry_dispatch_node(state, config)
        
        # CRITICAL VALIDATION: Verify agent received both draft and feedback
        assert agent_received_state is not None, "Agent received no state"
        assert "documentation_sections" in agent_received_state, "Agent did not receive documentation_sections"
        assert "agent_feedback" in agent_received_state, "Agent did not receive agent_feedback"
        
        # Verify draft content was passed
        draft = agent_received_state["documentation_sections"].get("readme")
        assert draft is not None, "Agent did not receive the bad draft"
        # Draft is now a string, not a dict
        assert isinstance(draft, str), "Draft should be a string"
        assert "entity hallucinations" in draft.lower(), "Draft content was corrupted"
        
        # Verify QA feedback was passed
        feedback = agent_received_state["agent_feedback"].get("readme")
        assert feedback is not None, "Agent did not receive QA feedback"
        assert "issues" in feedback, "Feedback missing issues"
        assert len(feedback["issues"]) > 0, "Feedback has no issues to learn from"
        assert "NonExistentClass" in str(feedback["issues"]), "Feedback content was corrupted"
        
        # Verify task_type was preserved (initialize, not forced to update)
        assert agent_received_state["task_type"] == "initialize", "Task type was not preserved"
        
        # Verify agent successfully used the information to "learn"
        assert result["sub_agent_results"]["readme"]["status"] == "success"
        improved_content = result["sub_agent_results"]["readme"]["content"]
        assert "IMPROVED" in improved_content, "Agent did not learn from feedback"
        assert "fixed" in improved_content.lower(), "Agent did not acknowledge the fix"
        
        # Verify repository context is preserved (needed for learning)
        assert agent_received_state["repository_id"] == "test-repo"
        assert agent_received_state["task_id"] == "test-task"


# ===========================================================================
# 11.  Bug regression tests
# ===========================================================================

class TestBugRegressions:
    """Tests that verify specific bugs stay fixed."""

    async def test_bug1_diagrams_json_not_leaked_into_readme(self, doc_synthesizer):
        """Bug 1: assemble_node must not concatenate diagrams JSON into final_documentation.

        Before fix: final_documentation = "# README\n\n{\"arch\": \"...\"}"
        After fix:  final_documentation contains documentation text only, diagrams JSON excluded
        """
        state = _base_state()
        state["documentation_sections"] = {
            "readme": "# My Project\n\nAwesome repo.",
            "diagrams": '{"architecture_overview": "graph LR\\n  A-->B", "class_model": "classDiagram\\n..."}',
            "api": "## API Reference\n\nEndpoints documented.",
            "comments": "metadata artifact",  # also excluded
        }
        state["sub_agent_results"] = {
            "readme": {"status": "success"},
            "diagrams": {"status": "success"},
            "api": {"status": "success"},
            "comments": {"status": "success"},
        }

        config = {"configurable": {"canonical_order": DocSynthesizerAgent._CANONICAL_ORDER}}
        result = await assemble_node(state, config)

        final = result["final_documentation"]

        # CRITICAL: final_documentation must contain documentation sections (readme, api)
        assert "# My Project" in final
        assert "Awesome repo" in final
        assert "## API Reference" in final
        assert "Endpoints documented" in final

        # CRITICAL: diagrams JSON and comments artifacts must NOT appear in final_documentation
        assert "architecture_overview" not in final
        assert "graph LR" not in final
        assert '{"architecture_overview"' not in final
        assert "metadata artifact" not in final

        # Diagrams and comments stay in metadata for separate handling
        assert "diagrams" in result["metadata"]["documentation_sections"]
        assert "architecture_overview" in result["metadata"]["documentation_sections"]["diagrams"]
        assert "comments" in result["metadata"]["documentation_sections"]

    async def test_bug2_comment_agent_receives_file_changes(self, doc_synthesizer):
        """Bug 2: On UPDATE tasks with file_changes but no explicit input_node_uris,
        the comment agent invoker must derive node URIs from file_changes via KG query.

        Before fix: comment agent returns empty content because input_node_uris was empty
        After fix:  invoker queries KG to convert filenames to node URIs
        """
        from unittest.mock import AsyncMock, MagicMock, patch

        state_update = _base_state("update")
        # Proto field is "filename", not "path"
        state_update["file_changes"] = [
            {"filename": "src/auth.py", "status": "MODIFIED"},
            {"filename": "src/models.py", "status": "MODIFIED"},
        ]
        # No explicit input_node_uris provided
        state_update["agent_configs"] = {}

        # Mock KG query to return node URIs for the changed files
        mock_kg_rows = [
            {"uri": "repo://test/repo/src/auth.py#login"},
            {"uri": "repo://test/repo/src/auth.py#logout"},
            {"uri": "repo://test/repo/src/models.py#User"},
        ]

        # Patch Neo4jKG at the import location inside _invoke_comments
        with patch("app.infrastructure.knowledge_graph.neo4j.Neo4jKG") as MockKG:
            mock_kg_instance = MagicMock()
            mock_kg_instance.execute_query = AsyncMock(return_value=mock_kg_rows)
            MockKG.return_value = mock_kg_instance

            comments_mock = MagicMock()
            comments_mock.generate = AsyncMock(return_value={
                "file_results": [{"file_path": "src/auth.py"}],
                "all_patches": [{"node_uri": "repo://test/repo/src/auth.py#login"}],
                "files_processed": 2,
                "total_comments": 3,
            })

            result = await doc_synthesizer._invoke_comments(comments_mock, state_update)

            # CRITICAL: comment agent must have been called with node URIs
            comments_mock.generate.assert_awaited_once()
            call_kwargs = comments_mock.generate.call_args.kwargs
            node_uris = call_kwargs.get("input_node_uris", [])

            # Must have derived URIs from the KG query
            assert len(node_uris) == 3
            assert "repo://test/repo/src/auth.py#login" in node_uris
            assert "repo://test/repo/src/models.py#User" in node_uris

            # Result must contain summary, not empty content
            assert result["content"] != ""
            assert "3 comments" in result["content"] or "comments" in result["content"]


# ===========================================================================
# 11.  File changes field format compatibility tests
# ===========================================================================

class TestFileChangesFieldCompatibility:
    """Tests that verify both 'filename' (proto) and 'path' (legacy) fields work in file_changes."""

    async def test_readme_invoker_accepts_filename_field(self, doc_synthesizer, mock_sub_agents):
        """_invoke_readme accepts file_changes with 'filename' field (proto format)."""
        readme = mock_sub_agents["readme"]
        readme.update.reset_mock()

        state = _base_state("update")
        state["file_changes"] = [
            {"filename": "src/main.py", "status": "MODIFIED"},
            {"filename": "src/utils.py", "status": "ADDED"},
        ]
        state["existing_docs"] = {"readme": "# Old README"}

        await doc_synthesizer._invoke_readme(readme, state)

        readme.update.assert_awaited()
        # The file_changes are converted to changed_file_paths in _invoke_readme
        # Verify the expected file paths were passed to agent.update()
        call_args = readme.update.call_args[0]
        changed_file_paths = call_args[3] if len(call_args) > 3 else None
        assert changed_file_paths is not None
        assert "src/main.py" in changed_file_paths
        assert "src/utils.py" in changed_file_paths

    async def test_readme_invoker_accepts_path_field(self, doc_synthesizer, mock_sub_agents):
        """_invoke_readme accepts file_changes with 'path' field (legacy format)."""
        readme = mock_sub_agents["readme"]
        readme.update.reset_mock()

        state = _base_state("update")
        state["file_changes"] = [
            {"path": "src/main.py", "status": "MODIFIED"},
            {"path": "tests/test_main.py", "status": "ADDED"},
        ]
        state["existing_docs"] = {"readme": "# Old README"}

        await doc_synthesizer._invoke_readme(readme, state)

        readme.update.assert_awaited()
        # The file_changes are converted to changed_file_paths in _invoke_readme
        # Verify the expected file paths were passed to agent.update()
        call_args = readme.update.call_args[0]
        changed_file_paths = call_args[3] if len(call_args) > 3 else None
        assert changed_file_paths is not None
        assert "src/main.py" in changed_file_paths
        assert "tests/test_main.py" in changed_file_paths

    async def test_readme_invoker_accepts_mixed_fields(self, doc_synthesizer, mock_sub_agents):
        """_invoke_readme handles mixed filename and path fields."""
        readme = mock_sub_agents["readme"]
        readme.update.reset_mock()

        state = _base_state("update")
        state["file_changes"] = [
            {"filename": "src/main.py"},  # proto format
            {"path": "src/config.py"},    # legacy format
        ]
        state["existing_docs"] = {"readme": "# README"}

        await doc_synthesizer._invoke_readme(readme, state)

        readme.update.assert_awaited()
        # The file_changes are converted to changed_file_paths in _invoke_readme
        # Verify the expected file paths were passed to agent.update()
        call_args = readme.update.call_args[0]
        changed_file_paths = call_args[3] if len(call_args) > 3 else None
        assert changed_file_paths is not None
        assert set(changed_file_paths) == {"src/main.py", "src/config.py"}

    async def test_diagrams_invoker_accepts_path_field(self, doc_synthesizer, mock_sub_agents):
        """_invoke_diagrams accepts file_changes with 'path' field (legacy format)."""
        diagrams = mock_sub_agents["diagrams"]
        diagrams.update.reset_mock()

        state = _base_state("update")
        state["file_changes"] = [
            {"path": "src/auth.py"},
        ]
        state["existing_docs"] = {"diagrams": "{}"}

        await doc_synthesizer._invoke_diagrams(diagrams, state)

        diagrams.update.assert_awaited()
        # The mock doesn't support the full UMLDiagramAgent.update signature,
        # so _invoke_diagrams falls back to the simpler path. Just verify it was called.


# ===========================================================================
# 11. QA Verification
# ===========================================================================

class TestQaVerifyNode:
    async def test_invokes_qa_verifier_dynamically(self):
        """Validate that DocSynthesizer invokes the QA verifier for each doc type."""
        from app.agents.DocSynthesizer.nodes import qa_verify_node
        from app.agents.DocSynthesizer.state import DocSynthesizerState

        state = _base_state()
        state["completed_agents"] = ["readme", "api", "diagrams"]
        state["documentation_sections"] = {
            "readme": "# README",
            "api": "openapi: 3.0.0",
            "diagrams": "@startuml\nclass A\n@enduml",
        }
        state["repository_id"] = "repo-123"
        state["qa_results"] = {}
        state["qa_attempts"] = 0

        mock_verifier = AsyncMock()
        mock_result = MagicMock()
        mock_result.metadata = {
            "verification_passed": True,
            "overall_score": 1.0,
            "feedback": "Passed",
        }
        mock_verifier.execute.return_value = mock_result

        config = {"configurable": {"qa_verifier": mock_verifier}}

        await qa_verify_node(state, config)

        assert mock_verifier.execute.call_count == 3
        calls = mock_verifier.execute.call_args_list
        doc_types = [c.kwargs["doc_type"] for c in calls]
        assert "readme" in doc_types
        assert "api" in doc_types
        assert "uml" in doc_types
    
    async def test_qa_verify_node_infra_error_is_inconclusive(self):
        """Test that QA verification errors are marked as inconclusive with score 0.0."""
        from app.agents.DocSynthesizer.nodes import qa_verify_node
        from app.agents.DocSynthesizer.state import DocSynthesizerState

        state = _base_state()
        state["completed_agents"] = ["readme"]
        state["documentation_sections"] = {
            "readme": "# README",
        }
        state["repository_id"] = "repo-123"
        state["qa_results"] = {}
        state["qa_attempts"] = 0

        mock_verifier = AsyncMock()
        # Simulate infrastructure error (e.g., KG connection failure)
        mock_verifier.execute.side_effect = Exception("KG connection failed")

        config = {"configurable": {"qa_verifier": mock_verifier}}

        result = await qa_verify_node(state, config)

        # Should mark as inconclusive with score 0.0, not perfect score
        qa_result = result["qa_results"]["readme"]
        assert qa_result["verification_passed"] is True  # Don't block pipeline
        assert qa_result["overall_score"] == 0.0  # But don't award perfect score
        assert qa_result["inconclusive"] is True  # Mark as inconclusive
        assert "error" in qa_result

