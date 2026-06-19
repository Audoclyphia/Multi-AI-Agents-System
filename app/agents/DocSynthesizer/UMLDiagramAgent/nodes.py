"""Node functions for the UML generation main graph.

Workflow graph:
    shared_bulk_retrieval → fan_out_node → diagram_lane (×N) → END

``shared_bulk_retrieval_node`` — deterministic, 0 LLM calls.
``fan_out_node``               — routing fn; returns List[Send] to fork
                                 one lane per diagram spec.
Per-diagram pipeline nodes live in generators/nodes.py and are wired
into the compiled lane subgraph in generators/lane_graph.py.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Dict, List, Set

from langgraph.types import Send
from langchain_core.runnables import RunnableConfig

from app.infrastructure.knowledge_graph import queries as kg_queries
from ..state import ContextChunk
from ..context_utils import find_context_chunk
from ..tool_utils import invoke_tool, build_tool_map
from ..kg_optimization_utils import extract_node_metadata, has_sufficient_file_metadata
from .state import (
    UMLDiagramAgentState,
    SpecificDiagramState,
    KGNodeChange,
    KGChangeSet,
    DiagramType,
)
from .generators import STRATEGY_REGISTRY
from .tracer import PipelineTracer
from ...utils import safe_json_loads, to_list

logger = logging.getLogger(__name__)


def _get_tracer(config: RunnableConfig) -> PipelineTracer | None:
    """Extract optional tracer from LangGraph config."""
    return config.get("configurable", {}).get("tracer")

# ======================================================================
# 1.  Shared Bulk Retrieval  (deterministic — 0 LLM calls)
# ======================================================================

async def shared_bulk_retrieval_node(
    state: UMLDiagramAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Cheap, deterministic retrieval shared by all diagram generators.

    Collects:
    - Repository overview  (name, langs, deps, entry points)
    - Cluster summaries    (feature domains)
    - Changed-files context (when in update mode)

    Total LLM calls: 0.  Total Cypher queries: 2-3.
    """
    tools: List = config.get("configurable", {}).get("tools", [])
    tool_map = build_tool_map(tools)
    repo_id = state["repository_id"]
    tracer = _get_tracer(config)

    context_chunks: List[ContextChunk] = list(state.get("retrieved_context") or [])
    repository_context: Dict[str, Any] = dict(state.get("repository_context") or {})

    def _has_usable_preloaded_chunk(*, source: str, query: str) -> bool:
        chunk = find_context_chunk(context_chunks, source=source, query=query)
        if chunk is None:
            return False

        raw_data = chunk.get("data")
        if raw_data is None:
            return False
        if isinstance(raw_data, str) and not raw_data.strip():
            return False
        if isinstance(raw_data, (list, dict, tuple, set)) and not raw_data:
            return False

        parsed_data = safe_json_loads(raw_data)
        if isinstance(parsed_data, dict):
            if (
                bool(parsed_data.get("error"))
                or bool(parsed_data.get("errors"))
                or parsed_data.get("status") == "error"
            ):
                return False
        return True

    has_overview = _has_usable_preloaded_chunk(
        source="get_repository_overview",
        query="get_repository_overview(repo_id)",
    )
    has_clusters = _has_usable_preloaded_chunk(
        source="get_cluster_summaries",
        query="get_cluster_summaries(repo_id)",
    )
    has_changed_detail = _has_usable_preloaded_chunk(
        source="relational",
        query="batch:changed_files_detail",
    )

    if tracer:
        tracer.record("shared_retrieval", "info", "Starting shared bulk retrieval",
                       data={"repo_id": repo_id, "tools_available": list(tool_map.keys())})

    # 1. Repository overview
    if not has_overview and "get_repository_overview" in tool_map:
        if tracer:
            tracer.tool_call("shared_retrieval", "get_repository_overview", {"repo_id": repo_id})
        raw = await invoke_tool(tool_map, "get_repository_overview", {"repo_id": repo_id})
        if tracer:
            tracer.tool_result("shared_retrieval", "get_repository_overview", raw)
        context_chunks.append(ContextChunk(
            source="get_repository_overview",
            query="get_repository_overview(repo_id)",
            data=raw,
            relevant_sections=[],
        ))
        overview = safe_json_loads(raw)
        if isinstance(overview, dict):
            repository_context.update({
                "name": overview.get("name") or repository_context.get("name") or repo_id,
                "files": to_list(overview.get("files")),
                "main_languages": to_list(overview.get("languages")),
                "dependencies": to_list(
                    overview.get("dependencies") or overview.get("deps")
                ),
                "entry_points": to_list(overview.get("entry_points")),
                "core_components": to_list(overview.get("core_components")),
            })

    # 2. Cluster summaries
    if not has_clusters and "get_cluster_summaries" in tool_map:
        if tracer:
            tracer.tool_call("shared_retrieval", "get_cluster_summaries", {"repo_id": repo_id})
        raw = await invoke_tool(tool_map, "get_cluster_summaries", {"repo_id": repo_id})
        if tracer:
            tracer.tool_result("shared_retrieval", "get_cluster_summaries", raw)
        context_chunks.append(ContextChunk(
            source="get_cluster_summaries",
            query="get_cluster_summaries(repo_id)",
            data=raw,
            relevant_sections=[],
        ))
        clusters = safe_json_loads(raw)
        if isinstance(clusters, list):
            key_features = [
                c.get("feature_domain") or c.get("purpose")
                for c in clusters
                if isinstance(c, dict) and (c.get("feature_domain") or c.get("purpose"))
            ]
            if key_features:
                repository_context["key_features"] = key_features[:25]

    # 3. Update mode: fetch details about changed files
    changed_files = [
        n.get("file_path")
        for n in (state.get("added_nodes") or []) + (state.get("modified_nodes") or []) + (state.get("deleted_nodes") or [])
        if n.get("file_path")
    ]
    if not changed_files:
        changed_files = [
            f.get("path")
            for f in (state.get("files") or [])
            if f.get("path")
        ]
    
    # Query skipping: check if modified_nodes/deleted_nodes already have sufficient metadata
    if changed_files and not has_changed_detail and "cypher_query" in tool_map:
        existing_nodes = (state.get("added_nodes") or []) + (state.get("modified_nodes") or []) + (state.get("deleted_nodes") or [])
        if existing_nodes:
            available_metadata = extract_node_metadata(existing_nodes)
            if has_sufficient_file_metadata(changed_files, available_metadata, threshold=0.7):
                logger.info(
                    "UMLDiagramAgent: skipping changed_files_detail query - metadata available in state (%d files)",
                    len(changed_files)
                )
                has_changed_detail = True  # Mark as "already have it" to skip the query
                # Simulate the context chunk so downstream strategies find the "detail" they expect
                simulated_rows = changed_files
                context_chunks.append(ContextChunk(
                    source="relational",
                    query="batch:changed_files_detail",
                    data=json.dumps(simulated_rows, default=str),
                    relevant_sections=[],
                ))
    
    if changed_files and not has_changed_detail and "cypher_query" in tool_map:
        changed_cypher = kg_queries.changed_files_detail()
        params_json = json.dumps({"repo_id": repo_id, "file_paths": changed_files})
        if tracer:
            tracer.tool_call("shared_retrieval", "cypher_query",
                             {"query": changed_cypher.strip()[:200], "params": params_json, "_label": "changed_files_detail"})
        raw = await invoke_tool(
            tool_map, "cypher_query",
            {"query": changed_cypher.strip(), "params": params_json},
        )
        if tracer:
            tracer.tool_result("shared_retrieval", "cypher_query:changed_files_detail", raw)
        context_chunks.append(ContextChunk(
            source="relational",
            query="batch:changed_files_detail",
            data=raw,
            relevant_sections=[],
        ))

    # 4. Service components (for service-oriented architectures)
    if "cypher_query" in tool_map:
        service_cypher = kg_queries.service_components()
        params_json = json.dumps({"repo_id": repo_id})
        if tracer:
            tracer.tool_call("shared_retrieval", "cypher_query",
                             {"query": service_cypher.strip()[:200], "params": params_json, "_label": "service_components"})
        raw = await invoke_tool(
            tool_map, "cypher_query",
            {"query": service_cypher.strip(), "params": params_json},
        )
        if tracer:
            tracer.tool_result("shared_retrieval", "cypher_query:service_components", raw)
        context_chunks.append(ContextChunk(
            source="service_components",
            query="service_components(repo_id)",
            data=raw,
            relevant_sections=[],
        ))

    logger.info(
        "Shared bulk retrieval: %d context chunks for repo %s",
        len(context_chunks), repo_id,
    )

    if tracer:
        tracer.record("shared_retrieval", "info",
                       f"Shared retrieval complete: {len(context_chunks)} chunks",
                       data={"chunk_count": len(context_chunks),
                             "chunk_sources": [c.get("source", "?") for c in context_chunks]})

    return {
        "retrieved_context": context_chunks,
        "repository_context": repository_context,
        "retrieval_rounds": (state.get("retrieval_rounds") or 0) + 1,
        "current_step": "fan_out",
    }


# ======================================================================
# 2.  Triage  (delta update — 0 LLM calls)
# ======================================================================

async def triage_node(
    state: UMLDiagramAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Classify which diagrams need regeneration in update mode.

    In full-generate mode (no ``changed_node_uris``), returns ``{}``
    immediately and the workflow proceeds unchanged.

    In delta-update mode:
    1. Resolves ``changed_node_uris`` → KG node kinds via ``nodes_by_uris()``.
    2. Asks each diagram strategy whether those kinds affect it.
    3. Marks unaffected diagrams in ``diagrams_to_skip`` and pre-fills
       ``diagram_content`` with their existing content so the reducer
       carries them forward without re-running the lane.
    """
    added_nodes: List[Dict[str, Any]] = [n for n in (state.get("added_nodes") or [])]
    modified_nodes: List[Dict[str, Any]] = [n for n in (state.get("modified_nodes") or [])]
    deleted_nodes: List[Dict[str, Any]] = [n for n in (state.get("deleted_nodes") or [])]
    changed_node_uris: List[str] = [
        str(node.get("uri"))
        for node in added_nodes + modified_nodes + deleted_nodes
        if node.get("uri")
    ]
    if not state.get("update_mode") or not changed_node_uris:
        return {}

    repo_id = state.get("repository_id") or ""

    tools: List = config.get("configurable", {}).get("tools", [])
    tool_map = build_tool_map(tools)

    if "cypher_query" not in tool_map:
        logger.warning("triage_node: cypher_query tool not available — skipping triage")
        return {}

    # 1. Resolve URIs → node kinds
    cypher = kg_queries.nodes_by_uris()
    params_json = json.dumps({"uris": changed_node_uris, "repo_id": repo_id})
    raw = await invoke_tool(tool_map, "cypher_query", {"query": cypher.strip(), "params": params_json})

    node_records = safe_json_loads(raw)
    if not isinstance(node_records, list):
        logger.warning("triage_node: unexpected nodes_by_uris result: %r", raw)
        return {}

    deleted_uris = {str(node.get("uri")) for node in deleted_nodes if node.get("uri")}
    modified_uris = {str(node.get("uri")) for node in modified_nodes if node.get("uri")}
    changes: List[KGNodeChange] = []
    for row in node_records:
        if not isinstance(row, dict):
            continue
        uri = str(row.get("uri", ""))
        if uri in deleted_uris:
            change_type = "deleted"
        elif uri in modified_uris:
            change_type = "modified"
        else:
            change_type = "added"

        changes.append(
            KGNodeChange(
                uri=uri,
                kind=row.get("kind", ""),
                name=row.get("name", ""),
                file_path=row.get("file_path", ""),
                change_type=change_type,
            )
        )
    changed_kinds: Set[str] = {c["kind"] for c in changes if c.get("kind")}

    kg_changeset: KGChangeSet = KGChangeSet(
        changes=changes,
        changed_kinds=list(changed_kinds),
    )

    # 2. Classify each configured diagram
    config_map = (state.get("config") or {}).get("diagrams", {})
    existing: Dict[str, str] = state.get("existing_diagram_content") or {}
    diagrams_to_skip: Dict[str, str] = {}
    pre_filled_content: Dict[str, str] = {}

    for key, spec in config_map.items():
        dtype = spec.get("type")
        if isinstance(dtype, str):
            try:
                dtype = DiagramType(dtype)
            except ValueError:
                continue
        strategy = STRATEGY_REGISTRY.get(dtype)
        if strategy is None:
            continue
        if not strategy.is_affected_by_changes(kg_changeset, spec):
            reason = (
                f"No changes to relevant node kinds or scope "
                f"(changed: {sorted(changed_kinds)})"
            )
            diagrams_to_skip[key] = reason
            if key in existing:
                pre_filled_content[key] = existing[key]

    logger.info(
        "triage_node: %d/%d diagram(s) skipped (unaffected), %d to regenerate",
        len(diagrams_to_skip), len(config_map),
        len(config_map) - len(diagrams_to_skip),
    )

    return {
        "kg_changeset": kg_changeset,
        "diagrams_to_skip": diagrams_to_skip,
        "diagram_content": pre_filled_content,
    }


# ======================================================================
# 3.  Fan-out  (deterministic — 0 LLM calls)
# ======================================================================

def fan_out_node(state: UMLDiagramAgentState) -> List[Send]:
    """Routing function: fork one lane per diagram spec via Send().

    Used as the conditional routing function from ``triage`` to
    ``diagram_lane``.  Each returned Send dispatches a fresh
    SpecificDiagramState into the compiled lane subgraph.

    Diagrams marked in ``diagrams_to_skip`` (by ``triage_node``) are
    omitted — their existing content was already written into
    ``diagram_content`` by the triage node.

    Small-repo pruning: when the repository contains fewer than
    ``_SMALL_REPO_FILE_THRESHOLD`` files the agent skips diagram types that
    are unlikely to yield useful output for tiny codebases (e.g. a sequence
    diagram for a repo with only 2 files will be nearly empty).
    """
    import os as _os

    # ── Small-repo threshold (overridable via env) ────────────────────
    try:
        _SMALL_REPO_FILE_THRESHOLD = int(_os.getenv("UML_SMALL_REPO_THRESHOLD", "5"))
    except ValueError:
        _SMALL_REPO_FILE_THRESHOLD = 5

    # Diagram types that add little value for very small repos
    _SMALL_REPO_SKIP_TYPES: set = {DiagramType.SEQUENCE}

    config_map = (state.get("config") or {}).get("diagrams", {})
    shared_context: List[ContextChunk] = list(state.get("retrieved_context") or [])
    repository_context: Dict[str, Any] = dict(state.get("repository_context") or {})
    update_mode: bool = state.get("update_mode", False)
    existing: Dict[str, str] = state.get("existing_diagram_content") or {}
    repo_id: str = state.get("repository_id", "")
    diagrams_to_skip: Dict[str, str] = state.get("diagrams_to_skip") or {}
    kg_changeset = state.get("kg_changeset")
    changed_uris: List[str] = [
        str(node.get("uri"))
        for node in (state.get("added_nodes") or []) + (state.get("modified_nodes") or []) + (state.get("deleted_nodes") or [])
        if node.get("uri")
    ]

    # Determine retrieval mode for all lanes in this run
    delta_mode: bool = update_mode and bool(kg_changeset)
    change_type: str = "delta_update" if delta_mode else "full_generate"

    if not config_map:
        logger.warning("fan_out_node: no diagrams configured — nothing to generate")
        return []

    # ── Small-repo detection ──────────────────────────────────────────
    repo_files: List[str] = list(repository_context.get("files") or [])
    is_small_repo = 0 < len(repo_files) < _SMALL_REPO_FILE_THRESHOLD
    small_repo_pruned: List[str] = []

    sends = []
    skipped = 0
    for key, spec in config_map.items():
        if key in diagrams_to_skip:
            skipped += 1
            continue

        # Small-repo pruning: skip diagram types that would be nearly empty
        if is_small_repo:
            dtype_raw = spec.get("type", "")
            dtype_enum = (
                dtype_raw if isinstance(dtype_raw, DiagramType)
                else DiagramType(dtype_raw) if dtype_raw else None
            )
            if dtype_enum in _SMALL_REPO_SKIP_TYPES:
                small_repo_pruned.append(key)
                logger.info(
                    "fan_out_node: skipping '%s' (%s) — repo has only %d file(s) "
                    "(threshold: %d). Too small for meaningful %s diagram.",
                    key, dtype_enum.value if dtype_enum else "?",
                    len(repo_files), _SMALL_REPO_FILE_THRESHOLD,
                    dtype_enum.value if dtype_enum else "?",
                )
                skipped += 1
                continue

        sends.append(Send("diagram_lane", SpecificDiagramState(
            repository_id=repo_id,
            # project_id=state.get("project_id") or repo_id,
            user_id=state.get("user_id"),
            diagram_key=key,
            spec=spec,
            repository_context=repository_context,
            cross_repo_topology=state.get("cross_repo_topology") or {},
            update_mode=update_mode,
            existing_content=existing.get(key, ""),
            full_context=list(shared_context),
            diagram_content="",
            render_fix_attempts=0,
            render_error=None,
            render_error_history=[],
            result_key="",
            result_content="",
            result_error=None,
            change_type=change_type,
            changed_uris=changed_uris if delta_mode else [],
            qa_feedback=state.get("qa_feedback"),
        )))

    if small_repo_pruned:
        logger.info(
            "fan_out_node: pruned %d diagram(s) for small repo (%d files): %s",
            len(small_repo_pruned), len(repo_files), small_repo_pruned,
        )

    logger.info(
        "fan_out_node: dispatching %d diagram lane(s), skipped %d (unaffected or pruned)",
        len(sends), skipped,
    )
    return sends
