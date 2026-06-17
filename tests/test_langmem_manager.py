import pytest
from unittest.mock import AsyncMock, MagicMock
from app.agents.DocSynthesizer import langmem_manager

@pytest.mark.asyncio
async def test_record_and_read_memories_hierarchical():
    store = {}
    project_id = "test-proj"
    repo_id = "test-repo"
    
    # 1. Record episodic memory
    ok = await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content="QA failed due to syntax error in tests",
        metadata={"step": "lint"}
    )
    assert ok is True
    
    # 2. Add some mock procedural and semantic memories manually
    store[("audoclyphia", project_id, "procedural")] = [
        {"rule": "Use proper formatting", "context": "all files", "instruction": "Do not output empty code blocks"}
    ]
    store[("audoclyphia", "skills", "readme", "markdown")] = [
        {"rule": "Global installation rule", "context": "readme", "instruction": "Prefer pip over manual install"}
    ]
    store[("audoclyphia", project_id, repo_id, "semantic")] = [
        {"category": "tone", "value": "formal"}
    ]
    
    # 3. Read memories back
    mems = await langmem_manager.read_memories_for_agent(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        agent_name="readme",
        doc_type="readme",
        language="markdown",
        user_id="user456"
    )
    
    assert len(mems["episodic"]) == 1
    assert mems["episodic"][0]["content"] == "QA failed due to syntax error in tests"
    assert mems["episodic"][0]["metadata"]["step"] == "lint"
    
    assert len(mems["procedural_project"]) == 1
    assert mems["procedural_project"][0]["rule"] == "Use proper formatting"
    
    assert len(mems["procedural_global"]) == 1
    assert mems["procedural_global"][0]["rule"] == "Global installation rule"
    
    assert len(mems["semantic"]) == 1
    assert mems["semantic"][0]["value"] == "formal"


@pytest.mark.asyncio
async def test_trigger_memory_consolidation(monkeypatch):
    store = {}
    project_id = "test-proj"
    repo_id = "test-repo"
    
    # 1. Record episodic memory to consolidate
    await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content="QA failed due to syntax error in tests",
        metadata={"step": "lint"}
    )
    
    # 2. Add existing procedural rule
    store[("audoclyphia", project_id, "procedural")] = [
        {"rule": "Old Rule", "context": "general", "instruction": "Do old things"}
    ]
    
    from app.agents.DocSynthesizer.langmem_manager import ProceduralRule
    
    # Mock manager response
    mock_response = {
        "memories": [
            ProceduralRule(
                rule="New Consolidated Rule",
                context="tests",
                instruction="Always check syntax"
            )
        ]
    }
    
    mock_mgr = AsyncMock()
    mock_mgr.ainvoke = AsyncMock(return_value=mock_response)
    
    # Mock create_memory_manager to return our mock manager
    mock_create = MagicMock(return_value=mock_mgr)
    monkeypatch.setattr("app.agents.DocSynthesizer.langmem_manager.create_memory_manager", mock_create)
    
    # Mock LLM provider to return a mock LLM (since trigger_memory_consolidation resolves LLM)
    mock_llm_provider = MagicMock()
    monkeypatch.setattr("app.agents.DocSynthesizer.langmem_manager._get_consolidation_llm", mock_llm_provider)
    
    # 3. Trigger consolidation
    success = await langmem_manager.trigger_memory_consolidation(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        agent_name="readme"
    )
    
    assert success is True
    
    # 4. Read back updated procedural rules
    proj_rules = store[("audoclyphia", project_id, "procedural")]
    assert len(proj_rules) == 1
    assert proj_rules[0]["rule"] == "New Consolidated Rule"
    assert proj_rules[0]["context"] == "tests"
    assert proj_rules[0]["instruction"] == "Always check syntax"


@pytest.mark.asyncio
async def test_record_episodic_memory_requires_store():
    ok = await langmem_manager.record_episodic_memory(
        store=None,
        project_id="test-proj",
        repo_id="test-repo",
        content="should not persist",
    )
    assert ok is False


@pytest.mark.asyncio
async def test_episodic_entries_to_comment_memories_qa_and_quality():
    episodes = [
        {
            "content": "[QA failure] Agent: comment. Reason: Too generic; missing parameters",
            "metadata": {"purpose": "QA verifier failure correction", "language": "python"},
        },
        {
            "content": "[Quality check success] FUNCTION 'foo' passed. Good comment: Validates input.",
            "metadata": {"kind": "FUNCTION", "language": "python", "purpose": "Validate user input"},
        },
    ]
    flat = langmem_manager.episodic_entries_to_comment_memories(episodes, default_language="python")
    assert len(flat) == 2
    qa = next(m for m in flat if "Too generic" in m.get("failure_reason", ""))
    assert qa["type"] == "failure_pattern"
    assert qa["purpose"] == "QA verifier failure correction"
    good = next(m for m in flat if m["type"] == "good_example")
    assert "Validates input" in good["comment"]


@pytest.mark.asyncio
async def test_log_qa_failure_memory():
    from app.agents.DocSynthesizer.nodes import log_qa_failure_memory
    
    store = {}
    state = {
        "repository_id": "test-repo-owner/test-repo-name",
    }
    feedback = {
        "issues": ["Issue 1", "Issue 2"],
        "critique": "Overall bad comment style"
    }
    
    await log_qa_failure_memory(
        agent_name="comments",
        feedback=feedback,
        state=state,
        store=store,
    )
    
    # Legacy repo namespace (memory_manager)
    repo_key = ("comment", "test-repo-owner/test-repo-name")
    assert repo_key in store
    entries = store[repo_key]
    assert len(entries) == 1
    assert entries[0]["type"] == "failure_pattern"
    assert "Overall bad comment style" in entries[0]["failure_reason"]
    assert "Issue 1" in entries[0]["failure_reason"]

    # LangMem episodic namespace
    episodic_key = (
        "audoclyphia",
        "test-repo-owner/test-repo-name",
        "test-repo-owner/test-repo-name",
        "episodic",
    )
    assert episodic_key in store
    assert len(store[episodic_key]) == 1
    assert "[QA failure]" in store[episodic_key][0]["content"]


