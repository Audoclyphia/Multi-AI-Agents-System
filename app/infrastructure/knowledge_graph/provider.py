"""Knowledge-graph provider abstraction.

Re-exports the concrete Neo4j service from the persistence layer.
"""

from ..persistence.knowledge_graph.neo4j_service import Neo4jService, get_neo4j_service

__all__ = ["Neo4jService", "get_neo4j_service"]