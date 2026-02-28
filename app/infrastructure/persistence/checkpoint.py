"""LangGraph checkpointer factory.

Provides get_checkpointer() which returns either an
InMemorySaver (for development / testing) or a
PostgresSaver (for production), driven by CheckpointSettings.
"""

from __future__ import annotations

import asyncio
import logging
import os
from typing import Optional

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver

from ...config.settings import get_settings

logger = logging.getLogger(__name__)

_checkpointer: Optional[BaseCheckpointSaver] = None
_checkpointer_lock = asyncio.Lock()


async def get_checkpointer() -> BaseCheckpointSaver:
    """Return the application-wide checkpointer (singleton).

    On first call the backend is selected from
    Settings().checkpoint.backend:

    - "memory" → MemorySaver (default, no external deps).
    - "postgres" → PostgresSaver via langgraph-checkpoint-postgres.
    """
    global _checkpointer
    if _checkpointer is not None:
        return _checkpointer

    async with _checkpointer_lock:
        # Double-check after acquiring lock
        if _checkpointer is not None:
            return _checkpointer

        cfg = get_settings().checkpoint

        if cfg.backend == "postgres":
            _checkpointer = await _build_postgres_checkpointer(cfg.postgres_uri)
        else:
            _checkpointer = MemorySaver()
            logger.info("Using in-memory checkpointer (dev mode)")

        return _checkpointer


async def _build_postgres_checkpointer(uri: Optional[str]) -> BaseCheckpointSaver:
    # Resolve connection string with fallback chain:
    #   1. Explicitly passed uri (from CheckpointSettings.postgres_uri / CHECKPOINT_POSTGRES_URI)
    #   2. DATABASE_URL env var  (standard Supabase key in .env)
    #   3. RelationalDBSettings.get_connection_string()  (database_url or host/user/pass/db)
    settings = get_settings()
    candidate_uri = (
        uri
        or os.getenv("CHECKPOINT_POSTGRES_URI")
        or settings.relational_db.get_connection_string()
    )

    if not candidate_uri:
        raise ValueError(
            "Postgres checkpoint backend selected but no URI found. Set CHECKPOINT_POSTGRES_URI or DATABASE_URL."
        )

    try:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        saver = AsyncPostgresSaver.from_conn_string(candidate_uri)
        await saver.setup()
        logger.info("Using PostgreSQL checkpointer")
        return saver
    except ImportError:
        raise ImportError(
            "Install 'langgraph-checkpoint-postgres' to use the postgres checkpointer: "
            "pip install langgraph-checkpoint-postgres"
        )
