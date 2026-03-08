"""Node functions for Comment Agent workflow.

Each node is a plain async function: ``async def node(state, config)``.

Flow:
  initialize_repository → retrieve_memories → resolve_nodes_from_uris →
    collect_all_nodes → prepare_cluster_batches → generate_batch_comments (loop) →
    process_file (per file) → process_node → build_prompt → generate_comment →
    reflect → store_edit → ... → generate_batch_diff → apply_batch_diff → next file →
    handle_retries → update_memories → complete
"""

from __future__ import annotations
import json
import logging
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
    DiffApplicator,
    EmbeddingRelevanceChecker,
)

logger = logging.getLogger(__name__)


# ============================================================================
# Helpers
# ============================================================================

def _find_insert_line(file_content: str, start_line: int, language: str) -> int:
    """
    Return the line number where a docstring/block comment should be inserted.

    For Java and Kotlin, code nodes often have `start_line` pointing at the
    first annotation (e.g. ``@PreAuthorize``, ``@GetMapping``).  Inserting a
    Javadoc comment *inside* the annotation stack produces broken code.  This
    helper walks backward from ``start_line`` past any annotation / existing
    comment lines to find the first truly empty or non-annotation line, then
    returns ``start_line`` as the insertion point so the Javadoc lands *above*
    all annotations.

    For all other languages the original ``start_line`` is returned unchanged.
    """
    annotation_langs = {"java", "kotlin", "typescript", "javascript"}
    if language.lower() not in annotation_langs or not file_content:
        return start_line

    lines = file_content.splitlines()
    # Convert to 0-based index, clamped to valid range
    idx = max(0, min(start_line - 1, len(lines) - 1))

    # Walk upward while the line is an annotation (@...) or blank
    while idx > 0:
        prev = lines[idx - 1].strip()
        if prev.startswith("@") or prev == "":
            idx -= 1
        else:
            break

    # Return 1-based line: insert BEFORE the first annotation
    return idx + 1

async def retrieve_memories_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Load past comment-generation memories from LangMem store."""
    store = state["config"].get("store")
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
        "current_step": "resolve_nodes_from_uris",
    }


# ============================================================================
# 3. Resolve Nodes from URIs (replaces get_modified_files)
# ============================================================================

async def resolve_nodes_from_uris_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Fetch full node data from the KG for each input URI,
    then derive the unique set of files those nodes belong to.

    This is the main input step — the agent works on these URIs only.
    """
    kg_tool: CommentKGTool = state["config"]["kg_tool"]
    repository_id = state["repository_id"]
    input_uris = state["input_node_uris"]
    
    if not input_uris:
        logger.warning("CommentAgent: no input URIs provided — nothing to do")
        return {
            "modified_files": [],
            "all_filtered_nodes": [],
            "current_step": "handle_retries",
        }

    # Fetch full node data for each URI
    resolved_nodes: List[Dict[str, Any]] = []
    failed_uris: List[str] = []
    for uri in input_uris:
        try:
            node_data = kg_tool.get_node_by_uri(uri)
            if node_data:
                resolved_nodes.append(node_data)
            else:
                logger.warning("CommentAgent: URI not found in KG: %s", uri)
                failed_uris.append(uri)
        except Exception as exc:
            logger.error("CommentAgent: failed to resolve URI %s: %s", uri, exc)
            failed_uris.append(uri)

    if failed_uris:
        logger.warning(
            "CommentAgent: %d/%d URIs could not be resolved: %s",
            len(failed_uris), len(input_uris), failed_uris[:5],
        )

    # Derive unique files from resolved nodes
    files_seen: Dict[str, bool] = {}
    for node in resolved_nodes:
        fp = node.get("file_path", "")
        if fp:
            files_seen[fp] = True

    modified_files = list(files_seen.keys())

    logger.info(
        "CommentAgent: resolved %d/%d URIs across %d files",
        len(resolved_nodes), len(input_uris), len(modified_files),
    )

    return {
        "modified_files": modified_files,
        "all_filtered_nodes": resolved_nodes,
        "current_file_index": 0,
        "file_results": [],
        "all_patches": [],
        "current_step": "collect_all_nodes",
    }


# ============================================================================
# 4. Collect All Nodes — filters already-resolved nodes
# ============================================================================

async def collect_all_nodes_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Filter the resolved nodes through the decision engine.
    Nodes are already fetched from resolve_nodes_from_uris — just filter.
    """
    comment_config = state["config"]
    decision_engine: CommentDecisionEngine = state["config"]["decision_engine"]

    resolved_nodes = state.get("all_filtered_nodes", [])

    all_filtered = [
        n for n in resolved_nodes
        if decision_engine.needs_comment(n, comment_config)
    ]

    logger.info(
        "CommentAgent: %d/%d nodes need comments after filtering",
        len(all_filtered), len(resolved_nodes),
    )

    if not all_filtered:
        logger.info("CommentAgent: no nodes require comments — done")
        return {
            "all_filtered_nodes": [],
            "current_step": "handle_retries",
        }

    return {
        "all_filtered_nodes": all_filtered,
        "current_step": "prepare_cluster_batches",
    }

# ============================================================================
# 4. Prepare Cluster Batches (new)
# ============================================================================

async def prepare_cluster_batches_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Group all_filtered_nodes by cluster and split into batches."""
    all_nodes = state.get("all_filtered_nodes", [])
    comment_config = state["config"]
    BATCH_SIZE = comment_config.get("batch_size", 20)

    # Group by cluster_id (assume metadata contains "cluster_id")
    clusters = {}
    for node in all_nodes:
        cluster_id = node.get("metadata", {}).get("cluster_id", "default")
        clusters.setdefault(cluster_id, []).append(node)

    # Create batches per cluster (no sorting needed for generation)
    batches = []
    for cluster_id, nodes in clusters.items():
        for i in range(0, len(nodes), BATCH_SIZE):
            batches.append(nodes[i:i+BATCH_SIZE])

    logger.info("CommentAgent: created %d batches for comment generation", len(batches))

    return {
        "cluster_batches": batches,
        "current_batch_index": 0,
        "batch_comments": {},
        "nodes_to_retry": [],
        "current_step": "generate_batch_comments",
    }


# ============================================================================
# 5. Generate Batch Comments (new – loops)
# ============================================================================

async def generate_batch_comments_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Generate comments for one batch of nodes (from possibly multiple clusters).
    Outputs a JSON mapping node_uri -> comment.
    """
    llm = state["config"].get("llm")
    batches = state["cluster_batches"]
    idx = state.get("current_batch_index", 0)

    if idx >= len(batches):
        # All batches processed – move to file loop
        return {
            "current_step": "process_file_loop",
            "current_file_index": 0,          # reset file index
            "pending_edits": [],
            "file_results": [],
            "all_patches": [],
        }

    batch = batches[idx]
    # Build prompt for all nodes in this batch
    nodes_section = []
    for node in batch:
        summary = node.get("summary", {})
        purpose = summary.get("purpose", "No purpose available")
        snippet = node.get("code_snippet", "")[:500]  # truncate to avoid huge prompts
        lang = node.get("language", "text")
        nodes_section.append(f"""
Node URI: {node['uri']}
Kind: {node['kind']}
Name: {node['name']}
Purpose: {purpose}
Code snippet:
```{lang}
{snippet}
```
""")

    prompt = f"""Generate a documentation comment for each of the following code elements.
Output a JSON object where keys are node URIs and values are the comment text.
Do not include any other text.

{chr(10).join(nodes_section)}
"""

    messages = [
        SystemMessage(content=(
            "You are a code documentation specialist. "
            "Output ONLY a valid JSON object — no markdown fences, no preamble, no trailing text."
        )),
        HumanMessage(content=prompt)
    ]

    try:
        response = await llm.ainvoke(messages)
        raw = response.content.strip() if response.content else ""

        # Strip markdown code fences the LLM sometimes adds (```json ... ```)
        if raw.startswith("```"):
            lines = raw.splitlines()
            # drop opening fence line (e.g. ```json or ```)
            lines = lines[1:]
            # drop closing fence if present
            if lines and lines[-1].strip() == "```":
                lines = lines[:-1]
            raw = "\n".join(lines).strip()

        if not raw:
            raise ValueError("LLM returned an empty response")

        comments = json.loads(raw)
        if not isinstance(comments, dict):
            raise ValueError(f"Expected JSON object, got {type(comments).__name__}")
    except Exception as e:
        logger.error("Batch comment generation failed for batch %d: %s", idx, e)
        comments = {}

    # Update batch_comments
    batch_comments = state.get("batch_comments", {})
    batch_comments.update(comments)

    # Mark any missing nodes as empty (will be retried later)
    for node in batch:
        if node['uri'] not in batch_comments:
            batch_comments[node['uri']] = ""

    return {
        "batch_comments": batch_comments,
        "current_batch_index": idx + 1,
        "current_step": "generate_batch_comments",
    }


# ============================================================================
# 6. Process File (loop entry / file selection) – modified to use all_filtered_nodes
# ============================================================================

async def process_file_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Select the next file to process or signal completion."""
    idx = state.get("current_file_index", 0)
    files = state.get("modified_files", [])

    if idx >= len(files):
        # All files processed – go to handle retries
        return {"current_step": "handle_retries"}

    file_path = files[idx]
    kg_tool: CommentKGTool = state["config"]["kg_tool"]
    content = kg_tool.get_file_content(state["repository_id"], file_path)

    # Get nodes for this file from all_filtered_nodes
    all_nodes = state.get("all_filtered_nodes", [])
    file_nodes = [n for n in all_nodes if n["file_path"] == file_path]

    # Sort bottom‑up by start_line
    file_nodes.sort(
        key=lambda n: n.get("metadata", {}).get("start_line", 0),
        reverse=True,
    )

    logger.info(
        "CommentAgent: processing file %d/%d — %s with %d nodes",
        idx + 1, len(files), file_path, len(file_nodes)
    )

    return {
        "current_file_path": file_path,
        "current_file_content": content,
        "filtered_nodes": file_nodes,
        "current_node_index": 0,
        "current_retry_count": 0,
        "last_failure_reason": None,
        "pending_edits": [],
        "current_step": "process_node",
    }


# ============================================================================
# 7. Query KG for Nodes – kept for backward compatibility, but not used after refactor
# ============================================================================

async def query_kg_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """(Deprecated in new flow) Fetch all commentable code nodes for the current file."""
    kg_tool: CommentKGTool = state["config"]["kg_tool"]
    nodes = kg_tool.get_nodes_for_file(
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
# 8. Filter & Sort Nodes – kept, but not used after refactor
# ============================================================================

async def filter_nodes_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """(Deprecated) Apply rule-based decision engine."""
    engine: CommentDecisionEngine = state["config"]["decision_engine"]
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
# 9. Process Node (loop entry / node selection) – unchanged
# ============================================================================

async def process_node_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Pick the next node to comment or finalise this file."""
    idx = state.get("current_node_index", 0)
    nodes = state.get("filtered_nodes", [])

    if idx >= len(nodes):
        # All nodes in this file processed
        pending = state.get("pending_edits", [])
        if not pending:
            # No edits for this file – finalise immediately
            file_path = state["current_file_path"]
            file_results = list(state.get("file_results", []))
            file_results.append(
                FileResult(
                    file_path=file_path,
                    original_content="",
                    updated_content=state.get("current_file_content", ""),
                    patches=[],
                    nodes_processed=0,
                    nodes_skipped=len(state.get("filtered_nodes", [])),
                    errors=[],
                )
            )
            return {
                "file_results": file_results,
                "current_file_index": state.get("current_file_index", 0) + 1,
                "current_step": "process_file",
            }
        else:
            # There are edits – generate a batch diff
            logger.info(
                "CommentAgent: file %s done, %d edits pending – generating batch diff",
                state["current_file_path"], len(pending)
            )
            return {
                "current_step": "generate_batch_diff",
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
        "last_failure_reason": None,
        "current_step": "build_prompt",
    }


# ============================================================================
# 10. Build Prompt – unchanged
# ============================================================================

_COMMENT_SYSTEM_PROMPT = """
You are a code documentation specialist.

Your job: generate a single, precise comment for the given code element.

Rules
  Output ONLY the comment text — no code, no markdown fences, no explanations.
  Match the verbosity level specified.
  Use information from the semantic summary — do not invent behaviour.
  If parameters are listed, document them.
  Keep language natural and professional.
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
) -> Dict[str, Any]:
    """
    Assemble the LLM prompt for the current node.

    Uses:
      Node.name, Node.kind, Node.summary (SemanticSummary)
      Node.code_snippet (raw source — for context, NOT for parsing)
      Memories (style preferences from prior runs)
      Config (verbosity, style)
      Failure reason (if retrying)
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
        lines = snippet.split("\n")
        if len(lines) > 40:
            lines = lines[:40] + ["    # ... (truncated)"]
        code_ctx = "\n## Code (for context only — do NOT repeat it)\n\n" + "\n".join(lines) + "\n"

    # ── Failure reason (if retrying) ──
    failure_reason = state.get("last_failure_reason")
    failure_instruction = ""
    if failure_reason:
        failure_instruction = f"\n## Previous attempt was rejected because: {failure_reason}\nPlease address this issue in your new comment."

    prompt = f"""Generate a comment for this code element.
{failure_instruction}

## Element
  Kind: {node.get('kind', 'FUNCTION')}
  Name: {node.get('name', 'unknown')}
  Language: {comment_config['language']}
  URI: {node.get('uri', '')}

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
# 11. Generate Comment (LLM) – modified to use batch_comments
# ============================================================================

async def generate_comment_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Produce comment text – first check if we have a pre-generated comment from batch."""
    node = state["current_node"]
    batch_comments = state.get("batch_comments", {})

    # If we have a pre‑generated comment (and it's not empty), use it.
    # Strip any comment markers the LLM may have added — reflect_node expects raw text.
    if node["uri"] in batch_comments and batch_comments[node["uri"]]:
        comment_text = _strip_comment_markers(batch_comments[node["uri"]])
        return {
            "generated_comment": comment_text,
            "current_step": "reflect",
        }

    # Otherwise, fallback to individual generation (original code)
    llm = state["config"].get("llm")
    prompt = state.get("current_prompt", "")

    if llm is None:
        # Fallback: use the semantic summary purpose directly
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


def _strip_comment_markers(text: str) -> str:
    """
    Strip leading comment syntax markers from LLM-generated text so that
    reflect_node receives raw prose instead of pre-formatted comment text.

    Handles:
      - Javadoc / C-style block comments: /** ... */ and /* ... */
      - Line-comment prefixes:  // ...  # ...  -- ...  /// ...
      - Python docstring quotes: \"\"\" ... \"\"\"  or ''' ... '''
      - HTML/XML comments:  <!-- ... -->
      - Markdown code fences (``` ... ```)
    """
    t = text.strip()

    # Strip markdown code fences first
    if t.startswith("```"):
        lines = t.splitlines()
        # drop first and last fence lines
        inner = lines[1:] if len(lines) > 1 else lines
        if inner and inner[-1].strip() == "```":
            inner = inner[:-1]
        t = "\n".join(inner).strip()

    # Block markers: /** ... */ or /* ... */
    for open_m, close_m in [("/**", "*/"), ("/*", "*/"), ("<!--", "-->")]:
        if t.startswith(open_m) and t.endswith(close_m):
            inner = t[len(open_m):-len(close_m)].strip()
            # Strip leading " * " from each line (Javadoc style)
            cleaned_lines = []
            for line in inner.splitlines():
                s = line.strip()
                if s.startswith("* "):
                    s = s[2:]
                elif s == "*":
                    s = ""
                cleaned_lines.append(s)
            t = "\n".join(cleaned_lines).strip()
            return t

    # Python docstrings
    for q in ['"""', "'''"]:
        if t.startswith(q) and t.endswith(q) and len(t) > len(q) * 2:
            t = t[len(q):-len(q)].strip()
            return t

    # Line-comment prefixes (only if ALL non-empty lines share the same prefix)
    for prefix in ("/// ", "// ", "# ", "-- ", "/// ", "//! "):
        lines = t.splitlines()
        non_empty = [l for l in lines if l.strip()]
        if non_empty and all(l.lstrip().startswith(prefix.strip()) for l in non_empty):
            stripped = []
            for line in lines:
                s = line.lstrip()
                if s.startswith(prefix.strip()):
                    s = s[len(prefix.strip()):].lstrip()
                stripped.append(s)
            return "\n".join(stripped).strip()

    return t


# ============================================================================
# 12. Reflect / Quality Check – modified to handle retries via nodes_to_retry
# ============================================================================

def _basic_grammar_ok(text: str) -> bool:
    text = text.strip()
    if not text:
        return False
    if not text[0].isupper():
        return False
    if text[-1] not in {'.', '!', '?'}:
        return False
    return True


_PLACEHOLDERS = {"todo", "fixme", "your comment", "write a comment", "change this"}


def _contains_placeholder(text: str) -> bool:
    lower = text.lower()
    return any(p in lower for p in _PLACEHOLDERS)


def _has_comment_markers(text: str, language: str) -> bool:
    text = text.strip()
    if not text:
        return False
    if text.startswith("<!--") and text.endswith("-->"):
        return True
    lines = text.split("\n")
    markers = {
        "python": ('"""', "'''", "#"),
        "javascript": ("//", "/*"),
        "typescript": ("//", "/*"),
        "java": ("//", "/*"),
        "go": ("//", "/*"),
        "rust": ("//", "/*", "///", "//!", "/*!"),
        "c": ("//", "/*"),
        "cpp": ("//", "/*"),
        "csharp": ("//", "/*"),
        "ruby": ("#", "=begin"),
        "php": ("//", "#", "/*"),
        "swift": ("//", "/*"),
        "kotlin": ("//", "/*"),
        "shell": ("#",),
        "sql": ("--", "/*"),
        "html": ("<!--",),
        "xml": ("<!--",),
    }
    lang_markers = markers.get(language.lower(), ("//", "/*", "#", "<!--", "%"))
    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        if any(stripped.startswith(marker) for marker in lang_markers):
            return True
    return False


def _compute_cosine_similarity(vec_a: np.ndarray, vec_b: np.ndarray) -> float:
    norm_a = np.linalg.norm(vec_a)
    norm_b = np.linalg.norm(vec_b)
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return float(np.dot(vec_a, vec_b) / (norm_a * norm_b))


async def reflect_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Quality gate — deterministic checks + optional semantic similarity.

    If comment fails and came from batch, we add node to nodes_to_retry and skip.
    If comment passes, we proceed to store_edit.
    """
    comment_text = state.get("generated_comment", "")
    node = state["current_node"]
    comment_config = state["config"]
    max_retries = comment_config["max_retries"]
    retry_count = state.get("current_retry_count", 0)

    embedding_checker: Optional[EmbeddingRelevanceChecker] = comment_config.get("embedding_checker")
    embedding_model = comment_config.get("embedding_model")
    language = node.get("language") or comment_config["language"]
    relevance_threshold = comment_config.get("relevance_threshold", 0.5)

    reasons: List[str] = []

    # Basic checks
    if not comment_text or not comment_text.strip():
        reasons.append("Comment is empty")
    else:
        if len(comment_text) < 10:
            reasons.append("Comment is too short (<10 chars)")
        if len(comment_text) > 2000:
            reasons.append("Comment is too long (>2000 chars)")
        if _contains_placeholder(comment_text):
            reasons.append("Comment contains placeholder text (TODO/FIXME/etc.)")
        node_name = node.get("name", "")
        code = node.get("code_snippet", "")
        if node_name and comment_text.strip() == node_name:
            reasons.append("Comment is identical to the node name")
        if code:
            first_line = code.split("\n")[0].strip()
            if comment_text.strip() == first_line:
                reasons.append("Comment is identical to the first line of code")
        if comment_config.get("check_grammar", False) and not _basic_grammar_ok(comment_text):
            reasons.append("Comment fails basic grammar (capitalization/punctuation)")

        if _has_comment_markers(comment_text, language):
            reasons.append("Comment contains its own formatting markers (e.g., triple quotes, //)")

    # Semantic relevance (if available)
    if not reasons and comment_text:
        summary = node.get("summary", {})
        purpose = summary.get("purpose", "")
        if purpose:
            if embedding_checker is not None:
                try:
                    is_relevant, score = embedding_checker.is_relevant(
                        comment=comment_text,
                        reference=purpose,
                        threshold=relevance_threshold,
                    )
                    logger.info(
                        "CommentAgent [reflect] cosine similarity for %s '%s': %.4f (threshold=%.2f) → %s",
                        node.get("kind"), node.get("name"),
                        score, relevance_threshold,
                        "PASS" if is_relevant else "FAIL",
                    )
                    if not is_relevant:
                        reasons.append(f"Comment is not semantically relevant (similarity={score:.3f}, threshold={relevance_threshold})")
                except Exception as exc:
                    logger.warning("CommentAgent: EmbeddingRelevanceChecker failed: %s", exc)
            elif embedding_model is not None:
                try:
                    comment_emb = embedding_model.encode(comment_text, convert_to_numpy=True)
                    code_emb = node.get("code_embedding")
                    if code_emb is None:
                        code_emb = embedding_model.encode(purpose, convert_to_numpy=True)
                    if code_emb is not None:
                        sim = _compute_cosine_similarity(comment_emb, code_emb)
                        logger.info(
                            "CommentAgent [reflect] cosine similarity for %s '%s': %.4f (threshold=%.2f) → %s",
                            node.get("kind"), node.get("name"),
                            sim, relevance_threshold,
                            "PASS" if sim >= relevance_threshold else "FAIL",
                        )
                        if sim < relevance_threshold:
                            reasons.append(f"Comment is not semantically relevant (similarity={sim:.3f}, threshold={relevance_threshold})")
                except Exception as exc:
                    logger.warning("CommentAgent: embedding relevance check failed: %s", exc)

    # Decision
    if reasons:
        failure_reason = "; ".join(reasons)
        retry_count += 1
        if retry_count >= max_retries:
            logger.warning(
                "CommentAgent: max retries reached for %s '%s' — skipping",
                node.get("kind"), node.get("name")
            )
            # Move to next node without storing edit
            return {
                "current_retry_count": retry_count,
                "current_node_index": state.get("current_node_index", 0) + 1,
                "last_failure_reason": None,
                "current_step": "process_node",
            }
        else:
            # Comment failed but we have retries left.
            # If this comment came from batch, we can't easily regenerate just one node in the batch.
            # We'll add the node to nodes_to_retry and skip it for now.
            nodes_to_retry = list(state.get("nodes_to_retry", []))
            nodes_to_retry.append(node)
            logger.info(
                "CommentAgent: quality check failed for '%s' (%s) — added to retry list",
                node.get("name"), failure_reason
            )
            return {
                "current_retry_count": retry_count,
                "last_failure_reason": failure_reason,
                "nodes_to_retry": nodes_to_retry,
                "current_node_index": state.get("current_node_index", 0) + 1,
                "current_step": "process_node",
            }

    # All checks passed – resolve style and format the comment
    style_resolver: CommentStyleResolver = comment_config["style_resolver"]
    style = style_resolver.resolve_style(node, comment_config)
    formatted = style_resolver.format_comment(
        text=comment_text,
        style=style,
        language=language,
    )

    return {
        "last_failure_reason": None,
        "current_style": style,
        "formatted_comment": formatted,
        "current_step": "store_edit",
    }


# ============================================================================
# 13. Store Edit Node
# ============================================================================

async def store_edit_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Append the current node's edit to pending_edits and move to the next node.

    Stores the raw KG start_line — annotation-walking and offset adjustment
    both happen together in apply_batch_diff_node so they don't compound.
    """
    node = state["current_node"]
    style = state.get("current_style")
    formatted = state.get("formatted_comment")
    meta = node.get("metadata", {})
    raw_start_line = meta.get("start_line", 1)
    has_existing = meta.get("has_existing_comment", False)
    existing_start = meta.get("existing_comment_start_line")
    existing_end = meta.get("existing_comment_end_line")
    language = node.get("language") or state["config"].get("language", "python")

    edit = {
        "node_uri": node["uri"],
        "start_line": raw_start_line,   # raw — adjusted at apply time
        "language": language,
        "formatted_comment": formatted,
        "style": style,
        "replaced_existing": has_existing,
        "existing_start": existing_start,
        "existing_end": existing_end,
    }

    pending = list(state.get("pending_edits", []))
    pending.append(edit)

    logger.info(
        "CommentAgent: stored edit for %s '%s' at line %d (raw start_line=%d)",
        node.get("kind"), node.get("name"), raw_start_line,
    )

    return {
        "pending_edits": pending,
        "current_node_index": state.get("current_node_index", 0) + 1,
        "current_step": "process_node",
    }


# ============================================================================
# 14. Generate Batch Diff — REPLACED with offset-aware deterministic patching
# ============================================================================

async def generate_batch_diff_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Previously asked an LLM to produce a unified diff.  This was unreliable
    because the LLM did not account for the line-number offset introduced by
    each successive comment insertion, causing every diff to be rejected by
    unidiff with "Hunk is shorter/longer than expected".

    This step is now a no-op redirect — all work is done in apply_batch_diff_node
    using the deterministic PatchApplicator so we bypass the LLM diff entirely.
    """
    logger.debug(
        "CommentAgent: skipping LLM diff generation for %s — using deterministic patching",
        state.get("current_file_path"),
    )
    return {
        "generated_diff": "",   # empty → apply_batch_diff_node goes straight to fallback
        "current_step": "apply_batch_diff",
    }


# ============================================================================
# 15. Apply Batch Diff — deterministic offset-aware sequential patching
# ============================================================================

async def apply_batch_diff_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Apply all pending edits for the current file using the deterministic
    PatchApplicator.

    Key fix (Bug 1): edits are sorted top-to-bottom and a running line offset
    is maintained so that each successive insertion uses the *correct* line
    number in the already-modified content, not the original KG start_line.

    This replaces the previous LLM-diff approach which failed on every run
    because it generated @@ hunk headers without accounting for line shifts.
    """
    patch_applicator: PatchApplicator = state["config"]["patch_applicator"]
    # Use the *original* file content fetched from the KG (before any edits
    # this session) so we always start from a known-good baseline.
    original = state.get("current_file_content", "")
    pending = state.get("pending_edits", [])
    file_path = state["current_file_path"]

    # Sort top-to-bottom so offset arithmetic is straightforward.
    sorted_edits = sorted(pending, key=lambda e: e["start_line"])

    content = original
    patches: List[CommentPatch] = []
    line_offset = 0  # accumulated line shift from previous insertions

    for edit in sorted_edits:
        # Step 1: apply the running offset to get the line number in the
        # current (already-modified) content.
        offset_line = edit["start_line"] + line_offset

        if (edit["replaced_existing"]
                and edit.get("existing_start") is not None
                and edit.get("existing_end") is not None):
            # Replace existing comment range — adjust range with current offset
            adj_start = edit["existing_start"] + line_offset
            adj_end = edit["existing_end"] + line_offset
            old_line_count = adj_end - adj_start + 1
            new_line_count = edit["formatted_comment"].count("\n") + 1
            content = patch_applicator.replace_range(
                content,
                start_line=adj_start,
                end_line=adj_end,
                new_text=edit["formatted_comment"],
            )
            line_offset += new_line_count - old_line_count
            adjusted_line = adj_start
        else:
            # Step 2: walk above annotations on the *current* content so the
            # Javadoc lands above the whole annotation stack.  This must happen
            # AFTER adding the offset so both adjustments reference the same
            # (already-modified) line numbers and never compound incorrectly.
            language = edit.get("language", "java")
            adjusted_line = _find_insert_line(content, offset_line, language)

            patch = CommentPatch(
                node_uri=edit["node_uri"],
                file_path=file_path,
                insert_at_line=adjusted_line,
                comment_text=edit["formatted_comment"],
                comment_style=edit["style"],
                replaced_existing=edit["replaced_existing"],
            )
            content = patch_applicator.apply_patch(content, patch)

            # Count actual lines inserted (comment + possible leading blank line
            # added by apply_patch's Javadoc hygiene logic).
            inserted_lines = edit["formatted_comment"].count("\n") + 1
            # apply_patch may prepend a blank line for Javadoc — account for it.
            if edit["formatted_comment"].strip().startswith("/**"):
                # Check if preceding line in content-before-insert was non-empty
                pre_lines = content.split("\n")
                pre_idx = adjusted_line - 1
                if 0 < pre_idx < len(pre_lines) and pre_lines[pre_idx - 1].strip() != "":
                    inserted_lines += 1  # the blank separator line
            line_offset += inserted_lines

        patches.append(
            CommentPatch(
                node_uri=edit["node_uri"],
                file_path=file_path,
                insert_at_line=adjusted_line,   # actual line used after offset+annotation walk
                comment_text=edit["formatted_comment"],
                comment_style=edit["style"],
                replaced_existing=edit["replaced_existing"],
            )
        )

    all_patches = list(state.get("all_patches", []))
    all_patches.extend(patches)

    file_results = list(state.get("file_results", []))
    file_results.append(
        FileResult(
            file_path=file_path,
            original_content="",
            updated_content=content,
            patches=patches,
            nodes_processed=len(pending),
            nodes_skipped=0,
            errors=[],
        )
    )

    logger.info("CommentAgent: applied %d edits to %s", len(pending), file_path)

    return {
        "current_file_content": content,
        "all_patches": all_patches,
        "file_results": file_results,
        "pending_edits": [],
        "current_file_index": state.get("current_file_index", 0) + 1,
        "current_step": "process_file",
    }




# ============================================================================
# 16. Handle Retries — regenerates failed nodes individually
# ============================================================================

async def handle_retries_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Regenerate comments individually for nodes that failed the batch quality gate.

    For each node in nodes_to_retry:
      1. Call the LLM individually with the full build_prompt logic.
      2. Run the same quality checks.
      3. If the comment passes, apply it directly via PatchApplicator (no diff needed).
      4. If it still fails after max_retries attempts, log and skip.

    Results are merged into file_results / all_patches so the final summary is accurate.
    """
    nodes_to_retry: List[KGNodeData] = state.get("nodes_to_retry", [])

    if not nodes_to_retry:
        return {"current_step": "update_memories"}

    logger.info("CommentAgent: retrying %d nodes individually", len(nodes_to_retry))

    comment_config = state["config"]
    llm = comment_config.get("llm")
    style_resolver: CommentStyleResolver = comment_config["style_resolver"]
    patch_applicator: PatchApplicator = comment_config["patch_applicator"]
    max_retries: int = comment_config.get("max_retries", 2)
    embedding_checker = comment_config.get("embedding_checker")
    embedding_model = comment_config.get("embedding_model")
    relevance_threshold = comment_config.get("relevance_threshold", 0.5)

    # Build a mutable map of file_path -> current content so we can apply
    # patches to the already-updated content from the main flow.
    file_content_map: Dict[str, str] = {}
    for fr in state.get("file_results", []):
        file_content_map[fr["file_path"]] = fr["updated_content"]

    new_patches: List[CommentPatch] = []

    for node in nodes_to_retry:
        file_path = node.get("file_path", "")
        language = node.get("language") or comment_config.get("language", "python")
        meta = node.get("metadata", {})
        start_line = meta.get("start_line", 1)

        # Build a minimal prompt for this node
        summary = node.get("summary", {})
        purpose = summary.get("purpose", "No purpose available")
        feature_domain = summary.get("feature_domain", "")
        verbosity_instruction = _VERBOSITY_INSTRUCTIONS.get(
            comment_config.get("verbosity", CommentVerbosity.STANDARD),
            _VERBOSITY_INSTRUCTIONS[CommentVerbosity.STANDARD],
        )
        snippet = node.get("code_snippet", "")
        snippet_lines = snippet.split("\n")
        if len(snippet_lines) > 40:
            snippet_lines = snippet_lines[:40] + ["    # ... (truncated)"]
        code_ctx = "\n## Code (for context only)\n\n" + "\n".join(snippet_lines) + "\n"

        prompt = f"""Generate a comment for this code element.

## Element
  Kind: {node.get('kind', 'FUNCTION')}
  Name: {node.get('name', 'unknown')}
  Language: {language}
  URI: {node.get('uri', '')}

## Semantic Summary
  Purpose: {purpose}
  {f'Domain: {feature_domain}' if feature_domain else ''}

## Verbosity
  {verbosity_instruction}
{code_ctx}
"""

        comment_text = ""
        passed = False

        for attempt in range(max_retries):
            if llm is None:
                comment_text = purpose
            else:
                messages = [
                    SystemMessage(content=_COMMENT_SYSTEM_PROMPT),
                    HumanMessage(content=prompt),
                ]
                try:
                    response = await llm.ainvoke(messages)
                    comment_text = response.content.strip()
                except Exception as exc:
                    logger.error(
                        "CommentAgent retry: LLM call failed for '%s': %s",
                        node.get("name"), exc,
                    )
                    comment_text = ""

            # Quick quality checks (mirrors reflect_node)
            reasons: List[str] = []
            if not comment_text or len(comment_text.strip()) < 10:
                reasons.append("empty or too short")
            elif _contains_placeholder(comment_text):
                reasons.append("placeholder text")
            elif _has_comment_markers(comment_text, language):
                # Try stripping markers before giving up
                comment_text = _strip_comment_markers(comment_text)
                if _has_comment_markers(comment_text, language):
                    reasons.append("still contains comment markers after strip")

            if not reasons and embedding_checker is not None:
                try:
                    is_relevant, score = embedding_checker.is_relevant(
                        comment=comment_text,
                        reference=purpose,
                        threshold=relevance_threshold,
                    )
                    logger.info(
                        "CommentAgent [retry] cosine similarity for %s '%s' (attempt %d): %.4f (threshold=%.2f) → %s",
                        node.get("kind"), node.get("name"),
                        attempt + 1, score, relevance_threshold,
                        "PASS" if is_relevant else "FAIL",
                    )
                    if not is_relevant:
                        reasons.append(f"not semantically relevant (score={score:.3f})")
                except Exception as exc:
                    logger.warning("CommentAgent retry: embedding check failed: %s", exc)

            if not reasons:
                passed = True
                break

            logger.info(
                "CommentAgent retry attempt %d/%d failed for '%s': %s",
                attempt + 1, max_retries, node.get("name"), "; ".join(reasons),
            )
            # Amend prompt with failure reason for next attempt
            prompt += f"\n## Previous attempt rejected: {'; '.join(reasons)}\nPlease fix.\n"

        if not passed:
            logger.warning(
                "CommentAgent: giving up on '%s' after %d retry attempts",
                node.get("name"), max_retries,
            )
            continue

        # Format and apply the comment deterministically
        style = style_resolver.resolve_style(node, comment_config)
        formatted = style_resolver.format_comment(
            text=comment_text,
            style=style,
            language=language,
        )

        # Adjust insert_at_line for Java/Kotlin: walk above annotation lines
        insert_line = _find_insert_line(
            file_content_map.get(file_path, ""),
            start_line,
            language,
        )

        patch = CommentPatch(
            node_uri=node["uri"],
            file_path=file_path,
            insert_at_line=insert_line,
            comment_text=formatted,
            comment_style=style,
            replaced_existing=meta.get("has_existing_comment", False),
        )

        current_content = file_content_map.get(file_path, "")
        updated_content = patch_applicator.apply_patch(current_content, patch)
        file_content_map[file_path] = updated_content
        new_patches.append(patch)

        logger.info(
            "CommentAgent retry: successfully commented '%s' at line %d",
            node.get("name"), insert_line,
        )

    # Merge updated content back into file_results
    file_results = list(state.get("file_results", []))
    for fr in file_results:
        if fr["file_path"] in file_content_map:
            # FileResult is a TypedDict — rebuild it with updated content
            fr["updated_content"] = file_content_map[fr["file_path"]]

    all_patches = list(state.get("all_patches", [])) + new_patches

    return {
        "file_results": file_results,
        "all_patches": all_patches,
        "nodes_to_retry": [],
        "current_step": "update_memories",
    }


# ============================================================================
# 17. Update Memories (unchanged)
# ============================================================================

async def update_memories_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Optionally store run metadata into LangMem for future runs."""
    store = state["config"].get("store")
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


# ============================================================================
# 18. Apply Patch (kept as fallback, not used in main flow)
# ============================================================================

async def apply_patch_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Fallback deterministic patching."""
    style_resolver: CommentStyleResolver = state["config"]["style_resolver"]
    patch_applicator: PatchApplicator = state["config"]["patch_applicator"]

    node = state["current_node"]
    comment_config = state["config"]
    comment_text = state.get("formatted_comment", "")
    style = state.get("current_style", "docstring")
    language = node.get("language") or comment_config["language"]
    if not comment_text:
        comment_text = state.get("generated_comment", "")
        comment_text = style_resolver.format_comment(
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
        comment_text=comment_text,
        comment_style=style,
        replaced_existing=meta.get("has_existing_comment", False),
    )

    updated_content = patch_applicator.apply_patch(
        state.get("current_file_content", ""),
        patch,
    )

    all_patches = list(state.get("all_patches", []))
    all_patches.append(patch)

    logger.info(
        "CommentAgent: patched %s '%s' at line %d (fallback)",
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