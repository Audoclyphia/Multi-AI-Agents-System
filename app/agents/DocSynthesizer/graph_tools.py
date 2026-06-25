"""Shared KG-backed LangChain tools for DocSynth agents.

Implements the GraphSearch + Youtu-GraphRAG hybrid:

-   Relational channel — arbitrary Cypher queries against Neo4j
    (structural traversal of CONTAINS / INHERITS / USES / IMPLEMENTS / DEPENDS edges).
-   Semantic channel — vector-similarity search over ``text_embedding``
    stored *inside* Neo4j nodes, using the native vector-index when available
    and a brute-force cosine fallback otherwise.

Provides dual-channel retrieval (Cypher + semantic) over the Neo4j-based
knowledge graph. Used by README and UML diagram agents.
"""

from __future__ import annotations

import json
import logging
import re
import asyncio
from threading import Lock
from typing import Any, Dict, List, Optional

from app.infrastructure.knowledge_graph import queries as kg_queries
from .tool_utils import truncate_rows, invoke_tool

from langchain_core.tools import tool

logger = logging.getLogger(__name__)

_MAX_RESULT_ROWS = 60
_MAX_SEMANTIC_RESULTS = 15
_MAX_OVERVIEW_FILES = 50
_EMBED_MODEL_CACHE: Dict[str, Any] = {}
_EMBED_MODEL_CACHE_LOCK = Lock()


class KGContext:
    """Shared context closed over by every tool instance."""

    def __init__(
        self,
        kg_client: Optional[Any] = None,
        embed_fn: Optional[Any] = None,
        vector_index_name: str = "kg_node_embeddings",
    ) -> None:
        self.kg_client = kg_client
        self.embed_fn = embed_fn or self._load_default_embed_model()
        self.vector_index_name = vector_index_name
        self._index_verified: Optional[bool] = None

    @staticmethod
    def _load_default_embed_model() -> Optional[Any]:
        """Try to create an embedding model from app settings.

        Returns ``None`` silently if the dependency is missing or
        the model name is not configured — callers handle ``None``.
        """
        try:
            from app.config.settings import get_settings
            model_name = get_settings().llm.embedding_model_name
            if not model_name:
                return None
            with _EMBED_MODEL_CACHE_LOCK:
                cached_model = _EMBED_MODEL_CACHE.get(model_name)
                if cached_model is not None:
                    return cached_model

                from sentence_transformers import SentenceTransformer

                logger.info("KGContext: loading default embed model '%s'", model_name)
                loaded_model = SentenceTransformer(model_name)
                _EMBED_MODEL_CACHE[model_name] = loaded_model
                return loaded_model
        except Exception as exc:  # noqa: BLE001
            logger.debug("KGContext: could not load default embed model: %s", exc)
            return None

    async def execute(
        self, query: str, parameters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        if self.kg_client is None:
            return []
        try:
            return await self.kg_client.execute_query(query, parameters or {})
        except Exception as exc:  # noqa: BLE001
            logger.warning("Cypher execution error: %s", exc)
            return []

    async def has_vector_index(self) -> bool:
        if self._index_verified is not None:
            return self._index_verified

        result = await self.execute(
            "SHOW INDEXES YIELD name, type WHERE type = 'VECTOR' RETURN name LIMIT 5"
        )
        if result:
            self.vector_index_name = result[0].get("name", self.vector_index_name)
            self._index_verified = True
        else:
            self._index_verified = False
        return self._index_verified

    async def embed(self, text: str) -> Optional[List[float]]:
        if self.embed_fn is None:
            return None
        loop = asyncio.get_running_loop()
        try:
            if callable(getattr(self.embed_fn, "embed_query", None)):
                return await loop.run_in_executor(None, self.embed_fn.embed_query, text)
            if callable(getattr(self.embed_fn, "encode", None)):
                vec = await loop.run_in_executor(None, self.embed_fn.encode, text)
                return vec.tolist() if hasattr(vec, "tolist") else list(vec)
            return None
        except Exception:  # noqa: BLE001
            logger.warning("Embedding failed for text: %.60s…", text)
            return None


# Keep a module-level alias for backward compatibility
_truncate = truncate_rows


# ---------------------------------------------------------------------------
# Base tool factory
# ---------------------------------------------------------------------------

def build_common_kg_tools(ctx: KGContext) -> List:
    """Return the common KG tools bound to the provided context."""

    def _apply_disambiguation(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        from app.infrastructure.knowledge_graph.entity_resolution import build_disambiguation_label
        names = [r.get("name") for r in rows if isinstance(r, dict) and r.get("name")]
        if len(set(names)) == len(names):
            return rows
        
        for r in rows:
            if isinstance(r, dict) and r.get("name") and names.count(r.get("name")) > 1:
                r["disambiguated_name"] = build_disambiguation_label(r)
        return rows

    @tool
    async def cypher_query(query: str, params: str = "{}") -> str:
        """Execute an arbitrary Cypher query against the knowledge graph.

        Use this for **structural / relational** retrieval: traversing
        CONTAINS, IMPORTS, USES, DEPENDS edges; counting nodes;
        aggregating properties; etc.

        IMPORTANT GUIDELINES (FAILURE TO FOLLOW WILL CAUSE ERRORS):
        - All code nodes MUST use the generic label `KGNode` with a `kind` property.
        - NEVER use labels like `:REPOSITORY` or `:FILE`. Instead, use `(n:KGNode {kind:'FILE'})`, `(r:KGNode {kind:'REPOSITORY'})`, etc.
        - NEVER use expressions like `(n:KGNode {kind:'FILE'})` inside a WHERE clause context that expects boolean expressions (e.g. `WHERE (f:KGNode {kind: 'FILE'}) AND ...`). Instead, specify labels and properties inside the `MATCH` pattern or check properties like `WHERE f.kind = 'FILE'`.
        - Always scope queries to the target repository using:
          MATCH (r:KGNode {kind:'REPOSITORY'})
          WHERE r.repo_id=$repo_id OR r.name=$repo_id OR r.uri=$repo_id
        - Keep LIMIT reasonable (<=60) to avoid overloading context.
        - Do NOT return text_embedding or centroid properties — they are
          large float arrays.
        - SCHEMA CONSTRAINTS: REPOSITORY nodes do NOT have `file_count`, `languages`, or `version` properties. MODULE/DEPENDENCY nodes do NOT have `version` property. Use `get_repository_overview` for repository metadata.

        Args:
            query: A valid Cypher query string.
            params: JSON-encoded parameter dictionary (e.g. '{"repo_id":"my-repo"}').
        """
        try:
            parameters = json.loads(params)
        except (json.JSONDecodeError, TypeError):
            parameters = {}

        rows = await ctx.execute(query, parameters)
        return _truncate(_apply_disambiguation(rows))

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
            # Embedding unavailable — degrade to a keyword search so the
            # tool always returns useful results rather than a hard error.
            logger.debug(
                "semantic_search: no embedding model; falling back to keyword search "
                "for '%s'", search_text[:80]
            )
            words = [
                re.sub(r"[^\w]", "", w).lower()
                for w in search_text.split()
                if len(w.strip()) > 2
            ]
            words = [w for w in words if w]  # drop empty after sanitising
            if not words:
                return json.dumps({"note": "No search terms after stop-word removal."})

            kind_conditions = ""
            if node_kinds.strip():
                kinds_list = [k.strip().upper() for k in node_kinds.split(",") if k.strip()]
                kind_conditions = f"AND n.kind IN {kinds_list!r}"

            # Match nodes whose name or summary contains any of the query words
            word_filter = " OR ".join(
                f"toLower(coalesce(n.name,'')) CONTAINS '{w}' "
                f"OR toLower(coalesce(n.summary_purpose,'')) CONTAINS '{w}'"
                for w in words[:6]
            )
            keyword_cypher = (
                "MATCH (r:KGNode {kind:'REPOSITORY'}) "
                "WHERE r.repo_id=$repo_id OR r.name=$repo_id OR r.uri=$repo_id "
                "MATCH (n:KGNode)-[:CONTAINS*1..3]-(r) "
                f"WHERE ({word_filter}) {kind_conditions} "
                "RETURN n.name AS name, n.kind AS kind, "
                "n.file_path AS file_path, n.summary_purpose AS summary "
                f"LIMIT {limit}"
            )
            rows = await ctx.execute(keyword_cypher, {"repo_id": repo_id})
            if not rows:
                return json.dumps({"note": "No keyword matches found."})
            return _truncate(_apply_disambiguation(rows), _MAX_SEMANTIC_RESULTS)

        has_idx = await ctx.has_vector_index()

        kind_filter = ""
        if node_kinds.strip():
            kinds_list = [k.strip().upper() for k in node_kinds.split(",") if k.strip()]
            kind_filter = f"AND n.kind IN {kinds_list}"

        if has_idx:
            q = kg_queries.semantic_vector_query(kind_filter)
            params = {
                "index_name": ctx.vector_index_name,
                "top_k": limit * 3,
                "query_vec": query_vec,
                "repo_id": repo_id,
                "limit": limit,
            }
        else:
            q = kg_queries.semantic_bruteforce_query(kind_filter)
            params = {
                "repo_id": repo_id,
                "query_vec": query_vec,
                "limit": limit,
            }

        rows = await ctx.execute(q, params)

        for row in rows:
            snippet = row.get("code_snippet")
            if snippet and len(str(snippet)) > 600:
                row["code_snippet"] = str(snippet)[:600] + " ...(truncated)"

        return _truncate(_apply_disambiguation(rows), _MAX_SEMANTIC_RESULTS)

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
        rows = await ctx.execute(kg_queries.cluster_summaries(), {"repo_id": repo_id})

        if not rows:
            rows = await ctx.execute(kg_queries.cluster_summaries_fallback(), {"repo_id": repo_id})

        return _truncate(rows, 30)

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

        q = kg_queries.explore_node_neighbourhood(depth, node_kind)
        rows = await ctx.execute(q, {
            "repo_id": repo_id,
            "node_name": node_name,
            "limit": limit,
        })
        return _truncate(rows)

    @tool
    async def get_repository_overview(repo_id: str) -> str:
        """Get a quick structural overview of the repository.

        Returns the repository's metadata, file count, language breakdown,
        dependency list, and top-referenced internal files.  This is a
        reliable baseline when you're unsure what else to query.

        Args:
            repo_id: Repository ID, name, or URI.
        """
        rows, core, entries, detail_rows = await asyncio.gather(
            ctx.execute(kg_queries.repository_overview(), {"repo_id": repo_id}),
            ctx.execute(kg_queries.core_components(), {"repo_id": repo_id}),
            ctx.execute(kg_queries.entry_points(), {"repo_id": repo_id}),
            ctx.execute(kg_queries.entry_points_and_snippets(), {"repo_id": repo_id}),
        )

        if not rows:
            return json.dumps({"note": "No repository found for this ID."})

        record = dict(rows[0])

        files = [
            str(path).replace("\\", "/")
            for path in (record.get("files") or [])
            if path
        ]
        files = list(dict.fromkeys(files))
        if len(files) > _MAX_OVERVIEW_FILES:
            files = files[:_MAX_OVERVIEW_FILES]

        merged_entry_points: Dict[str, Dict[str, Any]] = {}
        for path in entries[0].get("entry_points", []) if entries else []:
            normalized = str(path).replace("\\", "/").strip()
            if normalized:
                merged_entry_points[normalized] = {"file_path": normalized}

        for row in detail_rows or []:
            path = str(row.get("file_path") or row.get("path") or "").replace("\\", "/").strip()
            if not path:
                continue
            item = dict(merged_entry_points.get(path) or {"file_path": path})
            for key in ("name", "kind", "purpose", "feature_domain", "code_snippet"):
                value = row.get(key)
                if value:
                    item[key] = value
            merged_entry_points[path] = item

        entry_paths = sorted(merged_entry_points.keys())
        entry_details = [merged_entry_points[path] for path in entry_paths]

        record["core_components"] = core
        record["entry_points"] = entry_paths
        record["entry_point_details"] = entry_details
        record["files"] = files
        record["files_omitted_count"] = max(
            0,
            int(record.get("file_count") or 0) - len(files),
        )
        return json.dumps(record, indent=2, default=str)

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
        q = kg_queries.file_details(include_code)
        rows = await ctx.execute(q, {"repo_id": repo_id, "file_path": file_path})

        if not rows:
            return json.dumps({"note": f"File '{file_path}' not found in KG."})

        record = rows[0]
        if include_code and record.get("code_snippet"):
            snippet = str(record["code_snippet"])
            if len(snippet) > 2000:
                record["code_snippet"] = snippet[:2000] + " ...(truncated)"
        return json.dumps(record, indent=2, default=str)

    return [
        cypher_query,
        semantic_search,
        get_cluster_summaries,
        explore_node_neighbourhood,
        get_repository_overview,
        get_file_details,
    ]


def create_common_kg_tools(
    kg_client: Optional[Any] = None,
    embed_model: Optional[Any] = None,
    vector_index_name: str = "kg_node_embeddings",
) -> List:
    ctx = KGContext(kg_client, embed_model, vector_index_name)
    return build_common_kg_tools(ctx)

# ---------------------------------------------------------------------------
# Cross-repo topology fetch
# ---------------------------------------------------------------------------

async def fetch_cross_repo_topology(
    tool_map: dict,
    repo_id: str,
    *,
    _invoke=None,          # injectable for testing
) -> dict:
    """
    Fetch a compact cross-repo topology summary using EXTERNAL_REPO_CALL edges.

    Returns:
        {
            "outbound": [{"remote_repo_id", "call_type", "sample_endpoints", "remote_summaries"}, ...],
            "inbound":  [{"remote_repo_id", "call_type", "sample_endpoints", "remote_summaries"}, ...],
        }
    Returns {"outbound": [], "inbound": []} on any failure (non-fatal).
    """
    import json as _json
    from app.agents.utils import safe_json_loads

    _fn = _invoke or invoke_tool

    if "cypher_query" not in tool_map:
        logger.debug("fetch_cross_repo_topology: cypher_query tool not available, skipping")
        return {"outbound": [], "inbound": []}

    try:
        query = kg_queries.cross_repo_calls()
        params = _json.dumps({"repo_id": repo_id})
        raw = await _fn(tool_map, "cypher_query", {"query": query.strip(), "params": params})

        rows = safe_json_loads(raw)
        if not isinstance(rows, list):
            return {"outbound": [], "inbound": []}

        outbound, inbound = [], []
        for row in rows:
            if not isinstance(row, dict):
                continue
            entry = {
                "remote_repo_id":  str(row.get("remote_repo_id") or ""),
                "call_type":       str(row.get("call_type") or "UNKNOWN"),
                "sample_endpoints": row.get("sample_endpoints") or [],
                "remote_summaries": row.get("remote_summaries") or [],
            }
            if not entry["remote_repo_id"]:
                continue
            if row.get("direction") == "outbound":
                outbound.append(entry)
            elif row.get("direction") == "inbound":
                inbound.append(entry)

        logger.info(
            "fetch_cross_repo_topology [%s]: %d outbound, %d inbound connections",
            repo_id, len(outbound), len(inbound),
        )
        return {"outbound": outbound, "inbound": inbound}

    except Exception as exc:
        logger.warning("fetch_cross_repo_topology: failed for %s — %s", repo_id, exc)
        return {"outbound": [], "inbound": []}
