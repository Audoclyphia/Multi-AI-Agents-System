import pytest
import logging
from unittest.mock import AsyncMock, MagicMock
from app.agents.DocSynthesizer import langmem_manager

logger = logging.getLogger(__name__)

@pytest.mark.asyncio
async def test_record_and_read_memories_hierarchical():
    store = {}
    logger.info("=" * 80)
    logger.info("TEST: Using DICT store (type=%s)", type(store).__name__)
    logger.info("This test uses a plain Python dict, NOT Supabase")
    logger.info("=" * 80)
    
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
    logger.info("=" * 80)
    logger.info("TEST: Using DICT store for consolidation test")
    logger.info("=" * 80)
    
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
    
    # Mock LLM to return consolidated rules as JSON
    mock_response = MagicMock()
    mock_response.content = '[{"rule": "New Consolidated Rule", "context": "tests", "instruction": "Always check syntax"}]'
    
    mock_llm = AsyncMock()
    mock_llm.ainvoke = AsyncMock(return_value=mock_response)
    
    # Mock _get_consolidation_llm to return our mock LLM
    monkeypatch.setattr("app.agents.DocSynthesizer.langmem_manager._get_consolidation_llm", lambda: mock_llm)
    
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
    logger.info("=" * 80)
    logger.info("TEST: Using DICT store for QA failure memory test")
    logger.info("=" * 80)
    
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


# ============================================================================
# SUPABASE INTEGRATION TEST (Optional - requires MEMORYSTORE_BACKEND=postgres)
# ============================================================================

@pytest.mark.asyncio
@pytest.mark.integration  # Mark as integration test (skip in unit tests)
async def test_record_memory_with_supabase():
    """Test that memory writes actually persist to Supabase.
    
    This test requires:
    - MEMORYSTORE_BACKEND=postgres
    - MEMORYSTORE_POSTGRES_URI or DATABASE_URL set
    - Supabase database accessible
    
    Run with: pytest -m integration tests/test_langmem_manager.py
    Skip with: pytest -m "not integration" tests/
    """
    from app.infrastructure.persistence.memory_store import get_store
    import uuid
    
    logger.info("=" * 80)
    logger.info("INTEGRATION TEST: Testing with REAL Supabase store")
    logger.info("=" * 80)
    
    # Get the real store (SupabaseMemoryStore or InMemoryStore depending on env)
    store = await get_store()
    
    logger.info("Store type: %s", type(store).__name__)
    
    # Use unique IDs to avoid conflicts
    test_id = str(uuid.uuid4())[:8]
    project_id = f"test-proj-{test_id}"
    repo_id = f"test-repo-{test_id}"
    
    # Record episodic memory
    logger.info("Writing memory with project_id=%s, repo_id=%s", project_id, repo_id)
    ok = await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content=f"Integration test memory - {test_id}",
        metadata={"test": "integration", "test_id": test_id}
    )
    
    assert ok is True, "record_episodic_memory should return True"
    logger.info("Memory write reported success")
    
    # If using SupabaseMemoryStore, verify it was written to database
    store_type = type(store).__name__
    if store_type == "SupabaseMemoryStore":
        logger.info("=" * 80)
        logger.info("VERIFICATION: Checking if data was written to Supabase")
        logger.info("=" * 80)
        
        # Read back from store
        namespace = ("audoclyphia", project_id, repo_id, "episodic")
        items = await store.search(namespace)
        
        logger.info("Found %d items in namespace %s", len(items), namespace)
        
        assert len(items) >= 1, f"Should have at least 1 episodic memory, found {len(items)}"
        
        # Find our test memory
        found = False
        for item in items:
            if item.value.get("metadata", {}).get("test_id") == test_id:
                found = True
                logger.info("✅ Found test memory in Supabase!")
                logger.info("   Content: %s", item.value.get("content"))
                break
        
        assert found, f"Test memory with test_id={test_id} not found in Supabase"
        
        # Clean up test data
        logger.info("Cleaning up test data...")
        for item in items:
            if item.value.get("metadata", {}).get("test_id") == test_id:
                await store.delete(namespace, item.key)
                logger.info("Deleted test memory: %s", item.key)
        
        logger.info("=" * 80)
        logger.info("✅ INTEGRATION TEST PASSED: Data successfully written to Supabase")
        logger.info("=" * 80)
    
    elif store_type == "InMemoryStore":
        logger.warning("=" * 80)
        logger.warning("⚠️  Store type is InMemoryStore (not persistent)")
        logger.warning("Set MEMORYSTORE_BACKEND=postgres to test Supabase integration")
        logger.warning("=" * 80)
        pytest.skip("InMemoryStore detected - skipping Supabase verification")
    
    else:
        logger.warning("Unknown store type: %s", store_type)
        pytest.skip(f"Unknown store type {store_type} - cannot verify")


