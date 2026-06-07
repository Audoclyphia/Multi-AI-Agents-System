"""LangGraph BaseStore factory (shared memory / knowledge store).

Provides ``get_store()`` which returns one of three backends driven by
``MemoryStoreSettings.backend``:

* ``"memory"``   → ``InMemoryStore``     (dev / testing, no persistence)
* ``"postgres"`` → ``SupabaseMemoryStore`` (production, uses existing
                    ``public.memory_store`` table in Supabase Postgres)
"""

from __future__ import annotations

import logging
from typing import Optional

from langgraph.store.memory import InMemoryStore

from ...config.settings import get_settings

logger = logging.getLogger(__name__)

_store: Optional[object] = None


async def get_store() -> object:
    """Return the application-wide memory store (singleton).

    Backend is selected from ``Settings().memory_store.backend``:

    * ``"memory"``   → ``InMemoryStore`` (default, non-persistent).
    * ``"postgres"`` → ``SupabaseMemoryStore`` backed by Supabase Postgres
                       using the existing ``public.memory_store`` table.
    """
    global _store
    if _store is not None:
        return _store

    cfg = get_settings().memory_store

    if cfg.backend == "postgres":
        _store = await _build_supabase_store(cfg.postgres_uri)
    else:
        _store = InMemoryStore()
        logger.info("Using in-memory store (dev mode)")

    return _store


async def _build_supabase_store(uri: Optional[str]) -> object:
    if not uri:
        raise ValueError(
            "MEMORYSTORE_POSTGRES_URI (or DATABASE_URL) must be set "
            "when MEMORYSTORE_BACKEND=postgres"
        )

    from .supabase_memory_store import SupabaseMemoryStore

    store = SupabaseMemoryStore(uri)
    await store.setup()
    return store
