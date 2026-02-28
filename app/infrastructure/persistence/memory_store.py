"""LangGraph BaseStore factory (shared memory / knowledge store).

Provides ``get_store()`` which returns either an ``InMemoryStore``
(for development) or an ``AsyncPostgresStore`` (for production),
driven by ``MemoryStoreSettings``.
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from langgraph.store.base import BaseStore
from langgraph.store.memory import InMemoryStore

from ...config.settings import get_settings

logger = logging.getLogger(__name__)

_store: Optional[BaseStore] = None
_store_lock = asyncio.Lock()


async def get_store() -> BaseStore:
    """Return the application-wide LangGraph store (singleton).

    Backend is selected from ``Settings().memory_store.backend``:

    * ``"memory"`` → ``InMemoryStore`` (default).
    * ``"postgres"`` → ``AsyncPostgresStore`` via ``langgraph-store-postgres``.
    """
    global _store
    if _store is not None:
        return _store

    async with _store_lock:
        # Double-check after acquiring lock
        if _store is not None:
            return _store

        cfg = get_settings().memory_store

        if cfg.backend == "postgres":
            _store = await _build_postgres_store(cfg.postgres_uri)
        else:
            _store = InMemoryStore()
            logger.info("Using in-memory store (dev mode)")

        return _store


async def _build_postgres_store(uri: Optional[str]) -> BaseStore:
    # Fallback: explicit URI -> RelationalDBSettings (DATABASE_URL / host combo)
    if not uri:
        from ...config.settings import get_settings as _gs
        uri = _gs().relational_db.get_connection_string()

    if not uri:
        raise ValueError(
            "No PostgreSQL URI found for memory store. "
            "Set MEMORYSTORE_POSTGRES_URI or DATABASE_URL in .env."
        )

    try:
        from langgraph.store.postgres import AsyncPostgresStore

        store = AsyncPostgresStore.from_conn_string(uri)
        await store.setup()
        logger.info("Using PostgreSQL store")
        return store
    except ImportError:
        raise ImportError(
            "Install 'langgraph-store-postgres' to use the postgres store: "
            "pip install langgraph-store-postgres"
        )
