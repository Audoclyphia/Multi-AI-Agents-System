"""Unit tests for Orchestrator nodes and helpers.

All tests use mocks — no LLM calls, no network, no KG.
Each class tests one node or helper function in isolation.
"""
from __future__ import annotations

import asyncio
import hashlib
import time
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock

import pytest

from tests.orchestrator.conftest import (
    _base_state,
    make_mock_doc_synthesizer,
    make_mock_changelog_agent,
)


# ---------------------------------------------------------------------------
# route_node
# ---------------------------------------------------------------------------

class TestRouteNode:
    """route_node sets agents_to_run based on task type and commit data."""

    async def test_initialize_runs_only_doc_synthesizer(self):
        from app.agents.orchestrator.nodes import route_node
        state = _base_state("initialize")
        result = await route_node(state)
        assert result["agents_to_run"] == ["doc_synthesizer"]

    async def test_update_without_commits_runs_only_doc_synthesizer(self):
        from app.agents.orchestrator.nodes import route_node
        state = _base_state("update")
        state["task_data"] = {"changed_files": [{"path": "src/x.py"}]}
        result = await route_node(state)
        assert result["agents_to_run"] == ["doc_synthesizer"]

    async def test_update_with_commits_runs_both_agents(self):
        from app.agents.orchestrator.nodes import route_node
        state = _base_state("update")
        state["task_data"] = {
            "commits": [{"sha": "abc", "message": "fix: something"}],
        }
        result = await route_node(state)
        assert "doc_synthesizer" in result["agents_to_run"]
        assert "changelog" in result["agents_to_run"]

    async def test_update_with_empty_commits_list_no_changelog(self):
        from app.agents.orchestrator.nodes import route_node
        state = _base_state("update")
        state["task_data"] = {"commits": []}  # empty list, falsy
        result = await route_node(state)
        assert "changelog" not in result["agents_to_run"]

    async def test_missing_task_type_defaults_to_initialize(self):
        from app.agents.orchestrator.nodes import route_node
        state = _base_state()
        del state["task_type"]
        result = await route_node(state)
        assert result["agents_to_run"] == ["doc_synthesizer"]

# ---------------------------------------------------------------------------
# planner_node
# ---------------------------------------------------------------------------

class TestPlannerNode:
    """planner_node calls LLM and returns PlanOutput."""

    async def test_planner_returns_plan_from_llm(self):
        from app.agents.orchestrator.nodes import planner_node
        import json
        
        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content=json.dumps({
            "steps": [{"agent_name": "doc_synthesizer", "dependencies": []}]
        })))
        
        config = {"configurable": {"llm": mock_llm}}
        state = _base_state("initialize")
        
        result = await planner_node(state, config)
        
        assert "plan" in result
        assert result["plan"]["steps"][0]["agent_name"] == "doc_synthesizer"

    async def test_initialize_full_project_infers_baseline_once(self, monkeypatch):
        from app.agents.orchestrator import nodes as orchestrator_nodes
        import json

        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content=json.dumps({
            "steps": [{"agent_name": "doc_synthesizer", "dependencies": []}]
        })))

        persisted = []

        def _fake_upsert(repo_id, cfg):
            persisted.append((repo_id, cfg))
            return True

        monkeypatch.setattr(
            orchestrator_nodes.RepositoryStore,
            "upsert_repository_config",
            staticmethod(_fake_upsert),
        )

        state = _base_state("initialize")
        state["documentation_config"] = {
            "format": "MARKDOWN",
            "artifact_policy": {
                "full_project_mode": True,
                "initialize_infer_baseline": True,
                "update_allow_additive_inference": True,
            },
            "artifact_plan": [],
            "inference_metadata": {"baseline_initialized": False},
        }
        state["task_data"] = {
            "repository_context": {
                "has_api": True,
                "has_tests": True,
                "project_types": ["api"],
                "tech_stack": ["fastapi", "jwt"],
                "key_features": ["Authentication: login and token flow"],
            }
        }

        result = await orchestrator_nodes.planner_node(
            state,
            {"configurable": {"llm": mock_llm}},
        )

        assert result["documentation_config"]["inference_metadata"]["baseline_initialized"] is True
        assert any(a.get("file_path") == "CONTRIBUTING.md" for a in result["artifact_plan"])
        assert persisted, "Expected inferred baseline config to be persisted"

    async def test_initialize_with_existing_baseline_does_not_reinfer(self, monkeypatch):
        from app.agents.orchestrator import nodes as orchestrator_nodes
        import json

        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content=json.dumps({
            "steps": [{"agent_name": "doc_synthesizer", "dependencies": []}]
        })))

        persisted = []

        def _fake_upsert(repo_id, cfg):
            persisted.append((repo_id, cfg))
            return True

        monkeypatch.setattr(
            orchestrator_nodes.RepositoryStore,
            "upsert_repository_config",
            staticmethod(_fake_upsert),
        )

        baseline = [{
            "doc_type": "README",
            "file_path": "README.md",
            "owner_agent": "readme",
        }]
        state = _base_state("initialize")
        state["documentation_config"] = {
            "artifact_policy": {"full_project_mode": True},
            "artifact_plan": baseline,
            "inference_metadata": {"baseline_initialized": True},
        }
        state["task_data"] = {
            "repository_context": {
                "has_api": True,
                "tech_stack": ["fastapi", "jwt"],
            }
        }

        result = await orchestrator_nodes.planner_node(
            state,
            {"configurable": {"llm": mock_llm}},
        )

        assert result["artifact_plan"] == baseline
        assert not persisted, "Baseline should not be re-persisted when already initialized"

    async def test_update_allows_additive_inference_only(self, monkeypatch):
        from app.agents.orchestrator import nodes as orchestrator_nodes
        import json

        mock_llm = MagicMock()
        mock_llm.ainvoke = AsyncMock(return_value=MagicMock(content=json.dumps({
            "steps": [{"agent_name": "doc_synthesizer", "dependencies": []}]
        })))

        persisted = []

        def _fake_upsert(repo_id, cfg):
            persisted.append((repo_id, cfg))
            return True

        monkeypatch.setattr(
            orchestrator_nodes.RepositoryStore,
            "upsert_repository_config",
            staticmethod(_fake_upsert),
        )

        state = _base_state("update")
        state["documentation_config"] = {
            "artifact_policy": {
                "full_project_mode": True,
                "update_allow_additive_inference": True,
            },
            "artifact_plan": [
                {
                    "doc_type": "README",
                    "file_path": "README.md",
                    "owner_agent": "readme",
                }
            ],
            "inference_metadata": {"baseline_initialized": True},
        }
        state["task_data"] = {
            "commits": [{"sha": "abc", "message": "feat: add deployment stack"}],
            "repository_context": {
                "has_api": True,
                "has_tests": True,
                "project_types": ["api", "infrastructure"],
                "tech_stack": ["fastapi", "docker"],
            },
        }

        result = await orchestrator_nodes.planner_node(
            state,
            {"configurable": {"llm": mock_llm}},
        )

        file_paths = {a.get("file_path") for a in result["artifact_plan"]}
        assert "README.md" in file_paths
        assert "docs/DEPLOYMENT.md" in file_paths
        assert persisted, "Expected additive artifact updates to be persisted"

# ---------------------------------------------------------------------------
# scheduler_node
# ---------------------------------------------------------------------------

class TestSchedulerNode:
    """scheduler_node determines next agents to run based on dependencies."""

    async def test_scheduler_picks_independent_steps(self):
        from app.agents.orchestrator.nodes import scheduler_node
        state = _base_state()
        state["plan"] = {"steps": [
            {"agent_name": "agent1", "dependencies": []},
            {"agent_name": "agent2", "dependencies": ["agent1"]}
        ]}
        state["agent_results"] = {}
        
        result = await scheduler_node(state)
        
        assert result["agents_to_run"] == ["agent1"]
        assert len(result["plan"]["steps"]) == 1
        assert result["plan"]["steps"][0]["agent_name"] == "agent2"

    async def test_scheduler_picks_dependent_step_when_ready(self):
        from app.agents.orchestrator.nodes import scheduler_node
        state = _base_state()
        state["plan"] = {"steps": [
            {"agent_name": "agent2", "dependencies": ["agent1"]}
        ]}
        state["agent_results"] = {"agent1": {"status": "success"}}
        
        result = await scheduler_node(state)
        
        assert result["agents_to_run"] == ["agent2"]
        assert result["plan"]["steps"] == []

    async def test_scheduler_returns_empty_when_no_steps_ready(self):
        from app.agents.orchestrator.nodes import scheduler_node
        state = _base_state()
        state["plan"] = {"steps": [
            {"agent_name": "agent2", "dependencies": ["agent1"]}
        ]}
        state["agent_results"] = {} # agent1 hasn't run
        
        result = await scheduler_node(state)
        
        assert result["agents_to_run"] == []
        assert len(result["plan"]["steps"]) == 1

    async def test_scheduler_empty_plan_terminates(self):
        from app.agents.orchestrator.nodes import scheduler_node
        state = _base_state()
        state["plan"] = {"steps": []}
        
        result = await scheduler_node(state)
        
        assert result["agents_to_run"] == []
        assert result["plan"]["steps"] == []


# ---------------------------------------------------------------------------
# execute_node
# ---------------------------------------------------------------------------

class TestExecuteNode:
    """execute_node calls sub-agents and collects results."""

    def _make_config(self, doc_synthesizer=None, changelog_agent=None) -> Dict:
        return {
            "configurable": {
                "doc_synthesizer": doc_synthesizer,
                "changelog_agent": changelog_agent,
            }
        }

    async def test_doc_synthesizer_called_on_initialize(self):
        from app.agents.orchestrator.nodes import execute_node
        doc = make_mock_doc_synthesizer()
        state = _base_state("initialize")
        state["agents_to_run"] = ["doc_synthesizer"]

        result = await execute_node(state, self._make_config(doc_synthesizer=doc))

        assert "doc_synthesizer" in result["agent_results"]
        r = result["agent_results"]["doc_synthesizer"]
        assert r["status"] == "success"
        assert len(r["content"]) > 0

    async def test_both_agents_called_for_update_with_commits(self):
        from app.agents.orchestrator.nodes import execute_node
        doc = make_mock_doc_synthesizer()
        changelog = make_mock_changelog_agent()
        state = _base_state("update")
        state["agents_to_run"] = ["doc_synthesizer", "changelog"]
        state["task_data"] = {
            "commits": [{"sha": "abc", "message": "feat: new stuff"}],
        }

        result = await execute_node(
            state,
            self._make_config(doc_synthesizer=doc, changelog_agent=changelog),
        )

        assert "doc_synthesizer" in result["agent_results"]
        assert "changelog" in result["agent_results"]

    async def test_unregistered_agent_returns_error(self):
        from app.agents.orchestrator.nodes import execute_node
        state = _base_state("initialize")
        state["agents_to_run"] = ["doc_synthesizer"]

        # Pass no sub-agents at all
        result = await execute_node(state, self._make_config())
        assert result["agent_results"] == {} or result.get("error")

    async def test_agent_exception_captured_as_failed_status(self):
        from app.agents.orchestrator.nodes import execute_node

        async def _bad_execute(**kwargs):
            raise RuntimeError("Simulated agent crash")

        doc = MagicMock()
        doc.execute = _bad_execute
        state = _base_state("initialize")
        state["agents_to_run"] = ["doc_synthesizer"]

        result = await execute_node(state, self._make_config(doc_synthesizer=doc))

        r = result["agent_results"]["doc_synthesizer"]
        assert r["status"] == "failed"
        assert "Simulated agent crash" in r["error"]

    async def test_update_task_calls_agent_update(self):
        from app.agents.orchestrator.nodes import execute_node
        from app.agents.base.agent import AgentResult

        execute_called = []

        async def _execute(**kwargs):
            execute_called.append(kwargs)
            # Verify it's being called for update task
            assert kwargs.get("task_type") == "update"
            return AgentResult(
                content="Updated docs",
                metadata={},
                status="success"
            )

        doc = MagicMock()
        doc.execute = _execute
        state = _base_state("update")
        state["agents_to_run"] = ["doc_synthesizer"]
        state["task_data"] = {}

        await execute_node(state, self._make_config(doc_synthesizer=doc))
        assert execute_called, "execute() was not called for an 'update' task"
        # Verify task_type was passed correctly
        assert execute_called[0].get("task_type") == "update"


# ---------------------------------------------------------------------------
# assemble_node
# ---------------------------------------------------------------------------

class TestAssembleNode:
    """assemble_node merges agent_results into final_output."""

    async def test_final_output_has_required_keys(self):
        from app.agents.orchestrator.nodes import assemble_node
        state = _base_state("initialize")
        state["agent_results"] = {
            "doc_synthesizer": {"status": "success", "content": "# README"}
        }
        result = await assemble_node(state)
        fo = result["final_output"]
        for key in ("task_id", "repository_id", "task_type", "agents_ran",
                    "agents_succeeded", "agents_failed", "documentation", "changelog"):
            assert key in fo, f"Key '{key}' missing from final_output"

    async def test_succeeded_and_failed_lists_are_accurate(self):
        from app.agents.orchestrator.nodes import assemble_node
        state = _base_state("update")
        state["agent_results"] = {
            "doc_synthesizer": {"status": "success", "content": "docs"},
            "changelog": {"status": "failed", "content": "", "error": "boom"},
        }
        result = await assemble_node(state)
        fo = result["final_output"]
        assert "doc_synthesizer" in fo["agents_succeeded"]
        assert "changelog" in fo["agents_failed"]

    async def test_documentation_comes_from_doc_synthesizer_content(self):
        from app.agents.orchestrator.nodes import assemble_node
        state = _base_state("initialize")
        state["agent_results"] = {
            "doc_synthesizer": {"status": "success", "content": "# My Docs"}
        }
        result = await assemble_node(state)
        assert result["final_output"]["documentation"] == "# My Docs"

    async def test_changelog_comes_from_changelog_content_key(self):
        from app.agents.orchestrator.nodes import assemble_node
        state = _base_state("update")
        state["agent_results"] = {
            "doc_synthesizer": {"status": "success", "content": "docs"},
            "changelog": {
                "status": "success",
                "changelog_content": "## v1.1\n\n- change",
            },
        }
        result = await assemble_node(state)
        assert "v1.1" in result["final_output"]["changelog"]

    async def test_skipped_status_counts_as_succeeded(self):
        from app.agents.orchestrator.nodes import assemble_node
        state = _base_state("initialize")
        state["agent_results"] = {
            "doc_synthesizer": {"status": "skipped", "content": ""},
        }
        result = await assemble_node(state)
        assert "doc_synthesizer" in result["final_output"]["agents_succeeded"]

    async def test_empty_agent_results(self):
        from app.agents.orchestrator.nodes import assemble_node
        state = _base_state("initialize")
        state["agent_results"] = {}
        result = await assemble_node(state)
        fo = result["final_output"]
        assert fo["agents_ran"] == []
        assert fo["agents_succeeded"] == []
        assert fo["documentation"] == ""

    async def test_persists_markdown_artifacts_from_plan(self, monkeypatch):
        from app.agents.orchestrator import nodes as orchestrator_nodes

        saved = []

        def _fake_latest(*args, **kwargs):
            return None

        def _fake_save(**kwargs):
            saved.append(kwargs)
            return {"id": "row-1", **kwargs}

        monkeypatch.setattr(
            orchestrator_nodes.DocumentStore,
            "get_latest_generated_document",
            staticmethod(_fake_latest),
        )
        monkeypatch.setattr(
            orchestrator_nodes.DocumentStore,
            "save_generated_document",
            staticmethod(_fake_save),
        )

        state = _base_state("initialize")
        state["artifact_plan"] = [
            {"doc_type": "README", "file_path": "README.md", "owner_agent": "readme"},
            {
                "doc_type": "CONTRIBUTING_GUIDE",
                "file_path": "CONTRIBUTING.md",
                "owner_agent": "readme",
            },
        ]
        state["agent_results"] = {
            "doc_synthesizer": {
                "status": "success",
                "content": "# README",
                "metadata": {
                    "documentation_sections": {"readme": "# README"},
                    "sub_agent_results": {
                        "readme": {
                            "status": "success",
                            "readme_outputs": [
                                {"file_path": "README.md", "content": "# README"},
                                {
                                    "file_path": "CONTRIBUTING.md",
                                    "content": "# Contributing\n\nUse pull requests.",
                                },
                            ],
                        }
                    },
                },
            }
        }

        await orchestrator_nodes.assemble_node(state)

        by_path = {item["file_path"]: item for item in saved}
        assert "README.md" in by_path
        assert "CONTRIBUTING.md" in by_path
        assert by_path["README.md"]["doc_type"] == "README"
        assert by_path["CONTRIBUTING.md"]["doc_type"] == "CONTRIBUTING_GUIDE"

    async def test_skips_persist_when_hash_is_unchanged(self, monkeypatch):
        from app.agents.orchestrator import nodes as orchestrator_nodes

        existing_content = "# README"
        existing_hash = hashlib.sha256(existing_content.encode("utf-8")).hexdigest()
        saved = []

        def _fake_latest(repository_id, doc_type, file_path=None):
            if doc_type == "README" and file_path == "README.md":
                return {"content_hash": existing_hash}
            return None

        def _fake_save(**kwargs):
            saved.append(kwargs)
            return {"id": "row-1", **kwargs}

        monkeypatch.setattr(
            orchestrator_nodes.DocumentStore,
            "get_latest_generated_document",
            staticmethod(_fake_latest),
        )
        monkeypatch.setattr(
            orchestrator_nodes.DocumentStore,
            "save_generated_document",
            staticmethod(_fake_save),
        )

        state = _base_state("initialize")
        state["artifact_plan"] = [{"doc_type": "README", "file_path": "README.md"}]
        state["agent_results"] = {
            "doc_synthesizer": {
                "status": "success",
                "content": existing_content,
                "metadata": {
                    "documentation_sections": {"readme": existing_content},
                },
            }
        }

        await orchestrator_nodes.assemble_node(state)

        assert saved == []


# ---------------------------------------------------------------------------
# _extract_existing_docs helper
# ---------------------------------------------------------------------------

class TestExtractExistingDocs:
    """_extract_existing_docs pulls readme content from task_data."""

    def test_extracts_readme_from_current_readme_files(self):
        from app.agents.orchestrator.nodes import _extract_existing_docs
        task_data = {
            "current_readme_files": [
                {"file_path": "README.md", "content": "# Hello"},
            ]
        }
        result = _extract_existing_docs(task_data)
        assert "readme" in result
        assert "# Hello" in result["readme"]

    def test_joins_multiple_readme_files(self):
        from app.agents.orchestrator.nodes import _extract_existing_docs
        task_data = {
            "current_readme_files": [
                {"file_path": "README.md", "content": "Part 1"},
                {"file_path": "docs/README.md", "content": "Part 2"},
            ]
        }
        result = _extract_existing_docs(task_data)
        assert "Part 1" in result["readme"]
        assert "Part 2" in result["readme"]

    def test_empty_task_data_returns_empty_dict(self):
        from app.agents.orchestrator.nodes import _extract_existing_docs
        assert _extract_existing_docs({}) == {}

    def test_files_without_content_are_skipped(self):
        from app.agents.orchestrator.nodes import _extract_existing_docs
        task_data = {
            "current_readme_files": [
                {"file_path": "README.md", "content": ""},  # empty
                {"file_path": "docs/intro.md", "content": "Real content"},
            ]
        }
        result = _extract_existing_docs(task_data)
        assert result.get("readme") == "Real content"


# ---------------------------------------------------------------------------
# _proto_repo_to_context helper
# ---------------------------------------------------------------------------

class TestProtoRepoToContext:
    """_proto_repo_to_context normalises the proto Repository dict."""

    def test_none_input_returns_none(self):
        from app.agents.orchestrator.nodes import _proto_repo_to_context
        assert _proto_repo_to_context(None) is None

    def test_basic_fields_mapped_correctly(self):
        from app.agents.orchestrator.nodes import _proto_repo_to_context
        repo = {
            "name": "my-repo",
            "description": "A test repo",
            "language": "Python",
            "tech_stack": ["FastAPI", "SQLAlchemy"],
            "has_api": True,
            "has_cli": False,
            "has_tests": True,
        }
        ctx = _proto_repo_to_context(repo)
        assert ctx["name"] == "my-repo"
        assert ctx["language"] == "Python"
        assert ctx["has_api"] is True
        assert "FastAPI" in ctx["tech_stack"]

    def test_missing_fields_default_correctly(self):
        from app.agents.orchestrator.nodes import _proto_repo_to_context
        ctx = _proto_repo_to_context({"name": "minimal"})
        assert ctx["language"] == ""
        assert ctx["tech_stack"] == []
        assert ctx["has_api"] is True  # default is True

    def test_full_name_falls_back_to_name(self):
        from app.agents.orchestrator.nodes import _proto_repo_to_context
        ctx = _proto_repo_to_context({"name": "my-repo"})
        assert ctx["full_name"] == "my-repo"


# ---------------------------------------------------------------------------
# _run_doc_synthesizer helper
# ---------------------------------------------------------------------------

class TestRunDocSynthesizer:
    """_run_doc_synthesizer dispatches to generate or update correctly."""

    async def test_initialize_calls_generate(self):
        from app.agents.orchestrator.nodes import _run_doc_synthesizer
        from app.agents.base.agent import AgentResult

        execute_called = []

        async def _exec(**kwargs):
            execute_called.append(kwargs)
            # Verify it's being called for initialize task
            assert kwargs.get("task_type") == "initialize"
            return AgentResult(
                content="# Generated",
                metadata={},
                status="success"
            )

        agent = MagicMock()
        agent.execute = _exec
        state = _base_state("initialize")
        result = await _run_doc_synthesizer(agent, state)

        assert execute_called, "execute() was not called"
        assert result["status"] == "success"
        assert result["content"] == "# Generated"

    async def test_update_calls_update(self):
        from app.agents.orchestrator.nodes import _run_doc_synthesizer
        from app.agents.base.agent import AgentResult

        execute_called = []

        async def _exec(**kwargs):
            execute_called.append(kwargs)
            # Verify it's being called for update task
            assert kwargs.get("task_type") == "update"
            return AgentResult(
                content="# Updated",
                metadata={},
                status="success"
            )

        agent = MagicMock()
        agent.execute = _exec
        state = _base_state("update")
        state["task_data"] = {}
        result = await _run_doc_synthesizer(agent, state)

        assert execute_called, "execute() was not called"
        assert result["status"] == "success"
        assert result["content"] == "# Updated"

    async def test_exception_returns_failed_status(self):
        from app.agents.orchestrator.nodes import _run_doc_synthesizer

        async def _bad_execute(**kwargs):
            raise ValueError("Agent error")

        agent = MagicMock()
        agent.execute = _bad_execute
        state = _base_state("initialize")
        result = await _run_doc_synthesizer(agent, state)

        assert result["status"] == "failed"
        assert "Agent error" in result["error"]


# ---------------------------------------------------------------------------
# _run_changelog helper
# ---------------------------------------------------------------------------

class TestRunChangelog:
    """_run_changelog calls execute() and maps the result dict correctly."""

    async def test_success_returns_changelog_content(self):
        from app.agents.orchestrator.nodes import _run_changelog

        async def _exec(task_data=None, repository_id=None, task_id=None, **kwargs):
            return {
                "status": "success",
                "changelog_content": "## v1.0\n\n- init",
                "entries_added": 1,
                "entries_skipped": 0,
            }

        agent = MagicMock()
        agent.execute = _exec
        state = _base_state("update")
        state["task_data"] = {"commits": [{"sha": "abc"}]}
        result = await _run_changelog(agent, state)

        assert result["status"] == "success"
        assert "v1.0" in result["changelog_content"]
        assert result["entries_added"] == 1

    async def test_exception_returns_failed_status(self):
        from app.agents.orchestrator.nodes import _run_changelog

        async def _bad(**kwargs):
            raise RuntimeError("DB down")

        agent = MagicMock()
        agent.execute = _bad
        state = _base_state("update")
        result = await _run_changelog(agent, state)

        assert result["status"] == "failed"
        assert "DB down" in result["error"]

    async def test_non_dict_result_is_stringified(self):
        from app.agents.orchestrator.nodes import _run_changelog

        async def _exec(**kwargs):
            return "plain string result"

        agent = MagicMock()
        agent.execute = _exec
        state = _base_state("update")
        result = await _run_changelog(agent, state)

        assert result["status"] == "success"
        assert "plain string result" in result["changelog_content"]


# ---------------------------------------------------------------------------
# Update workflow data flow tests
# ---------------------------------------------------------------------------

class TestUpdateWorkflowDataFlow:
    """Verify existing_docs and file_changes flow correctly through update workflow."""

    async def test_existing_docs_passed_to_doc_synthesizer(self):
        from app.agents.orchestrator.nodes import _run_doc_synthesizer
        from app.agents.base.agent import AgentResult

        execute_kwargs = []

        async def _exec(**kwargs):
            execute_kwargs.append(kwargs)
            return AgentResult(content="Updated", metadata={}, status="success")

        agent = MagicMock()
        agent.execute = _exec
        state = _base_state("update")
        state["task_data"] = {
            "current_readme_files": [
                {"file_path": "README.md", "content": "# Old README content"}
            ],
        }
        await _run_doc_synthesizer(agent, state)

        assert execute_kwargs, "execute() was not called"
        passed_existing = execute_kwargs[0].get("existing_docs")
        assert passed_existing is not None
        assert "readme" in passed_existing
        assert "# Old README content" in passed_existing["readme"]

    async def test_file_changes_passed_to_doc_synthesizer(self):
        from app.agents.orchestrator.nodes import _run_doc_synthesizer
        from app.agents.base.agent import AgentResult

        execute_kwargs = []

        async def _exec(**kwargs):
            execute_kwargs.append(kwargs)
            return AgentResult(content="Updated", metadata={}, status="success")

        agent = MagicMock()
        agent.execute = _exec
        state = _base_state("update")
        state["task_data"] = {
            "changed_files": [
                {"filename": "src/main.py", "status": "MODIFIED"},
                {"filename": "tests/test_main.py", "status": "ADDED"},
            ],
        }
        await _run_doc_synthesizer(agent, state)

        assert execute_kwargs, "execute() was not called"
        passed_changes = execute_kwargs[0].get("file_changes")
        assert passed_changes is not None
        assert len(passed_changes) == 2

    async def test_repository_context_passed_to_doc_synthesizer(self):
        from app.agents.orchestrator.nodes import _run_doc_synthesizer
        from app.agents.base.agent import AgentResult

        execute_kwargs = []

        async def _exec(**kwargs):
            execute_kwargs.append(kwargs)
            return AgentResult(content="Docs", metadata={}, status="success")

        agent = MagicMock()
        agent.execute = _exec
        state = _base_state("update")
        state["task_data"] = {
            "repository": {
                "name": "test-repo",
                "description": "Test repository",
                "language": "Python",
                "has_api": True,
            },
            "changed_files": [{"filename": "src/api.py"}],
        }
        await _run_doc_synthesizer(agent, state)

        assert execute_kwargs, "execute() was not called"
        ctx = execute_kwargs[0].get("repository_context")
        assert ctx is not None
        assert ctx["name"] == "test-repo"
        assert ctx["has_api"] is True

    async def test_update_extracts_diagram_files(self):
        from app.agents.orchestrator.nodes import _extract_existing_docs

        task_data = {
            "current_readme_files": [
                {"file_path": "README.md", "content": "# Readme"}
            ],
            "current_diagram_files": [
                {"file_path": "docs/architecture.mmd", "content": "graph TD; A-->B"},
                {"file_path": "docs/sequence.mmd", "content": "sequenceDiagram; A->>B: msg"},
            ],
        }
        result = _extract_existing_docs(task_data)

        assert "readme" in result
        assert "docs/architecture.mmd" in result
        assert "docs/sequence.mmd" in result
        assert "graph TD" in result["docs/architecture.mmd"]

    async def test_update_extracts_api_doc_files(self):
        from app.agents.orchestrator.nodes import _extract_existing_docs

        task_data = {
            "current_api_doc_files": [
                {"file_path": "docs/openapi.yaml", "content": "openapi: 3.0.0\ninfo: ..."},
            ],
        }
        result = _extract_existing_docs(task_data)

        assert "docs/openapi.yaml" in result
        assert "openapi: 3.0.0" in result["docs/openapi.yaml"]

