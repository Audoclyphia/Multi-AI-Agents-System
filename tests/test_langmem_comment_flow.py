"""End-to-end LangMem tests for comment-agent learning loop."""

import pytest
from unittest.mock import AsyncMock, MagicMock

from app.agents.DocSynthesizer import langmem_manager
from app.agents.DocSynthesizer.nodes import log_qa_failure_memory


@pytest.mark.asyncio
async def test_record_read_roundtrip_via_read_memories_for_agent():
    store = {}
    repo_id = "org/payments-service"
    project_id = repo_id
    purpose = "Process card payments asynchronously."

    ok = await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content=(
            "[Quality check failure] FUNCTION 'chargeCard': "
            "Comment is not semantically relevant (similarity=0.21). "
            "Bad comment: Charges the card."
        ),
        metadata={
            "agent": "comment",
            "source": "reflect_node",
            "kind": "FUNCTION",
            "language": "python",
            "purpose": purpose,
            "bad_comment": "Charges the card.",
        },
    )
    assert ok is True

    ctx = await langmem_manager.read_memories_for_agent(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        agent_name="comment",
        doc_type="comment",
        language="python",
    )
    flat = langmem_manager.episodic_entries_to_comment_memories(
        ctx["episodic"],
        default_language="python",
    )

    assert len(flat) == 1
    mem = flat[0]
    assert mem["type"] == "failure_pattern"
    assert mem["purpose"] == purpose
    assert mem["bad_comment"] == "Charges the card."


@pytest.mark.asyncio
async def test_log_qa_failure_memory_writes_langmem_episodic():
    store = {}
    state = {
        "repository_id": "org/api",
        "project_id": "org/api",
    }
    feedback = {
        "issues": ["Comments are too generic"],
        "critique": "Comments must describe behavior",
    }

    await log_qa_failure_memory("comments", feedback, state, store)

    namespace = ("audoclyphia", "org/api", "org/api", "episodic")
    episodes = store.get(namespace, [])
    assert len(episodes) == 1
    assert "[QA failure]" in episodes[0]["content"]
    assert "Comments must describe behavior" in episodes[0]["content"]

    flat = langmem_manager.episodic_entries_to_comment_memories(episodes)
    assert len(flat) == 1
    assert flat[0]["type"] == "failure_pattern"
    assert flat[0]["purpose"] == "QA verifier failure correction"


@pytest.mark.asyncio
async def test_record_episodic_memory_returns_false_without_store():
    ok = await langmem_manager.record_episodic_memory(
        store=None,
        project_id="p",
        repo_id="r",
        content="[Quality check failure] test",
    )
    assert ok is False


@pytest.mark.asyncio
async def test_consolidation_produces_procedural_rules_readable_on_next_run(monkeypatch):
    store = {}
    repo_id = "org/shop"
    project_id = repo_id

    await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content="[Quality check failure] FUNCTION 'addItem': too generic",
        metadata={"agent": "comment", "purpose": "Add item to cart"},
    )

    from app.agents.DocSynthesizer.langmem_manager import ProceduralRule

    mock_mgr = AsyncMock()
    mock_mgr.ainvoke = AsyncMock(return_value={
        "memories": [
            ProceduralRule(
                rule="Avoid generic comments",
                context="cart functions",
                instruction="Mention cart state changes explicitly.",
            )
        ]
    })
    monkeypatch.setattr(
        "app.agents.DocSynthesizer.langmem_manager.create_memory_manager",
        MagicMock(return_value=mock_mgr),
    )
    monkeypatch.setattr(
        "app.agents.DocSynthesizer.langmem_manager._get_consolidation_llm",
        MagicMock(),
    )

    consolidated = await langmem_manager.trigger_memory_consolidation(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        agent_name="comment",
    )
    assert consolidated is True

    ctx = await langmem_manager.read_memories_for_agent(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        agent_name="comment",
        doc_type="comment",
        language="python",
    )
    assert len(ctx["procedural_project"]) == 1
    assert ctx["procedural_project"][0]["instruction"].startswith("Mention cart")
