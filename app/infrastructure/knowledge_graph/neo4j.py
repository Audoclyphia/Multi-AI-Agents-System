import os
import json
import asyncio
from typing import List, Dict, Any, Optional
from .provider import KnowledgeGraphProvider
from typing import List, Dict, Any
from app.domain.enums.KG_Schema.node import Node, NodeKind, SemanticSummary
from app.domain.enums.KG_Schema.relation import Relation
from langchain_neo4j import Neo4jGraph

# Node kinds that are commentable (subset of NodeKind enum)
_COMMENTABLE_KINDS = {"FUNCTION", "CLASS", "METHOD", "INTERFACE", "MODULE"}

class Neo4jKG(KnowledgeGraphProvider):

    _ALLOWED_REL_TYPES = frozenset({
        "USES",
        "INHERITS",
        "CALLS",
        "DEFINES",
        "IMPORTS",
        "CONTAINS",
        "DEPENDS_ON",
        "HAS_DEPENDENCY",
        "EXTENDS",
        "USES_LANGUAGE",
        "HAS_METHOD",
        "HAS_FUNCTION",
    })

    def __init__(self, repo_id: str):
        self.repo_id = repo_id
        self.uri = os.getenv("NEO4J_URI")
        self.username = os.getenv("NEO4J_USERNAME")
        self.password = os.getenv("NEO4J_PASSWORD")
        self.database = os.getenv("NEO4J_DATABASE")        

        if not all([self.uri, self.username, self.password, self.database]):
            raise ValueError("Neo4j requires uri, username, password, and database to be set.")

        self.kg = Neo4jGraph(
            url=self.uri,
            username=self.username,
            password=self.password,
            database=self.database,
        )
        
        if not self._verify_repo():
            raise ValueError("Neo4j repo not found.")
        
        
    def _verify_repo(self) -> bool:
        cypher = """MATCH (r:KGNode {kind: 'REPOSITORY', uri: $repository_id}) RETURN count(r) > 0 AS exists"""
        repo_uri = "repo://" + self.repo_id
        print("Repo URI: ", repo_uri)
        rows = self.kg.query(cypher, {"repository_id": repo_uri}) or []
        return rows[0]["exists"] if rows else False
        
    
    def get_all_nodes(self, node_type: str = None, limit: int = None) -> List[Node]:
        repo_prefix = f"repo://{self.repo_id}"
        if node_type:
            if limit:
                query = """MATCH (n:KGNode) WHERE n.kind = $node_type AND n.uri STARTS WITH $repo_prefix RETURN properties(n) AS props LIMIT $limit""" 
            else:
                query = """MATCH (n:KGNode) WHERE n.kind = $node_type AND n.uri STARTS WITH $repo_prefix RETURN properties(n) AS props""" 
        else:
            if limit:
                query = """MATCH (n:KGNode) WHERE n.uri STARTS WITH $repo_prefix RETURN properties(n) AS props LIMIT $limit"""
            else:
                query = """MATCH (n:KGNode) WHERE n.uri STARTS WITH $repo_prefix RETURN properties(n) AS props"""

        params = {"repo_prefix": repo_prefix}
        if node_type:
            params["node_type"] = node_type
        if limit:
            params["limit"] = limit

        rows = self.kg.query(query, params)
        return [self._props_to_node(row["props"]) for row in rows]
    
    def get_related_nodes(self, node_uri: str, relation_type:str = None) -> List[Node]:
        if relation_type:
            rel_type = self._validate_rel_type(relation_type)
            cypher = f"""
            MATCH (src:KGNode {{uri: $uri}})-[r:{rel_type}]->(dst:KGNode)
            RETURN properties(dst) AS dst_props
            """
        else:
            cypher = """
            MATCH (src:KGNode {uri: $uri})-[r]->(dst:KGNode)
            RETURN properties(dst) AS dst_props
            """
        rows = self.kg.query(cypher, {"uri": node_uri}) or []
        return [self._props_to_node(row["dst_props"]) for row in rows]

    def kg_vector_search(self, query, top_k=5):
        pass

    def query(self, cypher: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        return self.kg.query(cypher, parameters)

    # =========================================================================
    # CommentAgent KG Queries
    # =========================================================================

    def get_modified_files(self, file_path) -> List[Dict[str, Any]]:
        """Return all commentable code nodes for a given file.

        Returns raw row dicts with kind in {FUNCTION, CLASS, METHOD, INTERFACE, MODULE}.
        Properties map directly to the project's ``Node`` Pydantic model.
        """
        kind_list = list(_COMMENTABLE_KINDS)
        cypher = """
        MATCH (r:REPOSITORY {id: $repository_id})-[:CONTAINS]->(f:FILE {file_path: $file_path})
              -[:CONTAINS]->(n)
        WHERE n.kind IN $kind_list
        RETURN n.uri           AS uri,
               n.name          AS name,
               n.kind          AS kind,
               n.file_path     AS file_path,
               n.language      AS language,
               n.code_snippet  AS code_snippet,
               n.code_hash     AS code_hash,
               n.summary       AS summary,
               n.metadata      AS metadata
        ORDER BY n.metadata.start_line
        """
        rows = self.kg.query(cypher, {
            "repository_id": self.repo_id,
            "file_path": file_path,
            "kind_list": kind_list,
        }) or []
        return rows

    def get_file_content(self, file_path: str) -> str:
        """Retrieve the current file content from the KG."""
        cypher = """
        MATCH (r:REPOSITORY {id: $repository_id})-[:CONTAINS]->(f:FILE {file_path: $file_path})
        RETURN f.content AS content
        """
        rows = self.kg.query(cypher, {
            "repository_id": self.repo_id,
            "file_path": file_path,
        }) or []
        if rows and "content" in rows[0]:
            return rows[0]["content"]
        return ""

    # =========================================================================
    # Internal helpers
    # =========================================================================

    def _validate_rel_type(self, relation_type: str) -> str:
        """Validate and return a safe relation type string for Cypher injection."""
        # Only allow alphanumeric and underscores
        cleaned = "".join(c for c in relation_type if c.isalnum() or c == "_")
        if not cleaned:
            raise ValueError(f"Invalid relation type: {relation_type}")
        return cleaned

    async def execute_query(self, cypher: str, parameters: Optional[Dict[str, Any]] = None):
        """Async-friendly wrapper that reuses the sync Neo4jGraph client.

        LangGraph tools call ``await kg_client.execute_query(...)``; this makes
        the existing synchronous ``query`` compatible without changing callers.
        """
        return await asyncio.to_thread(self.query, cypher, parameters or {})

    def kg_vector_search(self, query, top_k = 5):
        pass

    def query(self, cypher: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        return self.kg.query(cypher, parameters)
    
    def _props_to_node(self, props: Dict[str, Any]) -> Node:
        # props are neo4j node properties (flat)
        metadata = {}
        metadata_json = props.get("metadata_json")
        if isinstance(metadata_json, str) and metadata_json:
            try:
                metadata = json.loads(metadata_json)
            except Exception:
                metadata = {}

        summary_purpose = props.get("summary_purpose")
        summary = None
        if summary_purpose is not None:
            summary = SemanticSummary(
                purpose=summary_purpose,
                feature_domain=props.get("summary_feature_domain"),
                complexity_score=props.get("summary_complexity_score"),
                # side_effects=props.get("summary_side_effects"),
                # technical_tags=props.get("summary_technical_tags") or [],
                # extracted_claims=props.get("summary_extracted_claims") or [],
            )

        kind_val = props.get("kind")
        try:
            kind = NodeKind(kind_val) if kind_val is not None else NodeKind.MODULE
        except Exception:
            kind = NodeKind.MODULE

        return Node(
            uri=props["uri"],
            name=props.get("name") or "",
            kind=kind,
            file_path=props.get("file_path") or "",
            language=props.get("language"),
            code_snippet=props.get("code_snippet"),
            code_hash=props.get("code_hash"),
            summary=summary,
            code_embedding=props.get("code_embedding"),
            text_embedding=props.get("text_embedding"),
            graph_embedding=props.get("graph_embedding"),
            centroid=props.get("centroid"),
            metadata=metadata,
        )

    def _validate_rel_type(self, relation_type: str) -> str:
        """Validate a relationship type against the known allowlist.

        Neo4j does not support parameterized relationship types, so the value
        must be checked before being interpolated into a Cypher query.

        Raises:
            ValueError: if ``relation_type`` is not in the allowlist.
        """
        normalized = relation_type.upper()
        if normalized not in self._ALLOWED_REL_TYPES:
            raise ValueError(
                f"Invalid relation type '{relation_type}'. "
                f"Allowed types: {sorted(self._ALLOWED_REL_TYPES)}"
            )
        return normalized

    def get_api_context(self, node_uri: str) -> List[Node]:
        """Return context nodes for a given URI.

        - Non-CLASS 1-hop neighbours are returned as-is (1 hop).
        - CLASS nodes found at 1 hop are included, and their own
          direct neighbours are also returned (2 hops through CLASS).
        """
        cypher = """
        // 1-hop: all direct neighbours (any kind)
        MATCH (src:KGNode {uri: $uri})-[r]->(dst:KGNode)
        RETURN properties(dst) AS dst_props, type(r) AS rel_type

        UNION

        // 2-hop: neighbours of CLASS nodes found at 1 hop
        MATCH (src:KGNode {uri: $uri})-[r1]->(mid:KGNode)-[r2]->(dst:KGNode)
        WHERE mid.kind = 'CLASS'
        RETURN properties(dst) AS dst_props, type(r2) AS rel_type
        """
        rows = self.kg.query(cypher, {"uri": node_uri}) or []
        return [self._props_to_node(row["dst_props"]) for row in rows]
