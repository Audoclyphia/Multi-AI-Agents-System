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
import re
from typing import Any, Dict, List, Optional

import numpy as np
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
        "last_failure_reason": None,          # reset for new file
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
        "last_failure_reason": None,          # NEW: reset for new node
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
    - Failure reason (if retrying)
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

    # ── Failure reason (if retrying) ──
    failure_reason = state.get("last_failure_reason")
    failure_instruction = ""
    if failure_reason:
        failure_instruction = f"\n## Previous attempt was rejected because: {failure_reason}\nPlease address this issue in your new comment."

    prompt = f"""Generate a comment for this code element.
{failure_instruction}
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
# 9. Reflect / Quality Check (NO LLM — deterministic + optional embeddings)
# ============================================================================

# Basic grammar helper
def _basic_grammar_ok(text: str) -> bool:
    text = text.strip()
    if not text:
        return False
    if not text[0].isupper():
        return False
    if text[-1] not in {'.', '!', '?'}:
        return False
    return True

# Placeholder words
_PLACEHOLDERS = {"todo", "fixme", "your comment", "write a comment", "change this"}

def _contains_placeholder(text: str) -> bool:
    lower = text.lower()
    return any(p in lower for p in _PLACEHOLDERS)

# Style compatibility: raw comment should NOT contain language-specific markers
def _has_comment_markers(text: str, language: str) -> bool:
    """
    Detect if the raw comment text contains language-specific comment markers
    that would indicate the LLM accidentally included formatting.
    
    Returns True if any line (after stripping) starts with a comment marker
    for the given language, or if the entire text is wrapped in triple backticks.
    """
    # Strip leading/trailing whitespace
    text = text.strip()
    if not text:
        return False

    # Check for markdown code fences
    if text.startswith("```") and text.endswith("```"):
        return True

    lines = text.split("\n")
    # Define comment markers per language (start of line patterns)
    markers = {
        "python": ('"""', "'''", "#"),
        "javascript": ("//", "/*", "* "),          # * for JSDoc continuation lines
        "typescript": ("//", "/*", "* "),
        "java": ("//", "/*", "* "),
        "go": ("//", "/*"),
        "rust": ("//", "/*", "///", "//!", "/*!", "* "),  # doc comments
        "c": ("//", "/*", "* "),
        "cpp": ("//", "/*", "* "),
        "csharp": ("//", "/*", "* "),
        "ruby": ("#", "=begin"),
        "php": ("//", "#", "/*", "* "),
        "swift": ("//", "/*", "* "),
        "kotlin": ("//", "/*", "* "),
        "shell": ("#",),
        "sql": ("--", "/*"),
        "html": ("<!--",),
        "xml": ("<!--",),
    }
    lang_markers = markers.get(language.lower(), ("//", "/*", "#", "<!--", "%"))  # removed '"' # fallback

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if any(stripped.startswith(marker) for marker in lang_markers):
            return True
    return False


async def reflect_node(
    state: CommentAgentState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Quality gate — deterministic checks + optional semantic similarity.

    On failure → increment retry count → loop back to build_prompt.
    On max retries → skip to next node.
    On success → proceed to apply_patch.
    """
    comment_text = state.get("generated_comment", "")
    node = state["current_node"]
    comment_config = state["config"]
    max_retries = comment_config["max_retries"]
    retry_count = state.get("current_retry_count", 0)

    # Get tools / models from configurable
    cfg = _cfg(config)
    embedding_model = cfg.get("embedding_model")
    language = node.get("language") or comment_config["language"]

    reasons = []

    # ----- Basic structural checks -----
    if not comment_text or not comment_text.strip():
        reasons.append("Comment is empty")
    else:
        # Length
        if len(comment_text) < 10:
            reasons.append("Comment is too short (<10 chars)")
        if len(comment_text) > 2000:
            reasons.append("Comment is too long (>2000 chars)")

        # Placeholders
        if _contains_placeholder(comment_text):
            reasons.append("Comment contains placeholder text (TODO/FIXME/etc.)")

        # Code repetition – check if comment equals node name or first line of code
        node_name = node.get("name", "")
        code = node.get("code_snippet", "")
        if node_name and comment_text.strip() == node_name:
            reasons.append("Comment is identical to the node name")
        if code:
            first_line = code.split("\n")[0].strip()
            if comment_text.strip() == first_line:
                reasons.append("Comment is identical to the first line of code")

        # Basic grammar (if enabled)
        if comment_config.get("check_grammar", False) and not _basic_grammar_ok(comment_text):
            reasons.append("Comment fails basic grammar (capitalization/punctuation)")

    # ----- Style compatibility -----
    if _has_comment_markers(comment_text, language):
        reasons.append("Comment contains its own formatting markers (e.g., triple quotes, //)")

    # ----- Semantic relevance (if embedding model available) -----
    if embedding_model is not None and not reasons:   # only run if basic checks already passed
        # Compute embedding for comment
        comment_emb = embedding_model.encode(comment_text, convert_to_numpy=True)

        # Get reference embedding: prefer code_embedding from node, else summary purpose
        code_emb = node.get("code_embedding")
        if code_emb is None:
            summary = node.get("summary", {})
            purpose = summary.get("purpose", "")
            if purpose:
                code_emb = embedding_model.encode(purpose, convert_to_numpy=True)
        if code_emb is not None:
            sim = np.dot(comment_emb, code_emb) / (np.linalg.norm(comment_emb) * np.linalg.norm(code_emb))
            threshold = comment_config.get("relevance_threshold", 0.5)
            if sim < threshold:
                reasons.append(f"Comment is not semantically relevant (similarity {sim:.2f} < {threshold})")

    # ----- Decision -----
    if reasons:
        failure_reason = "; ".join(reasons)
        retry_count += 1
        if retry_count >= max_retries:
            logger.warning(
                "CommentAgent: max retries reached for %s '%s' — skipping",
                node.get("kind"), node.get("name")
            )
            return {
                "current_retry_count": retry_count,
                "current_node_index": state.get("current_node_index", 0) + 1,
                "last_failure_reason": None,
                "current_step": "process_node",
            }
        logger.info(
            "CommentAgent: quality check failed for '%s' (%s) — retry %d/%d",
            node.get("name"), failure_reason, retry_count, max_retries
        )
        return {
            "current_retry_count": retry_count,
            "last_failure_reason": failure_reason,
            "current_step": "build_prompt",
        }

    # All checks passed
    return {
        "last_failure_reason": None,
        "current_step": "apply_patch",
    }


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
    has_existing = meta.get("has_existing_comment", False)
    existing_start = meta.get("existing_comment_start_line")
    existing_end = meta.get("existing_comment_end_line")

    # Determine insertion line (as before)
    inside_docstring_langs = {"python", "ruby"}
    if style == "docstring" and language in inside_docstring_langs:
        insert_line = meta.get("body_start_line") or (meta.get("start_line", 1) + 1)
    else:
        insert_line = meta.get("start_line", 1)

    # If we have an existing comment and its range, replace it
    if has_existing and existing_start is not None and existing_end is not None:
        updated_content = patch_applicator.replace_range(
            state.get("current_file_content", ""),
            start_line=existing_start,
            end_line=existing_end,
            new_text=formatted,
        )
        logger.info(
            "CommentAgent: replaced existing comment for %s '%s' (lines %d-%d)",
            node.get("kind"), node.get("name"), existing_start, existing_end
        )
    else:
        # Otherwise, just insert
        patch = CommentPatch(
            node_uri=node["uri"],
            file_path=state["current_file_path"],
            insert_at_line=insert_line,
            comment_text=formatted,
            comment_style=style,
            replaced_existing=has_existing,   # keep flag for info
        )
        updated_content = patch_applicator.apply_patch(
            state.get("current_file_content", ""),
            patch,
        )
        # We still record the patch (even if not used for replacement)
        all_patches = list(state.get("all_patches", []))
        all_patches.append(patch)

    # Update state (common part)
    # Note: When replacing, we didn't create a CommentPatch. If you still want to record the patch,
    # you could create one anyway with the insert_line set to the start of the replaced range.
    # For simplicity, we'll create a patch in both cases.
    patch = CommentPatch(
        node_uri=node["uri"],
        file_path=state["current_file_path"],
        insert_at_line=existing_start if has_existing else insert_line,
        comment_text=formatted,
        comment_style=style,
        replaced_existing=has_existing,
    )
    all_patches = list(state.get("all_patches", []))
    all_patches.append(patch)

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