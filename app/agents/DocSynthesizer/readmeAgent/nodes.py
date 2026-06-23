"""Node functions for the README generation workflow.

Workflow graph:
    agentic_retrieval → verify_context
        ↑(loop back once if not sufficient)↓
    plan_sections ← ← ← ← ← ← ← ← ← ← ← ← ← 
        ↓
    generate_sections → grounded_validation → END

Key design choices
~~~~~~~~~~~~~~~~~~
- agentic_retrieval uses a *structured two-phase* approach:
  1. Phase 1 — deterministic bulk retrieval (0 LLM calls): directly
     invokes ``get_repository_overview``, ``get_cluster_summaries``, and
     a small set of pre-defined Cypher queries to collect files, classes,
     interfaces, modules, and entry-point code snippets.
  2. Phase 2 — optional LLM gap-fill (≤2 LLM calls): the LLM sees
     a compact context summary and may issue up to 3 targeted follow-up
     tool calls if it spots gaps.

  Total LLM calls for retrieval: 0–2 (previously 51+).

- verify_context is purely deterministic (no LLM) — it checks
  whether the context set covers the minimum required categories
  and only triggers one more retrieval round if critical data is missing.

- generate_sections receives structured context + raw context chunks
  so the LLM can ground its output in real data.

- grounded_validation sees both the draft AND the context chunks.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List, Optional

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig

from .context_processing import (
    build_context_digest,
    context_chunks_to_repository_context,
    enrich_with_project_scope,
)
from ..context_utils import (
    extract_rows as _extract_rows,
    find_context_chunk as _find_context_chunk,
    merge_entry_point_details as _merge_entry_point_details,
    safe_json_loads as _safe_json_loads,
)
from app.infrastructure.knowledge_graph import queries as kg_queries
from ..tool_utils import invoke_tool, build_tool_map
from .prompts import (
    GAP_FILL_SYSTEM_PROMPT,
    build_full_readme_prompt,
    build_gap_fill_user_prompt,
    build_grounded_validation_prompt,
    build_system_prompt,
    build_update_readme_prompt,
    build_update_needed_prompt,
    build_project_readme_prompt,
    build_patch_project_readme_prompt,
)
from .state import (
    ALL_AVAILABLE_SECTIONS,
    ContextChunk,
    KG_SCHEMA,
    KG_CONCEPTUAL_SCHEMA,
    ReadmeAgentState,
)
from .patch_utils import apply_readme_patch, sanitize_patch
from .tools import detect_badges
from app.agents.DocSynthesizer import memory_manager
from app.agents.DocSynthesizer import langmem_manager
from ..kg_optimization_utils import extract_node_metadata
from ...utils import safe_json_loads

logger = logging.getLogger(__name__)

# Phase-2 gap-fill: at most this many LLM rounds (each may produce
# multiple parallel tool calls).
_MAX_GAP_FILL_ROUNDS = 2
# Maximum retrieve→verify loops (the graph back-edge).
_MAX_REMEDIATION_ROUNDS = 2


def extract_edge_snapshot(topology: Dict[str, Any]) -> List[str]:
    """Serialize topology into a flat, deterministic list of edge strings for diffing."""
    snapshot = []
    edges = topology.get("cross_repo_topology", {})
    for out_e in edges.get("outbound", []):
        src = out_e.get("from", "unknown")
        tgt = out_e.get("target_repo", "unknown")
        ctype = out_e.get("call_type", "UNKNOWN")
        snapshot.append(f"{src}->{tgt}:{ctype}")
    for in_e in edges.get("inbound", []):
        src = in_e.get("source_repo", "unknown")
        tgt = in_e.get("to", "unknown")
        ctype = in_e.get("call_type", "UNKNOWN")
        snapshot.append(f"{src}->{tgt}:{ctype}")
    return sorted(list(set(snapshot)))

async def generate_project_readme_node(
    state: ReadmeAgentState, config: RunnableConfig
) -> Dict[str, Any]:
    llm = config["configurable"]["llm"]

    project_context = state.get("project_context", {})
    if not project_context:
        return {}

    # Extract all possible context into a string
    context_json = json.dumps(project_context, indent=2, sort_keys=True)

    messages = [
        SystemMessage(content=build_project_readme_prompt(json.dumps(KG_CONCEPTUAL_SCHEMA))),
        HumanMessage(content=f"Project Context:\n```json\n{context_json}\n```"),
    ]

    response = await llm.ainvoke(messages)
    project_readme = response.content

    new_snapshot = extract_edge_snapshot(project_context.get("topology", {}))

    return {
        "project_readme": project_readme,
        "topology_edge_snapshot": new_snapshot
    }

async def diff_and_patch_project_readme_node(
    state: ReadmeAgentState, config: RunnableConfig
) -> Dict[str, Any]:
    project_context = state.get("project_context", {})
    old_snapshot = set(state.get("topology_edge_snapshot", []))
    new_snapshot_list = extract_edge_snapshot(project_context.get("topology", {}))
    new_snapshot = set(new_snapshot_list)

    if old_snapshot == new_snapshot:
        logger.info("Topology diff is empty; skipping project README update.")
        return {"project_readme": state.get("project_readme") or ""}

    logger.info("Topology diff detected. Patching project README.")
    
    # Needs to patch using LLM logic
    llm = config["configurable"]["llm"]
    context_json = json.dumps(project_context, indent=2)

    patch_prompt = build_patch_project_readme_prompt()
    
    # We pass the previously stored project_readme here
    old_readme = state.get("project_readme", "") # Assuming the orchestrator gave us this
    
    messages = [
        SystemMessage(content=patch_prompt),
        HumanMessage(content=f"Original Project README:\n{old_readme}\n\nNew Project Topology:\n```json\n{context_json}\n```"),
    ]

    response = await llm.ainvoke(messages)
    patched_readme = response.content

    return {
        "project_readme": patched_readme,
        "topology_edge_snapshot": new_snapshot_list
    }

def _changed_file_paths_from_state(state: ReadmeAgentState) -> List[str]:
    paths: List[str] = []

    for file_item in state.get("files") or []:
        file_path = file_item.get("path")
        if file_path:
            paths.append(str(file_path))

    # Preserve order while de-duplicating.
    return list(dict.fromkeys(paths))


def _resolve_sections_for_planning(state: ReadmeAgentState) -> List[str]:
    """Return the section list to use before ``plan_sections_node`` runs."""
    planned = state.get("planned_sections")
    if planned:
        return list(planned)

    readme_config = state.get("config") or {}
    configured = readme_config.get("sections")
    if isinstance(configured, list) and configured:
        return list(configured)
    return list(ALL_AVAILABLE_SECTIONS)


def _parse_json_payload(text: str) -> Dict[str, Any]:
    cleaned = (text or "").strip()
    if "```" in cleaned:
        parts = cleaned.split("```")
        if len(parts) >= 2:
            cleaned = parts[1]
        cleaned = cleaned.replace("json", "", 1).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else {}
    except (json.JSONDecodeError, TypeError, ValueError) as exc:
        logger.debug("Failed to parse JSON in _safe_json_loads: %s", exc)
        return {}


def _overview_has_entry_point_details(chunks: List[ContextChunk]) -> bool:
    overview_chunk = _find_context_chunk(
        chunks,
        source="get_repository_overview",
        query="get_repository_overview(repo_id)",
    )
    if not overview_chunk:
        return False
    overview = _safe_json_loads(overview_chunk.get("data"))
    if not isinstance(overview, dict):
        return False
    return bool(overview.get("entry_point_details"))


def _merge_entry_points_into_overview(
    chunks: List[ContextChunk],
    entry_points_with_snippets_raw: Any,
) -> bool:
    """Merge path-only and snippet-rich entry-point sources into one deduped overview chunk."""
    overview_chunk = _find_context_chunk(
        chunks,
        source="get_repository_overview",
        query="get_repository_overview(repo_id)",
    )
    if not overview_chunk:
        return False

    overview = _safe_json_loads(overview_chunk.get("data"))
    if not isinstance(overview, dict):
        return False

    merged_paths, merged_details = _merge_entry_point_details(
        overview.get("entry_points") or [],
        _extract_rows(entry_points_with_snippets_raw),
    )
    overview["entry_points"] = merged_paths
    overview["entry_point_details"] = merged_details
    overview_chunk["data"] = json.dumps(overview, default=str)
    return True

# --------------------------------------------------------------------------- #
# Pre-defined Cypher queries executed in Phase 1 (deterministic).             #
# Each entry is (label, cypher).                                               #
# --------------------------------------------------------------------------- #

_BULK_QUERIES: List[tuple] = [
    ("classes_and_interfaces", kg_queries.classes_and_interfaces()),
    ("module_hierarchy", kg_queries.module_hierarchy()),
    ("entry_points_and_snippets", kg_queries.entry_points_and_snippets()),
    ("file_summaries", kg_queries.file_summaries()),
    ("api_endpoints_and_routes", kg_queries.api_endpoints_and_routes()),
]


async def agentic_retrieval_node(
    state: ReadmeAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Gather context from the KG using structured retrieval.

    **Phase 1 — deterministic bulk retrieval** (0 LLM calls):
      Directly invokes ``get_repository_overview``,
      ``get_cluster_summaries``, and pre-defined Cypher batch queries
      to collect the baseline context every README needs.

    **Phase 2 — optional LLM gap-fill** (≤2 LLM calls):
      The LLM receives a compact context summary and may issue up to
      3 targeted tool calls per round to fill gaps it detects.

    This brings total LLM calls for retrieval down to 0–2.
    """
    llm = config.get("configurable", {}).get("llm")
    tools: List = config.get("configurable", {}).get("tools", [])
    tool_map = build_tool_map(tools)

    repo_id = state["repository_id"]
    schema_info = KG_CONCEPTUAL_SCHEMA
    planned = _resolve_sections_for_planning(state)
    context_chunks: List[ContextChunk] = list(state.get("retrieved_context", []))
    new_messages: list = []
    readme_config = state.get("config", {})
    changed_files = _changed_file_paths_from_state(state)
    
    added_nodes = state.get("added_nodes") or []
    modified_nodes = state.get("modified_nodes") or []
    deleted_nodes = state.get("deleted_nodes") or []

    is_delta_update = bool(
        readme_config.get("mode") == "update" and changed_files
    )

    def _has_usable_preloaded_chunk(source: str, query: str) -> bool:
        chunk = _find_context_chunk(context_chunks, source=source, query=query)
        if chunk is None:
            return False
        raw_data = chunk.get("data")
        if raw_data is None:
            return False
        if isinstance(raw_data, str) and not raw_data.strip():
            return False
        if isinstance(raw_data, (list, dict, tuple, set)) and not raw_data:
            return False
        parsed_data = safe_json_loads(raw_data) if isinstance(raw_data, str) else raw_data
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

    # ------------------------------------------------------------------ #
    # Phase 1: deterministic bulk retrieval (no LLM)                      #
    # ------------------------------------------------------------------ #

    if "cypher_query" in tool_map:
        for label, cypher, *_ in _BULK_QUERIES:
            chunk_query = f"batch:{label}"

            if label == "entry_points_and_snippets" and _overview_has_entry_point_details(context_chunks):
                continue

            params_json = json.dumps({"repo_id": repo_id})
            raw = await invoke_tool(
                tool_map, "cypher_query",
                {"query": cypher.strip(), "params": params_json},
            )

            if label == "entry_points_and_snippets":
                if _merge_entry_points_into_overview(context_chunks, raw):
                    continue

            context_chunks.append(ContextChunk(
                name=label,
                source="relational",
                query=chunk_query,
                data=raw,
                relevant_sections=[],
            ))

    logger.info(
        "Phase 1 complete: %d context chunks for repo %s",
        len(context_chunks), repo_id,
    )

    # ------------------------------------------------------------------ #
    # Phase 1e: Cross-repo topology retrieval                             #
    # ------------------------------------------------------------------ #
    # Fetch cross-query topology directly using the tool.
    if "fetch_cross_repo_topology" in tool_map:
        raw_topology = await invoke_tool(tool_map, "fetch_cross_repo_topology", {"repo_id": repo_id})
        # Remove any existing cross-repo topology chunk to ensure fresh fetch
        context_chunks = [c for c in context_chunks if c.get("source") != "fetch_cross_repo_topology"]
        
        topology_dict = _safe_json_loads(raw_topology) if isinstance(raw_topology, str) else raw_topology
        # fetch_cross_repo_topology returns {"outbound": [...], "inbound": [...]} directly
        if topology_dict and isinstance(topology_dict, dict) and (topology_dict.get("outbound") or topology_dict.get("inbound")):
            context_chunks.append(ContextChunk(
                source="fetch_cross_repo_topology",
                query=f"fetch_cross_repo_topology({repo_id})",
                data=raw_topology,
                relevant_sections=["architecture", "project_structure", "project_overview"],
            ))

    # ------------------------------------------------------------------ #
    # Phase 2: optional LLM gap-fill (≤ _MAX_GAP_FILL_ROUNDS LLM calls)  #
    #                                                                    #
    # Wrapped in try/except — if the model doesn't support tool-calling  #
    # or the provider returns a bad response, we fall back gracefully    #
    # to the Phase-1 context which is already sufficient in most cases.  #
    # ------------------------------------------------------------------ #

    if llm is not None and tools:
        try:
            # Build a concise context digest for the LLM
            context_digest = build_context_digest(context_chunks)
            schema_str = (
                json.dumps(schema_info, indent=2, default=str)
                if schema_info else None
            )
            
            # Extract changed node metadata for smarter gap-fill in update mode
            changed_nodes_info = None
            if is_delta_update and (added_nodes or modified_nodes or deleted_nodes):
                all_changed_nodes = added_nodes + modified_nodes + deleted_nodes
                metadata = extract_node_metadata(all_changed_nodes)
                changed_nodes_info = (
                    f"Changed node kinds: {', '.join(sorted(metadata['kinds'])) if metadata['kinds'] else 'None'}\n"
                    f"Languages: {', '.join(sorted(metadata['languages'])) if metadata['languages'] else 'None'}\n"
                    f"Feature domains: {', '.join(sorted(metadata['feature_domains'])) if metadata['feature_domains'] else 'None'}\n"
                    f"Total changed files: {len(metadata['file_paths'])}"
                )

            llm_with_tools = llm.bind_tools(tools)

            gap_messages = [
                SystemMessage(content=GAP_FILL_SYSTEM_PROMPT),
                HumanMessage(content=build_gap_fill_user_prompt(
                    repo_id, planned, context_digest, schema_str, changed_nodes_info,
                )),
            ]

            for _round in range(_MAX_GAP_FILL_ROUNDS):
                response: AIMessage = await llm_with_tools.ainvoke(
                    gap_messages
                )
                gap_messages.append(response)

                resp_text = (response.content or "")
                logger.info(
                    "Gap-fill round %d: content_len=%d, tool_calls=%d, "
                    "preview=%.120s",
                    _round + 1,
                    len(resp_text),
                    len(response.tool_calls) if response.tool_calls else 0,
                    resp_text[:120],
                )

                if not response.tool_calls:
                    logger.info(
                        "Gap-fill LLM signalled done (round %d)",
                        _round + 1,
                    )
                    break

                # Execute tool calls (LLM may issue 1-3 in parallel)
                for tc in response.tool_calls:
                    result_str = await invoke_tool(
                        tool_map, tc["name"], tc["args"],
                    )
                    gap_messages.append(
                        ToolMessage(
                            content=result_str,
                            tool_call_id=tc.get("id", ""),
                        )
                    )
                    context_chunks.append(ContextChunk(
                        name=tc["name"],
                        source=(
                            "relational" if tc["name"] == "cypher_query"
                            else "semantic"
                            if tc["name"] == "semantic_search"
                            else tc["name"]
                        ),
                        query=(
                            f"{tc['name']}"
                            f"({json.dumps(tc['args'], default=str)[:200]})"
                        ),
                        data=result_str,
                        relevant_sections=[],
                    ))

            new_messages.extend(gap_messages)

        except Exception:
            logger.warning(
                "Phase 2 gap-fill failed — continuing with "
                "Phase 1 context only",
                exc_info=True,
            )

    logger.info("Retrieval complete: %d context chunks total", len(context_chunks))

    return {
        "messages": new_messages,
        "retrieved_context": context_chunks,
        "retrieval_rounds": (state.get("retrieval_rounds") or 0) + 1,
        "current_step": "verify_context",
    }


# ====================================================================== #
# 3.  Context Verification Node  (deterministic — no LLM)              #
# ====================================================================== #

# Minimum context categories we expect after Phase 1.
_REQUIRED_CONTEXT_SOURCES = {
    "get_repository_overview",
    "get_cluster_summaries",
    "relational",  # at least one batch Cypher result
}


async def verify_context_node(
    state: ReadmeAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Deterministic check that bulk retrieval produced usable data.

    No LLM call — just verifies that the required context categories
    are present and non-empty.  If critical data is missing and we
    haven't hit ``_MAX_REMEDIATION_ROUNDS``, the workflow loops back
    to ``agentic_retrieval`` for one more attempt.
    """
    context_chunks = state.get("retrieved_context", [])
    rounds = state.get("retrieval_rounds") or 0

    # Collect which source categories we have with non-error data
    present_sources: set = set()
    for e in context_chunks:
        data_str = str(e.get("data", ""))
        # Count as present only if it's not an error
        if '"error"' not in data_str[:200]:
            present_sources.add(e.get("source", ""))

    readme_config = state.get("config", {})
    is_delta_update = bool(
        readme_config.get("mode") == "update" and _changed_file_paths_from_state(state)
    )
    required_sources = {
        "get_repository_overview",
        "relational",
    } if is_delta_update else _REQUIRED_CONTEXT_SOURCES

    missing = required_sources - present_sources
    sufficient = len(missing) == 0 or rounds >= _MAX_REMEDIATION_ROUNDS

    if missing and not sufficient:
        logger.warning(
            "Context missing sources %s — scheduling remediation (round %d)",
            missing, rounds,
        )

    return {
        "context_sufficient": sufficient,
        "current_step": "plan_sections" if sufficient else "agentic_retrieval",
    }


# ====================================================================== #
# 4.  Plan Sections Node                                                 #
# ====================================================================== #

async def plan_sections_node(
    state: ReadmeAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Plan which sections to include based on config and context.

    Also builds the structured ``RepositoryContext`` from context chunks and
    detects badges.
    """
    readme_config = state["config"]
    context_chunks = state.get("retrieved_context", [])
    repo_id = state["repository_id"]

    # Build RepositoryContext from context chunks
    parsed_context = context_chunks_to_repository_context(context_chunks)
    existing_context = state.get("repository_context") or {}
    
    context = dict(parsed_context)
    for k, v in existing_context.items():
        if k not in context or not context[k]:
            context[k] = v
        elif isinstance(v, list) and isinstance(context[k], list):
            context[k] = list(dict.fromkeys(v + context[k]))

    # Badge detection
    badge_result = detect_badges(context, readme_config)
    context["detected_badges"] = badge_result.get("badges", [])
    if badge_result.get("guidance"):
        context["badge_guidance"] = badge_result["guidance"]

    # Project-scope enrichment: trigger when this repo IS the main repo in a project.
    # `is_main` is forwarded into repository_context by the orchestrator from
    # the DB `repositories.is_main` column (via `repository_context["is_main"]`).
    is_main_repo = bool(context.get("is_main", False))
    if is_main_repo:
        context = await enrich_with_project_scope(context, repo_id)

    # Section filtering
    configured_sections = readme_config.get("sections")
    if not isinstance(configured_sections, list) or not configured_sections:
        configured_sections = list(ALL_AVAILABLE_SECTIONS)
    planned = list(configured_sections)

    # Auto-filter only when the user did not explicitly choose sections
    # (runtime task payload or sections_user_specified flag).
    user_specified_sections = bool(readme_config.get("sections_user_specified"))

    if not user_specified_sections:
        # Auto-filtering only applies when using default ALL_AVAILABLE_SECTIONS
        if not context.get("has_cli") and "cli_reference" in planned:
            planned.remove("cli_reference")
        if "api" in planned:
            # CRITICAL: Require actual endpoint data from the KG.
            # has_api_confirmed is ONLY set when api_endpoints_and_routes query
            # returned real endpoint rows. The path-based has_api flag is just
            # a hint and should NOT be used for section inclusion decisions.
            # If cypher_query tool is unavailable, the api section is omitted
            # (safer than hallucinating endpoints based on filename alone).
            if not context.get("has_api_confirmed", False):
                planned.remove("api")
        if not context.get("has_tests") and "testing" in planned:
            planned.remove("testing")
        # Include project_overview only for main repo (formerly gated by `project_scope` config flag).
        if not is_main_repo and "project_overview" in planned:
            planned.remove("project_overview")

    valid_sections = [s for s in planned if s in ALL_AVAILABLE_SECTIONS]

    # Auto-inject "additional_documentation" section when markdown_references exist
    markdown_references = state.get("markdown_references") or []
    if markdown_references:
        # Filter out self-references (markdown files for this document)
        other_docs = [ref for ref in markdown_references if ref.get("file_path", "").lower() not in ("readme.md", "")]
        if other_docs:
            # Add additional_documentation before contributing and license sections
            if "additional_documentation" not in valid_sections:
                # Insert before "contributing" or "license", or at the end
                insert_idx = len(valid_sections)
                for sec in ["contributing", "license"]:
                    if sec in valid_sections:
                        insert_idx = valid_sections.index(sec)
                        break
                valid_sections.insert(insert_idx, "additional_documentation")
                logger.info(
                    "plan_sections: auto-injected 'additional_documentation' section for %d markdown file(s)",
                    len(other_docs)
                )

    return {
        "repository_context": context,
        "planned_sections": valid_sections,
        "current_step": "generate_sections",
    }


# ====================================================================== #
# 5.  Generate Sections Node                                             #
# ====================================================================== #

async def generate_sections_node(
    state: ReadmeAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Generate the full README in a single LLM call.

    All planned section instructions are bundled into one prompt together
    with the context retrieved from the KG.  This produces a cohesive
    document with natural cross-references between sections.
    """
    llm = config.get("configurable", {}).get("llm")
    readme_config = state["config"]
    context = state.get("repository_context", {})
    planned_sections = state.get("planned_sections", [])
    context_chunks = state.get("retrieved_context", [])
    existing_markdowns = state.get("existing_markdowns", {})
    changed_files = _changed_file_paths_from_state(state)
    markdown_outputs = state.get("markdown_outputs") or []
    diagram_placeholders = readme_config.get("diagram_placeholders") or []
    markdown_references = state.get("markdown_references") or []
    qa_feedback = state.get("qa_feedback")

    # ── Memory: load hierarchical memories (global + repo + user prefs) ────
    store = config.get("configurable", {}).get("store")
    repo_id_mem = state.get("repository_id", "")
    user_id = state.get("user_id")  # May be None if not provided

    # ── Memory: Read user preferences only (LangMem handles learning) ────
    user_prefs = []
    if user_id and store:
        user_prefs = await memory_manager.read_user_preferences(store, user_id)
    
    # ── Extract user_prompt from config (already scoped to README by process_user_prompt_node) ────
    scoped_user_prompt = readme_config.get("user_prompt", "")
    user_pref_ctx = memory_manager.build_user_preference_context(user_prefs)
    readme_memory_ctx = user_pref_ctx if user_pref_ctx else ""

    # ── LangMem: append consolidated procedural rules ───────────────────
    project_id = state.get("project_id") or repo_id_mem
    try:
        langmem_ctx = await langmem_manager.read_memories_for_agent(
            store=store,
            project_id=project_id,
            repo_id=repo_id_mem,
            agent_name="readme",
            doc_type="readme",
            language="markdown",
            user_id=user_id,
        )
        procedural_rules = (
            langmem_ctx.get("procedural_project", [])
            + langmem_ctx.get("procedural_global", [])
        )
        if procedural_rules:
            rules_text = "\n".join(
                f"- [{r.get('context', '')}] {r.get('instruction', r.get('rule', ''))}"
                for r in procedural_rules
                if isinstance(r, dict)
            )
            readme_memory_ctx = (readme_memory_ctx or "") + (
                f"\n\nLearned procedural rules (must follow):\n{rules_text}"
            )
            logger.info("ReadmeAgent: injected %d LangMem procedural rules", len(procedural_rules))
    except Exception as _lm_exc:
        logger.warning("ReadmeAgent: failed to retrieve LangMem procedural rules: %s", _lm_exc)

    async def _generate_content(
        local_config: Dict[str, Any],
        sections: List[str],
        existing_override: Optional[str],
        document_title: Optional[str],
        markdown_references: Optional[List[Dict[str, Any]]] = None,
        file_path: str = "readme.md",
    ) -> str:
        is_update = bool(existing_override and local_config.get("mode") == "update")

        if llm is None:
            parts = [
                f"## {s.replace('_', ' ').title()}\n\nContent for {s}."
                for s in sections
            ]
            return "\n\n".join(parts)

        base_system_prompt = build_system_prompt(local_config)
        if is_update:
            update_rules, user_prompt = build_update_readme_prompt(
                planned_sections=sections,
                config=local_config,
                context=context,
                existing_readme=existing_override,
                changed_files=changed_files,
                context_data=context_chunks,
                document_title=document_title,
                diagram_placeholders=diagram_placeholders,
                markdown_references=markdown_references,
                memory_context=readme_memory_ctx,
                modified_nodes_old=state.get("modified_nodes") or [],
                after_modification_nodes=state.get("after_modification_nodes", []),
                deleted_nodes=state.get("deleted_nodes") or [],
                added_nodes=state.get("added_nodes") or [],
                qa_feedback=qa_feedback,
                cross_repo_topology=state.get("cross_repo_topology"),
                user_prompt=scoped_user_prompt,
                file_path=file_path,
            )
            system_prompt = f"{base_system_prompt}\n\n{update_rules}"
            logger.info(
                "generate_sections: UPDATE mode (existing=%d chars, "
                "changed_files=%d)",
                len(existing_override or ""),
                len(changed_files) if changed_files else 0,
            )
        else:
            system_prompt = base_system_prompt
            user_prompt = build_full_readme_prompt(
                sections,
                local_config,
                context,
                context_data=context_chunks,
                document_title=document_title,
                diagram_placeholders=diagram_placeholders,
                markdown_references=markdown_references,
                memory_context=readme_memory_ctx,
                qa_feedback=qa_feedback,
                cross_repo_topology=state.get("cross_repo_topology"),
                user_prompt=scoped_user_prompt,
                file_path=file_path,
            )

        try:
            logger.info(
                "generate_sections: calling LLM (prompt_len=%d, sections=%s)",
                len(user_prompt), ", ".join(sections),
            )
            
            if is_update:
                from .schemas import ReadmePatch
                # Bind LLM to structured output for the patch
                structured_llm = llm.with_structured_output(ReadmePatch)
                patch = await structured_llm.ainvoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_prompt),
                ])

                if patch is None:
                    logger.warning(
                        "generate_sections: LLM returned None for ReadmePatch (likely a parsing error or text-only response). "
                        "Falling back to an empty patch to prevent crashes."
                    )
                    patch = ReadmePatch()

                # ── Sanitise the patch ─────────────────────────────────────────
                # The model sometimes puts internal section *keys* (e.g.
                # "title_description", "project_overview") into deleted_sections
                # instead of the actual Markdown heading text.  Those keys will
                # never match a real heading in patch_utils._normalize_header, so
                # they are harmless in isolation — BUT they indicate the model
                # misunderstood the instruction and the rest of the patch is also
                # likely wrong (e.g. it may have placed real headings there too).
                # We strip keys and warn.
                _key_pattern = set(ALL_AVAILABLE_SECTIONS)  # e.g. "title_description"
                _bad_deletions = [d for d in patch.deleted_sections if d.strip().lower().replace(" ", "_") in _key_pattern or "_" in d.strip()]
                if _bad_deletions:
                    logger.warning(
                        "generate_sections: Stripped %d section key(s) from deleted_sections "
                        "(model used internal keys instead of display titles): %s",
                        len(_bad_deletions), _bad_deletions,
                    )
                    patch.deleted_sections = [d for d in patch.deleted_sections if d not in _bad_deletions]

                # Deduplicate deletions (model sometimes lists same title twice)
                patch.deleted_sections = list(dict.fromkeys(patch.deleted_sections))

                # Phase 1: Deterministic post-generation guardrail
                patch = sanitize_patch(
                    patch=patch,
                    existing_readme=existing_override,
                    deleted_nodes=state.get("deleted_nodes") or []
                )

                logger.info(
                    "generate_sections: Received structured patch. Modifications=%d, Additions=%d, Deletions=%d",
                    len(patch.modified_sections), len(patch.added_sections), len(patch.deleted_sections)
                )

                # CRITICAL CHECK: Detect if LLM is regenerating instead of updating
                total_patch_ops = len(patch.modified_sections) + len(patch.added_sections) + len(patch.deleted_sections)
                if total_patch_ops == 0:
                    logger.warning(
                        "generate_sections: LLM returned EMPTY patch in update mode! "
                        "This means no changes were detected. Keeping existing content."
                    )
                    readme_content = existing_override
                elif len(patch.deleted_sections) > len(sections) * 0.5:
                    # If more than half of all planned sections are being deleted, the
                    # model almost certainly misunderstood the task (mass-deletion bug).
                    # Fall back to keeping the existing README to avoid data loss.
                    logger.error(
                        "generate_sections: MASS-DELETION GUARD triggered — LLM wants to delete "
                        "%d sections out of %d planned (%s). This indicates a model error. "
                        "Keeping existing README unchanged.",
                        len(patch.deleted_sections), len(sections), patch.deleted_sections,
                    )
                    readme_content = existing_override
                elif len(patch.modified_sections) > len(sections) * 0.8:
                    # If more than 80% of sections are marked as "modified", the LLM is likely regenerating
                    logger.warning(
                        "generate_sections: LLM marked %d/%d sections as modified (>80%%). "
                        "This suggests regeneration instead of incremental update! "
                        "Consider improving the update prompt or using a different model.",
                        len(patch.modified_sections), len(sections)
                    )
                    # Apply the patches anyway, but log the warning
                    readme_content = apply_readme_patch(existing_override, patch)
                else:
                    logger.info(
                        "generate_sections: Applying %d patch operations to existing README (%d chars)",
                        total_patch_ops, len(existing_override)
                    )
                    # Apply the patches to the existing readme
                    readme_content = apply_readme_patch(existing_override, patch)
            else:
                response = await llm.ainvoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_prompt),
                ])
                readme_content = (response.content or "").strip()
                
            logger.info(
                "generate_sections: attempt-1 returned %d chars, "
                "preview=%.200s",
                len(readme_content), readme_content[:200],
            )

            if len(readme_content) < 50:
                logger.warning(
                    "LLM returned near-empty README (%d chars) — retrying "
                    "with a shorter prompt (no context block).",
                    len(readme_content),
                )
                if is_update:
                    update_rules, user_prompt = build_update_readme_prompt(
                        planned_sections=sections,
                        config=local_config,
                        context=context,
                        existing_readme=existing_override,
                        changed_files=changed_files,
                        context_data=None, # drop heavy context on retry
                        document_title=document_title,
                        diagram_placeholders=diagram_placeholders,
                        memory_context=readme_memory_ctx,
                        modified_nodes_old=state.get("modified_nodes") or [],
                        after_modification_nodes=state.get("after_modification_nodes", []),
                        deleted_nodes=state.get("deleted_nodes") or [],
                        added_nodes=state.get("added_nodes") or [],
                        qa_feedback=qa_feedback,
                        cross_repo_topology=state.get("cross_repo_topology"),
                        user_prompt=scoped_user_prompt,
                        file_path=file_path,
                    )
                    system_prompt = f"{base_system_prompt}\n\n{update_rules}"
                else:
                    system_prompt = base_system_prompt
                    user_prompt = build_full_readme_prompt(
                        sections,
                        local_config,
                        context,
                        context_data=None,  # Omit KG context
                        document_title=document_title,
                        diagram_placeholders=diagram_placeholders,
                        memory_context=readme_memory_ctx,
                        qa_feedback=qa_feedback,
                        cross_repo_topology=state.get("cross_repo_topology"),
                        user_prompt=scoped_user_prompt,
                        file_path=file_path,
                    )
                response2 = await llm.ainvoke([
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=user_prompt),
                ])
                readme_content = (response2.content or "").strip()
                logger.info(
                    "generate_sections: attempt-2 (no context) returned "
                    "%d chars, preview=%.200s",
                    len(readme_content), readme_content[:200],
                )

            if len(readme_content) < 50:
                logger.warning(
                    "Still near-empty after attempt-2 (%d chars) — trying "
                    "last-resort minimal prompt.",
                    len(readme_content),
                )
                repo_name = context.get("name", "Unknown")
                langs = ", ".join(context.get("main_languages", [])) or "Unknown"
                pm = context.get("package_manager", "unknown")
                desc = context.get("description") or "A software project"
                sections_csv = ", ".join(
                    s.replace("_", " ").title() for s in sections
                )
                minimal_prompt = (
                    f"Generate a README.md for a project called "
                    f"\"{repo_name}\".\n"
                    f"Description: {desc}\n"
                    f"Languages: {langs}\n"
                    f"Package manager: {pm}\n\n"
                    f"Include these sections: {sections_csv}.\n"
                    f"Output ONLY valid Markdown."
                )
                response3 = await llm.ainvoke([
                    HumanMessage(content=minimal_prompt),
                ])
                readme_content = (response3.content or "").strip()
                logger.info(
                    "generate_sections: attempt-3 (minimal) returned "
                    "%d chars, preview=%.200s",
                    len(readme_content), readme_content[:200],
                )
        except Exception as e:
            logger.exception("README generation failed")
            parts = [
                f"## {s.replace('_', ' ').title()}\n\nError generating README: {e}"
                for s in sections
            ]
            readme_content = "\n\n".join(parts)

        logger.info(
            "generate_sections: final output %d chars", len(readme_content),
        )
        return readme_content

    main_content = await _generate_content(
        readme_config,
        list(planned_sections),
        existing_markdowns.get("README.md", ""),
        None,
        markdown_references=markdown_references,
        file_path="readme.md",
    )

    outputs = []
    if markdown_outputs:
        for idx, output_cfg in enumerate(markdown_outputs):
            local_config = dict(readme_config)
            if output_cfg.get("tone") is not None:
                local_config["tone"] = output_cfg["tone"]
            if output_cfg.get("include_badges") is not None:
                local_config["include_badges"] = output_cfg["include_badges"]

            sections = output_cfg.get("sections")
            if sections is None:
                sections = list(planned_sections)
            include_folder_structure = output_cfg.get("include_folder_structure")
            if include_folder_structure is False and "project_structure" in sections:
                sections = [s for s in sections if s != "project_structure"]

            file_path = str(output_cfg.get("file_path", ""))
            existing_file = existing_markdowns.get(file_path, "")
            # Filter references to exclude the current file
            relevant_refs = [ref for ref in markdown_references if ref.get("file_path") != file_path]

            content = await _generate_content(
                local_config,
                sections,
                existing_file,
                output_cfg.get("title"),
                markdown_references=relevant_refs,
                file_path=file_path,
            )
            outputs.append({
                "file_path": file_path,
                "content": content,
                "title": output_cfg.get("title"),
                "image_path": output_cfg.get("image_path"),
            })

    return {
        "readme_content": main_content,
        "readme_outputs": outputs,
        "current_step": "grounded_validation",
    }


# ====================================================================== #
# 6.  Grounded Validation Node                                           #
# ====================================================================== #

async def grounded_validation_node(
    state: ReadmeAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Validate and improve all generated markdown files with context grounding."""
    llm = config.get("configurable", {}).get("llm")
    readme_config = state["config"]
    context_chunks = state.get("retrieved_context", [])
    existing_markdowns = state.get("existing_markdowns") or {}
    is_update = bool(existing_markdowns and readme_config.get("mode") == "update")

    if llm is None:
        return {
            "readme_content": state.get("readme_content", ""),
            "readme_outputs": state.get("readme_outputs", []),
            "current_step": "complete",
        }

    async def _validate_document(
        draft: str,
        existing_content: str,
        file_path: str,
        sections: List[str],
        markdown_references: List[Dict[str, Any]],
    ) -> tuple[str, Dict[str, Any]]:
        if not draft:
            return draft, {}
            
        validation_prompt = build_grounded_validation_prompt(
            readme_config,
            context_chunks,
            planned_sections=sections,
            markdown_references=markdown_references,
        )
        
        metadata: Dict[str, Any] = {}
        try:
            response = await asyncio.wait_for(
                llm.ainvoke([
                    SystemMessage(content=validation_prompt),
                    HumanMessage(content=f"Review and improve this markdown document ({file_path}):\n\n{draft}"),
                ]),
                timeout=60.0  # 60 second timeout for validation
            )
            validated = (response.content or "").strip()

            if len(validated) < 50:
                logger.warning(
                    "grounded_validation: LLM returned near-empty response for %s "
                    "(%d chars) — keeping original draft. Draft length: %d chars",
                    file_path, len(validated), len(draft),
                )
                validated = draft
            else:
                logger.info(
                    "grounded_validation: LLM validated %s, returned %d chars.",
                    file_path, len(validated),
                )
        except asyncio.TimeoutError:
            logger.warning(
                "grounded_validation: LLM timeout for %s after 60s — keeping original draft",
                file_path
            )
            validated = draft
        except Exception:
            logger.exception("Validation failed for %s — keeping original draft", file_path)
            validated = draft

        if is_update and existing_content:
            try:
                import difflib
                diff_lines = list(difflib.unified_diff(
                    existing_content.splitlines(keepends=True),
                    validated.splitlines(keepends=True),
                    fromfile=f"existing_{file_path}",
                    tofile=f"proposed_{file_path}",
                    n=3
                ))
                readme_diff = "".join(diff_lines)
                if not readme_diff:
                    metadata["update_skipped"] = True
                    metadata["update_skip_reason"] = "No changes detected in diff."
                    validated = existing_content
                else:
                    decision_prompt = build_update_needed_prompt(readme_diff)
                    decision_resp = await llm.ainvoke([
                        HumanMessage(content=decision_prompt),
                    ])
                    decision = _parse_json_payload(decision_resp.content)
                    if decision.get("should_update") is False:
                        metadata["update_skipped"] = True
                        metadata["update_skip_reason"] = decision.get("reason")
                        validated = existing_content
            except Exception:
                logger.exception("Update-needed check failed for %s — proceeding with update", file_path)
                
        return validated, metadata

    # 1. Validate main README
    main_draft = state.get("readme_content", "")
    main_existing = existing_markdowns.get("README.md", "")
    markdown_references=state.get("markdown_references", [])
    val_main, main_metadata = await _validate_document(main_draft, main_existing, "README.md", state.get("planned_sections") or [], markdown_references)

    # 2. Validate custom outputs
    readme_outputs = list(state.get("readme_outputs") or [])
    val_outputs = []
    
    markdown_outputs = state.get("markdown_outputs", [])
    for out in readme_outputs:
        file_path = out.get("file_path", "")
        draft = out.get("content", "")
        existing_content = existing_markdowns.get(file_path, "")
        def _get_secitons(file_path):
            for cfg in markdown_outputs:
                if cfg.get("file_path") == file_path:
                    return cfg.get("sections", state.get("planned_sections", []))
            return state.get("planned_sections", [])
        val_content, _ = await _validate_document(draft, existing_content, file_path, _get_secitons(file_path), markdown_references)
        
        new_out = dict(out)
        new_out["content"] = val_content
        val_outputs.append(new_out)

    # Memory recording for main readme
    store = config.get("configurable", {}).get("store")
    repo_id_mem = state.get("repository_id", "")
    project_id = state.get("project_id") or repo_id_mem
    
    if val_main and len(val_main) >= 50:
        await langmem_manager.record_episodic_memory(
            store=store,
            project_id=project_id,
            repo_id=repo_id_mem,
            content=f"[README success] Generated complete README ({len(val_main)} chars). "
                   f"Tone: {readme_config.get('tone', 'N/A')}, "
                   f"Audience: {readme_config.get('audience', 'N/A')}, "
                   f"Verbosity: {readme_config.get('verbosity', 'N/A')}. "
                   f"Preview: {val_main[:200]}...",
            metadata={
                "agent": "readme",
                "event": "success",
                "tone": str(readme_config.get("tone", "")),
                "audience": str(readme_config.get("audience", "")),
                "verbosity": str(readme_config.get("verbosity", "")),
                "length": len(val_main),
            },
        )
    elif len(val_main) < 50:
        await langmem_manager.record_episodic_memory(
            store=store,
            project_id=project_id,
            repo_id=repo_id_mem,
            content=f"[README failure] LLM returned near-empty README ({len(val_main)} chars). "
                   f"Output: {val_main[:100]}",
            metadata={
                "agent": "readme",
                "event": "failure",
                "failure_reason": "near_empty_output",
                "length": len(val_main),
            },
        )

    return {
        "readme_content": val_main,
        "readme_outputs": val_outputs,
        "metadata": main_metadata,
        "current_step": "complete",
    }