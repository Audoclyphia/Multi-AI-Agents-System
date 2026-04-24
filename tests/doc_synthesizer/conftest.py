"""Shared fixtures for DocSynthesizer tests.

Scope hierarchy:
  session  - LLM (expensive to build), repo discovery
  module   - Agent instances (compile LangGraph graph once per module)
  function - State dicts (recreated fresh each test to avoid pollution)
"""

from __future__ import annotations

import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import AsyncMock, MagicMock

import pytest

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from tests.smoke_payload_utils import prioritize_repos_with_input_code

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")

ARTIFACTS_DIR = PROJECT_ROOT / "tests" / "artifacts" / "doc_synthesizer"

# ---------------------------------------------------------------------------
# LLM helpers
# ---------------------------------------------------------------------------

def _build_real_llm(max_tokens: int = 2048) -> Any:
    """Build a real (cheap) OpenRouter LLM for integration/smoke tests."""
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


def _build_mock_llm() -> Any:
    """An LLM that never hits the network — returns a fixed JSON diagram spec."""
    from langchain_core.messages import AIMessage
    llm = MagicMock()
    llm.ainvoke = AsyncMock(return_value=AIMessage(
        content='[{"diagram_type":"architecture","label":"Overview","description":"High level"}]'
    ))
    llm.bind_tools = MagicMock(return_value=llm)
    return llm


# ---------------------------------------------------------------------------
# Mock sub-agent factories
# ---------------------------------------------------------------------------

def make_mock_readme_agent(readme_content: str = "# Mock README\n\nGenerated content.") -> Any:
    from app.agents.base.agent import AgentResult
    agent = MagicMock()
    agent.generate = AsyncMock(return_value=readme_content)
    
    async def _update(repo_id, task_id, existing_readme, changed_files=None, config=None, user_id=None, **kwargs):
        return readme_content + "\n\n*Updated.*"
    
    agent.update = AsyncMock(side_effect=_update)
    return agent


def make_mock_diagrams_agent(delay: float = 0.0) -> Any:
    """Mock diagrams agent.  ``delay`` simulates parallel work duration."""
    from app.agents.base.agent import AgentResult
    import asyncio

    async def _generate(repo_id, task_id, config=None):
        if delay:
            await asyncio.sleep(delay)
        return AgentResult(
            content='{"architecture_overview": "graph LR\\n  A-->B"}',
            metadata={"diagrams_generated": ["architecture_overview"]},
            status="success",
        )

    async def _update(repo_id, task_id, existing_diagram_content, added_nodes=None, modified_nodes=None, deleted_nodes=None, files=None, changed_files=None, changed_node_uris=None, config=None, user_id=None, retrieved_context=None, repository_context=None, **kwargs):
        return AgentResult(
            content='{"architecture_overview": "graph LR\\n  A-->B updated"}',
            metadata={"diagrams_generated": ["architecture_overview"]},
            status="success",
        )

    agent = MagicMock()
    agent.generate = AsyncMock(side_effect=_generate)
    agent.update = AsyncMock(side_effect=_update)
    return agent


def make_mock_api_agent() -> Any:
    agent = MagicMock()
    agent.handle_orchestrator_request = AsyncMock(
        return_value={"documentation": {"openapi": "3.0.0", "paths": {}}}
    )
    return agent


def make_mock_comments_agent() -> Any:
    agent = MagicMock()
    agent.generate = AsyncMock(return_value={
        "file_results": [],
        "all_patches": [],
        "files_processed": 2,
        "total_comments": 5,
    })
    return agent


# ---------------------------------------------------------------------------
# Core fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def mock_llm():
    return _build_mock_llm()


@pytest.fixture(scope="module")
def mock_sub_agents():
    return {
        "readme":   make_mock_readme_agent(),
        "diagrams": make_mock_diagrams_agent(),
        "api":      make_mock_api_agent(),
        "comments": make_mock_comments_agent(),
    }


@pytest.fixture(scope="module")
def doc_synthesizer(mock_llm, mock_sub_agents):
    """DocSynthesizer with all sub-agents mocked — compiles graph once per module."""
    from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
    return DocSynthesizerAgent(llm=mock_llm, sub_agents=mock_sub_agents)


# ---------------------------------------------------------------------------
# State builders (function scope — fresh per test)
# ---------------------------------------------------------------------------

def _base_state(task_type: str = "initialize") -> Dict[str, Any]:
    return {
        "messages": [],
        "repository_id": "repo://test-user/test-repo",
        "task_id": "unit-test-task",
        "task_type": task_type,
        "repository_context": {
            "name": "test-repo",
            "description": "Unit test repo",
            "language": "Python",
            "tech_stack": ["FastAPI"],
            "has_api": True,
            "has_cli": False,
            "has_tests": True,
        },
        "file_changes": [],
        "planned_agents": [],
        "completed_agents": [],
        "sub_agent_results": {},
        "agent_configs": {},
        "existing_docs": {},
        "agent_feedback": {},
        "diagram_specs": [],
        "diagram_placeholders": [],
        "generated_diagrams": {},
        "documentation_sections": {},
        "final_documentation": None,
        "intermediate_results": [],
        "error": None,
        "metadata": {},
    }


@pytest.fixture
def state_init():
    return _base_state("initialize")


@pytest.fixture
def state_update():
    s = _base_state("update")
    s["existing_docs"] = {"readme": "# Old README\n\nOld content."}
    s["file_changes"] = [{"filename": "src/auth.py"}, {"filename": "src/models.py"}]
    return s


@pytest.fixture
def state_no_api():
    s = _base_state("initialize")
    s["repository_context"]["has_api"] = False
    return s


# ---------------------------------------------------------------------------
# Smoke-test fixtures (real LLM + real KG)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def smoke_llm():
    return _build_real_llm(max_tokens=2048)


@pytest.fixture(scope="module")
def smoke_repo_ids() -> List[str]:
    """Discover all repo URIs from the live KG (up to SMOKE_MAX_REPOS)."""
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
