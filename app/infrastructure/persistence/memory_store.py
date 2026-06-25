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
        logger.info(
            "get_store: returning cached store, type=%s",
            type(_store).__name__,
        )
        return _store

    cfg = get_settings().memory_store

    logger.info(
        "get_store: initializing NEW store\n"
        "  backend      = %s\n"
        "  postgres_uri = %s",
        cfg.backend,
        cfg.postgres_uri[:50] + "..." if cfg.postgres_uri and len(cfg.postgres_uri) > 50 else cfg.postgres_uri,
    )

    if cfg.backend == "postgres":
        try:
            _store = await _build_supabase_store(cfg.postgres_uri)
        except Exception as e:
            logger.warning(
                "Failed to connect to PostgreSQL memory store (%s). Falling back to InMemoryStore. "
                "Error: %s",
                type(e).__name__, str(e)[:200]
            )
            # InMemoryStore: non-persistent, in-process only.
            # All episodic memory is lost when the process exits.
            # No semantic search (has_embedding=False) - memories can only be retrieved by exact key.
            # This is suitable for dev/testing but not production.
            _store = InMemoryStore()
            logger.info("Using in-memory store (fallback due to PostgreSQL connection failure)")
    else:
        # InMemoryStore: non-persistent, in-process only.
        # All episodic memory is lost when the process exits.
        # No semantic search (has_embedding=False) - memories can only be retrieved by exact key.
        # This is suitable for dev/testing but not production.
        _store = InMemoryStore()
        logger.info("Using in-memory store (dev mode, non-persistent, no semantic search)")

    logger.info("get_store: store created, type=%s", type(_store).__name__)
    
    return _store


async def _build_supabase_store(uri: Optional[str]) -> object:
    if not uri:
        raise ValueError(
            "MEMORYSTORE_POSTGRES_URI (or DATABASE_URL) must be set "
            "when MEMORYSTORE_BACKEND=postgres"
        )

    logger.info("_build_supabase_store: attempting to connect with URI (host masked): %s",
                uri.replace(uri.split('@')[1].split(':')[0], '***HOST***') if '@' in uri else uri)

    # Extract hostname for better error reporting
    try:
        if '@' in uri:
            host_part = uri.split('@')[1].split('/')[0]
            hostname = host_part.split(':')[0]
            logger.info("_build_supabase_store: target hostname: %s", hostname)
    except Exception:
        logger.warning("_build_supabase_store: could not extract hostname from URI")

    from .supabase_memory_store import SupabaseMemoryStore

    store = SupabaseMemoryStore(uri)
    await store.setup()
    logger.info("_build_supabase_store: successfully connected to PostgreSQL")
    return store
