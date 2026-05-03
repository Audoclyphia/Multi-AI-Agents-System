from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, List, Optional

from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig

from ...state import ContextChunk, KG_SCHEMA
from ...tool_utils import invoke_tool, build_tool_map, build_context_digest
from app.infrastructure.knowledge_graph import queries as kg_queries
from ..generators import STRATEGY_REGISTRY, get_prompt_builder
from ..generators.mermaid import MermaidGenerator
from ..prompts import (
    build_gap_fill_user_prompt,
    GAP_FILL_SYSTEM_PROMPT,
)
from ..state import (
    DiagramType,
    DiagramSpec,
    SpecificDiagramState,
)
from ....utils import safe_json_loads
from app.agents.DocSynthesizer.memory_manager import (
    read_memories_hierarchical,
    write_memories_hierarchical,
    build_hierarchical_memory_context,
)
logger = logging.getLogger(__name__)

# ── Constants ─────────────────────────────────────────────────────────
_MAX_GAP_FILL_ROUNDS = 1          # per sub-generator (kept tight)


def _load_render_fix_retry_limit() -> int:
    raw = os.getenv("UML_RENDER_FIX_RETRIES", "3").strip()
    try:
        value = int(raw)
    except ValueError:
        logger.warning(
            "Invalid UML_RENDER_FIX_RETRIES=%r; falling back to default=3",
            raw,
        )
        return 3
    return max(0, min(value, 8))


_MAX_RENDER_FIX_RETRIES = _load_render_fix_retry_limit()
_MAX_RENDER_ERROR_CHARS = 1200


def _truncate_render_error(message: Any, max_chars: int = _MAX_RENDER_ERROR_CHARS) -> str:
    """Cap render-check error payload size to keep retry prompts bounded."""
    text = str(message or "").strip()
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3] + "..."


def _recent_render_error_history(history: List[str], max_entries: int = 3, max_chars: int = 3000) -> str:
    """Return compact recent render-error history for retry prompts."""
    recent = history[-max_entries:]
    text = "\n".join(recent)
    if len(text) <= max_chars:
        return text
    return text[: max_chars - 3] + "..."

# ── Helpers ─────────────────────────────────────────────────────────
def _should_keep_context_chunk(result: Any) -> bool:
    """Drop retrieval chunks that are explicit errors or empty payloads."""
    parsed = safe_json_loads(result)
    if isinstance(parsed, dict):
        if parsed.get("error"):
            return False
        if parsed.get("note") and str(parsed.get("note", "")).lower().startswith("no "):
            return False
    if isinstance(parsed, list) and len(parsed) == 0:
        return False
    if isinstance(result, str):
        lower = result.lower()
        if "no embedding model available" in lower:
            return False
        if lower.strip() in {"[]", "{}", ""}:
            return False
    return True

def _normalize_gap_fill_args(tool_name: str, args: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize LLM-emitted tool args to match tool signatures."""
    if not isinstance(args, dict):
        return {}
    normalized = dict(args)
    if tool_name == "cypher_query":
        params = normalized.get("params", "{}")
        if isinstance(params, dict):
            normalized["params"] = json.dumps(params)
        elif not isinstance(params, str):
            normalized["params"] = "{}"
    return normalized

async def _process_gap_fill_tool_calls(
    tool_calls: list,
    tool_map: dict,
    tracer: Any,
    diagram_key: str,
    gap_messages: list,
    context_chunks: list
) -> None:
    """Process LLM tool calls for gap-fill and append updates to messages/context."""
    for tc in tool_calls:
        normalized_args = _normalize_gap_fill_args(tc["name"], tc["args"])
        if tracer:
            tracer.tool_call("gap_fill", tc["name"], normalized_args,
                             diagram_key=diagram_key)
        result_str = await invoke_tool(tool_map, tc["name"], normalized_args)
        if tracer:
            tracer.tool_result("gap_fill", tc["name"], result_str,
                               diagram_key=diagram_key)
        gap_messages.append(ToolMessage(
            content=result_str,
            tool_call_id=tc.get("id", ""),
        ))
        if _should_keep_context_chunk(result_str):
            context_chunks.append(ContextChunk(
                source=(
                    "relational" if tc["name"] == "cypher_query"
                    else "semantic" if tc["name"] == "semantic_search"
                    else tc["name"]
                ),
                query=f"{tc['name']}({json.dumps(normalized_args, default=str)[:200]})",
                data=result_str,
                relevant_sections=[],
            ))

# ── Type specific nodes ────────────────────────────────────────────────
async def type_retrieval_node(
        state: SpecificDiagramState, 
        config: RunnableConfig      
) -> SpecificDiagramState:
    """Run type-specific deterministic retrieval + optional LLM gap-fill.

    Returns the full context list (shared + type-specific).
    """
    repo_id= state["repository_id"]
    spec = state["spec"]
    diagram_key= state["diagram_key"]
    diagram_type = spec["type"]
    tools: List = config.get("configurable", {}).get("tools", [])
    tool_map = build_tool_map(tools)
    llm = config.get("configurable", {}).get("llm")
    tracer = config.get("configurable", {}).get("tracer")
    
    if isinstance(diagram_type, str):
        diagram_type = DiagramType(diagram_type)

    context_chunks = list(state.get("full_context") or [])  # pre-loaded with shared context
    initial_len = len(context_chunks)

    # ── Delta update: retrieve only changed-node neighbourhood ────────
    change_type: str = state.get("change_type") or "full_generate"
    changed_uris: List[str] = list(state.get("changed_uris") or [])

    if change_type == "delta_update" and changed_uris and "cypher_query" in tool_map:
        delta_cypher = kg_queries.changed_node_neighborhood()
        params_json = json.dumps({"uris": changed_uris, "limit": 200})
        if tracer:
            tracer.tool_call(
                "type_retrieval", "cypher_query",
                {"query": delta_cypher.strip()[:200], "_label": "delta_neighborhood"},
                diagram_key=diagram_key,
            )
        raw = await invoke_tool(
            tool_map, "cypher_query",
            {"query": delta_cypher.strip(), "params": params_json},
        )
        if tracer:
            tracer.tool_result(
                "type_retrieval", "cypher_query:delta_neighborhood", raw,
                diagram_key=diagram_key,
            )
        if _should_keep_context_chunk(raw):
            context_chunks.append(ContextChunk(
                source="relational",
                query="delta:changed_node_neighborhood",
                data=raw,
                relevant_sections=[],
            ))
        logger.info(
            "type_retrieval_node [%s]: delta mode — neighbourhood retrieved for %d URI(s)",
            diagram_type.value, len(changed_uris),
        )
        return {"full_context": context_chunks}

    # ── Phase 1: deterministic type-specific queries ──────────────────
    strategy = STRATEGY_REGISTRY.get(diagram_type)
    if strategy:
        calls = strategy.get_retrieval_calls(repo_id, spec)
        for label, tool_name, args in calls:
            if tracer:
                tracer.tool_call("type_retrieval", tool_name,
                                 {**args, "_label": label},
                                 diagram_key=diagram_key)
            raw = await invoke_tool(tool_map, tool_name, args)
            if tracer:
                tracer.tool_result("type_retrieval", f"{tool_name}:{label}", raw,
                                   diagram_key=diagram_key)
            if _should_keep_context_chunk(raw):
                context_chunks.append(ContextChunk(
                    source="relational" if tool_name == "cypher_query" else tool_name,
                    query=f"type_specific:{label}",
                    data=raw,
                    relevant_sections=[],
                ))

    logger.info(
        "Type-specific retrieval [%s]: %d chunks (shared=%d, new=%d)",
        diagram_type.value,
        len(context_chunks),
        initial_len,
        len(context_chunks) - initial_len,
    )

    return {"full_context": context_chunks}


async def gap_fill_node(state: SpecificDiagramState, config: RunnableConfig) -> SpecificDiagramState:
    """Optional LLM gap-fill to augment type-specific context, followed by sufficiency check."""
    repo_id = state["repository_id"]
    spec = state["spec"]
    diagram_key = state["diagram_key"]
    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        dtype_value = diagram_type.value
    else:
        dtype_value = diagram_type
    tools: List = config.get("configurable", {}).get("tools", [])
    tool_map = build_tool_map(tools)
    llm = config.get("configurable", {}).get("llm")
    tracer = config.get("configurable", {}).get("tracer")
    context_chunks = list(state.get("full_context") or [])

    if llm is not None and tools:
        try:
            context_digest = build_context_digest(context_chunks)
            schema_str = json.dumps(KG_SCHEMA, indent=2, default=str)

            llm_with_tools = llm.bind_tools(tools)

            gap_system = GAP_FILL_SYSTEM_PROMPT
            gap_user = build_gap_fill_user_prompt(
                repo_id, spec, context_digest, schema_str,
            )

            gap_messages: list = [
                SystemMessage(content=gap_system),
                HumanMessage(content=gap_user),
            ]

            if tracer:
                tracer.llm_prompt(
                    "gap_fill",
                    [{"role": "system", "content": gap_system},
                     {"role": "user", "content": gap_user}],
                    diagram_key=diagram_key,
                    label="Gap-fill LLM prompt",
                )

            for _round in range(_MAX_GAP_FILL_ROUNDS):
                response: AIMessage = await llm_with_tools.ainvoke(gap_messages)
                gap_messages.append(response)

                if tracer:
                    tracer.llm_response(
                        "gap_fill",
                        response.content or "",
                        diagram_key=diagram_key,
                        label=f"Gap-fill LLM response (round {_round + 1})",
                        tool_calls=[{"name": tc["name"], "args": tc["args"]}
                                    for tc in (response.tool_calls or [])],
                    )

                if not response.tool_calls:
                    break

                await _process_gap_fill_tool_calls(
                    response.tool_calls, tool_map, tracer, diagram_key, gap_messages, context_chunks
                )

        except Exception:
            logger.warning(
                "Gap-fill failed for %s — continuing with deterministic context",
                dtype_value,
                exc_info=True,
            )
            if tracer:
                import traceback
                tracer.record("gap_fill", "error", f"Gap-fill FAILED for {dtype_value}",
                              diagram_key=diagram_key,
                              data={"error": traceback.format_exc()})

    # ── Context sufficiency check (always runs, independent of LLM availability) ──
    strategy = STRATEGY_REGISTRY.get(
        diagram_type if isinstance(diagram_type, DiagramType)
        else DiagramType(diagram_type)
    )
    if strategy:
        sufficient, reason = strategy.is_context_sufficient(context_chunks)
        if tracer:
            tracer.context_check(diagram_key, sufficient, reason)
        if not sufficient:
            logger.warning(
                "Insufficient context for %s diagram '%s': %s",
                dtype_value, diagram_key, reason,
            )
            return {"diagram_content": "", "result_error": f"Insufficient context: {reason}"}

    return {"full_context": context_chunks}


async def generate_node(state: SpecificDiagramState, config: RunnableConfig) -> SpecificDiagramState:
    spec = state["spec"]
    diagram_key = state["diagram_key"]
    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        dtype_value = diagram_type.value
    else:
        dtype_value = diagram_type
    llm = config.get("configurable", {}).get("llm")
    tracer = config.get("configurable", {}).get("tracer")
    full_context = state.get("full_context") or []
    strategy = STRATEGY_REGISTRY.get(
        diagram_type if isinstance(diagram_type, DiagramType)
        else DiagramType(diagram_type)
    )
    repository_context = state["repository_context"]
    update_mode = state.get("update_mode", False)
    existing_content = state["existing_content"]
    guidance = strategy.generation_guidance if strategy else ""

    # Resolve syntax-specific prompt builder from the diagram spec
    prompt_builder = get_prompt_builder(spec)
    system_prompt = prompt_builder.build_system_prompt(spec, guidance)

    # ── Memory: load past diagrams and render errors for this repo ───────
    store = config.get("configurable", {}).get("store")
    repo_id = state.get("repository_id", "")
    user_id = state.get("user_id")
    (global_good, global_bad), (repo_good, repo_bad), user_prefs = read_memories_hierarchical(
        store,
        "uml",
        repo_id,
        user_id,
        limit_global_good=1,
        limit_global_bad=2,
        limit_repo_good=2,
        limit_repo_bad=3,
    )

    # Prefer examples/errors for the same diagram type.
    def _same_type(mem: Dict[str, Any]) -> bool:
        mtype = mem.get("diagram_type")
        return (not mtype) or (str(mtype).lower() == str(dtype_value).lower())

    global_good = [m for m in global_good if _same_type(m)]
    global_bad = [m for m in global_bad if _same_type(m)]
    repo_good = [m for m in repo_good if _same_type(m)]
    repo_bad = [m for m in repo_bad if _same_type(m)]

    uml_memory_ctx = build_hierarchical_memory_context(
        global_good,
        global_bad,
        repo_good,
        repo_bad,
        user_prefs,
    )

    if update_mode and existing_content:
        user_prompt = prompt_builder.build_update_generation_prompt(
            spec=spec,
            repository_context=repository_context,
            context_data=full_context,
            existing_content=existing_content,
            memory_context=uml_memory_ctx,
        )
    else:
        user_prompt = prompt_builder.build_generation_prompt(
            spec=spec,
            repository_context=repository_context,
            context_data=full_context,
            memory_context=uml_memory_ctx,
        )

    try:
        if tracer:
            tracer.llm_prompt(
                "generation",
                [{"role": "system", "content": system_prompt},
                 {"role": "user", "content": user_prompt}],
                diagram_key=diagram_key,
                label=f"Generation LLM prompt for {diagram_key}",
            )
        response = await llm.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ])
        diagram_content = (response.content or "").strip()

        if tracer:
            tracer.llm_response(
                "generation", diagram_content,
                diagram_key=diagram_key,
                label=f"Generation LLM response for {diagram_key}",
            )

        if len(diagram_content) < 20:
            return {
                "diagram_content": "",
                "result_error": f"LLM returned near-empty diagram ({len(diagram_content)} chars)",
            }

    except Exception as e:
        logger.exception("Diagram generation failed for %s", diagram_key)
        return {"diagram_content": "", "result_error": str(e)}
    
    return {"diagram_content": diagram_content}


async def validate_node(state: SpecificDiagramState, config: RunnableConfig) -> SpecificDiagramState:
    spec = state["spec"]
    diagram_key = state["diagram_key"]
    llm = config.get("configurable", {}).get("llm")
    tracer = config.get("configurable", {}).get("tracer")
    full_context = state.get("full_context") or []
    diagram_content = state.get("diagram_content", "")

    prompt_builder = get_prompt_builder(spec)
    try:
        context_digest = build_context_digest(full_context)
        validation_prompt = prompt_builder.build_validation_prompt(
            spec=spec,
            diagram_content=diagram_content,
            context_data=[{"source": "digest", "data": context_digest}],
        )
        if tracer:
            tracer.llm_prompt(
                "validation",
                [{"role": "system", "content": validation_prompt},
                 {"role": "user", "content": "Review and correct the diagram."}],
                diagram_key=diagram_key,
                label=f"Validation LLM prompt for {diagram_key}",
            )
        val_response = await llm.ainvoke([
            SystemMessage(content=validation_prompt),
            HumanMessage(content="Review and correct the diagram."),
        ])
        validated = (val_response.content or "").strip()

        if tracer:
            tracer.llm_response(
                "validation", validated,
                diagram_key=diagram_key,
                label=f"Validation LLM response for {diagram_key}",
            )

        # Reject validation output that is suspiciously large — this is a
        # reliable signal that the LLM hallucinated (e.g. repeated class-
        # diagram member tokens) rather than returning a corrected diagram.
        _max_valid_size = max(len(diagram_content) * 3, 8_000)
        if len(validated) >= 20 and len(validated) <= _max_valid_size:
            diagram_content = validated
        elif len(validated) > _max_valid_size:
            logger.warning(
                "Validation output for %s is %d chars (> %d limit) — "
                "discarding and keeping original (%d chars)",
                diagram_key, len(validated), _max_valid_size, len(diagram_content),
            )

    except Exception:
        logger.warning(
            "Validation failed for %s — keeping original",
            diagram_key,
            exc_info=True,
        )
    
    return {"diagram_content": diagram_content}


# ELK layout frontmatter — prepended to every Mermaid diagram so the
# ELK layout engine is used instead of the default Dagre engine.  ELK
# produces adaptive, crossing-free layouts for complex graphs and is the
# recommended engine for architecture and class diagrams with many edges.
_MERMAID_ELK_FRONTMATTER = "---\nconfig:\n  layout: elk\n---\n"


async def sanitize_node(state: SpecificDiagramState, config: RunnableConfig) -> SpecificDiagramState:
    spec = state["spec"]
    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        dtype_value = diagram_type.value
    else:
        dtype_value = diagram_type
    pre_sanitize = state["diagram_content"]

    # Resolve syntax-specific prompt builder from the diagram spec
    prompt_builder = get_prompt_builder(spec)
    diagram_content = prompt_builder.sanitize(pre_sanitize, dtype_value)

    # Prepend ELK frontmatter to all Mermaid diagrams so the ELK layout
    # engine is used, which prevents edge crossings on complex graphs.
    # Only inject for Mermaid syntax (not PlantUML) and only once.
    if isinstance(prompt_builder, MermaidGenerator) and diagram_content and not diagram_content.startswith("---"):
        diagram_content = _MERMAID_ELK_FRONTMATTER + diagram_content

    diagram_key = state["diagram_key"]
    tracer = config.get("configurable", {}).get("tracer")
    if tracer:
        tracer.sanitization(diagram_key, pre_sanitize, diagram_content)

    return {"diagram_content": diagram_content}


async def render_check_node(state: SpecificDiagramState, config: RunnableConfig) -> SpecificDiagramState:
    # Run mmdc to verify the diagram actually renders.  On failure, set
    # render_error so the conditional edge routes to render_fix_node.
    # If mmdc is not installed this is a no-op.
    spec = state["spec"]
    diagram_key = state["diagram_key"]
    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        dtype_value = diagram_type.value
    else:
        dtype_value = diagram_type
    tracer = config.get("configurable", {}).get("tracer")
    diagram_content = state.get("diagram_content", "")
    attempt = state.get("render_fix_attempts", 0)
    render_error_history = list(state.get("render_error_history") or [])

    # Resolve syntax-specific prompt builder from the diagram spec
    prompt_builder = get_prompt_builder(spec)
    render_ok, render_err = await prompt_builder.check_syntax(diagram_content, dtype_value)
    render_err = _truncate_render_error(render_err)

    if render_ok:
        if tracer:
            tracer.record(
                "render_check", "info",
                f"Diagram '{diagram_key}' renders OK"
                + (f" after {attempt} fix attempt(s)" if attempt else ""),
                diagram_key=diagram_key,
            )
        return {
            "render_error": None,
            "render_error_history": render_error_history,
        }

    render_error_history.append(f"Attempt {attempt + 1}: {render_err}")

    logger.warning(
        "Render check FAILED for '%s' (check %d, fix_attempts=%d/%d): %s",
        diagram_key,
        attempt + 1,
        attempt,
        _MAX_RENDER_FIX_RETRIES,
        render_err,
    )
    if tracer:
        tracer.record(
            "render_check", "error",
            f"Render check failed for '{diagram_key}' (attempt {attempt + 1}): {render_err}",
            diagram_key=diagram_key,
            data={"render_error": render_err, "attempt": attempt + 1},
        )

    if attempt >= _MAX_RENDER_FIX_RETRIES:
        logger.error(
            "Diagram '%s' still fails to render after %d fix attempts — "
            "preserving last sanitized diagram content.",
            diagram_key, _MAX_RENDER_FIX_RETRIES,
        )
        # Clear render_error so routing stops retrying, keep the latest content,
        # and surface the failure as a warning in result_error.
        history_tail = " | ".join(render_error_history[-3:])
        return {
            "render_error": None,
            "diagram_content": diagram_content,
            "render_error_history": render_error_history,
            "result_error": (
                f"Render failed after {_MAX_RENDER_FIX_RETRIES} fix attempts: {render_err}. "
                f"Recent errors: {history_tail}. Keeping last sanitized diagram content."
            ),
        }

    return {
        "render_error": render_err,
        "render_error_history": render_error_history,
    }

def should_fix_render(state: SpecificDiagramState) -> str:
    """Routing function: 'fix' if mmdc reported an error, 'correct' otherwise."""
    render_error = state.get("render_error")
    if render_error:
        return "fix"
    return "correct"

async def render_fix_node(state: SpecificDiagramState, config: RunnableConfig) -> SpecificDiagramState:
    spec = state["spec"]
    diagram_key= state["diagram_key"]
    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        dtype_value = diagram_type.value
    else:
        dtype_value = diagram_type
    llm = config.get("configurable", {}).get("llm")
    tracer = config.get("configurable", {}).get("tracer")
    diagram_content = state["diagram_content"]
    render_err = state.get("render_error", "")
    render_error_history = list(state.get("render_error_history") or [])
    attempt = state.get("render_fix_attempts", 0)

    if render_error_history:
        recent_history = _recent_render_error_history(render_error_history)
        render_err = f"{render_err}\n\nPrevious render-check failures:\n{recent_history}"

    if llm is None:
        return {
            "render_fix_attempts": attempt + 1,
            "render_error_history": render_error_history,
        }
    
    # Resolve syntax-specific prompt builder from the diagram spec
    prompt_builder = get_prompt_builder(spec)
    fix_prompt = prompt_builder.build_render_fix_prompt(diagram_content, render_err, dtype_value)
    fixed = ""
    try:
        if tracer:
            tracer.llm_prompt(
                "render_fix",
                [{"role": "user", "content": fix_prompt}],
                diagram_key=diagram_key,
                label=f"Render-fix LLM prompt for {diagram_key} (attempt {attempt + 1})",
            )
        fix_response = await llm.ainvoke([HumanMessage(content=fix_prompt)])
        fixed = (fix_response.content or "").strip()
        if tracer:
            tracer.llm_response(
                "render_fix", fixed,
                diagram_key=diagram_key,
                label=f"Render-fix LLM response for {diagram_key} (attempt {attempt + 1})",
            )
        if len(fixed) < 20:
            render_error_history.append(
                f"Attempt {attempt + 1}: render-fix response too short ({len(fixed)} chars)"
            )
            return {
                "render_fix_attempts": attempt + 1,
                "render_error_history": render_error_history,
            }

        sanitized = prompt_builder.sanitize(fixed, dtype_value)
        if sanitized == diagram_content:
            render_error_history.append(
                f"Attempt {attempt + 1}: render-fix returned no effective change"
            )
        diagram_content = sanitized
    except Exception:
        logger.warning(
            "Render-fix LLM call failed for %s", diagram_key, exc_info=True
        )
        render_error_history.append(
            f"Attempt {attempt + 1}: render-fix LLM invocation failed"
        )
        return {
            "render_fix_attempts": attempt + 1,
            "render_error_history": render_error_history,
        }

    # ── Memory: store this render error + fix so future runs avoid it ───
    store = config.get("configurable", {}).get("store")
    repo_id = state.get("repository_id", "")
    write_memories_hierarchical(store, "uml", repo_id, [{
        "type": "render_fix",
        "diagram_type": dtype_value,
        "error": render_err[:300],
        "fix_applied": fixed[:300],
    }], scope="repo", user_id=state.get("user_id"))

    return {
        "diagram_content": diagram_content,
        "render_fix_attempts": attempt + 1,
        "render_error": None,
        "render_error_history": render_error_history,
    }

async def collect_result_node(state: SpecificDiagramState, config: RunnableConfig) -> SpecificDiagramState:
    """Terminal lane node: promote diagram_content/result_error to output keys.

    Writes ``result_key``, ``result_content``, and ``result_error`` so the
    parent graph's ``_merge_diagram_results`` reducer can collect each lane's
    output into ``UMLDiagramAgentState.diagram_content``.
    """
    diagram_key = state["diagram_key"]
    diagram_content = state.get("diagram_content", "")
    result_error = state.get("result_error") or ""

    if diagram_content:
        logger.info("Lane '%s' complete: %d chars", diagram_key, len(diagram_content))
        # ── Memory: store successful diagram as a structural hint ──────
        store = config.get("configurable", {}).get("store")
        repo_id = state.get("repository_id", "")
        spec = state.get("spec", {})
        raw_type = spec.get("type", "")
        dtype_val = raw_type.value if isinstance(raw_type, DiagramType) else str(raw_type).lower()
        write_memories_hierarchical(store, "uml", repo_id, [{
            "type": "good_diagram",
            "diagram_type": dtype_val,
            "scope": spec.get("scope", ""),
            "content_preview": diagram_content[:400],
        }], scope="repo", user_id=state.get("user_id"))
    else:
        logger.warning("Lane '%s' produced no content: %s", diagram_key, result_error or "unknown error")

    return {
        "result_key": diagram_key,
        "result_content": diagram_content,
        "result_error": result_error,
    }