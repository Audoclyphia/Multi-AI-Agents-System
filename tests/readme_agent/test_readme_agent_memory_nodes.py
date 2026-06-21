"""Integration tests for README Agent memory nodes.

Covers:
    1. generate_sections_node  — reads hierarchical memories from all scopes
                                 and passes the assembled context to the prompt
                                 builder (llm=None exercises the codepath up to
                                 and including the memory read).
    2. grounded_validation_node
       a) writes `good_section` when the LLM returns a long, quality README
       b) writes `bad_section`  when the LLM returns near-empty content

All tests use an in-process dict store and AsyncMock for the LLM;
no real Neo4j or API calls are made.

Run with:
    pytest tests/test_readme_agent_memory_nodes.py
"""

import pytest
from unittest.mock import AsyncMock, MagicMock

# Import enums so config dicts satisfy `.value` calls inside prompt builders
from app.agents.DocSynthesizer.readmeAgent.state import (
    Audience,
    Goal,
    Verbosity,
    Tone,
    BadgeStyle,
)

from app.agents.DocSynthesizer.readmeAgent.nodes import (
    generate_sections_node,
    grounded_validation_node,
)
from app.agents.DocSynthesizer import memory_manager


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_config(store, llm=None):
    """Build a RunnableConfig dict that nodes unpack via config.get('configurable', {})."""
    return {"configurable": {"store": store, "llm": llm}}


def _make_state(repo_id: str = "test-org/readme-repo", user_id: str | None = None, **kwargs):
    """Minimal ReadmeAgentState with proper enum instances in config.

    Enum values are required because prompt builders call e.g. ``config['tone'].value``.
    """
    base = {
        "repository_id": repo_id,
        "user_id": user_id,
        "config": {
            "audience": Audience.DEVELOPERS,
            "goal": Goal.GET_STARTED_FAST,
            "verbosity": Verbosity.STANDARD,
            "tone": Tone.NEUTRAL,
            "include_badges": BadgeStyle.NONE,
            "custom_badges": None,
            "sections": ["title_description", "installation", "usage"],
            "project_scope": False,
            "mode": "generate",
            "markdown": None,
        },
        "planned_sections": ["title_description", "installation", "usage"],
        "retrieved_context": [],
        "repository_context": {},
        "readme_content": "",
        "readme_outputs": [],
    }
    base.update(kwargs)
    return base


def _make_llm_mock(response_text: str) -> AsyncMock:
    """Create an AsyncMock LLM whose ainvoke returns the given text."""
    mock_response = MagicMock()
    mock_response.content = response_text
    llm = AsyncMock()
    llm.ainvoke = AsyncMock(return_value=mock_response)
    return llm


# ---------------------------------------------------------------------------
# Test 1 — generate_sections_node reads hierarchical memories without crashing
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_generate_sections_node_reads_all_memory_scopes():
    """
    Seed the store with data at every hierarchy level (global, repo, user).
    Call generate_sections_node with llm=None so the built-in mock content path
    executes without a real LLM call.  Verify:
      • the node returns readme_content (the mock fallback sections joined)
      • the three scopes were read correctly by inspecting the populated store
    """
    store = {}
    repo_id = "test-org/readme-repo"
    user_id = "user_readme_1"

    # Seed global memories
    memory_manager.write_global_memories(store, "readme", [
        {
            "type": "good_section",
            "section": "installation",
            "content_preview": "Global: pip install mypackage",
            "tone": "neutral",
            "audience": "developers",
        }
    ])

    # Seed repo memories
    memory_manager.write_memories(store, "readme", repo_id, [
        {
            "type": "bad_section",
            "section": "installation",
            "failure_reason": "Missing virtualenv setup instructions",
            "bad_content_preview": "Just run pip install",
        }
    ])

    # Seed user preferences
    memory_manager.write_user_preferences(store, user_id, [
        {"type": "preference", "category": "audience", "value": "senior developers"},
    ])

    state = _make_state(repo_id=repo_id, user_id=user_id)
    config = _make_config(store, llm=None)

    result = await generate_sections_node(state, config)

    # Node must produce content (mock path joins section placeholders)
    readme = result.get("readme_content", "")
    assert readme, "generate_sections_node returned empty readme_content"

    # Confirm all three scopes were actually populated (i.e. readable)
    global_pool = store.get(("_global_", "readme"), [])
    repo_pool   = store.get(("readme", repo_id), [])
    user_pool   = store.get(("_user_", user_id), [])

    assert len(global_pool) == 1
    assert len(repo_pool)   == 1
    assert len(user_pool)   == 1
    assert user_pool[0]["value"] == "senior developers"


@pytest.mark.asyncio
async def test_generate_sections_node_tolerates_empty_store():
    """An empty store must not crash the node — all scopes return empty lists gracefully."""
    state = _make_state()
    config = _make_config(store={}, llm=None)

    result = await generate_sections_node(state, config)
    assert result.get("readme_content"), "Node should still return content with an empty store"


# ---------------------------------------------------------------------------
# Test 2a — grounded_validation_node writes good_section for quality README
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_grounded_validation_node_writes_good_section():
    """
    When the LLM returns a long, well-formed README (≥50 chars), the node
    should write a `good_section` entry to the repository memory pool.
    """
    store = {}
    repo_id = "test-org/readme-repo"

    quality_readme = (
        "# My Project\n\n"
        "This project solves the problem of X by doing Y.\n\n"
        "## Installation\n\n```bash\npip install myproject\n```\n\n"
        "## Usage\n\nRun `myproject --help` to see available commands."
    )  # well over 50 chars

    # Mock LLM returns the quality README unchanged (grounded validation approves it)
    llm = _make_llm_mock(quality_readme)

    state = _make_state(
        repo_id=repo_id,
        readme_content="# Draft README\n\nInitial content.",
    )
    config = _make_config(store, llm=llm)

    result = await grounded_validation_node(state, config)

    assert result["current_step"] == "complete"
    assert len(result["readme_content"]) >= 50

    # A good_section entry must be in the repo pool
    repo_pool = store.get(("readme", repo_id))
    assert repo_pool is not None, "Repo memory pool was not written"

    good_entries = [e for e in repo_pool if e.get("type") == "good_section"]
    assert len(good_entries) == 1, f"Expected 1 good_section, got {len(good_entries)}"
    assert good_entries[0]["section"] == "full_readme"
    assert "My Project" in good_entries[0]["content_preview"]


# ---------------------------------------------------------------------------
# Test 2b — grounded_validation_node writes bad_section for near-empty README
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_grounded_validation_node_writes_bad_section_on_empty_output():
    """
    When the LLM returns near-empty content (<50 chars), the node should write
    a `bad_section` entry so future runs know to avoid this failure mode.
    """
    store = {}
    repo_id = "test-org/readme-repo"

    # Mock LLM returns almost nothing — simulates a hallucination / truncation failure
    llm = _make_llm_mock("Too short.")  # 10 chars — well under the 50-char threshold

    state = _make_state(
        repo_id=repo_id,
        readme_content="# Draft README\n\nSome draft content here.",
    )
    config = _make_config(store, llm=llm)

    result = await grounded_validation_node(state, config)

    assert result["current_step"] == "complete"

    # A bad_section entry must be in the repo pool
    repo_pool = store.get(("readme", repo_id))
    assert repo_pool is not None, "Repo memory pool was not written"

    bad_entries = [e for e in repo_pool if e.get("type") == "bad_section"]
    assert len(bad_entries) == 1, f"Expected 1 bad_section, got {len(bad_entries)}"
    assert bad_entries[0]["section"] == "full_readme"
    assert "near-empty" in bad_entries[0]["failure_reason"].lower()


# ---------------------------------------------------------------------------
# Test 2c — grounded_validation_node skips when llm is None
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_grounded_validation_node_skips_and_does_not_write_memory_without_llm():
    """
    When no LLM is configured, the node returns the draft README unchanged
    and does NOT write anything to memory (no signal to preserve).
    """
    store = {}
    repo_id = "test-org/readme-repo"
    draft = "# Draft\n\nNo LLM configured for this run."

    state = _make_state(repo_id=repo_id, readme_content=draft)
    config = _make_config(store, llm=None)

    result = await grounded_validation_node(state, config)

    assert result["readme_content"] == draft
    assert result["current_step"] == "complete"

    # Nothing should have been written to memory
    repo_pool = store.get(("readme", repo_id))
    assert repo_pool is None, "Memory must NOT be written when LLM is absent"
