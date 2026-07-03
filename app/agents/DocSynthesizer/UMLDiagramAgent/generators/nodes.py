from __future__ import annotations

import json
import logging
import os
import re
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
from ..generators.base import (
    UML_MAX_CLASS_NAMESPACES,
    UML_MAX_CLASS_ENTITIES,
    UML_MAX_RENDER_FIX_RETRIES,
)
from ..generators.mermaid import MermaidGenerator
from ..prompts import (
    build_gap_fill_user_prompt,
    GAP_FILL_SYSTEM_PROMPT,
)
from ..checker import check_structural
from ..state import (
    DiagramType,
    DiagramSpec,
    SpecificDiagramState,
)
from ....utils import safe_json_loads
from app.agents.DocSynthesizer import memory_manager
from app.agents.DocSynthesizer import langmem_manager
logger = logging.getLogger(__name__)


_class_strategy = STRATEGY_REGISTRY.get(DiagramType.CLASS)
_class_syntax_rules = (
    _class_strategy.syntax_rules if _class_strategy else ""
)

# ── Constants ─────────────────────────────────────────────────────────

def _label_to_heading(label: str) -> str:
    """Convert an internal retrieval label to a human-readable section heading.

    E.g. ``"architecture_components"`` → ``"Architecture Components"``.
    Used when storing context chunks in ``type_retrieval_node`` so that all
    downstream prompt renderers show meaningful descriptions instead of raw
    internal identifiers.
    """
    return label.replace("_", " ").title()


def _load_gap_fill_rounds() -> int:
    raw = os.getenv("UML_GAP_FILL_ROUNDS", "1").strip()
    try:
        val = int(raw)
        return max(1, min(val, 3))
    except ValueError:
        return 1

_MAX_GAP_FILL_ROUNDS = _load_gap_fill_rounds()
_MAX_RENDER_ERROR_CHARS = 1200
_MAX_VALIDATE_ROUNDS = 4  # LLM gets max 4 turns to produce a valid diagram
_MAX_UPDATE_PRESERVATION_RETRIES = 2  # Max retries when update mode regenerates instead of updates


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
        params_json = json.dumps({"uris": changed_uris, "limit": 200, "repo_id": repo_id})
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
                query="Delta: Changed Node Neighbourhood",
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
                    query=_label_to_heading(label),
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
            return {"diagram_content": "", "result_error": f"Insufficient context: {reason}", "context_insufficient": True}

    return {"full_context": context_chunks}


def _extract_entities_and_edges(content: str):
    """Extract entities and edges from a Mermaid or PlantUML diagram."""
    entities = set()
    edges = set()
    
    if not content:
        return entities, edges

    # Clean comments and notes
    lines = []
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        # Skip notes or comments
        if line.startswith('%%') or line.startswith("'") or line.lower().startswith('note '):
            continue
        lines.append(line)
        
    # Regex to find explicit entity declarations:
    # 1. Keywords: class, interface, participant, actor, boundary, control, entity, database, collections, queue, state, usecase, node
    decl_regex = re.compile(
        r'\b(?:class|interface|participant|actor|boundary|control|entity|database|collections|queue|state|usecase|node)\s+([a-zA-Z0-9_-]+)',
        re.IGNORECASE
    )
    # 2. Mermaid flowchart shapes: A[Label], A(Label), A{Label}, etc.
    shape_regex = re.compile(r'\b([a-zA-Z0-9_-]+)\s*(?:\[[^\]]+\]|\([^)]+\)|\{[^}]+\}|>[^\]]+\])', re.IGNORECASE)
    
    # 3. Edges and relationship connections
    edge_regex = re.compile(
        r'\b([a-zA-Z0-9_-]+)\s*(?:-[a-zA-Z]*-+>|-[a-zA-Z]*-+|[-.=~]+(?:\|[^|]+\|)?[-.=~>]+)\s*([a-zA-Z0-9_-]+)\b',
        re.IGNORECASE
    )
    
    for line in lines:
        # Match declarations
        for match in decl_regex.finditer(line):
            entities.add(match.group(1).lower())
        # Match shapes
        for match in shape_regex.finditer(line):
            entities.add(match.group(1).lower())
        # Match edges
        for match in edge_regex.finditer(line):
            src, dst = match.group(1).lower(), match.group(2).lower()
            canonical_edge = tuple(sorted([src, dst]))
            edges.add(canonical_edge)
            entities.add(src)
            entities.add(dst)
            
    return entities, edges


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
    syntax_rules = strategy.syntax_rules if strategy else ""

    # Resolve syntax-specific prompt builder from the diagram spec
    prompt_builder = get_prompt_builder(spec)
    system_prompt = prompt_builder.build_system_prompt(spec, guidance)

    # ── Memory: load past diagrams and render errors for this repo ───────
    store = config.get("configurable", {}).get("store")
    repo_id = state.get("repository_id", "")
    user_id = state.get("user_id")
    
    # ── Extract user_prompt from config (already scoped to UML by process_user_prompt_node) ────
    diagrams_config = state.get("config") or {}
    scoped_user_prompt = diagrams_config.get("user_prompt", "")
    
    # ── Memory: Read user preferences only (LangMem handles learning) ────
    user_prefs = []
    if user_id and store:
        user_prefs = await memory_manager.read_user_preferences(store, user_id)
    
    user_pref_ctx = memory_manager.build_user_preference_context(user_prefs)
    uml_memory_ctx = user_pref_ctx if user_pref_ctx else ""

    # ── LangMem: append consolidated procedural rules ───────────────────
    project_id = state.get("project_id") or repo_id
    try:
        langmem_ctx = await langmem_manager.read_memories_for_agent(
            store=store,
            project_id=project_id,
            repo_id=repo_id,
            agent_name="uml",
            doc_type="uml",
            language=str(dtype_value).lower(),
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
            uml_memory_ctx = (uml_memory_ctx or "") + (
                f"\n\nLearned procedural rules (must follow):\n{rules_text}"
            )
            logger.info(
                "UMLDiagramAgent: injected %d LangMem procedural rules for %s",
                len(procedural_rules), dtype_value,
            )
    except Exception as _lm_exc:
        logger.warning("UMLDiagramAgent: failed to retrieve LangMem procedural rules: %s", _lm_exc)

    if update_mode and existing_content:
        user_prompt = prompt_builder.build_update_generation_prompt(
            spec=spec,
            repository_context=repository_context,
            context_data=full_context,
            existing_content=existing_content,
            memory_context=uml_memory_ctx,
            syntax_rules=syntax_rules,
            cross_repo_topology=state.get("cross_repo_topology"),
            user_prompt=scoped_user_prompt,
        )
    else:
        user_prompt = prompt_builder.build_generation_prompt(
            spec=spec,
            repository_context=repository_context,
            context_data=full_context,
            memory_context=uml_memory_ctx,
            syntax_rules=syntax_rules,
            cross_repo_topology=state.get("cross_repo_topology"),
            user_prompt=scoped_user_prompt,
        )

    # Preparing the mermaid tool
    tools: List = config.get("configurable", {}).get("tools", [])
    validate_tool = next(
        (t for t in tools if getattr(t, "name", None) == "validate_mermaid"),
        None,
    )

    try:
        # 1) Extract the entities and relationships first
        extract_instruction = (
            "Before drawing, enumerate the entities and relationships "
            "you will include. Format:\n"
            "ENTITIES: <comma-separated list>\n"
            "RELATIONSHIPS: <from → to (type) for each>\n"
            "EXCLUDED: <what you're leaving out and why>\n"
        )
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=f"{user_prompt}\n\n{extract_instruction}"),
        ]

        if tracer:
            tracer.llm_prompt(
                "generation_extract",
                [{"role": "system", "content": system_prompt},
                 {"role": "user", "content": messages[1].content}],
                diagram_key=diagram_key,
                label=f"Generation Extract LLM prompt for {diagram_key}",
            )

        qa_feedback = state.get("qa_feedback")
        if qa_feedback:
            issues = "\n".join(
                f"- {issue}" for issue in qa_feedback.get("issues", [])
            )
            feedback_instruction = (
                f"⚠️ PREVIOUS ATTEMPT FAILED QA REVIEW ⚠️\n"
                f"Your previous diagram was rejected. You MUST fix all of the "
                f"following issues in this attempt:\n{issues}\n\n"
                f"Now enumerate the entities and relationships you will include, "
                f"ensuring every issue above is addressed."
            )
            # Replace the last HumanMessage with an augmented version
            # to avoid a multi-turn injection that confuses the model.
            original_human = messages[-1].content
            messages[-1] = HumanMessage(
                content=f"{original_human}\n\n{feedback_instruction}"
            )
            
        extract_response = await llm.ainvoke(messages)
        messages.append(extract_response)
        
        if tracer:
            tracer.llm_response(
                "generation_extract", (extract_response.content or ""),
                diagram_key=diagram_key,
                label=f"Generation Extract LLM response for {diagram_key}",
            )

        # 2) Generate + validate loop        
        action = "updated " if update_mode else ""
        syntax_name = "PlantUML" if "plantuml" in type(prompt_builder).__name__.lower() else "Mermaid"
        
        if validate_tool:
            # Tell the LLM it has a validate tool and must use it
            render_instruction = (
                f"Good. Now generate the {action}{dtype_value} diagram using exactly "
                f"those entities and relationships.\n\n"
                f"You have a `validate_mermaid` tool. You MUST:\n"
                f"1. Write the diagram.\n"
                f"2. Call validate_mermaid() on it immediately.\n"
                f"3. If you get an error, fix it and call validate_mermaid() again.\n"
                f"4. Only stop when validate_mermaid returns 'VALID'.\n"
                f"5. Output ONLY the final fenced {syntax_name} code block — no prose, no explanations."
            )
            llm_with_validate = llm.bind_tools([validate_tool])
        else:
            # Fallback: no validate tool, same behaviour as before
            render_instruction = (
                f"Good. Now generate the {action}{dtype_value} diagram using exactly "
                f"those entities and relationships. "
                f"Output ONLY the fenced {syntax_name} code block — no prose, no explanations."
            )
            llm_with_validate = llm

        messages.append(HumanMessage(content=render_instruction))

        if tracer:
            tracer.llm_prompt(
                "generation_render",
                [{"role": "user", "content": render_instruction}],
                diagram_key=diagram_key,
                label=f"Generation Render LLM prompt for {diagram_key}",
            )

        diagram_content = ""
        # Retry loop for update mode preservation check
        for preservation_retry in range(_MAX_UPDATE_PRESERVATION_RETRIES + 1):
            for _round in range(_MAX_VALIDATE_ROUNDS):
                response = await llm_with_validate.ainvoke(messages)
                messages.append(response)

                # If the LLM made tool calls, execute them and continue the loop
                if hasattr(response, "tool_calls") and response.tool_calls:
                    for tc in response.tool_calls:
                        if tc["name"] == "validate_mermaid":
                            # Inject diagram_type so the checker applies type-specific rules
                            args_with_type = dict(tc["args"])
                            if "diagram_type" not in args_with_type or not args_with_type.get("diagram_type"):
                                args_with_type["diagram_type"] = dtype_value
                            result = await validate_tool.ainvoke(args_with_type)
                            if tracer:
                                tracer.tool_result(
                                    "generate_validate", "validate_mermaid", result,
                                    diagram_key=diagram_key,
                                )
                            messages.append(ToolMessage(
                                content=result,
                                tool_call_id=tc.get("id", ""),
                            ))
                    continue  # let the LLM see the validation result

                # No tool call — LLM is done, extract the diagram content
                diagram_content = (response.content or "").strip()
                
                # CRITICAL CHECK: If in update mode, verify that content was actually updated, not regenerated
                if update_mode and existing_content:
                    old_entities, old_edges = _extract_entities_and_edges(existing_content)
                    new_entities, new_edges = _extract_entities_and_edges(diagram_content)
                    
                    old_elements = old_entities.union({f"{e[0]}--{e[1]}" for e in old_edges})
                    new_elements = new_entities.union({f"{e[0]}--{e[1]}" for e in new_edges})
                    
                    if old_elements:
                        preserved_elements = old_elements & new_elements
                        preservation_ratio = len(preserved_elements) / len(old_elements)
                        is_element_based = True
                    else:
                        old_lines = set(existing_content.split('\n'))
                        new_lines = set(diagram_content.split('\n'))
                        preserved_lines = old_lines & new_lines
                        preservation_ratio = len(preserved_lines) / len(old_lines) if old_lines else 1.0
                        is_element_based = False
                        
                    if preservation_ratio < 0.2:
                        if is_element_based:
                            logger.warning(
                                "UMLDiagramAgent: Generated diagram for '%s' preserves only %.1f%% of original elements! "
                                "This suggests REGENERATION instead of incremental UPDATE. "
                                "Old elements: %d, New elements: %d, Preserved: %d. "
                                "Retry %d/%d.",
                                diagram_key, preservation_ratio * 100,
                                len(old_elements), len(new_elements), len(preserved_elements),
                                preservation_retry + 1, _MAX_UPDATE_PRESERVATION_RETRIES
                            )
                        else:
                            logger.warning(
                                "UMLDiagramAgent: Generated diagram for '%s' preserves only %.1f%% of original content lines (element fallback)! "
                                "This suggests REGENERATION instead of incremental UPDATE. "
                                "Old lines: %d, New: %d, Preserved: %d. "
                                "Retry %d/%d.",
                                diagram_key, preservation_ratio * 100,
                                len(old_lines), len(new_lines), len(preserved_lines),
                                preservation_retry + 1, _MAX_UPDATE_PRESERVATION_RETRIES
                            )
                        # If we haven't exceeded max retries, retry with stronger instructions
                        if preservation_retry < _MAX_UPDATE_PRESERVATION_RETRIES:
                            # Add stronger update instruction to messages
                            stronger_instruction = (
                                "\n\n⚠️ CRITICAL: Your previous attempt REGENERATED the diagram instead of UPDATING it. "
                                "You MUST preserve the existing structure and only make incremental changes.\n\n"
                                "STRICT RULES:\n"
                                "1. START with the existing diagram above\n"
                                "2. PRESERVE all elements that are still accurate\n"
                                "3. ADD only new components/relationships from the updated context\n"
                                "4. REMOVE only elements that definitively no longer exist\n"
                                "5. DO NOT rebuild the entire diagram from scratch\n\n"
                                "Now generate the UPDATED diagram following these rules."
                            )
                            messages[-1] = HumanMessage(content=messages[-1].content + stronger_instruction)
                            break  # Break inner validate loop to retry outer preservation loop
                        else:
                            # Max retries exceeded, return error
                            logger.error(
                                "UMLDiagramAgent: Diagram '%s' failed update mode preservation check after %d retries. "
                                "Returning error to prevent regeneration.",
                                diagram_key, _MAX_UPDATE_PRESERVATION_RETRIES
                            )
                            return {
                                "diagram_content": "",
                                "result_error": (
                                    f"Update mode failed: diagram was regenerated instead of incrementally updated "
                                    f"after {_MAX_UPDATE_PRESERVATION_RETRIES} retry attempts. "
                                    f"Preservation ratio: {preservation_ratio * 100:.1f}%. "
                                    f"This suggests the LLM cannot perform incremental updates for this diagram."
                                )
                            }
                    else:
                        if is_element_based:
                            logger.info(
                                "UMLDiagramAgent: Updated diagram for '%s' preserves %.1f%% of original elements. "
                                "Old elements: %d, New elements: %d, Preserved: %d.",
                                diagram_key, preservation_ratio * 100,
                                len(old_elements), len(new_elements), len(preserved_elements)
                            )
                        else:
                            logger.info(
                                "UMLDiagramAgent: Updated diagram for '%s' preserves %.1f%% of original lines (element fallback). "
                                "Old lines: %d, New lines: %d, Preserved: %d.",
                                diagram_key, preservation_ratio * 100,
                                len(old_lines), len(new_lines), len(preserved_lines)
                            )
                
                # Break inner validate loop and outer preservation loop when preservation is good or not in update mode
                break
            
            # If we broke out of the inner loop due to retry, continue outer loop
            # Otherwise, break outer loop as well
            if update_mode and existing_content and preservation_retry < _MAX_UPDATE_PRESERVATION_RETRIES:
                # This means we hit a retry case, continue the outer loop
                continue
            else:
                # Preservation is good or not in update mode, break outer loop
                break

        if tracer:
            tracer.llm_response(
                "generation_render", diagram_content,
                diagram_key=diagram_key,
                label=f"Generation Render LLM response for {diagram_key}",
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
    diagram_type = spec["type"]
    dtype_value = diagram_type.value if isinstance(diagram_type, DiagramType) else str(diagram_type)

    llm = config.get("configurable", {}).get("llm")
    tracer = config.get("configurable", {}).get("tracer")
    full_context = state.get("full_context") or []
    diagram_content = state.get("diagram_content", "")

    if not diagram_content or len(diagram_content) < 50:
        return {}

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
                 {"role": "user", "content": "Review and correct the diagram. Return the original diagram unchanged if it is correct, or return the corrected diagram if changes are needed."}],
                diagram_key=diagram_key,
                label=f"Validation LLM prompt for {diagram_key}",
            )
        val_response = await llm.ainvoke([
            SystemMessage(content=validation_prompt),
            HumanMessage(content="Review and correct the diagram. Return the original diagram unchanged if it is correct, or return the corrected diagram if changes are needed."),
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
            orig_ok, orig_err = check_structural(diagram_content, dtype_value)
            new_ok, new_err = check_structural(validated, dtype_value)

            if orig_ok and not new_ok:
                # Validated output introduced new structural errors → discard
                logger.warning(
                    "Validation output introduced new structural errors for %s. "
                    "Discarding and keeping original. Error: %s",
                    diagram_key, new_err,
                )
                if not orig_ok:
                    return {"diagram_content": diagram_content, "result_error": f"Structural validation failed: {orig_err}"}
            elif not orig_ok and not new_ok:
                # Both versions have errors — only keep if validated has fewer lines of errors
                orig_error_count = len(orig_err.splitlines()) if orig_err else 0
                new_error_count = len(new_err.splitlines()) if new_err else 0
                if new_error_count < orig_error_count:
                    logger.info(
                        "Validation reduced structural errors for %s: %d → %d",
                        diagram_key, orig_error_count, new_error_count,
                    )
                    diagram_content = validated
                    # Still has errors, so track them
                    return {"diagram_content": diagram_content, "result_error": f"Structural validation failed (improved but still broken): {new_err}"}
                else:
                    logger.warning(
                        "Validation did not improve structural errors for %s "
                        "(orig=%d, new=%d errors). Keeping original.",
                        diagram_key, orig_error_count, new_error_count,
                    )
                    return {"diagram_content": diagram_content, "result_error": f"Structural validation failed: {orig_err}"}
            else:
                # orig_ok=True and new_ok=True, or orig_ok=False and new_ok=True → accept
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
    diagram_key = state["diagram_key"]

    tracer = config.get("configurable", {}).get("tracer")
    
    # Resolve syntax-specific prompt builder from the diagram spec
    prompt_builder = get_prompt_builder(spec)
    diagram_content = prompt_builder.sanitize(pre_sanitize, dtype_value)

    # Clutter check
    if dtype_value == "class":
        ns_count = len(re.findall(r'^\s*namespace\s+\w+', diagram_content, re.MULTILINE))
        class_count = len(re.findall(r'^\s*class\s+\w+', diagram_content, re.MULTILINE))
        if ns_count > UML_MAX_CLASS_NAMESPACES or class_count > UML_MAX_CLASS_ENTITIES:
            llm = config.get("configurable", {}).get("llm")
            if llm:
                simplify_prompt = (
                    "You are a Mermaid.js expert. The class diagram below is too cluttered. "
                    f"Simplify it to at most {UML_MAX_CLASS_NAMESPACES} namespaces and "
                    f"{UML_MAX_CLASS_ENTITIES} classes by merging or removing the least "
                    "important elements.\n\n"
                    "CRITICAL: You MUST obey every rule below or the diagram will fail to render.\n\n"
                    + (_class_syntax_rules or "") + "\n\n"
                    "Return ONLY the valid fenced ```mermaid ... ``` code block."
                )
                try:
                    if tracer:
                        tracer.llm_prompt(
                            "clutter_simplify",
                            [{"role": "system", "content": simplify_prompt},
                             {"role": "user", "content": diagram_content}],
                            diagram_key=diagram_key,
                            label=f"Clutter simplify prompt for {diagram_key}",
                        )
                    resp = await llm.ainvoke([
                        SystemMessage(content=simplify_prompt),
                        HumanMessage(content=diagram_content),
                    ])
                    simplified = (resp.content or "").strip()
                    if tracer:
                        tracer.llm_response(
                            "clutter_simplify",
                            simplified,
                            diagram_key=diagram_key,
                            label=f"Clutter simplify response for {diagram_key}",
                        )
                        
                    _EXPECTED_DECL = "classDiagram"
                    _simplified_check = re.sub(r'^```mermaid\s*\n?', '', simplified, flags=re.IGNORECASE).strip()
                    _simplified_check = re.sub(r'^---[\s\S]*?---\s*', '', _simplified_check).strip()
                    _first_non_comment = next(
                        (l.strip() for l in _simplified_check.splitlines()
                         if l.strip() and not l.strip().startswith('%')),
                        ""
                    )

                    if len(simplified) >= 20 and _first_non_comment.lower().startswith(_EXPECTED_DECL.lower()):
                        diagram_content = prompt_builder.sanitize(simplified, dtype_value)
                    elif len(simplified) >= 20:
                        logger.warning(
                            "Clutter simplify response for %s did not contain expected '%s' "
                            "declaration — discarding and keeping original.",
                            diagram_key, _EXPECTED_DECL,
                        )
                except Exception as e:
                    logger.warning("Simplify LLM pass failed for %s: %s", diagram_key, e)

    if (isinstance(prompt_builder, MermaidGenerator)
            and diagram_content
            and dtype_value == "class"
            and not diagram_content.startswith("---")):
        diagram_content = _MERMAID_ELK_FRONTMATTER + diagram_content    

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
            
        if attempt > 0 and render_error_history:
            store = config.get("configurable", {}).get("store")
            repo_id = state.get("repository_id", "")
            project_id = state.get("project_id") or repo_id
            
            # Record episodic memory of render fix
            await langmem_manager.record_episodic_memory(
                store=store,
                project_id=project_id,
                repo_id=repo_id,
                content=f"[UML render fix] Diagram type: {dtype_value}. "
                       f"Error: {render_error_history[-1][:200]}. "
                       f"Fixed after {attempt} attempt(s).",
                metadata={
                    "agent": "uml",
                    "event": "render_fix",
                    "diagram_type": dtype_value,
                    "attempts": attempt,
                },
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
        UML_MAX_RENDER_FIX_RETRIES,
        render_err,
    )
    if tracer:
        tracer.record(
            "render_check", "error",
            f"Render check failed for '{diagram_key}' (attempt {attempt + 1}): {render_err}",
            diagram_key=diagram_key,
            data={"render_error": render_err, "attempt": attempt + 1},
        )

    if attempt >= UML_MAX_RENDER_FIX_RETRIES:
        logger.error(
            "Diagram '%s' still fails to render after %d fix attempts — "
            "preserving last sanitized diagram content.",
            diagram_key, UML_MAX_RENDER_FIX_RETRIES,
        )
        # Clear render_error so routing stops retrying, keep the latest content,
        # and surface the failure as a warning in result_error.
        history_tail = " | ".join(render_error_history[-3:])
        return {
            "render_error": None,
            "diagram_content": diagram_content,
            "render_error_history": render_error_history,
            "result_error": (
                f"Render failed after {UML_MAX_RENDER_FIX_RETRIES} fix attempts: {render_err}. "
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
            logger.warning("Render-fix loop for '%s' made no effective change; aborting repair.", diagram_key)
            return {
                "render_fix_attempts": UML_MAX_RENDER_FIX_RETRIES, # Force abort in render_check
                "render_error_history": render_error_history,
                "diagram_content": diagram_content,
            }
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
    spec = state.get("spec", {})
    prompt_builder = get_prompt_builder(spec)

    # Resolve the diagram type so we can gate ELK frontmatter to classDiagram only.
    # ELK frontmatter is not supported by sequenceDiagram or flowchart/architecture
    # and causes parse errors when prepended to those types.
    raw_type = spec.get("type", "")
    dtype_val = raw_type.value if isinstance(raw_type, DiagramType) else str(raw_type).lower()

    # if (isinstance(prompt_builder, MermaidGenerator)
    #         and diagram_content
    #         and dtype_val == "class"
    #         and not diagram_content.startswith("---")):
    #     diagram_content = _MERMAID_ELK_FRONTMATTER + diagram_content

    if diagram_content:
        logger.info("Lane '%s' complete: %d chars", diagram_key, len(diagram_content))
        # ── Memory: record successful diagram generation ──────
        store = config.get("configurable", {}).get("store")
        repo_id = state.get("repository_id", "")
        project_id = state.get("project_id") or repo_id
        spec = state.get("spec", {})
        raw_type = spec.get("type", "")
        dtype_val = raw_type.value if isinstance(raw_type, DiagramType) else str(raw_type).lower()
        
        await langmem_manager.record_episodic_memory(
            store=store,
            project_id=project_id,
            repo_id=repo_id,
            content=f"[UML success] Generated {dtype_val} diagram. "
                   f"Scope: {spec.get('scope', 'N/A')}. "
                   f"Length: {len(diagram_content)} chars. "
                   f"Preview: {diagram_content[:200]}...",
            metadata={
                "agent": "uml",
                "event": "success",
                "diagram_type": dtype_val,
                "scope": spec.get("scope", ""),
                "length": len(diagram_content),
            },
        )
    else:
        logger.warning("Lane '%s' produced no content: %s", diagram_key, result_error or "unknown error")

    return {
        "result_key": diagram_key,
        "result_content": diagram_content,
        "result_error": result_error,
    }