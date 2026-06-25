"""Agentic tools for UML Diagram generation — dual-channel KG retrieval.

All tools are proper LangChain ``@tool`` decorated async functions that can
be bound to an LLM via ``llm.bind_tools(tools)``.  They close over a shared
``KGContext`` that holds the Neo4j client and an embedding model.

Public API
----------
``create_diagram_tools(kg_client, embed_model)``
    Factory that returns ``List[BaseTool]`` ready for ``bind_tools``.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool

from app.agents.DocSynthesizer.graph_tools import KGContext, build_common_kg_tools

logger = logging.getLogger(__name__)
from app.agents.DocSynthesizer.tool_utils import pivot_rows, truncate_rows
from app.infrastructure.knowledge_graph import queries as kg_queries
from .checker import check_mermaid_syntax

_MAX_RESULT_ROWS = 60


def create_diagram_tools(
    kg_client: Optional[Any] = None,
    embed_model: Optional[Any] = None,
    vector_index_name: str = "kg_node_embeddings",
) -> List:
    """Create LangChain tools for the UML diagram agent.

    Returns the shared KG retrieval tools plus UML-specific helper stubs.
    Replace the stub bodies with real Cypher queries when ready.
    """

    ctx = KGContext(kg_client, embed_model, vector_index_name)
    tools = build_common_kg_tools(ctx)

    def _resolve_repo_id(explicit: str) -> str:
        if explicit:
            return explicit
        if ctx.kg_client is not None:
            return str(getattr(ctx.kg_client, "repo_id", "") or "")
        return ""

    @tool
    async def get_class_relationships(
        repo_id: str,
        class_name: str = "",
        depth: int = 2,
    ) -> str:
        """Retrieve class inheritance and dependency edges for UML class diagrams.

        Returns CLASS and INTERFACE nodes together with their structural
        (INHERITS/IMPLEMENTS) and usage (USES) relationships.

        Args:
            repo_id: Repository ID, name, or URI.
            class_name: Optional scope hint to filter the results by class name.
            depth: How many indirect USES hops to chase (1 = direct method calls only, max 3).
        """
        depth = max(1, min(depth, 3))
        q = kg_queries.class_relationships(depth)
        rows = await ctx.execute(q, {"repo_id": repo_id})
        
        if class_name and class_name.lower() not in ("whole repository", "whole repo", "all", ""):
            target = class_name.lower()
            filtered_rows = []
            for row in rows:
                row_name = str(row.get("name", "")).lower()
                row_uri = str(row.get("uri", "")).lower()
                # Check if the class itself matches
                if target in row_name or target in row_uri:
                    filtered_rows.append(row)
                    continue
                
                # Check if any dependency matches
                deps = row.get("dependencies") or []
                if isinstance(deps, list):
                    if any(target in str(d.get("target_name", "")).lower() or target in str(d.get("target_uri", "")).lower() for d in deps if isinstance(d, dict)):
                        filtered_rows.append(row)
                        continue
                        
                # Check if any hierarchy matches
                hierarchy = row.get("hierarchy") or []
                if isinstance(hierarchy, list):
                    if any(target in str(h.get("target_name", "")).lower() or target in str(h.get("target_uri", "")).lower() for h in hierarchy if isinstance(h, dict)):
                        filtered_rows.append(row)
                        continue
                        
            rows = filtered_rows

        # Each row already contains nested hierarchy/dependencies lists per class;
        # no further pivoting needed.
        return truncate_rows(rows, text_limit=500)

    @tool
    async def get_call_chain(
        node_uri: str = "",
        repo_id: str = "",
        function_name: str = "",
        direction: str = "outbound",
        depth: int = 3,
        limit: int = 40,
    ) -> str:
        """Explore function/method call chains for sequence diagram generation.

        Traverses USES edges between FUNCTION and ENDPOINT nodes reachable from
        the given starting node and returns the direct edges among them.  Each
        result row includes the owning CLASS or FILE of both caller and callee
        so they can be used as Mermaid ``participant`` labels.

        Accepts either:
        - ``node_uri`` directly, or
        - ``repo_id`` + ``function_name`` and resolves the function URI first.

        Args:
            node_uri:  URI of the entry-point FUNCTION or ENDPOINT.
            repo_id: Repository ID when resolving URI from function name.
            function_name: Scope/function hint used to resolve URI.
            direction: Traversal direction — ``"outbound"`` (default, functions
                       called by node), ``"inbound"`` (callers of node), or
                       ``"both"``.
            depth:     Max USES hops from the starting node (default 3, max 3).
            limit:     Max direct edges returned (default 40, max 80).
        """

        depth = max(1, min(depth, 3))
        limit = max(1, min(limit, 80))

        if direction == "out":
            direction = "outbound"
        elif direction == "in":
            direction = "inbound"

        if direction not in {"outbound", "inbound", "both"}:
            direction = "outbound"

        repo_id = _resolve_repo_id(repo_id)
        if not repo_id:
            return json.dumps({
                "note": "repo_id is required for call-chain retrieval.",
                "node_uri": node_uri,
                "function_name": function_name,
            })

        if not node_uri and repo_id and function_name:
            resolved = await ctx.execute(
                kg_queries.resolve_function_uri(),
                {"repo_id": repo_id, "function_name": function_name},
            )
            if resolved:
                node_uri = str(resolved[0].get("uri") or "")

        if not node_uri:
            return json.dumps({
                "note": "No function URI resolved for call-chain retrieval.",
                "repo_id": repo_id,
                "function_name": function_name,
            })

        q = kg_queries.call_chain(direction, depth)

        rows = await ctx.execute(q, {"node_uri": node_uri, "limit": limit, "repo_id": repo_id})
        # Group rows by caller identity so each caller entry lists its callees.
        rows = pivot_rows(rows, ["from_func", "from_class", "from_file"], "callees")
        return truncate_rows(rows, text_limit=500)

    @tool
    async def get_architecture_components(
        repo_id: str,
        limit: int = 100,
    ) -> str:
        """Retrieve high-level architectural components and their inter-connections for architecture/component diagrams.

        Finds MODULE, SERVICE, PACKAGE, and FILE nodes ranked by connectivity
        (degree of IMPORTS/USES/DEPENDS edges) and returns each component
        together with its outgoing dependency edges.  Ideal for generating
        architecture overview or component diagrams.

        Args:
            repo_id: Repository ID, name, or URI to scope the search.
            limit: Maximum number of top components to return (max 60).
        """

        limit = min(limit, _MAX_RESULT_ROWS)

        q = kg_queries.architecture_components()

        rows = await ctx.execute(q, {"repo_id": repo_id, "limit": limit})
        # Compact edges: [{k:"MODULE", n:"numpy", rel:"USES"}] → ["USES→numpy(M)"]
        for row in rows:
            raw_edges = row.get("edges")
            if isinstance(raw_edges, list):
                _KIND_ABBR = {"MODULE": "M", "FILE": "F"}
                row["edges"] = [
                    f"{e.get('rel', '?')}→{e.get('n', '?')}({_KIND_ABBR.get(e.get('k', ''), e.get('k', '?'))})"
                    for e in raw_edges
                    if isinstance(e, dict)
                ]
        return truncate_rows(rows, text_limit=500)

    @tool
    async def get_node_code_snippets(
        node_uris: List[str],
        repo_id: str = "",
    ) -> str:
        """Fetch code snippets for an arbitrary list of KG node URIs.

        Works for any node kind (CLASS, FUNCTION, ENDPOINT, FILE).  Useful
        during gap-fill when the collected context lacks detail needed for
        accurate diagram generation.

        Obtain URIs from previous tool results — the ``uri`` / ``target_uri``
        columns returned by ``get_class_relationships`` or ``get_call_chain``
        contain valid values.  Keep ``node_uris`` to ≤ 10 entries to avoid
        inflating the context window.

        Args:
            node_uris: List of KGNode URIs to fetch (globally unique identifiers).
            repo_id: Repository ID to scope results. Defaults to the active KG repo.
        """
        repo_id = _resolve_repo_id(repo_id)
        if not repo_id:
            return json.dumps({"note": "repo_id is required for code snippet retrieval."})
        q = kg_queries.node_code_snippets()
        rows = await ctx.execute(q, {"node_uris": node_uris, "repo_id": repo_id})
        # text_limit=None: return full code_snippet values without additional clipping.
        return truncate_rows(rows, text_limit=None)

    @tool
    async def get_function_logic(
        node_uri: str,
        repo_id: str = "",
    ) -> str:
        """Fetch all enclosed FUNCTION implementations for a given FILE or CLASS URI.
        
        Since FILE and CLASS nodes only contain structural outlines (signatures and attributes),
        use this tool when you need to see the actual execution logic (e.g., inside methods for Sequence Diagrams).
        
        Args:
            node_uri: The URI of the FILE or CLASS node.
            repo_id: Repository ID to scope results. Defaults to the active KG repo.
        """
        repo_id = _resolve_repo_id(repo_id)
        if not repo_id:
            return json.dumps({"note": "repo_id is required for function logic retrieval."})
        q = kg_queries.get_function_implementations()
        rows = await ctx.execute(q, {"uri": node_uri, "repo_id": repo_id})
        return truncate_rows(rows, text_limit=None)
    
    @tool
    def validate_mermaid(code: str, diagram_type: Optional[str] = None) -> str:
        """Validate Mermaid diagram syntax using the mmdc checker.
        Returns 'VALID' or an error string with the exact problem.
        Always call this after writing a diagram. Fix any errors and call again.
        Only stop iterating when you receive 'VALID'.
        """
        ok, err = check_mermaid_syntax(code, diagram_type)
        if ok:
            logger.info("validate_mermaid: diagram_type=%s, result=VALID", diagram_type)
        else:
            logger.warning("validate_mermaid: diagram_type=%s, result=ERROR: %s", diagram_type, err[:200] if err else "unknown error")
        return "VALID" if ok else err

    return tools + [
        get_class_relationships,
        get_call_chain,
        get_architecture_components,
        get_node_code_snippets,
        get_function_logic,
        validate_mermaid,
    ]
