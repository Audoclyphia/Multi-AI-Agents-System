import os
import json
from .provider import KnowledgeGraphProvider
from typing import List, Dict, Any, Optional
from domain.enums.KG_Schema.node import Node, NodeKind, SemanticSummary
from domain.enums.KG_Schema.relation import Relation
from langchain_neo4j import Neo4jGraph

# Node kinds that are commentable (subset of NodeKind enum)
_COMMENTABLE_KINDS = {"FUNCTION", "CLASS", "METHOD", "INTERFACE", "MODULE"}


class Neo4jKG(KnowledgeGraphProvider):
    
    def __init__(self):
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
    
    def get_all_nodes(self, node_type: str = None, limit: int = None) -> List[Node]:
        if node_type:
            if limit:
                query = """Match (n:KGNode) where n.kind = $node_type RETURN properties(n) AS props LIMIT $limit""" 
            else:
                query = """Match (n:KGNode) where n.kind = $node_type RETURN properties(n) AS props""" 
        else:
            if limit:
                query = """Match (n:KGNode) RETURN properties(n) AS props LIMIT $limit"""
            else:
                query = """Match (n:KGNode) RETURN properties(n) AS props"""    
            
        rows = self.kg.query(query, {"node_type": node_type, "limit": limit}) 
        return [self._props_to_node(row["props"]) for row in rows]
    
    def get_related_nodes(self, node_uri: str, relation_type: str = None) -> List[Node]:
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

    def get_modified_files(self, repository_id: str) -> List[str]:
        """Return file paths containing at least one modified node.

        The ``is_modified`` flag is set by the KG diff engine upstream.
        We query FILE nodes whose children have ``is_modified = true``.
        """
        cypher = """
        MATCH (r:REPOSITORY {id: $repository_id})-[:CONTAINS]->(f:FILE)
              -[:CONTAINS]->(n)
        WHERE n.is_modified = true
        RETURN collect(DISTINCT f.file_path) AS modified_files
        """
        rows = self.kg.query(cypher, {"repository_id": repository_id}) or []
        if rows and "modified_files" in rows[0]:
            return rows[0]["modified_files"]
        return []

    def get_nodes_for_file(
        self, repository_id: str, file_path: str
    ) -> List[Dict[str, Any]]:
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
            "repository_id": repository_id,
            "file_path": file_path,
            "kind_list": kind_list,
        }) or []
        return rows

    def get_file_content(self, repository_id: str, file_path: str) -> str:
        """Retrieve the current file content from the KG."""
        cypher = """
        MATCH (r:REPOSITORY {id: $repository_id})-[:CONTAINS]->(f:FILE {file_path: $file_path})
        RETURN f.content AS content
        """
        rows = self.kg.query(cypher, {
            "repository_id": repository_id,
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
                # side_effects=props.get("summary_side_effects"),
                # complexity_score=props.get("summary_complexity_score"),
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