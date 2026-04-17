"""Shared fixtures for Orchestrator tests.

Scope hierarchy:
  module   - mock orchestrator instance (graph compiled once)
  function - fresh state dicts per test
"""
from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock

import pytest

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tests.smoke_payload_utils import prioritize_repos_with_input_code

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")


# ---------------------------------------------------------------------------
# Mock sub-agent factories
# ---------------------------------------------------------------------------

def make_mock_doc_synthesizer(
    content: str = "# Generated README\n\nDocumentation content.",
    delay: float = 0.0,
) -> Any:
    """Mock DocSynthesizer with configurable response delay."""
    import asyncio

    async def _generate(repository_id, task_id, repository_context=None, config=None):
        if delay:
            await asyncio.sleep(delay)
        return content

    async def _update(
        repository_id, task_id, existing_docs=None, file_changes=None,
        repository_context=None, config=None,
    ):
        if delay:
            await asyncio.sleep(delay)
        return content + "\n\n*Updated.*"

    async def _execute(**kwargs):
        if delay:
            await asyncio.sleep(delay)
        
        task_type = kwargs.get("task_type", "initialize")
        res_content = content
        if task_type == "update":
            res_content = content + "\n\n*Updated.*"
            
        from app.agents.base.agent import AgentResult
        return AgentResult(
            content=res_content,
            metadata={"documentation_sections": {"readme": res_content}},
            status="success",
            intermediate_steps=[]
        )

    agent = MagicMock()
    agent.generate = _generate
    agent.update = _update
    agent.execute = _execute
    return agent


def make_mock_changelog_agent(
    changelog_content: str = "## v1.1.0\n\n- Fixed bug\n- Added feature",
    delay: float = 0.0,
) -> Any:
    """Mock ChangelogComposer with configurable response delay."""
    import asyncio

    async def _execute(task_data=None, repository_id=None, task_id=None, **kwargs):
        if delay:
            await asyncio.sleep(delay)
        return {
            "status": "success",
            "changelog_content": changelog_content,
            "entries_added": 2,
            "entries_skipped": 0,
        }

    agent = MagicMock()
    agent.execute = _execute
    return agent


# ---------------------------------------------------------------------------
# LLM mock (no-op — orchestrator doesn't route via LLM)
# ---------------------------------------------------------------------------

def _build_mock_llm() -> Any:
    import json
    llm = MagicMock()
    
    async def fake_ainvoke(messages, *args, **kwargs):
        content = " ".join([getattr(m, "content", "") for m in messages])
        plan = {"steps": []}
        
        # Determine plan based on task type in prompt
        if "**Task Type:** update" in content:
            # For update with commits
            if "int-parallel" in content:
                plan = {"steps": [
                    {"agent_name": "doc_synthesizer", "dependencies": [], "parameters": {}},
                    {"agent_name": "changelog", "dependencies": [], "parameters": {}}
                ]}
            elif "abc123" in content or "Commits present: True" in content:
                plan = {"steps": [
                    {"agent_name": "doc_synthesizer", "dependencies": [], "parameters": {}},
                    {"agent_name": "changelog", "dependencies": ["doc_synthesizer"], "parameters": {}}
                ]}
            else:
                plan = {"steps": [
                    {"agent_name": "doc_synthesizer", "dependencies": [], "parameters": {}}
                ]}
        else:
            plan = {"steps": [
                {"agent_name": "doc_synthesizer", "dependencies": [], "parameters": {}}
            ]}
            
        return MagicMock(content=json.dumps(plan))

    llm.ainvoke = AsyncMock(side_effect=fake_ainvoke)
    return llm


# ---------------------------------------------------------------------------
# Real LLM for integration/smoke
# ---------------------------------------------------------------------------

def _build_real_llm(max_tokens: int = 8192) -> Any:
    from langchain_openai import ChatOpenAI
    api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("LLM_OPENROUTER_API_KEY")
    if not api_key:
        pytest.skip("OPENROUTER_API_KEY not set — skipping real-LLM test")
    model = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001").strip('"')
    return ChatOpenAI(
        model=model,
        openai_api_key=api_key,
        openai_api_base="https://openrouter.ai/api/v1",
        temperature=0.2,
        max_tokens=max_tokens,
    )


# ---------------------------------------------------------------------------
# Core fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def mock_llm():
    return _build_mock_llm()


@pytest.fixture(scope="module")
def mock_doc_synthesizer():
    return make_mock_doc_synthesizer()


@pytest.fixture(scope="module")
def mock_changelog_agent():
    return make_mock_changelog_agent()


@pytest.fixture(scope="module")
def orchestrator(mock_llm, mock_doc_synthesizer, mock_changelog_agent):
    """OrchestratorAgent with all sub-agents mocked — graph compiled once per module."""
    from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
    return OrchestratorAgent(
        llm=mock_llm,
        doc_synthesizer=mock_doc_synthesizer,
        changelog_agent=mock_changelog_agent,
    )


# ---------------------------------------------------------------------------
# State builders (function scope — fresh per test)
# ---------------------------------------------------------------------------

def _base_state(task_type: str = "initialize") -> Dict:
    return {
        "messages": [],
        "task_id": "test-task-123",
        "repository_id": "repo://test-user/test-repo",
        "task_type": task_type,
        "task_data": {},
        "agents_to_run": [],
        "agent_results": {},
        "final_output": None,
        "error": None,
    }


@pytest.fixture
def state_init():
    return _base_state("initialize")


@pytest.fixture
def state_update():
    s = _base_state("update")
    s["task_data"] = {
        "commits": [{"sha": "abc123", "message": "fix: fixed bug"}],
        "changed_files": [{"path": "src/main.py"}],
        "current_readme_files": [{"file_path": "README.md", "content": "# Old README"}],
        "repository": {
            "name": "test-repo",
            "description": "Test repository",
            "language": "Python",
            "tech_stack": ["FastAPI"],
            "has_api": True,
        },
    }
    return s


@pytest.fixture
def state_update_no_commits():
    s = _base_state("update")
    s["task_data"] = {
        "changed_files": [{"path": "src/main.py"}],
    }
    return s


# ---------------------------------------------------------------------------
# Smoke fixtures (real LLM + KG)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def smoke_llm():
    return _build_real_llm(max_tokens=8192)


@pytest.fixture(scope="module")
def smoke_repo_ids() -> List[str]:
    """Discover REPOSITORY nodes from the live KG."""
    neo4j_uri = os.getenv("NEO4J_URI")
    if not neo4j_uri:
        pytest.skip("NEO4J_URI not set — skipping smoke tests")
    try:
        from langchain_neo4j import Neo4jGraph
        graph = Neo4jGraph(
            url=neo4j_uri,
            username=os.getenv("NEO4J_USERNAME", "neo4j"),
            password=os.getenv("NEO4J_PASSWORD", ""),
            database=os.getenv("NEO4J_DATABASE", "neo4j"),
        )
        rows = graph.query(
            "MATCH (r:KGNode {kind:'REPOSITORY'}) "
            "RETURN r.uri AS uri ORDER BY r.uri"
        ) or []
        uris = [r["uri"] for r in rows if r.get("uri")]
        if not uris:
            pytest.skip("No REPOSITORY nodes found in KG")
        max_r = int(os.getenv("SMOKE_MAX_REPOS", "3"))
        selected = prioritize_repos_with_input_code(uris, max_r)
        preferred_count = sum(
            1 for uri in selected if (PROJECT_ROOT / "tests" / "artifacts" / "inputCode" / uri.rsplit("/", 1)[-1]).exists()
        )
        print(
            f"\n[smoke] Discovered {len(uris)} repos, selected {len(selected)} "
            f"({preferred_count} backed by tests/artifacts/inputCode)"
        )
        return selected
    except Exception as exc:
        pytest.skip(f"KG not reachable: {exc}")
