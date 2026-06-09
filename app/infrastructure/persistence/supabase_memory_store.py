"""Custom async memory store backed by the existing Supabase ``memory_store`` table.

Schema (must already exist in Supabase):
    CREATE TABLE public.memory_store (
        namespace      text[]               NOT NULL,
        key            text                 NOT NULL,
        value          jsonb                NULL,
        embedding      public.vector        NULL,
        created_at     timestamp with time zone NULL,
        updated_at     timestamp with time zone NULL,
        memory_type    text                 NULL,
        agent_name     text                 NULL,
        repository_id  text                 NULL,
        CONSTRAINT memory_store_pkey PRIMARY KEY (namespace, key)
    );

This store is a drop-in replacement for LangGraph's InMemoryStore /
AsyncPostgresStore and implements the same put / get / search / delete
interface expected by memory_manager.py and langmem_manager.py.
"""

from __future__ import annotations

import json
import logging
import ssl
import socket
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse, unquote

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Lightweight result wrapper (mirrors LangGraph's store.Item)
# ---------------------------------------------------------------------------

class _StoreItem:
    """Minimal stand-in for LangGraph store.Item with a .value attribute."""

    __slots__ = ("key", "value", "namespace")

    def __init__(self, namespace: Tuple[str, ...], key: str, value: Any) -> None:
        self.namespace = namespace
        self.key = key
        self.value = value

    def __repr__(self) -> str:  # pragma: no cover
        return f"_StoreItem(namespace={self.namespace!r}, key={self.key!r})"


# ---------------------------------------------------------------------------
# Helper namespace parser
# ---------------------------------------------------------------------------

def parse_namespace(namespace: Tuple[str, ...]) -> Tuple[str, Optional[str], Optional[str]]:
    """Parse namespace into (memory_type, agent_name, repository_id)."""
    if not namespace:
        return "episodic", None, None

    ns_str = [str(x) for x in namespace]

    # User preferences: ("_user_", user_id)
    if ns_str[0] == "_user_":
        return "preference", None, None

    # Legacy global: ("_global_", agent_name)
    if ns_str[0] == "_global_":
        agent = ns_str[1] if len(ns_str) > 1 else None
        return "procedural", agent, None

    # Legacy repo namespace: (agent_name, repository_id)
    if len(ns_str) == 2 and ns_str[0] not in ("audoclyphia", "_global_", "_user_"):
        return "procedural", ns_str[0], ns_str[1]

    # Hierarchical namespaces:
    #   - ("audoclyphia", project_id, repo_id, "episodic")
    #   - ("audoclyphia", project_id, repo_id, "semantic")
    #   - ("audoclyphia", project_id, "procedural")
    #   - ("audoclyphia", "skills", doc_type, language)
    if ns_str[0] == "audoclyphia":
        if len(ns_str) >= 4:
            if ns_str[1] == "skills":
                return "procedural", ns_str[2], None
            m_type = ns_str[3]
            repo_id = ns_str[2]
            return m_type, None, repo_id
        elif len(ns_str) == 3:
            m_type = ns_str[2]
            return m_type, None, None

    return "episodic", None, None


# ---------------------------------------------------------------------------
# Main store
# ---------------------------------------------------------------------------

class SupabaseMemoryStore:
    """Async Postgres store using the existing public.memory_store table.

    Usage::

        store = SupabaseMemoryStore(conn_string)
        await store.setup()        # connects; table must already exist
        await store.put(("a", "b"), "k1", {"entries": [...]})
        item = await store.get(("a", "b"), "k1")
        items = await store.search(("a", "b"))
        await store.delete(("a", "b"), "k1")
        await store.close()
    """

    def __init__(self, conn_string: str) -> None:
        self._conn_string = conn_string
        self._pool: Any = None  # asyncpg.Pool at runtime

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def setup(self) -> "SupabaseMemoryStore":
        """Create the asyncpg connection pool. Checks/alters table structure if needed."""
        try:
            import asyncpg  # type: ignore
        except ImportError as exc:
            raise ImportError(
                "asyncpg is required for SupabaseMemoryStore. "
                "Run: pip install asyncpg"
            ) from exc

        _p = urlparse(self._conn_string)

        # Resolve hostname to IPv4 explicitly — asyncpg on Windows picks the
        # IPv6 result from DNS and fails to connect with socket.gaierror 11001.
        _host = _p.hostname
        try:
            _infos = socket.getaddrinfo(_host, _p.port or 5432, socket.AF_INET, socket.SOCK_STREAM)
            _ipv4 = _infos[0][4][0]
        except Exception:
            _ipv4 = _host  # fall back to hostname if IPv4 resolution fails

        _ssl_ctx = ssl.create_default_context()
        _ssl_ctx.check_hostname = False
        _ssl_ctx.verify_mode = ssl.CERT_NONE

        self._pool = await asyncpg.create_pool(
            host=_ipv4,
            port=_p.port or 5432,
            user=unquote(_p.username or ""),
            password=unquote(_p.password or ""),
            database=(_p.path or "/postgres").lstrip("/"),
            ssl=_ssl_ctx,
            server_settings={
                "search_path": "public",
                "applic ation_name": "supabase_memory_store",
            },
            min_size=1,
            max_size=10,
            command_timeout=30,
            statement_cache_size=0,
)

        # Automatically alter table to include type columns if they don't exist
        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                ALTER TABLE public.memory_store
                    ADD COLUMN IF NOT EXISTS memory_type text DEFAULT 'episodic',
                    ADD COLUMN IF NOT EXISTS agent_name text NULL,
                    ADD COLUMN IF NOT EXISTS repository_id text NULL;
                """
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS memory_store_type_idx ON public.memory_store (memory_type);"
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS memory_store_agent_idx ON public.memory_store (agent_name);"
            )
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS memory_store_repo_idx ON public.memory_store (repository_id);"
            )

        logger.info("SupabaseMemoryStore: connected & schema initialized (pool ready)")
        return self

    async def close(self) -> None:
        """Close the connection pool gracefully."""
        if self._pool is not None:
            await self._pool.close()
            self._pool = None
            logger.info("SupabaseMemoryStore: pool closed")

    # ------------------------------------------------------------------
    # Core operations
    # ------------------------------------------------------------------

    async def put(
        self,
        namespace: Tuple[str, ...],
        key: str,
        value: Dict[str, Any],
    ) -> None:
        """Upsert a value into the memory_store table with auto-parsed metadata columns."""
        self._require_pool()
        value_json = json.dumps(value, default=str)
        m_type, agent, repo = parse_namespace(namespace)

        async with self._pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO public.memory_store
                    (namespace, key, value, memory_type, agent_name, repository_id, created_at, updated_at)
                VALUES
                    ($1, $2, $3::jsonb, $4, $5, $6, NOW(), NOW())
                ON CONFLICT (namespace, key)
                DO UPDATE SET
                    value         = $3::jsonb,
                    memory_type   = $4,
                    agent_name    = $5,
                    repository_id = $6,
                    updated_at    = NOW()
                """,
                list(namespace),
                key,
                value_json,
                m_type,
                agent,
                repo,
            )

    async def get(
        self,
        namespace: Tuple[str, ...],
        key: str,
    ) -> Optional[_StoreItem]:
        """Retrieve a single entry by (namespace, key).

        Returns ``None`` when not found.
        """
        self._require_pool()
        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT key, value
                FROM public.memory_store
                WHERE namespace = $1 AND key = $2
                """,
                list(namespace),
                key,
            )

        if row is None:
            return None

        raw = row["value"]
        val = json.loads(raw) if isinstance(raw, str) else (raw or {})
        return _StoreItem(namespace=namespace, key=row["key"], value=val)

    async def search(
        self,
        namespace: Tuple[str, ...],
        *,
        limit: int = 200,
        offset: int = 0,
    ) -> List[_StoreItem]:
        """Return all entries whose namespace equals the given tuple.

        Results are ordered by ``updated_at`` descending (newest first).
        """
        self._require_pool()
        async with self._pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT key, value
                FROM public.memory_store
                WHERE namespace = $1
                ORDER BY updated_at DESC
                LIMIT $2 OFFSET $3
                """,
                list(namespace),
                limit,
                offset,
            )

        items: List[_StoreItem] = []
        for row in rows:
            raw = row["value"]
            val = json.loads(raw) if isinstance(raw, str) else (raw or {})
            items.append(_StoreItem(namespace=namespace, key=row["key"], value=val))
        return items

    async def delete(
        self,
        namespace: Tuple[str, ...],
        key: str,
    ) -> None:
        """Remove a single entry. No-op if it does not exist."""
        self._require_pool()
        async with self._pool.acquire() as conn:
            await conn.execute(
                "DELETE FROM public.memory_store WHERE namespace = $1 AND key = $2",
                list(namespace),
                key,
            )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _require_pool(self) -> None:
        if self._pool is None:
            raise RuntimeError(
                "SupabaseMemoryStore.setup() has not been called. "
                "Await store.setup() before using the store."
            )