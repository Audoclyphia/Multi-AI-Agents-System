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
from typing import Any, Dict, List, Optional, Tuple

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

        self._pool = await asyncpg.create_pool(
            self._conn_string,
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
                    ADD COLUMN IF NOT EXISTS repository_id text NULL,
                    ADD COLUMN IF NOT EXISTS embedding public.vector(768) NULL;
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
            # Create ivfflat index for vector similarity search
            await conn.execute(
                "CREATE INDEX IF NOT EXISTS embedding_idx ON public.memory_store USING ivfflat (embedding vector_cosine_ops);"
            )
            
            # Try to alter existing embedding column to 768 dimensions if it has wrong dimensions
            try:
                await conn.execute(
                    "ALTER TABLE public.memory_store ALTER COLUMN embedding TYPE public.vector(768) USING embedding::public.vector(768);"
                )
                logger.info("SupabaseMemoryStore: altered embedding column to 768 dimensions")
            except Exception as exc:
                # Column might not exist or already has correct dimensions
                logger.debug("SupabaseMemoryStore: could not alter embedding column - %s", exc)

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
        *,
        agent_name: Optional[str] = None,
        embedding: Optional[List[float]] = None,
    ) -> None:
        """Upsert a value into the memory_store table with auto-parsed metadata columns.
        
        Args:
            namespace: Namespace tuple
            key: Unique key within namespace
            value: Dictionary to store as JSONB (embedding should NOT be included here)
            agent_name: Optional agent name override
            embedding: Optional embedding vector to store in the embedding column
        """
        # DIAGNOSTIC LOGGING
        logger.info(
            "=" * 80 + "\nSupabaseMemoryStore.put CALLED:\n"
            "  namespace      = %s\n"
            "  key            = %s\n"
            "  value keys     = %s\n"
            "  agent_name     = %s\n"
            "  has_embedding  = %s\n" +
            "=" * 80,
            list(namespace),
            key,
            list(value.keys()) if value else "None",
            agent_name,
            embedding is not None,
        )
        
        self._require_pool()
        value_json = json.dumps(value, default=str)
        m_type, agent_ns, repo = parse_namespace(namespace)

        # agent_name resolution priority:
        #   1. explicit kwarg passed by the caller
        #   2. metadata.agent inside the value dict  (episodic events)
        #   3. agent field at top level of value     (procedural rules)
        #   4. agent parsed from namespace
        resolved_agent = (
            agent_name
            or (value.get("metadata") or {}).get("agent")
            or value.get("agent")
            or agent_ns
        )

        logger.info(
            "SupabaseMemoryStore.put: parsed namespace:\n"
            "  memory_type    = %s\n"
            "  agent_name     = %s (resolved from: %s)\n"
            "  repository_id  = %s",
            m_type,
            resolved_agent,
            "kwarg" if agent_name else "metadata/value/ns",
            repo,
        )

        async with self._pool.acquire() as conn:
            logger.info("SupabaseMemoryStore.put: acquired connection from pool")
            
            # Convert embedding list to pgvector array literal string
            embedding_literal = None
            if embedding is not None:
                # pgvector expects array literal format: '[0.1, -0.2, 0.3]'
                embedding_literal = f"[{','.join(str(x) for x in embedding)}]"
                logger.info("SupabaseMemoryStore.put: converted embedding to pgvector literal")
            
            logger.info("SupabaseMemoryStore.put: executing SQL INSERT/UPDATE...")
            
            try:
                await conn.execute(
                    """
                    INSERT INTO public.memory_store
                        (namespace, key, value, embedding, memory_type, agent_name, repository_id, created_at, updated_at)
                    VALUES
                        ($1, $2, $3::jsonb, $4::public.vector, $5, $6, $7, NOW(), NOW())
                    ON CONFLICT (namespace, key)
                    DO UPDATE SET
                        value         = $3::jsonb,
                        embedding     = $4::public.vector,
                        memory_type   = $5,
                        agent_name    = $6,
                        repository_id = $7,
                        updated_at    = NOW()
                    """,
                    list(namespace),
                    key,
                    value_json,
                    embedding_literal,
                    m_type,
                    resolved_agent,
                    repo,
                )
                
                logger.info(
                    "SupabaseMemoryStore.put: SQL executed SUCCESSFULLY!\n" + "=" * 80
                )
            except Exception as sql_exc:
                logger.error(
                    "SupabaseMemoryStore.put: SQL execution FAILED!\n"
                    "  Exception: %s\n" +
                    "=" * 80,
                    sql_exc,
                )
                logger.exception("Full SQL exception traceback:")
                raise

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

    async def search_similar(
        self,
        namespace: Tuple[str, ...],
        query_embedding: List[float],
        *,
        limit: int = 10,
        similarity_threshold: float = 0.7,
    ) -> List[_StoreItem]:
        """Vector similarity search using pgvector cosine similarity.

        Returns entries from the namespace sorted by cosine similarity to the query embedding.
        Only returns entries with similarity >= threshold.

        Args:
            namespace: Namespace tuple to search within
            query_embedding: Query embedding vector (list of floats)
            limit: Maximum number of results to return
            similarity_threshold: Minimum cosine similarity (0-1)

        Returns:
            List of _StoreItem with .value and .similarity attribute
        """
        self._require_pool()
        
        if not query_embedding:
            logger.warning("SupabaseMemoryStore.search_similar: query_embedding is empty")
            return []

        async with self._pool.acquire() as conn:
            try:
                # Convert query_embedding to array literal string for pgvector
                query_embedding_literal = f"[{','.join(str(x) for x in query_embedding)}]"
                
                rows = await conn.fetch(
                    """
                    SELECT 
                        key, 
                        value,
                        1 - (embedding <=> $2::public.vector) as similarity
                    FROM public.memory_store
                    WHERE namespace = $1
                        AND embedding IS NOT NULL
                        AND 1 - (embedding <=> $2::public.vector) >= $3
                    ORDER BY similarity DESC
                    LIMIT $4
                    """,
                    list(namespace),
                    query_embedding_literal,
                    similarity_threshold,
                    limit,
                )

                items: List[_StoreItem] = []
                for row in rows:
                    raw = row["value"]
                    val = json.loads(raw) if isinstance(raw, str) else (raw or {})
                    item = _StoreItem(namespace=namespace, key=row["key"], value=val)
                    # Attach similarity score as attribute
                    setattr(item, "similarity", row["similarity"])
                    items.append(item)
                return items

            except Exception as exc:
                # pgvector might not be available or column might not exist
                logger.warning(
                    "SupabaseMemoryStore.search_similar: vector search failed - %s. "
                    "Falling back to empty results.",
                    exc,
                )
                return []

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _require_pool(self) -> None:
        if self._pool is None:
            logger.error(
                "SupabaseMemoryStore._require_pool: pool is None!\n"
                "setup() was NOT called. This will cause a RuntimeError."
            )
            raise RuntimeError(
                "SupabaseMemoryStore.setup() has not been called. "
                "Await store.setup() before using the store."
            )
        logger.debug("SupabaseMemoryStore._require_pool: pool check passed")
