"""Agentic tools for README generation — dual-channel KG retrieval.

Implements the GraphSearch + Youtu-GraphRAG hybrid:

-   Relational channel — arbitrary Cypher queries against Neo4j
    (structural traversal of CONTAINS / INHERITS / USES / IMPLEMENTS / DEPENDS_ON edges).
-   Semantic channel — vector-similarity search over ``text_embedding``
    stored *inside* Neo4j nodes, using the native vector-index when available
    and a brute-force cosine fallback otherwise.

All tools are proper LangChain ``@tool``-decorated async functions that can
be bound to an LLM via ``llm.bind_tools(tools)``.  They close over a shared
``KGContext`` that holds the Neo4j client and an embedding model.

Public API
----------
``create_readme_tools(kg_client, embed_model)``
    Factory that returns ``List[BaseTool]`` ready for ``bind_tools``.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool

logger = logging.getLogger(__name__)

# Maximum rows / neighbours any single tool may return to the LLM.
_MAX_RESULT_ROWS = 60
_MAX_SEMANTIC_RESULTS = 15


# ============================================================================
# Internal helpers
# ============================================================================

class _KGContext:
    """Shared context closed-over by every tool instance.

    Holds the Neo4j async client and an optional embedding callable.
    """

    def __init__(
        self,
        kg_client: Optional[Any] = None,
        embed_fn: Optional[Any] = None,
        vector_index_name: str = "kg_node_embeddings",
    ):
        self.kg_client = kg_client
        self.embed_fn = embed_fn
        self.vector_index_name = vector_index_name
        self._index_verified: Optional[bool] = None  # lazy check

    async def execute(
        self, query: str, parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Run a Cypher query, returning list-of-dicts."""
        if self.kg_client is None:
            return []
        try:
            return await self.kg_client.execute_query(query, parameters or {})
        except Exception as exc:  # noqa: BLE001
            logger.warning("Cypher execution error: %s", exc)
            return []

    async def has_vector_index(self) -> bool:
        """Check (once) whether a vector index exists."""
        if self._index_verified is not None:
            return self._index_verified

        result = await self.execute(
            "SHOW INDEXES YIELD name, type "
            "WHERE type = 'VECTOR' RETURN name LIMIT 5"
        )
        if result:
            # Use whatever index name exists
            self.vector_index_name = result[0].get("name", self.vector_index_name)
            self._index_verified = True
        else:
            self._index_verified = False
        return self._index_verified

    async def embed(self, text: str) -> Optional[List[float]]:
        """Produce an embedding vector for *text*."""
        if self.embed_fn is None:
            return None
        try:
            if callable(getattr(self.embed_fn, "embed_query", None)):
                return self.embed_fn.embed_query(text)
            if callable(getattr(self.embed_fn, "encode", None)):
                vec = self.embed_fn.encode(text)
                return vec.tolist() if hasattr(vec, "tolist") else list(vec)
            return None
        except Exception:  # noqa: BLE001
            logger.warning("Embedding failed for text: %.60s…", text)
            return None


def _truncate(rows: List[Dict[str, Any]], limit: int = _MAX_RESULT_ROWS) -> str:
    """Serialise *rows* to a JSON string, truncating beyond *limit*."""
    trimmed = rows[:limit]
    note = f"\n... ({len(rows) - limit} more rows truncated)" if len(rows) > limit else ""
    try:
        return json.dumps(trimmed, indent=2, default=str) + note
    except TypeError:
        return str(trimmed) + note


# ============================================================================
# Tool factory
# ============================================================================

def create_readme_tools(
    kg_client: Optional[Any] = None,
    embed_model: Optional[Any] = None,
    vector_index_name: str = "kg_node_embeddings",
) -> List:
    """Create all LangChain tools for README agentic retrieval.

    Parameters
    ----------
    kg_client:
        An async Neo4j service instance with ``execute_query(cypher, params)``.
    embed_model:
        Any object that exposes ``embed_query(text) -> List[float]`` or
        ``encode(text) -> array``.  Used by the semantic-search tool.
    vector_index_name:
        Name of the Neo4j vector index on ``KGNode.text_embedding`` (only
        needed when using native vector search).

    Returns
    -------
    list[BaseTool]
        Ready for ``llm.bind_tools(tools)`` or inclusion in a
        LangGraph ``ToolNode``.
    """

    ctx = _KGContext(kg_client, embed_model, vector_index_name)

    # ------------------------------------------------------------------ #
    # 1.  RELATIONAL CHANNEL — arbitrary Cypher                          #
    # ------------------------------------------------------------------ #

    @tool
    async def cypher_query(query: str, params: str = "{}") -> str:
        """Execute an arbitrary Cypher query against the knowledge graph.

        Use this for **structural / relational** retrieval: traversing
        CONTAINS, IMPORTS, USES, DEPENDS_ON edges; counting nodes;
        aggregating properties; etc.

        IMPORTANT GUIDELINES:
        - All code nodes use label `KGNode` with a `kind` property
          (e.g., kind:'FILE', kind:'CLASS', kind:'FUNCTION').
        - Always scope queries to the target repository using:
          MATCH (r:KGNode {kind:'REPOSITORY'})
          WHERE r.id=$repo_id OR r.name=$repo_id OR r.uri=$repo_id
        - Keep LIMIT reasonable (<=60) to avoid overloading context.
        - Do NOT return text_embedding or centroid properties — they are
          large float arrays.

        Args:
            query: A valid Cypher query string.
            params: JSON-encoded parameter dictionary (e.g. '{"repo_id":"my-repo"}').
        """
        try:
            parameters = json.loads(params)
        except (json.JSONDecodeError, TypeError):
            parameters = {}

        rows = await ctx.execute(query, parameters)
        return _truncate(rows)

    # ------------------------------------------------------------------ #
    # 2.  SEMANTIC CHANNEL — vector similarity in Neo4j                  #
    # ------------------------------------------------------------------ #

    @tool
    async def semantic_search(
        search_text: str,
        repo_id: str,
        node_kinds: str = "",
        limit: int = 10,
    ) -> str:
        """Search KG nodes by semantic similarity using text embeddings
        stored in Neo4j.

        Use this for **meaning-based** retrieval: finding code or summaries
        that are conceptually related to a natural-language description,
        even when exact keywords differ.

        Args:
            search_text: The natural-language query to embed and search for.
            repo_id:     Repository ID / name / URI to scope results.
            node_kinds:  Comma-separated KGNode kinds to restrict to
                         (e.g. "FILE,CLASS,FUNCTION").  Empty = all kinds.
            limit:       Maximum results to return (<=15).
        """
        limit = min(limit, _MAX_SEMANTIC_RESULTS)
        query_vec = await ctx.embed(search_text)

        if query_vec is None:
            return json.dumps({
                "error": (
                    "No embedding model available; "
                    "use cypher_query for keyword-based searches instead."
                )
            })

        has_idx = await ctx.has_vector_index()

        # Build optional kind filter
        kind_filter = ""
        if node_kinds.strip():
            kinds_list = [k.strip().upper() for k in node_kinds.split(",") if k.strip()]
            kind_filter = f"AND n.kind IN {kinds_list}"

        if has_idx:
            # Native vector index query
            q = f"""
            CALL db.index.vector.queryNodes($index_name, $top_k, $query_vec)
            YIELD node AS n, score
            WHERE (n)<-[:CONTAINS*1..3]-(r:KGNode {{kind:'REPOSITORY'}})
              AND (r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id)
              {kind_filter}
            RETURN n.kind AS kind, n.name AS name,
                   n.file_path AS file_path,
                   n.summary_purpose AS summary_purpose,
                   n.summary_feature_domain AS feature_domain,
                   n.code_snippet AS code_snippet,
                   score
            ORDER BY score DESC LIMIT $limit
            """
            params = {
                "index_name": ctx.vector_index_name,
                "top_k": limit * 3,  # over-fetch then filter by repo
                "query_vec": query_vec,
                "repo_id": repo_id,
                "limit": limit,
            }
        else:
            # Brute-force cosine similarity fallback
            q = f"""
            MATCH (r:KGNode {{kind:'REPOSITORY'}})
            WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
            MATCH (r)-[:CONTAINS*1..3]->(n:KGNode)
            WHERE n.text_embedding IS NOT NULL {kind_filter}
            WITH n,
                 gds.similarity.cosine(n.text_embedding, $query_vec) AS score
            ORDER BY score DESC LIMIT $limit
            RETURN n.kind AS kind, n.name AS name,
                   n.file_path AS file_path,
                   n.summary_purpose AS summary_purpose,
                   n.summary_feature_domain AS feature_domain,
                   n.code_snippet AS code_snippet,
                   score
            """
            params = {
                "repo_id": repo_id,
                "query_vec": query_vec,
                "limit": limit,
            }

        rows = await ctx.execute(q, params)

        # Truncate code_snippet to keep response size manageable
        for row in rows:
            snippet = row.get("code_snippet")
            if snippet and len(str(snippet)) > 600:
                row["code_snippet"] = str(snippet)[:600] + " ...(truncated)"

        return _truncate(rows, _MAX_SEMANTIC_RESULTS)

    # ------------------------------------------------------------------ #
    # 3.  CLUSTER / COMMUNITY SUMMARIES  (Youtu-GraphRAG communities)    #
    # ------------------------------------------------------------------ #

    @tool
    async def get_cluster_summaries(repo_id: str) -> str:
        """Get high-level semantic cluster summaries for the repository.

        CLUSTER nodes represent automatically-detected groups of related
        code entities.  Their ``summary_purpose`` and
        ``summary_feature_domain`` properties provide a bird's-eye view
        of the project's major functional areas — ideal for writing the
        Features, Architecture, and Title/Description sections.

        Args:
            repo_id: Repository ID, name, or URI.
        """
        q = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
        MATCH (r)-[:CONTAINS*1..3]->(c:KGNode {kind: 'CLUSTER'})
        RETURN c.name                    AS cluster_name,
               c.summary_purpose         AS purpose,
               c.summary_feature_domain  AS feature_domain,
               c.metadata_json           AS metadata
        ORDER BY c.name
        """
        rows = await ctx.execute(q, {"repo_id": repo_id})

        # If no explicit cluster relationship, try matching all clusters
        if not rows:
            q_fallback = """
            MATCH (c:KGNode {kind: 'CLUSTER'})
            WHERE c.uri STARTS WITH 'repo://'
            RETURN c.name                    AS cluster_name,
                   c.summary_purpose         AS purpose,
                   c.summary_feature_domain  AS feature_domain,
                   c.metadata_json           AS metadata
            ORDER BY c.name
            """
            rows = await ctx.execute(q_fallback, {})

        return _truncate(rows, 30)

    # ------------------------------------------------------------------ #
    # 4.  GRAPH NEIGHBOURHOOD EXPLORER                                   #
    # ------------------------------------------------------------------ #

    @tool
    async def explore_node_neighbourhood(
        node_name: str,
        repo_id: str,
        node_kind: str = "",
        depth: int = 1,
        limit: int = 30,
    ) -> str:
        """Explore the neighbourhood of a specific KG node.

        Returns the node's direct (or multi-hop) neighbours together with
        the relationship types connecting them.  Useful for understanding
        how a particular file, class, or module relates to the rest of
        the codebase.

        Args:
            node_name: Name (or file_path) of the node to explore.
            repo_id:   Repository ID to scope results.
            node_kind: Optional kind filter (e.g. "FILE").
            depth:     Hop depth (1 or 2).
            limit:     Max neighbours to return.
        """
        depth = max(1, min(depth, 2))
        limit = min(limit, _MAX_RESULT_ROWS)

        kind_clause = (
            f"AND n.kind = '{node_kind.upper()}'" if node_kind.strip() else ""
        )

        q = f"""
        MATCH (r:KGNode {{kind: 'REPOSITORY'}})
        WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
        MATCH (r)-[:CONTAINS*1..3]->(n:KGNode)
        WHERE (n.name = $node_name OR n.file_path = $node_name) {kind_clause}
        WITH n LIMIT 1
        MATCH (n)-[rel*1..{depth}]-(neighbour:KGNode)
        UNWIND rel AS r2
        WITH DISTINCT neighbour, r2
        RETURN neighbour.kind          AS kind,
               neighbour.name          AS name,
               neighbour.file_path     AS file_path,
               neighbour.summary_purpose AS summary_purpose,
               type(r2)               AS relationship
        LIMIT $limit
        """
        rows = await ctx.execute(q, {
            "repo_id": repo_id,
            "node_name": node_name,
            "limit": limit,
        })
        return _truncate(rows)

    # ------------------------------------------------------------------ #
    # 5.  BASELINE STRUCTURAL QUERIES  (defence-in-depth fallback)       #
    # ------------------------------------------------------------------ #

    @tool
    async def get_repository_overview(repo_id: str) -> str:
        """Get a quick structural overview of the repository.

        Returns the repository's metadata, file count, language breakdown,
        dependency list, and top-referenced internal files.  This is a
        reliable baseline when the LLM is unsure what else to query.

        Args:
            repo_id: Repository ID, name, or URI.
        """
        q = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
        OPTIONAL MATCH (r)-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        WITH r,
             collect(DISTINCT f.file_path) AS files,
             collect(DISTINCT f.language)  AS languages
        OPTIONAL MATCH (r)-[:CONTAINS]->(f2:KGNode {kind: 'FILE'})
                       -[:IMPORTS|USES|DEPENDS_ON|INHERITS|IMPLEMENTS]->(dep:KGNode)
        WHERE dep.kind IN ['DEPENDENCY','PACKAGE','LIBRARY']
           OR (dep.kind = 'MODULE' AND NOT (r)-[:CONTAINS]->(dep))
        WITH r, files, languages, collect(DISTINCT dep.name) AS deps
        RETURN r.name        AS name,
               r.description AS description,
               r.license     AS license,
               size(files)   AS file_count,
               files,
               [l IN languages WHERE l IS NOT NULL] AS languages,
               deps
        """
        rows = await ctx.execute(q, {"repo_id": repo_id})

        if not rows:
            return json.dumps({"note": "No repository found for this ID."})

        record = rows[0]

        # Core components (most-imported internal files)
        core_q = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
        MATCH (r)-[:CONTAINS]->(f1:KGNode {kind: 'FILE'})
              -[:IMPORTS|USES|DEPENDS_ON|INHERITS|IMPLEMENTS]->(f2:KGNode {kind: 'FILE'})
              <-[:CONTAINS]-(r)
        WITH f2, count(f1) AS refs
        ORDER BY refs DESC LIMIT 10
        RETURN f2.file_path AS path, f2.name AS name, refs AS references
        """
        core = await ctx.execute(core_q, {"repo_id": repo_id})

        # Entry-point heuristic
        entry_q = """
        MATCH (r:KGNode {kind: 'REPOSITORY'})
        WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
        MATCH (r)-[:CONTAINS]->(f:KGNode {kind: 'FILE'})
        OPTIONAL MATCH (f)-[:CONTAINS]->(fn:KGNode)
        WHERE fn.kind IN ['FUNCTION','METHOD']
          AND toLower(fn.name) IN ['main','run','execute']
        WITH f, fn
        WHERE fn IS NOT NULL
           OR f.name CONTAINS 'main'
           OR f.name CONTAINS 'index'
           OR f.name CONTAINS 'app'
           OR f.name = '__main__.py'
        RETURN collect(DISTINCT f.file_path) AS entry_points
        """
        entries = await ctx.execute(entry_q, {"repo_id": repo_id})

        record["core_components"] = core
        record["entry_points"] = (
            entries[0].get("entry_points", []) if entries else []
        )
        return json.dumps(record, indent=2, default=str)

    # ------------------------------------------------------------------ #
    # 6.  FILE / MODULE DETAIL                                           #
    # ------------------------------------------------------------------ #

    @tool
    async def get_file_details(
        file_path: str,
        repo_id: str,
        include_code: bool = False,
    ) -> str:
        """Get detailed information about a specific file in the KG.

        Returns the file's language, summary, contained classes/functions,
        and its import relationships.

        Args:
            file_path:    Path of the file within the repository.
            repo_id:      Repository ID, name, or URI.
            include_code: If True, include the code_snippet (can be long).
        """
        code_field = ", f.code_snippet AS code_snippet" if include_code else ""
        q = f"""
        MATCH (r:KGNode {{kind: 'REPOSITORY'}})
        WHERE r.id = $repo_id OR r.name = $repo_id OR r.uri = $repo_id
        MATCH (r)-[:CONTAINS]->(f:KGNode {{kind: 'FILE'}})
        WHERE f.file_path = $file_path OR f.name = $file_path
        OPTIONAL MATCH (f)-[:CONTAINS]->(child:KGNode)
        OPTIONAL MATCH (f)-[:IMPORTS|USES|DEPENDS_ON|INHERITS|IMPLEMENTS]->(dep:KGNode)
        RETURN f.name AS name,
               f.file_path AS path,
               f.language AS language,
               f.summary_purpose AS summary,
               f.summary_feature_domain AS feature_domain
               {code_field},
               collect(DISTINCT {{kind: child.kind, name: child.name,
                                   summary: child.summary_purpose}}) AS children,
               collect(DISTINCT dep.name) AS dependencies
        """
        rows = await ctx.execute(q, {"repo_id": repo_id, "file_path": file_path})

        if not rows:
            return json.dumps({"note": f"File '{file_path}' not found in KG."})

        record = rows[0]
        # Truncate code if too long
        if include_code and record.get("code_snippet"):
            snippet = str(record["code_snippet"])
            if len(snippet) > 2000:
                record["code_snippet"] = snippet[:2000] + " ...(truncated)"
        return json.dumps(record, indent=2, default=str)

    # ------------------------------------------------------------------ #
    # Collect all tools                                                  #
    # ------------------------------------------------------------------ #

    return [
        cypher_query,
        semantic_search,
        get_cluster_summaries,
        explore_node_neighbourhood,
        get_repository_overview,
        get_file_details,
    ]


# ============================================================================
# Badge Detector (pure function — not an LLM tool)
# ============================================================================

_BADGE_DOCS_URL = "https://shields.io/badges/read-the-docs"


def detect_badges(
    context: Dict[str, Any],
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return ``{"badges": [...], "guidance": "..."}``.

    Detects and generates shields.io badge markdown from repository context.
    """
    badges: List[str] = []
    guidance = (
        "Badge syntax via shields.io; see {}. "
        "Keep colors/logos aligned with project tech."
    ).format(_BADGE_DOCS_URL)

    cfg_include = None
    custom_badges: List[str] = []
    if config:
        cfg_include = config.get("include_badges")
        custom_badges = config.get("custom_badges") or []

    if cfg_include == "custom" and custom_badges:
        badges.extend(custom_badges)
        return {"badges": badges, "guidance": guidance}

    license_type = context.get("license_type")
    if license_type:
        badges.append(
            f"![License](https://img.shields.io/badge/license-{license_type}-blue)"
        )

    languages = [lang.lower() for lang in context.get("main_languages", [])]
    tech_stack = [t.lower() for t in context.get("tech_stack", [])]

    if any("python" in lang for lang in languages):
        badges.append(
            "![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python)"
        )
    if any(x in languages for x in ("javascript", "typescript")):
        badges.append(
            "![Node](https://img.shields.io/badge/Node-18%2B-green?logo=node.js)"
        )
    if any("react" in t for t in tech_stack):
        badges.append(
            "![React](https://img.shields.io/badge/React-latest-61DAFB?logo=react)"
        )
    if any("fastapi" in t for t in tech_stack):
        badges.append(
            "![FastAPI](https://img.shields.io/badge/FastAPI-ready-009688?logo=fastapi)"
        )
    if any("docker" in t for t in tech_stack):
        badges.append(
            "![Docker](https://img.shields.io/badge/Docker-enabled-2496ED?logo=docker)"
        )
    if context.get("has_tests"):
        badges.append(
            "![Tests](https://img.shields.io/badge/tests-available-brightgreen)"
        )

    if cfg_include == "custom" and custom_badges:
        badges.extend(custom_badges)

    return {"badges": badges, "guidance": guidance}
