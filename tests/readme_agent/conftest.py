"""Shared fixtures for README Agent tests.

Scope hierarchy:
  session  - LLM (expensive to build), repo discovery
  module   - Agent instances (compile LangGraph graph once per module)
  function - State dicts (recreated fresh each test to avoid pollution)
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

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")


# ---------------------------------------------------------------------------
# Fake LLM helpers
# ---------------------------------------------------------------------------

class FakeChatModel:
    """Deterministic LLM that returns canned responses."""
    
    def __init__(self, response: str = "{}"):
        self.response = response
        
    async def ainvoke(self, messages, *args, **kwargs):
        from langchain_core.messages import AIMessage
        return AIMessage(content=self.response)
        
    def bind_tools(self, tools, **kwargs):
        return self


# ---------------------------------------------------------------------------
# State builders (function scope — fresh per test)
# ---------------------------------------------------------------------------

def _base_state(task_type: str = "initialize") -> Dict[str, Any]:
    return {
        "messages": [],
        "repository_id": "repo://test-user/test-repo",
        "task_id": "test-task",
        "task_type": task_type,
        "repository_context": {
            "name": "test-repo",
            "description": "Test repository",
            "language": "Python",
            "main_languages": ["Python"],
            "tech_stack": ["FastAPI"],
            "has_api": True,
            "has_cli": False,
            "has_tests": True,
        },
        "retrieved_context": [],
        "planned_sections": [],
        "repository_context": {},
        "readme_content": "",
        "error": None,
    }


@pytest.fixture
def state_init():
    """Fresh state for initialization tests."""
    return _base_state("initialize")


@pytest.fixture
def state_update():
    """Fresh state for update tests."""
    s = _base_state("update")
    s["existing_readme"] = "# Old README\n\nOld content."
    s["changed_files"] = ["src/main.py", "src/models.py"]
    return s


@pytest.fixture
def fake_llm():
    """Return a fake LLM that returns valid JSON."""
    return FakeChatModel('{"sections": ["title_description", "features"]}')


# ---------------------------------------------------------------------------
# Real LLM fixtures (for integration tests)
# ---------------------------------------------------------------------------

@pytest.fixture(scope="session")
def real_llm():
    """Build a real (cheap) OpenRouter LLM for integration tests."""
    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        pytest.skip("langchain-openai not installed")
        
    api_key = os.getenv("OPENROUTER_API_KEY") or os.getenv("LLM_OPENROUTER_API_KEY")
    if not api_key:
        pytest.skip("OPENROUTER_API_KEY not set — skipping real-LLM test")
        
    model = os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001").strip('"')
    return ChatOpenAI(
        model=model,
        openai_api_key=api_key,
        openai_api_base="https://openrouter.ai/api/v1",
        temperature=0.2,
        max_tokens=2048,
    )


@pytest.fixture(scope="session")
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
        return uris[:max_r]
    except Exception as exc:
        pytest.skip(f"KG not reachable: {exc}")
