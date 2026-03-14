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

import json
import logging
from typing import Any, Dict, List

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
from .prompts import (
    GAP_FILL_SYSTEM_PROMPT,
    build_full_readme_prompt,
    build_gap_fill_user_prompt,
    build_grounded_validation_prompt,
    build_system_prompt,
    build_update_readme_prompt,
)
from .state import (
    ALL_AVAILABLE_SECTIONS,
    ContextChunk,
    KG_SCHEMA,
    ReadmeAgentState,
)
from .tools import detect_badges

logger = logging.getLogger(__name__)

# Phase-2 gap-fill: at most this many LLM rounds (each may produce
# multiple parallel tool calls).
_MAX_GAP_FILL_ROUNDS = 2
# Maximum retrieve→verify loops (the graph back-edge).
_MAX_REMEDIATION_ROUNDS = 2

# --------------------------------------------------------------------------- #
# Pre-defined Cypher queries executed in Phase 1 (deterministic).             #
# Each entry is (label, cypher, params_factory).                              #
# --------------------------------------------------------------------------- #

_BULK_QUERIES: List[tuple] = [
    (
        "classes_and_interfaces",
        """
        MATCH (r:KGNode)-[:CONTAINS*1..3]->(n:KGNode)
        WHERE (r.uri = $repo_id OR r.name = $repo_id OR r.id = $repo_id)
          AND n.kind IN ['CLASS', 'INTERFACE']
        OPTIONAL MATCH (n)-[r2:INHERITS|IMPLEMENTS]->(parent:KGNode)
        RETURN n.name        AS name,
               n.kind        AS kind,
               n.file_path   AS file_path,
               n.summary_purpose        AS purpose,
               n.summary_feature_domain AS feature_domain,
               collect(DISTINCT {rel_kind: type(r2), target: parent.name}) AS hierarchy
        LIMIT 50
        """,
    ),
    (
        "module_hierarchy",
        """
        MATCH (r:KGNode {kind:'REPOSITORY'})-[:CONTAINS]->(m:KGNode {kind:'MODULE'})
        WHERE r.uri = $repo_id OR r.name = $repo_id OR r.id = $repo_id
        OPTIONAL MATCH (m)-[:CONTAINS]->(sub:KGNode {kind:'MODULE'})
        RETURN m.name AS module, collect(DISTINCT sub.name) AS submodules
        """,
    ),
    (
        "entry_points_and_snippets",
        """
        MATCH (r:KGNode)-[:CONTAINS*1..3]->(n:KGNode)
        WHERE (r.uri = $repo_id OR r.name = $repo_id OR r.id = $repo_id)
          AND n.kind IN ['CLASS', 'FILE']
          AND (n.name CONTAINS 'Main' OR n.name CONTAINS 'App'
               OR n.name CONTAINS 'main' OR n.name CONTAINS 'index'
               OR n.file_path CONTAINS 'main')
        RETURN n.name       AS name,
               n.kind       AS kind,
               n.file_path  AS file_path,
               n.code_snippet AS code_snippet,
               n.summary_purpose AS purpose
        LIMIT 8
        """,
    ),
    (
        "file_summaries",
        """
        MATCH (r:KGNode)-[:CONTAINS*1..2]->(f:KGNode {kind:'FILE'})
        WHERE (r.uri = $repo_id OR r.name = $repo_id OR r.id = $repo_id)
        RETURN f.file_path      AS file_path,
               f.language       AS language,
               f.summary_purpose AS purpose,
               f.summary_feature_domain AS feature_domain
        LIMIT 60
        """,
    ),
]


# ====================================================================== #
# Tool invocation helper                                                  #
# ====================================================================== #

async def _invoke_tool(tool_map: Dict, name: str, args: Dict) -> str:
    """Invoke a tool by name, returning JSON string or error."""
    t = tool_map.get(name)
    if t is None:
        return json.dumps({"error": f"Tool '{name}' not found"})
    try:
        result = await t.ainvoke(args)
        return result if isinstance(result, str) else json.dumps(result, default=str)
    except Exception as exc:
        logger.warning("Tool %s failed: %s", name, exc)
        return json.dumps({"error": str(exc)})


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
    tool_map = {getattr(t, "name", str(t)): t for t in tools}

    repo_id = state["repository_id"]
    schema_info = KG_SCHEMA
    planned = state.get("planned_sections") or list(ALL_AVAILABLE_SECTIONS)
    context_chunks: List[ContextChunk] = list(state.get("retrieved_context", []))
    messages: list = list(state.get("messages", []))

    # ------------------------------------------------------------------ #
    # Phase 1: deterministic bulk retrieval (no LLM)                      #
    # ------------------------------------------------------------------ #

    # 1a. Repository overview
    if "get_repository_overview" in tool_map:
        raw = await _invoke_tool(tool_map, "get_repository_overview", {"repo_id": repo_id})
        context_chunks.append(ContextChunk(
            source="get_repository_overview",
            query="get_repository_overview(repo_id)",
            data=raw,
            relevant_sections=["title_description", "project_structure",
                               "installation", "requirements"],
        ))

    # 1b. Cluster summaries
    if "get_cluster_summaries" in tool_map:
        raw = await _invoke_tool(tool_map, "get_cluster_summaries", {"repo_id": repo_id})
        context_chunks.append(ContextChunk(
            source="get_cluster_summaries",
            query="get_cluster_summaries(repo_id)",
            data=raw,
            relevant_sections=["title_description", "features", "architecture"],
        ))

    # 1c. Batch Cypher queries
    if "cypher_query" in tool_map:
        for label, cypher, *_ in _BULK_QUERIES:
            params_json = json.dumps({"repo_id": repo_id})
            raw = await _invoke_tool(
                tool_map, "cypher_query",
                {"query": cypher.strip(), "params": params_json},
            )
            context_chunks.append(ContextChunk(
                source="relational",
                query=f"batch:{label}",
                data=raw,
                relevant_sections=[],
            ))

    logger.info(
        "Phase 1 complete: %d context chunks for repo %s",
        len(context_chunks), repo_id,
    )

    # ------------------------------------------------------------------ #
    # Phase 1d: changed-files targeted retrieval (update mode only)       #
    # ------------------------------------------------------------------ #
    changed_files = state.get("changed_files")
    if changed_files and "cypher_query" in tool_map:
        # Fetch details for the specific files that changed
        file_paths_json = json.dumps(changed_files[:50])
        changed_cypher = (
            "MATCH (f:KGNode {kind: 'FILE'})\n"
            "WHERE f.file_path IN $file_paths\n"
            "OPTIONAL MATCH (f)-[:CONTAINS]->(child:KGNode)\n"
            "RETURN f.file_path      AS file_path,\n"
            "       f.language       AS language,\n"
            "       f.summary_purpose AS purpose,\n"
            "       f.summary_feature_domain AS feature_domain,\n"
            "       collect(DISTINCT {name: child.name, kind: child.kind, "
            "purpose: child.summary_purpose})[0..10] AS children"
        )
        raw = await _invoke_tool(
            tool_map, "cypher_query",
            {"query": changed_cypher, "params": json.dumps({"file_paths": changed_files[:50]})},
        )
        context_chunks.append(ContextChunk(
            source="relational",
            query="batch:changed_files_detail",
            data=raw,
            relevant_sections=[],
        ))
        logger.info(
            "Changed-files retrieval: %d files queried",
            len(changed_files),
        )

    # ------------------------------------------------------------------ #
    # Phase 2: optional LLM gap-fill (≤ _MAX_GAP_FILL_ROUNDS LLM calls)  #
    #                                                                     #
    # Wrapped in try/except — if the model doesn't support tool-calling   #
    # or the provider returns a bad response, we fall back gracefully     #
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

            llm_with_tools = llm.bind_tools(tools)

            gap_messages = [
                SystemMessage(content=GAP_FILL_SYSTEM_PROMPT),
                HumanMessage(content=build_gap_fill_user_prompt(
                    repo_id, planned, context_digest, schema_str,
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
                    result_str = await _invoke_tool(
                        tool_map, tc["name"], tc["args"],
                    )
                    gap_messages.append(
                        ToolMessage(
                            content=result_str,
                            tool_call_id=tc.get("id", ""),
                        )
                    )
                    context_chunks.append(ContextChunk(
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

            messages.extend(gap_messages)

        except Exception:
            logger.warning(
                "Phase 2 gap-fill failed — continuing with "
                "Phase 1 context only",
                exc_info=True,
            )

    logger.info("Retrieval complete: %d context chunks total", len(context_chunks))

    return {
        "messages": messages,
        "retrieved_context": context_chunks,
        "retrieval_rounds": state.get("retrieval_rounds", 0) + 1,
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
    rounds = state.get("retrieval_rounds", 0)

    # Collect which source categories we have with non-error data
    present_sources: set = set()
    for e in context_chunks:
        data_str = str(e.get("data", ""))
        # Count as present only if it's not an error
        if '"error"' not in data_str[:200]:
            present_sources.add(e.get("source", ""))

    missing = _REQUIRED_CONTEXT_SOURCES - present_sources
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
    context = context_chunks_to_repository_context(context_chunks)

    # Badge detection
    badge_result = detect_badges(context, readme_config)
    context["detected_badges"] = badge_result.get("badges", [])
    if badge_result.get("guidance"):
        context["badge_guidance"] = badge_result["guidance"]

    # Project-scope enrichment
    if readme_config.get("project_scope", False):
        context = await enrich_with_project_scope(context, repo_id)

    # Section filtering
    configured_sections = readme_config.get("sections") or list(ALL_AVAILABLE_SECTIONS)
    planned = list(configured_sections)

    if not context.get("has_cli") and "cli_reference" in planned:
        planned.remove("cli_reference")
    if not context.get("has_api") and "api" in planned:
        planned.remove("api")
    if not context.get("has_tests") and "testing" in planned:
        planned.remove("testing")
    if not readme_config.get("project_scope", False) and "project_overview" in planned:
        planned.remove("project_overview")

    valid_sections = [s for s in planned if s in ALL_AVAILABLE_SECTIONS]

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
    existing_readme = state.get("existing_readme")
    changed_files = state.get("changed_files")
    is_update = bool(existing_readme and readme_config.get("mode") == "update")

    if llm is None:
        parts = [
            f"## {s.replace('_', ' ').title()}\n\nContent for {s}."
            for s in planned_sections
        ]
        return {
            "readme_content": "\n\n".join(parts),
            "current_step": "grounded_validation",
        }

    system_prompt = build_system_prompt(readme_config)
    if is_update:
        user_prompt = build_update_readme_prompt(
            planned_sections, readme_config, context,
            existing_readme=existing_readme,
            changed_files=changed_files,
            context_data=context_chunks,
        )
        logger.info(
            "generate_sections: UPDATE mode (existing=%d chars, "
            "changed_files=%d)",
            len(existing_readme),
            len(changed_files) if changed_files else 0,
        )
    else:
        user_prompt = build_full_readme_prompt(
            planned_sections, readme_config, context, context_data=context_chunks
        )

    try:
        logger.info(
            "generate_sections: calling LLM (prompt_len=%d, sections=%s)",
            len(user_prompt), ", ".join(planned_sections),
        )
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

        # Guard against empty / tool-call-only responses from weaker
        # models: if the LLM produced <50 chars it almost certainly
        # didn't generate a real README.
        if len(readme_content) < 50:
            logger.warning(
                "LLM returned near-empty README (%d chars) — retrying "
                "with a shorter prompt (no context block).",
                len(readme_content),
            )
            # Retry without the (potentially huge) context block
            user_prompt = build_full_readme_prompt(
                planned_sections, readme_config, context, context_data=None,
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

        # Last resort: ultra-simple prompt that even the weakest
        # free-tier model should be able to answer.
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
                s.replace("_", " ").title() for s in planned_sections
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
            f"## {s.replace('_', ' ').title()}\n\nError: {e}"
            for s in planned_sections
        ]
        readme_content = "\n\n".join(parts)

    logger.info(
        "generate_sections: final output %d chars", len(readme_content),
    )
    return {
        "readme_content": readme_content,
        "current_step": "grounded_validation",
    }


# ====================================================================== #
# 6.  Grounded Validation Node                                           #
# ====================================================================== #

async def grounded_validation_node(
    state: ReadmeAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Validate and improve the README with context grounding.

    Unlike the old validation that only saw the draft, this node receives
    both the README *and* the retrieved context so it can verify claims.
    """
    llm = config.get("configurable", {}).get("llm")
    readme = state.get("readme_content", "")
    readme_config = state["config"]
    context_chunks = state.get("retrieved_context", [])

    logger.info(
        "grounded_validation: input readme %d chars", len(readme),
    )

    if llm is None or not readme:
        logger.info(
            "grounded_validation: skipping (llm=%s, readme_len=%d)",
            "None" if llm is None else "present", len(readme),
        )
        return {
            "readme_content": readme,
            "current_step": "complete",
        }

    validation_prompt = build_grounded_validation_prompt(readme_config, context_chunks)

    try:
        response = await llm.ainvoke([
            SystemMessage(content=validation_prompt),
            HumanMessage(content=f"Review and improve this README:\n\n{readme}"),
        ])
        validated = (response.content or "").strip()
        logger.info(
            "grounded_validation: LLM returned %d chars, "
            "preview=%.200s",
            len(validated), validated[:200],
        )

        # Guard: if the validation LLM returned near-empty content,
        # keep the original README instead of replacing it with nothing.
        if len(validated) < 50:
            logger.warning(
                "grounded_validation: LLM returned near-empty response "
                "(%d chars) — keeping original README (%d chars).",
                len(validated), len(readme),
            )
            validated = readme
    except Exception:
        logger.exception("Validation failed — keeping original")
        validated = readme

    logger.info(
        "grounded_validation: final output %d chars", len(validated),
    )
    return {
        "readme_content": validated,
        "current_step": "complete",
    }
