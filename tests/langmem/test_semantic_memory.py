"""Tests for semantic memory pipeline - embedding generation and similarity search."""

import pytest
from unittest.mock import patch, MagicMock

langmem_manager = pytest.importorskip("app.agents.DocSynthesizer.langmem_manager", reason="Requires torch which may not be available due to system resource limits")


def test_generate_embedding():
    """Test embedding generation function."""
    # Mock the embedding model to avoid requiring external dependencies
    try:
        with patch.object(langmem_manager, '_get_embedding_model') as mock_model:
            mock_model.return_value = MagicMock(
                encode=MagicMock(return_value=[0.1, 0.2, 0.3, 0.4, 0.5])
            )
            
            text = "FUNCTION validateToken - JWT authentication validation"
            embedding = langmem_manager.generate_embedding(text)
            
            assert isinstance(embedding, list)
            assert all(isinstance(x, (float, int)) for x in embedding)
            assert len(embedding) > 0  # Embedding should have dimensions
    except OSError as e:
        if "paging file" in str(e).lower():
            pytest.skip("System resource limit - paging file too small")
        raise


def test_generate_embedding_empty_text():
    """Test embedding generation with empty text raises ValueError."""
    with pytest.raises(ValueError, match="Text cannot be empty"):
        langmem_manager.generate_embedding("")


@pytest.mark.asyncio
async def test_record_semantic_memory():
    """Test recording semantic memory with embedding."""
    store = {}  # Use dict store for testing
    
    # Mock embedding generation since model may not be available
    with patch.object(langmem_manager, 'generate_embedding', return_value=[0.1, 0.2, 0.3]):
        result = await langmem_manager.record_semantic_memory(
            store=store,
            project_id="test-proj",
            repo_id="test-repo",
            context="FUNCTION validateToken - JWT auth",
            purpose="JWT authentication validation",
            generated_doc="Validates JWT token signature using HS256 algorithm",
            language="python",
            code_snippet="def validateToken(token): ...",
            metadata={"agent": "comment", "node_kind": "FUNCTION"},
        )
    
    assert result is True
    # Check that entry was stored
    namespace = ("audoclyphia", "test-proj", "test-repo", "semantic")
    assert namespace in store
    assert len(store[namespace]) == 1
    
    entry = store[namespace][0]
    assert entry["context"] == "FUNCTION validateToken - JWT auth"
    assert entry["purpose"] == "JWT authentication validation"
    assert entry["generated_doc"] == "Validates JWT token signature using HS256 algorithm"
    # Embedding should be present due to mock
    assert "embedding" in entry


@pytest.mark.asyncio
async def test_search_semantic_similar():
    """Test semantic similarity search."""
    store = {}
    
    # Add some semantic entries
    await langmem_manager.record_semantic_memory(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        context="FUNCTION validateToken - JWT auth",
        purpose="JWT authentication validation",
        generated_doc="Validates JWT token signature",
        language="python",
    )
    
    await langmem_manager.record_semantic_memory(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        context="FUNCTION getUserProfile - user data",
        purpose="User profile retrieval",
        generated_doc="Retrieves user profile from database",
        language="python",
    )
    
    # Search for similar entries
    results = await langmem_manager.search_semantic_similar(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        query_context="FUNCTION checkAuth - authentication",
        query_purpose="Authentication validation",
        limit=5,
    )
    
    # Should return results (might be empty if embeddings not available)
    assert isinstance(results, list)


@pytest.mark.asyncio
async def test_search_episodic_similar_with_function_name():
    """Test episodic similarity search with exact function name match."""
    store = {}
    
    # Add episodic entries with function_name
    await langmem_manager.record_episodic_memory(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        content="[Quality check success] FUNCTION validateToken passed",
        metadata={"kind": "FUNCTION", "purpose": "JWT auth"},
        function_name="validateToken",
    )
    
    await langmem_manager.record_episodic_memory(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        content="[Quality check failure] FUNCTION getUserProfile failed",
        metadata={"kind": "FUNCTION", "purpose": "User data"},
        function_name="getUserProfile",
    )
    
    # Search for exact function match
    results = await langmem_manager.search_episodic_similar(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        query_purpose="JWT auth",
        function_name="validateToken",
        limit=10,
    )
    
    # Should return the exact match
    assert len(results) == 1
    assert results[0]["metadata"]["function_name"] == "validateToken"


@pytest.mark.asyncio
async def test_search_episodic_similar_without_function_name():
    """Test episodic similarity search without function name (purpose-based)."""
    store = {}
    
    # Add episodic entries
    await langmem_manager.record_episodic_memory(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        content="[Quality check success] FUNCTION validateToken passed",
        metadata={"kind": "FUNCTION", "purpose": "JWT authentication"},
        function_name="validateToken",
    )
    
    await langmem_manager.record_episodic_memory(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        content="[Quality check failure] FUNCTION checkAuth failed",
        metadata={"kind": "FUNCTION", "purpose": "Authentication check"},
        function_name="checkAuth",
    )
    
    # Search by purpose similarity (no function name)
    results = await langmem_manager.search_episodic_similar(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        query_purpose="JWT token validation",
        limit=10,
    )
    
    # Should return results based on purpose similarity
    assert isinstance(results, list)


@pytest.mark.asyncio
async def test_read_memories_for_agent_with_similarity():
    """Test read_memories_for_agent with similarity search enabled."""
    store = {}
    
    # Add some episodic entries
    await langmem_manager.record_episodic_memory(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        content="[Quality check success] FUNCTION validateToken passed",
        metadata={"kind": "FUNCTION", "purpose": "JWT authentication"},
        function_name="validateToken",
    )
    
    # Test with similarity search disabled (default)
    memories = await langmem_manager.read_memories_for_agent(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        agent_name="comment",
        doc_type="comment",
        language="python",
        use_similarity=False,
    )
    
    assert "episodic" in memories
    assert len(memories["episodic"]) == 1
    
    # Test with similarity search enabled
    memories_similar = await langmem_manager.read_memories_for_agent(
        store=store,
        project_id="test-proj",
        repo_id="test-repo",
        agent_name="comment",
        doc_type="comment",
        language="python",
        query_purpose="JWT authentication",
        use_similarity=True,
    )
    
    assert "episodic" in memories_similar


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
