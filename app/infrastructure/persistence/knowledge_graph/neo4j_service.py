from typing import List, Dict, Any, Optional
import logging
from contextlib import asynccontextmanager

from neo4j import AsyncGraphDatabase, AsyncDriver
from neo4j.exceptions import ServiceUnavailable

from ....config.settings import get_settings


logger = logging.getLogger(__name__)


class Neo4jService:
    """Neo4j knowledge graph service for code relationships."""
    
    def __init__(self):
        self.settings = get_settings()
        self._driver: Optional[AsyncDriver] = None
        self._initialized = False
    
    async def initialize(self) -> None:
        """Initialize the Neo4j connection."""
        if self._initialized:
            return
        
        kg_settings = self.settings.knowledge_graph
        
        if not kg_settings.neo4j_uri:
            raise ValueError("NEO4J_URI not configured")
        
        try:
            self._driver = AsyncGraphDatabase.driver(
                kg_settings.neo4j_uri,
                auth=(kg_settings.neo4j_username, kg_settings.neo4j_password)
            )
            # Verify connection
            async with self._driver.session() as session:
                await session.run("RETURN 1")
            
            self._initialized = True
            logger.info("Neo4j connection established")
            
        except ServiceUnavailable as e:
            logger.error(f"Failed to connect to Neo4j: {e}")
            raise
    
    async def close(self) -> None:
        """Close the Neo4j connection."""
        if self._driver:
            await self._driver.close()
            self._initialized = False
            logger.info("Neo4j connection closed")
    
    @asynccontextmanager
    async def session(self):
        """Get a Neo4j session context manager."""
        if not self._initialized:
            await self.initialize()
        
        session = self._driver.session(
            database=self.settings.knowledge_graph.neo4j_database or "neo4j"
        )
        try:
            yield session
        finally:
            await session.close()
    
    async def get_code_dependencies(
        self, 
        file_path: Optional[str] = None,
        module_name: Optional[str] = None,
        depth: int = 2
    ) -> List[Dict[str, Any]]:
        """Get code dependencies for a file or module."""
        query = """
        MATCH path = (source:Module)-[:IMPORTS|DEPENDS_ON*1..{depth}]->(target:Module)
        WHERE ($file_path IS NULL OR source.file_path = $file_path)
          AND ($module_name IS NULL OR source.name = $module_name)
        RETURN source.name as source_name,
               source.file_path as source_path,
               [rel in relationships(path) | type(rel)] as relationship_types,
               target.name as target_name,
               target.file_path as target_path
        LIMIT 100
        """.replace("{depth}", str(depth))
        
        async with self.session() as session:
            result = await session.run(
                query, 
                file_path=file_path, 
                module_name=module_name
            )
            records = await result.data()
            return records
    
    async def get_entity_relationships(
        self,
        entity_name: str,
        entity_type: str = "Class",
        relationship_types: Optional[List[str]] = None
    ) -> List[Dict[str, Any]]:
        """Get relationships for a code entity (class, function, etc.)."""
        rel_filter = "[r]"
        if relationship_types:
            rel_types = "|".join(relationship_types)
            rel_filter = f"[r:{rel_types}]"
        
        query = f"""
        MATCH (entity:{entity_type} {{name: $entity_name}})-{rel_filter}-(related)
        RETURN entity.name as entity_name,
               labels(entity) as entity_labels,
               type(r) as relationship_type,
               related.name as related_name,
               labels(related) as related_labels,
               properties(related) as related_properties
        LIMIT 50
        """
        
        async with self.session() as session:
            result = await session.run(query, entity_name=entity_name)
            records = await result.data()
            return records
    
    async def find_code_patterns(
        self,
        pattern_type: str = "inheritance",
        limit: int = 20
    ) -> List[Dict[str, Any]]:
        """Find code patterns like inheritance hierarchies, composition, etc."""
        patterns = {
            "inheritance": """
                MATCH (child:Class)-[:EXTENDS]->(parent:Class)
                RETURN child.name as child_class,
                       child.file_path as child_path,
                       parent.name as parent_class,
                       parent.file_path as parent_path
                LIMIT $limit
            """,
            "composition": """
                MATCH (container:Class)-[:CONTAINS]->(component:Class)
                RETURN container.name as container_class,
                       component.name as component_class,
                       container.file_path as file_path
                LIMIT $limit
            """,
            "circular_dependencies": """
                MATCH path = (a:Module)-[:IMPORTS*2..5]->(a)
                RETURN [node in nodes(path) | node.name] as cycle,
                       length(path) as cycle_length
                LIMIT $limit
            """,
        }
        
        query = patterns.get(pattern_type)
        if not query:
            return [{"error": f"Unknown pattern type: {pattern_type}"}]
        
        async with self.session() as session:
            result = await session.run(query, limit=limit)
            records = await result.data()
            return records
    
    async def get_code_structure(
        self,
        file_path: Optional[str] = None,
        include_relationships: bool = True
    ) -> Dict[str, Any]:
        """Get the overall code structure."""
        stats_query = """
        MATCH (n)
        WITH labels(n) as node_labels, count(n) as count
        RETURN node_labels, count
        ORDER BY count DESC
        """
        
        async with self.session() as session:
            result = await session.run(stats_query)
            stats = await result.data()
            
            structure = {
                "node_counts": {
                    record["node_labels"][0]: record["count"] 
                    for record in stats if record["node_labels"]
                },
                "total_nodes": sum(r["count"] for r in stats)
            }
            
            if include_relationships:
                rel_query = """
                MATCH ()-[r]->()
                WITH type(r) as rel_type, count(r) as count
                RETURN rel_type, count
                ORDER BY count DESC
                """
                rel_result = await session.run(rel_query)
                rel_stats = await rel_result.data()
                structure["relationship_counts"] = {
                    record["rel_type"]: record["count"] for record in rel_stats
                }
                structure["total_relationships"] = sum(r["count"] for r in rel_stats)
            
            return structure
    
    async def add_code_entity(
        self,
        entity_type: str,
        name: str,
        properties: Dict[str, Any]
    ) -> bool:
        """Add a code entity to the knowledge graph."""
        query = f"""
        MERGE (e:{entity_type} {{name: $name}})
        SET e += $properties
        RETURN e
        """
        
        try:
            async with self.session() as session:
                await session.run(query, name=name, properties=properties)
                return True
        except Exception as e:
            logger.error(f"Failed to add entity: {e}")
            return False
    
    async def add_relationship(
        self,
        source_type: str,
        source_name: str,
        target_type: str,
        target_name: str,
        relationship_type: str,
        properties: Optional[Dict[str, Any]] = None
    ) -> bool:
        """Add a relationship between entities."""
        query = f"""
        MATCH (source:{source_type} {{name: $source_name}})
        MATCH (target:{target_type} {{name: $target_name}})
        MERGE (source)-[r:{relationship_type}]->(target)
        SET r += $properties
        RETURN r
        """
        
        try:
            async with self.session() as session:
                await session.run(
                    query,
                    source_name=source_name,
                    target_name=target_name,
                    properties=properties or {}
                )
                return True
        except Exception as e:
            logger.error(f"Failed to add relationship: {e}")
            return False


# Singleton instance
_neo4j_service: Optional[Neo4jService] = None


async def get_neo4j_service() -> Neo4jService:
    """Get or create the Neo4j service instance."""
    global _neo4j_service
    if _neo4j_service is None:
        _neo4j_service = Neo4jService()
        await _neo4j_service.initialize()
    return _neo4j_service