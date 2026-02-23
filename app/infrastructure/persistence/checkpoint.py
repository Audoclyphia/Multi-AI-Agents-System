"""LangGraph checkpointer factory.

Provides ``get_checkpointer()`` which returns either an
``InMemorySaver`` (for development / testing) or a
``PostgresSaver`` (for production), driven by ``CheckpointSettings``.
"""

from __future__ import annotations

import logging
from typing import Optional

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import MemorySaver

from ...config.settings import get_settings

logger = logging.getLogger(__name__)

_checkpointer: Optional[BaseCheckpointSaver] = None


async def get_checkpointer() -> BaseCheckpointSaver:
    """Return the application-wide checkpointer (singleton).

    On first call the backend is selected from
    ``Settings().checkpoint.backend``:

    * ``"memory"`` → ``MemorySaver`` (default, no external deps).
    * ``"postgres"`` → ``PostgresSaver`` via ``langgraph-checkpoint-postgres``.
    """
    global _checkpointer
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
    if not uri:
        raise ValueError(
            "CHECKPOINT_POSTGRES_URI must be set when checkpoint backend is 'postgres'"
        )

    try:
        from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

        saver = AsyncPostgresSaver.from_conn_string(uri)
        await saver.setup()
        logger.info("Using PostgreSQL checkpointer")
        return saver
    except ImportError:
        raise ImportError(
            "Install 'langgraph-checkpoint-postgres' to use the postgres checkpointer: "
            "pip install langgraph-checkpoint-postgres"
        )
