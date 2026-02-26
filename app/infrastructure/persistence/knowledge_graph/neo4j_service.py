"""Neo4j knowledge-graph service.

Thin async wrapper around the Neo4j Python driver.  Provides:
- Singleton lifecycle  (`get_neo4j_service`)
- Connection & session management  (`initialize`, `close`, `session`)
- Raw Cypher dispatch  (`execute_query`)

Domain-specific queries live in the **agent tools layer**
(``app.agents.DocSynthesizer.readmeAgent.tools.KnowledgeGraphTool``)
rather than here, so the infrastructure stays schema-agnostic.
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional

from neo4j import AsyncGraphDatabase, AsyncDriver
from neo4j.exceptions import ServiceUnavailable

from ....config.settings import get_settings

logger = logging.getLogger(__name__)


class Neo4jService:
    """Async Neo4j connection manager and query executor."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self._driver: Optional[AsyncDriver] = None
        self._initialized = False

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def initialize(self) -> None:
        """Open the driver and verify connectivity."""
        if self._initialized:
            return

        kg = self.settings.knowledge_graph
        if not kg.neo4j_uri:
            raise ValueError("NEO4J_URI not configured")

        try:
            self._driver = AsyncGraphDatabase.driver(
                kg.neo4j_uri,
                auth=(kg.neo4j_username, kg.neo4j_password),
            )
            async with self._driver.session() as s:
                await s.run("RETURN 1")
            self._initialized = True
            logger.info("Neo4j connection established")
        except ServiceUnavailable as exc:
            logger.error("Failed to connect to Neo4j: %s", exc)
            raise

    async def close(self) -> None:
        """Shut down the driver cleanly."""
        if self._driver:
            await self._driver.close()
            self._initialized = False
            logger.info("Neo4j connection closed")

    # ------------------------------------------------------------------
    # Session / query helpers
    # ------------------------------------------------------------------

    @asynccontextmanager
    async def session(self):
        """Yield an ``AsyncSession`` (auto-initialises if needed)."""
        if not self._initialized:
            await self.initialize()

        session = self._driver.session(
            database=self.settings.knowledge_graph.neo4j_database or "neo4j"
        )
        try:
            yield session
        finally:
            await session.close()

    async def execute_query(
        self,
        query: str,
        parameters: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Run an arbitrary Cypher query and return the result records."""
        if parameters is None:
            parameters = {}
        async with self.session() as s:
            result = await s.run(query, **parameters)
            return await result.data()


# ------------------------------------------------------------------
# Singleton accessor
# ------------------------------------------------------------------

_neo4j_service: Optional[Neo4jService] = None


async def get_neo4j_service() -> Neo4jService:
    """Return (and lazily initialise) the global Neo4jService."""
    global _neo4j_service
    if _neo4j_service is None:
        _neo4j_service = Neo4jService()
        await _neo4j_service.initialize()
    return _neo4j_service