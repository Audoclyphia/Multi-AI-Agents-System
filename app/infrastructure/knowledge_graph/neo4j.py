import os
import json
import asyncio
import logging
import time
from typing import List, Dict, Any, Optional, Iterable

from .provider import KnowledgeGraphProvider
from app.domain.enums.KG_Schema.node import Node, NodeKind, SemanticSummary
from langchain_neo4j import Neo4jGraph

# Node kinds that are commentable (subset of NodeKind enum)
_COMMENTABLE_KINDS = {"FUNCTION", "CLASS", "METHOD", "INTERFACE", "MODULE"}
logger = logging.getLogger(__name__)

class Neo4jKG(KnowledgeGraphProvider):

    _SCHEMA_BOOTSTRAP_STATEMENTS = (
        "CREATE CONSTRAINT kgnode_uri_unique IF NOT EXISTS FOR (n:KGNode) REQUIRE n.uri IS UNIQUE",
        "CREATE INDEX kgnode_kind_idx IF NOT EXISTS FOR (n:KGNode) ON (n.kind)",
        "CREATE INDEX kgnode_kind_file_path_idx IF NOT EXISTS FOR (n:KGNode) ON (n.kind, n.file_path)",
        "CREATE INDEX kgnode_kind_name_idx IF NOT EXISTS FOR (n:KGNode) ON (n.kind, n.name)",
        "CREATE VECTOR INDEX kgnode_text_embedding IF NOT EXISTS FOR (n:KGNode) ON (n.text_embedding) OPTIONS {indexConfig: {`vector.dimensions`: 384, `vector.similarity_function`: 'cosine'}}",
    )

    _ALLOWED_REL_TYPES = frozenset({
        "CONTAINS",
        "USES",
        "DEPENDS",
        "INHERITS",
        "BELONGS_TO",
        "IMPLEMENTS",
        "EXTERNAL_REPO_CALL",
    })

    def __init__(self, repo_id: str):
        self.repo_id = self._normalize_repo_id(repo_id)
        self.uri = os.getenv("NEO4J_URI")
        self.username = os.getenv("NEO4J_USERNAME")
        self.password = os.getenv("NEO4J_PASSWORD")
        self.database = os.getenv("NEO4J_DATABASE")

        self.max_query_retries = self._parse_int_env(
            ("NEO4J_MAX_QUERY_RETRIES", "KNOWLEDGEGRAPH_NEO4J_MAX_QUERY_RETRIES"),
            default=2,
            min_value=0,
        )
        self.retry_backoff_seconds = self._parse_float_env(
            ("NEO4J_QUERY_RETRY_BACKOFF_SECONDS", "KNOWLEDGEGRAPH_NEO4J_QUERY_RETRY_BACKOFF_SECONDS"),
            default=0.25,
            min_value=0.0,
        )
        self.query_timeout_seconds = self._parse_float_env(
            ("NEO4J_QUERY_TIMEOUT_SECONDS", "KNOWLEDGEGRAPH_NEO4J_QUERY_TIMEOUT_SECONDS"),
            default=30.0,
            min_value=0.0,
        )
        self.bootstrap_schema = self._parse_bool_env(
            ("NEO4J_BOOTSTRAP_SCHEMA", "KNOWLEDGEGRAPH_NEO4J_BOOTSTRAP_SCHEMA"),
            default=False,
        )
        
        # Load embedding model name from environment with fallback
        self.embedding_model = self._get_env_value(
            ("EMBEDDING_MODEL_NAME", "KNOWLEDGEGRAPH_EMBEDDING_MODEL", "LLM_EMBEDDING_MODEL_NAME")
        ) or "all-MiniLM-L6-v2"

        if not all([self.uri, self.username, self.password, self.database]):
            raise ValueError("Neo4j requires uri, username, password, and database to be set.")

        self.kg = Neo4jGraph(
            url=self.uri,
            username=self.username,
            password=self.password,
            database=self.database,
        )

        if self.bootstrap_schema:
            self._bootstrap_schema()
        
        if not self._verify_repo():
            raise ValueError(f"Neo4j repo not found for repo_id '{self.repo_id}'.")

    @staticmethod
    def _normalize_repo_id(repo_id: str) -> str:
        """Normalize repo IDs so both forms are accepted: 'owner/repo' and 'repo://owner/repo'."""
        normalized = (repo_id or "").strip()
        if normalized.startswith("repo://"):
            return normalized.removeprefix("repo://")
        return normalized

    @staticmethod
    def _get_env_value(keys: Iterable[str]) -> Optional[str]:
        for key in keys:
            value = os.getenv(key)
            if value is not None and value.strip() != "":
                return value.strip()
        return None

    @classmethod
    def _parse_bool_env(cls, keys: Iterable[str], default: bool = False) -> bool:
        raw = cls._get_env_value(keys)
        if raw is None:
            return default

        normalized = raw.lower()
        if normalized in {"1", "true", "yes", "on"}:
            return True
        if normalized in {"0", "false", "no", "off"}:
            return False

        logger.warning("Invalid boolean env value '%s' for keys %s. Using default '%s'.", raw, list(keys), default)
        return default

    @classmethod
    def _parse_int_env(cls, keys: Iterable[str], default: int, min_value: int = 0) -> int:
        raw = cls._get_env_value(keys)
        if raw is None:
            return default

        try:
            value = int(raw)
        except ValueError:
            logger.warning("Invalid int env value '%s' for keys %s. Using default '%s'.", raw, list(keys), default)
            return default

        return max(min_value, value)

    @classmethod
    def _parse_float_env(cls, keys: Iterable[str], default: float, min_value: float = 0.0) -> float:
        raw = cls._get_env_value(keys)
        if raw is None:
            return default

        try:
            value = float(raw)
        except ValueError:
            logger.warning("Invalid float env value '%s' for keys %s. Using default '%s'.", raw, list(keys), default)
            return default

        return max(min_value, value)
        
        
    def _verify_repo(self) -> bool:
        cypher = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.uri = $repo_uri OR r.name = $repo_id
        RETURN count(r) > 0 AS exists
        """
        repo_uri = f"repo://{self.repo_id}"
        rows = self.query(cypher, {"repo_uri": repo_uri, "repo_id": self.repo_id}) or []
        return rows[0]["exists"] if rows else False

    def _bootstrap_schema(self) -> None:
        for statement in self._SCHEMA_BOOTSTRAP_STATEMENTS:
            try:
                self.query(statement, {})
            except Exception as exc:
                logger.warning("Neo4j schema bootstrap statement failed: %s", exc)

    def close(self) -> None:
        """Close the underlying Neo4j driver connection pool."""
        try:
            if hasattr(self, "kg") and getattr(self.kg, "_driver", None):
                self.kg._driver.close()
        except Exception as e:
            logger.warning("Failed to close Neo4j connection: %s", e)
        
    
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

        rows = self.query(query, params)
        return [self._props_to_node(row["props"]) for row in rows]
    
    def get_all_node_names(self) -> List[str]:
        query = """MATCH (n:KGNode) WHERE n.uri STARTS WITH $repo_prefix AND n.name IS NOT NULL RETURN n.name AS name"""
        rows = self.query(query, {"repo_prefix": f"repo://{self.repo_id}"})
        return [row["name"] for row in rows]
    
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
        rows = self.query(cypher, {"uri": node_uri}) or []
        return [self._props_to_node(row["dst_props"]) for row in rows]

    def kg_vector_search(self, query_text: str, top_k: int = 5) -> List[Node]:
        """
        Semantic nearest-neighbour search over KGNode.text_embedding.
        Requires a Neo4j vector index named 'kgnode_text_embedding'.
        Falls back to empty list if the index does not exist.
        """
        cypher = """
        CALL db.index.vector.queryNodes('kgnode_text_embedding', $top_k, $embedding)
        YIELD node, score
        WHERE node.uri STARTS WITH $repo_prefix
        RETURN properties(node) AS props, score
        ORDER BY score DESC
        """
        from sentence_transformers import SentenceTransformer
        model = SentenceTransformer(self.embedding_model)
        embedding = model.encode(query_text).tolist()
        repo_prefix = f"repo://{self.repo_id}"
        try:
            rows = self.query(cypher, {
                "top_k": top_k,
                "embedding": embedding,
                "repo_prefix": repo_prefix,
            }) or []
            return [self._props_to_node(row["props"]) for row in rows]
        except Exception as exc:
            logger.warning("kg_vector_search failed (index may not exist): %s", exc)
            return []

    def query(self, cypher: str, parameters: Dict[str, Any] = None) -> List[Dict[str, Any]]:
        params = parameters or {}
        total_attempts = self.max_query_retries + 1

        for attempt in range(1, total_attempts + 1):
            try:
                return self.kg.query(cypher, params)
            except Exception as exc:
                is_last_attempt = attempt >= total_attempts
                if is_last_attempt or not self._is_retryable_query_error(exc):
                    raise

                sleep_seconds = self.retry_backoff_seconds * (2 ** (attempt - 1))
                logger.warning(
                    "Neo4j query failed with retryable error (attempt %d/%d): %s",
                    attempt,
                    total_attempts,
                    exc,
                )
                if sleep_seconds > 0:
                    time.sleep(sleep_seconds)

        return []

    @staticmethod
    def _is_retryable_query_error(exc: Exception) -> bool:
        exc_name = exc.__class__.__name__.lower()
        message = str(exc).lower()

        non_retryable_markers = (
            "syntax",
            "invalid input",
            "parameter",
            "type mismatch",
            "invalid relationship",
        )
        if any(marker in message for marker in non_retryable_markers):
            return False

        retryable_name_markers = ("serviceunavailable", "sessionexpired", "transient")
        if any(marker in exc_name for marker in retryable_name_markers):
            return True

        retryable_message_markers = (
            "service unavailable",
            "temporarily unavailable",
            "connection reset",
            "connection refused",
            "connection closed",
            "timed out",
            "timeout",
            "deadlock",
            "unable to retrieve routing information",
            "failed to obtain",
        )
        return any(marker in message for marker in retryable_message_markers)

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
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.uri = $repo_uri OR r.name = $repo_id
        MATCH (r)-[:CONTAINS*1..3]->(f:KGNode {kind: 'FILE', file_path: $file_path})
        MATCH (f)-[:CONTAINS]->(n:KGNode)
        WHERE n.kind IN $kind_list
        RETURN n.uri           AS uri,
               n.name          AS name,
               n.kind          AS kind,
               n.file_path     AS file_path,
               n.language      AS language,
               n.code_snippet  AS code_snippet,
               n.code_hash     AS code_hash,
               n.summary_purpose AS summary_purpose,
               n.summary_feature_domain AS summary_feature_domain,
               n.summary_complexity_score AS summary_complexity_score,
               n.metadata_json AS metadata_json
        """
        rows = self.query(cypher, {
            "repo_id": self.repo_id,
            "repo_uri": f"repo://{self.repo_id}",
            "file_path": file_path,
            "kind_list": kind_list,
        }) or []

        normalized_rows: List[Dict[str, Any]] = []
        for row in rows:
            entry = dict(row)
            metadata = self._parse_metadata_json(row.get("metadata_json"), row.get("uri"))
            entry["metadata"] = metadata
            entry["summary"] = {
                "purpose": row.get("summary_purpose") or "",
                "feature_domain": row.get("summary_feature_domain") or "",
                "complexity_score": row.get("summary_complexity_score"),
            }
            normalized_rows.append(entry)

        normalized_rows.sort(key=lambda item: item.get("metadata", {}).get("start_line", 0))
        return normalized_rows

    def get_file_content(self, file_path: str) -> str:
        """Retrieve the current file content from the KG."""
        cypher = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.uri = $repo_uri OR r.name = $repo_id
        MATCH (r)-[:CONTAINS*1..3]->(f:KGNode {kind: 'FILE', file_path: $file_path})
        RETURN COALESCE(f.code_snippet, '') AS content
        LIMIT 1
        """
        rows = self.query(cypher, {
            "repo_id": self.repo_id,
            "repo_uri": f"repo://{self.repo_id}",
            "file_path": file_path,
        }) or []
        if rows and "content" in rows[0]:
            return rows[0]["content"]
        return ""
    
    # =========================================================================
    # QAVerifier helpers
    # =========================================================================

    def get_peripheral_nodes(self, used_uris: List[str], hop: int = 2, limit: int = 20) -> List[Node]:
        """
        Return nodes reachable via `hop` relationship hops FROM the used URIs,
        EXCLUDING the used URIs themselves. These are nodes the generator never
        saw directly — safe ground truth for verification.
        """
        if not used_uris:
            return self.get_all_nodes(limit=limit)
        cypher = f"""
        MATCH (src:KGNode)-[*1..{hop}]->(dst:KGNode)
        WHERE src.uri IN $used_uris
        AND NOT dst.uri IN $used_uris
        AND dst.uri STARTS WITH $repo_prefix
        RETURN DISTINCT properties(dst) AS props
        LIMIT $limit
        """
        repo_prefix = f"repo://{self.repo_id}"
        rows = self.query(cypher, {
            "used_uris": used_uris,
            "repo_prefix": repo_prefix,
            "limit": limit,
        }) or []
        return [self._props_to_node(row["props"]) for row in rows]
    
    # =========================================================================
    # Internal helpers
    # =========================================================================

    async def execute_query(self, cypher: str, parameters: Optional[Dict[str, Any]] = None):
        """Async-friendly wrapper that reuses the sync Neo4jGraph client.

        LangGraph tools call ``await kg_client.execute_query(...)``; this makes
        the existing synchronous ``query`` compatible without changing callers.
        """
        query_task = asyncio.to_thread(self.query, cypher, parameters or {})

        if self.query_timeout_seconds <= 0:
            return await query_task

        try:
            return await asyncio.wait_for(query_task, timeout=self.query_timeout_seconds)
        except asyncio.TimeoutError:
            logger.error("Neo4j query timed out after %.2fs", self.query_timeout_seconds)
            raise

    def _parse_metadata_json(self, metadata_json: Any, uri: Optional[str]) -> Dict[str, Any]:
        if isinstance(metadata_json, str) and metadata_json:
            try:
                return json.loads(metadata_json)
            except json.JSONDecodeError as exc:
                logger.warning("Malformed metadata_json for node '%s': %s", uri or "<unknown>", exc)
        return {}
    
    def _props_to_node(self, props: Dict[str, Any]) -> Node:
        # props are neo4j node properties (flat)
        metadata = self._parse_metadata_json(props.get("metadata_json"), props.get("uri"))

        summary_purpose = props.get("summary_purpose")
        summary = None
        if summary_purpose is not None:
            summary = SemanticSummary(
                purpose=summary_purpose,
                feature_domain=props.get("summary_feature_domain"),
                complexity_score=props.get("summary_complexity_score"),
                is_cross_repo_candidate=props.get("summary_is_cross_repo_candidate", "F"),
                outbound_calls=props.get("summary_outbound_calls") or [],
                inbound_contracts=props.get("summary_inbound_contracts") or [],
            )

        kind_val = props.get("kind")
        try:
            kind = NodeKind(kind_val) if kind_val is not None else NodeKind.MODULE
        except Exception:
            logger.warning("Unknown node kind '%s' for uri '%s'. Falling back to MODULE.", kind_val, props.get("uri"))
            kind = NodeKind.MODULE

        return Node(
            uri=props["uri"],
            project_id=props.get("project_id") or "",
            repo_id=props.get("repo_id") or self.repo_id,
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
        - DTOs and models related to FUNCTION/ENDPOINT are included (3 hops).
        """
        cypher = """
        // 1-hop: all direct neighbours (any kind)
        MATCH (src:KGNode {uri: $uri})-[r]->(dst:KGNode)
        RETURN DISTINCT properties(dst) AS dst_props, type(r) AS rel_type, 1 AS hop

        UNION

        // 2-hop: neighbours of CLASS nodes found at 1 hop
        MATCH (src:KGNode {uri: $uri})-[r1]->(mid:KGNode)-[r2]->(dst:KGNode)
        WHERE mid.kind = 'CLASS'
        RETURN DISTINCT properties(dst) AS dst_props, type(r2) AS rel_type, 2 AS hop

        UNION

        // 3-hop: DTOs and models related to FUNCTION/ENDPOINT
        MATCH (src:KGNode {uri: $uri})-[r1]->(mid:KGNode)-[r2]->(mid2:KGNode)-[r3]->(dst:KGNode)
        WHERE mid.kind = 'FUNCTION' OR mid.kind = 'CLASS'
          AND (mid2.kind = 'CLASS' OR mid2.kind = 'INTERFACE')
          AND (dst.kind = 'CLASS' OR dst.kind = 'INTERFACE')
        RETURN DISTINCT properties(dst) AS dst_props, type(r3) AS rel_type, 3 AS hop
        """
        rows = self.query(cypher, {"uri": node_uri}) or []
        return [self._props_to_node(row["dst_props"]) for row in rows]

    def get_nodes_details(self, nodes_uri: List[str], repo_id: str = None) -> Dict[str, Node]:
        """Return detailed node objects for the given URIs, scoped to a repository."""
        if not nodes_uri:
            return {}
        
        if not repo_id:
            repo_id = self.repo_id

        cypher = """
        MATCH (n:KGNode)
        WHERE n.uri IN $nodes_uri
          AND n.repo_id = $repo_id
        RETURN n.uri AS uri,
               properties(n) AS props
        """

        rows = self.query(cypher, {
            "nodes_uri": nodes_uri,
            "repo_id": repo_id,
        }) or []

        details: Dict[str, Node] = {}
        for row in rows:
            uri = row.get("uri")
            props = row.get("props") or {}
            if not uri or not props:
                continue
            details[uri] = self._props_to_node(props)

        return details
