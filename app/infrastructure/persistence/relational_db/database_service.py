"""Relational-database service (Supabase / PostgreSQL).

Async service for querying project-level and repository-level
data from the relational database.  Uses ``asyncpg`` directly
for lightweight access (no ORM).

Key responsibilities
--------------------
- Fetch documentation config for a repository (``get_documentation_config``)
- Fetch project metadata for a repository  (``get_project_for_repository``)
- List sibling repositories in the same project  (``get_sibling_repositories``)
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from ....config.settings import get_settings
import asyncio
_pool_lock = asyncio.Lock()

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lazy asyncpg import — only required at runtime, not during testing.
# ---------------------------------------------------------------------------
_pool = None


async def _get_pool():
    """Return (and lazily create) the shared asyncpg connection pool."""
    global _pool
    if _pool is not None:
        return _pool

    async with _pool_lock:
        if _pool is not None:
            return _pool

        try:
            import asyncpg  # noqa: WPS433
        except ImportError:
            raise ImportError(
                "Install 'asyncpg' to use the relational database service: "
                "pip install asyncpg"
            )

        dsn = get_settings().relational_db.get_connection_string()
        if not dsn:
            raise ValueError(
                "No PostgreSQL connection string found.  "
                "Set DATABASE_URL in .env or configure RELATIONALDB_* settings."
            )

        _pool = await asyncpg.create_pool(dsn=dsn, min_size=1, max_size=5)
        logger.info("asyncpg connection pool created")
        return _pool


async def close_pool() -> None:
    """Gracefully close the connection pool (call at shutdown)."""
    global _pool
    if _pool is not None:
        await _pool.close()
        _pool = None
        logger.info("asyncpg connection pool closed")


# ======================================================================
# Public query helpers
# ======================================================================


async def get_documentation_config(repository_id: str) -> Optional[Dict[str, Any]]:
    """Fetch the ``documentation_configs.config`` JSONB for a repository.

    Returns ``None`` if no config row exists.
    """
    pool = await _get_pool()
    row = await pool.fetchrow(
        """
        SELECT config
          FROM documentation_configs
         WHERE repository_id = $1
        """,
        repository_id,
    )
    if row is None:
        return None

    import json

    cfg = row["config"]
    # asyncpg returns JSONB as a Python dict automatically, but
    # if it comes back as str, parse it.
    if isinstance(cfg, str):
        cfg = json.loads(cfg)
    return cfg


async def get_project_for_repository(repository_id: str) -> Optional[Dict[str, Any]]:
    """Return the project that owns *repository_id*.

    Returns a dict with ``id``, ``name``, ``description``, ``is_public``
    or ``None`` if the repository doesn't exist.
    """
    pool = await _get_pool()
    row = await pool.fetchrow(
        """
        SELECT p.id, p.name, p.description, p.is_public
          FROM projects p
          JOIN repositories r ON r.project_id = p.id
         WHERE r.id = $1
        """,
        repository_id,
    )
    return dict(row) if row else None


async def get_sibling_repositories(
    repository_id: str,
    *,
    include_self: bool = False,
) -> List[Dict[str, Any]]:
    """Return all repositories in the same project as *repository_id*.

    Each dict contains: ``id``, ``full_name``, ``default_branch``,
    ``is_private``, ``last_synced_at``.

    Parameters
    ----------
    repository_id:
        The UUID of the "current" repository.
    include_self:
        If ``True`` the current repo is included in the result list.
    """
    pool = await _get_pool()

    query = """
        SELECT r2.id,
               r2.full_name,
               r2.default_branch,
               r2.is_private,
               r2.last_synced_at
          FROM repositories r1
          JOIN repositories r2 ON r2.project_id = r1.project_id
         WHERE r1.id = $1
    """
    if not include_self:
        query += "   AND r2.id != $1"
    query += "\n ORDER BY r2.full_name"

    rows = await pool.fetch(query, repository_id)
    return [dict(r) for r in rows]


async def get_repository_by_id(repository_id: str) -> Optional[Dict[str, Any]]:
    """Fetch basic repository info by UUID."""
    pool = await _get_pool()
    row = await pool.fetchrow(
        """
        SELECT id, project_id, github_repo_id, full_name,
               default_branch, is_private, last_synced_at
          FROM repositories
         WHERE id = $1
        """,
        repository_id,
    )
    return dict(row) if row else None
