import pytest
from unittest.mock import AsyncMock, MagicMock
from app.infrastructure.persistence.supabase_memory_store import (
    SupabaseMemoryStore,
    parse_namespace,
)

def test_parse_namespace():
    # 1. User preferences
    assert parse_namespace(("_user_", "u123")) == ("preference", None, None)

    # 2. Legacy global
    assert parse_namespace(("_global_", "comment")) == ("procedural", "comment", None)

    # 3. Legacy repo namespace
    assert parse_namespace(("comment", "repo-abc")) == ("procedural", "comment", "repo-abc")

    # 4. Hierarchical namespaces (episodic, semantic, procedural)
    assert parse_namespace(("audoclyphia", "proj123", "repo-xyz", "episodic")) == ("episodic", None, "repo-xyz")
    assert parse_namespace(("audoclyphia", "proj123", "repo-xyz", "semantic")) == ("semantic", None, "repo-xyz")
    assert parse_namespace(("audoclyphia", "proj123", "procedural")) == ("procedural", None, None)
    
    # 5. Global skills namespace
    assert parse_namespace(("audoclyphia", "skills", "readme", "markdown")) == ("procedural", "readme", None)


@pytest.mark.asyncio
async def test_supabase_memory_store_operations():
    # Mock connection and pool
    mock_conn = AsyncMock()
    mock_pool = MagicMock()
    mock_pool.acquire.return_value.__aenter__.return_value = mock_conn

    # Initialize store
    store = SupabaseMemoryStore("postgresql://localhost/dummy")
    store._pool = mock_pool

    # Test put
    namespace = ("audoclyphia", "proj123", "repo-xyz", "episodic")
    await store.put(namespace, "key-abc", {"foo": "bar"})

    # Check insert arguments
    mock_conn.execute.assert_called_once()
    sql_arg = mock_conn.execute.call_args[0][0]
    args = mock_conn.execute.call_args[0][1:]
    
    assert "INSERT INTO public.memory_store" in sql_arg
    assert args[0] == ["audoclyphia", "proj123", "repo-xyz", "episodic"]  # namespace
    assert args[1] == "key-abc"                   # key
    assert "bar" in args[2]                       # value JSON
    # args[3] is embedding_literal (None or vector string)
    assert args[4] == "episodic"                  # parsed memory_type
    assert args[5] is None                        # parsed agent_name
    assert args[6] == "repo-xyz"                  # parsed repository_id

    # Reset mock and test get
    mock_conn.execute.reset_mock()
    mock_conn.fetchrow.return_value = {"key": "key-abc", "value": '{"foo": "bar"}'}
    
    item = await store.get(namespace, "key-abc")
    assert item is not None
    assert item.key == "key-abc"
    assert item.value == {"foo": "bar"}
    mock_conn.fetchrow.assert_called_once()

    # Reset mock and test search
    mock_conn.fetchrow.reset_mock()
    mock_conn.fetch.return_value = [
        {"key": "key-abc", "value": '{"foo": "bar"}'}
    ]
    
    items = await store.search(namespace)
    assert len(items) == 1
    assert items[0].key == "key-abc"
    assert items[0].value == {"foo": "bar"}
    mock_conn.fetch.assert_called_once()

    # Reset mock and test delete
    mock_conn.fetch.reset_mock()
    await store.delete(namespace, "key-abc")
    mock_conn.execute.assert_called_once()
    assert "DELETE FROM" in mock_conn.execute.call_args[0][0]
