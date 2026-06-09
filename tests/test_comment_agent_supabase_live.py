"""Live Supabase integration tests for CommentAgent LangMem episodic writes.

Requires DATABASE_URL (or MEMORYSTORE_POSTGRES_URI) in the environment.
Skip automatically when not configured.
"""

import os
import uuid

import pytest

from app.agents.DocSynthesizer.CommentAgent.nodes import reflect_node
from app.infrastructure.persistence.supabase_memory_store import SupabaseMemoryStore
from dotenv import load_dotenv
load_dotenv()  # loads .env from the project root

def _database_url() -> str | None:
    return os.getenv("DATABASE_URL") or os.getenv("MEMORYSTORE_POSTGRES_URI")


pytestmark = pytest.mark.integration


@pytest.fixture
async def supabase_store():
    url = _database_url()
    if not url:
        pytest.skip("DATABASE_URL or MEMORYSTORE_POSTGRES_URI not set")
    store = SupabaseMemoryStore(url)
    await store.setup()
    return store
def _database_url() -> str | None:
    url = os.getenv("DATABASE_URL") or os.getenv("MEMORYSTORE_POSTGRES_URI")
    print(f"\n[DEBUG] DATABASE_URL resolved to: {url!r}")
    return url

@pytest.mark.asyncio
async def test_reflect_failure_writes_episodic_to_supabase(supabase_store):
    repo_id = f"live-test/repo-{uuid.uuid4().hex[:8]}"
    project_id = repo_id

    state = {
        "generated_comment": "TODO",
        "current_node": {
            "kind": "METHOD",
            "name": "perimeter",
            "uri": f"repo://{repo_id}#perimeter",
            "summary": {"purpose": "Compute perimeter"},
            "language": "python",
        },
        "config": {"store": supabase_store, "max_retries": 2, "language": "python"},
        "repository_id": repo_id,
        "project_id": project_id,
        "current_retry_count": 0,
        "memory_entries": [],
    }

    result = await reflect_node(state)
    assert result.get("memory_entries")

    namespace = ("audoclyphia", project_id, repo_id, "episodic")
    entries = await supabase_store.search(namespace)
    assert entries, "No episodic rows written to Supabase"

    matching = [
        item for item in entries
        if "[Quality check failure]" in str(item.value.get("content", ""))
    ]
    assert matching, "Expected failure episodic entry in memory_store"

    for item in matching:
        await supabase_store.delete(namespace, item.key)
