"""Node functions for Comment Agent workflow.

Each node is a plain async function: ``async def node(state, config)``.

Aligned with the project's KG Node schema:
- node.uri, node.name, node.kind
- node.summary.purpose, node.summary.feature_domain
- node.metadata.start_line, is_public, complexity_cyclomatic, …
- node.code_snippet (raw source — passed to LLM for context, never parsed)

Flow (matches the flowchart):
  retrieve_memories → get_modified_files → [per-file loop] →
    query_kg → filter_nodes → [per-node loop] →
      build_prompt → generate_comment → reflect →
        apply_patch → next_node →
      next_file →
  update_memories → complete
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage

from .state import (
    CommentAgentState,
    CommentPatch,
    CommentConfig,
    CommentStyle,
    CommentVerbosity,
    FileResult,
    KGNodeData,
)
from .tools import (
    CommentKGTool,
    CommentDecisionEngine,
    CommentStyleResolver,
    PatchApplicator,
)

logger = logging.getLogger(__name__)


# ============================================================================
# Helper: extract tools / deps from config["configurable"]
# ============================================================================

def _cfg(config: Dict[str, Any]) -> Dict[str, Any]:
    return config.get("configurable", {})


# ============================================================================
# 1. Retrieve Memories
# ============================================================================

async def retrieve_memories_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Retrieve past comment-generation memories from LangMem.

    Memories include preferred phrasing, past corrections, style
    preferences — anything that makes future comments more consistent.
    """
    store = _cfg(config).get("store")
    repository_id = state["repository_id"]

    memories: List[Dict[str, Any]] = []
    if store is not None:
        try:
            namespace = ("comment_agent", repository_id)
            items = await store.alist(namespace)
            memories = [item.value for item in items] if items else []
            logger.info("CommentAgent: retrieved %d memories", len(memories))
        except Exception as exc:
            logger.warning("CommentAgent: failed to retrieve memories: %s", exc)

    return {
        "memories": memories,
        "current_step": "get_modified_files",
    }


# ============================================================================
# 2. Get Modified Files
# ============================================================================

async def get_modified_files_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Query KG for files containing modified nodes."""
    kg_tool: CommentKGTool = _cfg(config)["kg_tool"]
    repository_id = state["repository_id"]

    modified = await kg_tool.get_modified_files(repository_id)
    logger.info("CommentAgent: %d modified files to process", len(modified))

    return {
        "modified_files": modified,
        "current_file_index": 0,
        "file_results": [],
        "all_patches": [],
        "current_step": "process_file",
    }


# ============================================================================
# 3. Process File (loop entry / file selection)
# ============================================================================

async def process_file_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Select the next file to process or signal completion."""
    idx = state.get("current_file_index", 0)
    files = state.get("modified_files", [])

    if idx >= len(files):
        return {"current_step": "update_memories"}

    file_path = files[idx]
    kg_tool: CommentKGTool = _cfg(config)["kg_tool"]
    content = await kg_tool.get_file_content(state["repository_id"], file_path)

    logger.info(
        "CommentAgent: processing file %d/%d — %s", idx + 1, len(files), file_path
    )

    return {
        "current_file_path": file_path,
        "current_file_content": content,
        "current_node_index": 0,
        "current_retry_count": 0,
        "current_step": "query_kg",
    }


# ============================================================================
# 4. Query KG for Nodes
# ============================================================================

async def query_kg_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Fetch all commentable code nodes for the current file."""
    kg_tool: CommentKGTool = _cfg(config)["kg_tool"]
    nodes = await kg_tool.get_nodes_for_file(
        state["repository_id"],
        state["current_file_path"],
    )
    logger.info(
        "CommentAgent: found %d nodes in %s", len(nodes), state["current_file_path"]
    )

    return {
        "current_nodes": nodes,
        "current_step": "filter_nodes",
    }


# ============================================================================
# 5. Filter & Sort Nodes (NO LLM)
# ============================================================================

async def filter_nodes_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Apply the rule-based decision engine — zero LLM usage."""
    engine: CommentDecisionEngine = _cfg(config)["decision_engine"]
    comment_config = state["config"]
    all_nodes = state.get("current_nodes", [])

    filtered = engine.filter_and_sort(all_nodes, comment_config)
    skipped = len(all_nodes) - len(filtered)
    logger.info(
        "CommentAgent: %d nodes need comments, %d skipped", len(filtered), skipped
    )

    return {
        "filtered_nodes": filtered,
        "current_node_index": 0,
        "current_step": "process_node",
    }


# ============================================================================
# 6. Process Node (loop entry / node selection)
# ============================================================================

async def process_node_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Pick the next node to comment or finalise this file."""
    idx = state.get("current_node_index", 0)
    nodes = state.get("filtered_nodes", [])

    if idx >= len(nodes):
        # ── All nodes in this file done ──
        file_path = state["current_file_path"]
        file_results = list(state.get("file_results", []))
        all_nodes = state.get("current_nodes", [])
        filtered = state.get("filtered_nodes", [])

        file_results.append(
            FileResult(
                file_path=file_path,
                original_content="",
                updated_content=state.get("current_file_content", ""),
                patches=[
                    p
                    for p in state.get("all_patches", [])
                    if p["file_path"] == file_path
                ],
                nodes_processed=len(filtered),
                nodes_skipped=len(all_nodes) - len(filtered),
                errors=[],
            )
        )

        return {
            "file_results": file_results,
            "current_file_index": state.get("current_file_index", 0) + 1,
            "current_step": "process_file",  # back to file loop
        }

    node = nodes[idx]
    logger.info(
        "CommentAgent: commenting %s '%s' (line %d)",
        node.get("kind", "?"),
        node.get("name", "?"),
        node.get("metadata", {}).get("start_line", 0),
    )

    return {
        "current_node": node,
        "current_retry_count": 0,
        "current_step": "build_prompt",
    }


# ============================================================================
# 7. Build Prompt
# ============================================================================

_COMMENT_SYSTEM_PROMPT = """\
You are a code documentation specialist.

Your job: generate a single, precise comment for the given code element.

## Rules
- Output ONLY the comment text — no code, no markdown fences, no explanations.
- Match the verbosity level specified.
- Use information from the semantic summary — do not invent behaviour.
- If parameters are listed, document them.
- Keep language natural and professional.
"""

_VERBOSITY_INSTRUCTIONS = {
    CommentVerbosity.MINIMAL: "Write a single sentence describing the purpose.",
    CommentVerbosity.STANDARD: (
        "Write a brief description (1-3 sentences) including purpose and parameters."
    ),
    CommentVerbosity.DETAILED: (
        "Write a thorough docstring covering purpose, parameters, return value, "
        "exceptions, and a usage example."
    ),
}


async def build_prompt_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Assemble the LLM prompt for the current node.

    Uses:
    - Node.name, Node.kind, Node.summary (SemanticSummary)
    - Node.code_snippet (raw source — for context, NOT for parsing)
    - Memories (style preferences from prior runs)
    - Config (verbosity, style)
    """
    node = state["current_node"]
    comment_config = state["config"]
    memories = state.get("memories", [])

    summary = node.get("summary", {})
    purpose = summary.get("purpose", "No purpose available")
    feature_domain = summary.get("feature_domain", "")

    # ── Memory context ──
    memory_ctx = ""
    if memories:
        snippets = [
            m.get("preference", "") for m in memories[:5] if m.get("preference")
        ]
        if snippets:
            memory_ctx = "\n## Style Preferences (from history)\n" + "\n".join(
                f"- {s}" for s in snippets
            )

    verbosity_instruction = _VERBOSITY_INSTRUCTIONS.get(
        comment_config["verbosity"],
        _VERBOSITY_INSTRUCTIONS[CommentVerbosity.STANDARD],
    )

    # ── Optional: include a truncated code_snippet for context ──
    code_ctx = ""
    snippet = node.get("code_snippet", "")
    if snippet:
        # Cap at ~40 lines so the LLM prompt stays focused
        lines = snippet.split("\n")
        if len(lines) > 40:
            lines = lines[:40] + ["    # ... (truncated)"]
        code_ctx = "\n## Code (for context only — do NOT repeat it)\n```\n" + "\n".join(lines) + "\n```"

    prompt = f"""Generate a comment for this code element.

## Element
- Kind: {node.get('kind', 'FUNCTION')}
- Name: {node.get('name', 'unknown')}
- Language: {comment_config['language']}
- URI: {node.get('uri', '')}

## Semantic Summary
Purpose: {purpose}
{f'Domain: {feature_domain}' if feature_domain else ''}

## Verbosity
{verbosity_instruction}
{code_ctx}
{memory_ctx}
"""

    return {
        "current_prompt": prompt,
        "current_step": "generate_comment",
    }


# ============================================================================
# 8. Generate Comment (LLM)
# ============================================================================

async def generate_comment_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Call LLM to produce the comment text."""
    llm = _cfg(config).get("llm")
    prompt = state.get("current_prompt", "")

    if llm is None:
        # Fallback: use the semantic summary purpose directly
        node = state["current_node"]
        purpose = node.get("summary", {}).get("purpose", node.get("name", ""))
        return {
            "generated_comment": purpose,
            "current_step": "reflect",
        }

    messages = [
        SystemMessage(content=_COMMENT_SYSTEM_PROMPT),
        HumanMessage(content=prompt),
    ]

    try:
        response = await llm.ainvoke(messages)
        comment_text = response.content.strip()
    except Exception as exc:
        logger.error("CommentAgent: LLM generation failed: %s", exc)
        comment_text = ""

    return {
        "generated_comment": comment_text,
        "current_step": "reflect",
    }


# ============================================================================
# 9. Reflect / Quality Check (NO LLM — deterministic)
# ============================================================================

_QUALITY_CHECKS = [
    lambda text, _node: len(text) > 0,                         # Non-empty
    lambda text, _node: len(text) < 2000,                      # Not absurdly long
    lambda text, _node: "```" not in text,                     # No code fences leaked
    lambda text, _node: not text.lower().startswith("here"),   # No meta-commentary
]


async def reflect_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Quality gate — deterministic checks on generated comment.

    On failure → increment retry count → loop back to build_prompt.
    On max retries → skip to next node.
    On success → proceed to apply_patch.
    """
    comment_text = state.get("generated_comment", "")
    node = state["current_node"]
    max_retries = state["config"]["max_retries"]
    retry_count = state.get("current_retry_count", 0)

    passed = all(check(comment_text, node) for check in _QUALITY_CHECKS)

    if not passed:
        retry_count += 1
        if retry_count >= max_retries:
            logger.warning(
                "CommentAgent: max retries reached for %s '%s' — skipping",
                node.get("kind"),
                node.get("name"),
            )
            return {
                "current_retry_count": retry_count,
                "current_node_index": state.get("current_node_index", 0) + 1,
                "current_step": "process_node",
            }
        logger.info(
            "CommentAgent: quality check failed for '%s' — retry %d/%d",
            node.get("name"),
            retry_count,
            max_retries,
        )
        return {
            "current_retry_count": retry_count,
            "current_step": "build_prompt",
        }

    return {"current_step": "apply_patch"}


# ============================================================================
# 10. Apply Patch
# ============================================================================

async def apply_patch_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Build a CommentPatch, apply it to in-memory file content,
    then advance to the next node.
    """
    style_resolver: CommentStyleResolver = _cfg(config)["style_resolver"]
    patch_applicator: PatchApplicator = _cfg(config)["patch_applicator"]

    node = state["current_node"]
    comment_config = state["config"]
    comment_text = state.get("generated_comment", "")

    # Resolve style and format
    style = style_resolver.resolve_style(node, comment_config)
    language = node.get("language") or comment_config["language"]
    formatted = style_resolver.format_comment(
        text=comment_text,
        style=style,
        language=language,
    )

    meta = node.get("metadata", {})
    start_line = meta.get("start_line", 1)

    patch = CommentPatch(
        node_uri=node["uri"],
        file_path=state["current_file_path"],
        insert_at_line=start_line,
        comment_text=formatted,
        comment_style=style,
        replaced_existing=meta.get("has_existing_comment", False),
    )

    # Apply to in-memory content
    updated_content = patch_applicator.apply_patch(
        state.get("current_file_content", ""),
        patch,
    )

    all_patches = list(state.get("all_patches", []))
    all_patches.append(patch)

    logger.info(
        "CommentAgent: patched %s '%s' at line %d",
        node.get("kind"),
        node.get("name"),
        start_line,
    )

    return {
        "current_file_content": updated_content,
        "all_patches": all_patches,
        "current_node_index": state.get("current_node_index", 0) + 1,
        "current_step": "process_node",
    }


# ============================================================================
# 11. Update Memories
# ============================================================================

async def update_memories_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Optionally store run metadata into LangMem for future runs."""
    store = _cfg(config).get("store")
    repository_id = state["repository_id"]

    if store is not None:
        try:
            patches = state.get("all_patches", [])
            if patches:
                namespace = ("comment_agent", repository_id)
                memory = {
                    "total_comments_generated": len(patches),
                    "files_processed": len(state.get("file_results", [])),
                    "task_id": state.get("task_id", ""),
                }
                await store.aput(
                    namespace,
                    f"run_{state.get('task_id', 'latest')}",
                    memory,
                )
                logger.info("CommentAgent: saved run memory")
        except Exception as exc:
            logger.warning("CommentAgent: failed to update memories: %s", exc)

    return {"current_step": "complete"}