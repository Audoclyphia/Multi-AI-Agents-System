"""Node functions for Comment Agent workflow.

Each node is a plain async function: ``async def node(state, config)``.

Flow:
  initialize_repository → retrieve_memories → resolve_nodes_from_uris →
    collect_all_nodes → prepare_batches → generate_batch_comments (loop) →
    process_file (per file) → process_node → build_prompt → generate_comment →
    reflect → store_edit → ... → generate_batch_diff → apply_batch_diff → next file →
    handle_retries → update_memories → complete
"""

from __future__ import annotations
import difflib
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
from app.agents.DocSynthesizer import memory_manager
from app.agents.DocSynthesizer import langmem_manager

logger = logging.getLogger(__name__)


_MAX_SNIPPET_CHARS = 1_200
_MAX_BATCH_PROMPT_CHARS = 28_000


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
    # Languages where decorators/annotations sit ABOVE the declaration line.
    # Python uses @decorator, C# uses [Attribute], others use @annotation.
    annotation_langs = {"java", "kotlin", "typescript", "javascript", "python", "csharp", "cs"}
    if language.lower() not in annotation_langs or not file_content:
        return start_line

    lines = file_content.splitlines()
    # Convert to 0-based index, clamped to valid range
    idx = max(0, min(start_line - 1, len(lines) - 1))

    # Walk upward while the line is an annotation/decorator/attribute or blank.
    # Java/Kotlin/TS/JS use @annotation, Python uses @decorator, C# uses [Attribute].
    while idx > 0:
        prev = lines[idx - 1].strip()
        if prev.startswith("@") or prev.startswith("[") or prev == "":
            idx -= 1
        else:
            break

    # Return 1-based line: insert BEFORE the first annotation
    return idx + 1


def _find_declaration_line(file_content: str, start_line: int, language: str) -> int:
    """
    Return the line number of the actual declaration (class / method / function).

    `start_line` from the KG often points at the first decorator/annotation
    above the declaration.  For inline comments we want to append to the real
    declaration line itself — the `public class ...` or `def foo(...)` line.

    Walks FORWARD from start_line, skipping decorator/annotation/attribute lines
    and blank lines, until it hits the first real code line.

    Covers:
      Java/Kotlin/TS/JS  — @annotation
      Python             — @decorator
      C#                 — [Attribute]

    For all other languages start_line is returned unchanged.
    """
    lang = language.lower()
    annotation_langs = {"java", "kotlin", "typescript", "javascript", "python", "csharp", "cs"}
    if lang not in annotation_langs or not file_content:
        return start_line

    lines = file_content.splitlines()
    idx = max(0, min(start_line - 1, len(lines) - 1))

    if lang == "python":
        stripped = lines[idx].strip()

        # If start_line already points to a def/class, return it.
        if stripped.startswith("def ") or stripped.startswith("class ") or stripped.startswith("async def "):
            return idx + 1

        # If start_line points at a decorator, walk forward to the declaration.
        if stripped.startswith("@"):
            j = idx
            while j < len(lines):
                s = lines[j].strip()
                if s == "" or s.startswith("@"):
                    j += 1
                    continue
                if s.startswith("def ") or s.startswith("class ") or s.startswith("async def "):
                    return j + 1
                break

        # Otherwise, walk upward to find the nearest def/class line.
        current_indent = len(lines[idx]) - len(lines[idx].lstrip())
        for i in range(idx - 1, -1, -1):
            s = lines[i].strip()
            if s == "" or s.startswith("@"):
                continue
            indent = len(lines[i]) - len(lines[i].lstrip())
            if (s.startswith("def ") or s.startswith("class ") or s.startswith("async def ")) and indent < current_indent:
                return i + 1

        # Fall back to the original line if nothing is found.
        return idx + 1

    # Walk forward past annotations/decorators/attributes and blank lines
    while idx < len(lines):
        stripped = lines[idx].strip()
        if stripped.startswith("@") or stripped.startswith("[") or stripped == "":
            idx += 1
        else:
            break

    return idx + 1  # 1-based

async def retrieve_memories_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Load past comment-generation memories and LangMem procedural rules.

    LangMem is the single source of truth for both episodic (raw events)
    and procedural (consolidated rules) memories.  user_preferences are
    still read through memory_manager because LangMem has no equivalent.
    
    Note: Episodic memory is retrieved in bulk here. Similarity-based filtering
    happens per-node in build_prompt using search_episodic_similar for efficiency.
    """
    store = state["config"].get("store")
    repository_id = state["repository_id"]
    user_id = state.get("user_id")
    project_id = state.get("project_id") or repository_id
    language = state["config"].get("language", "python")

    # ── User preferences (only memory_manager handles this) ───────────────
    user_prefs: List[Dict] = []
    if store is not None and user_id:
        try:
            user_prefs = await memory_manager.read_user_preferences(store, user_id)
        except Exception as exc:
            logger.warning("CommentAgent: failed to retrieve user prefs: %s", exc)

    # ── LangMem: single source of truth for all memory ────────────────────
    procedural_rules: List[Dict] = []
    episodic_examples: List[Dict] = []
    if store is not None:
        try:
            # Retrieve procedural rules and semantic entries (no similarity needed)
            langmem_ctx = await langmem_manager.read_memories_for_agent(
                store=store,
                project_id=project_id,
                repo_id=repository_id,
                agent_name="comment",
                doc_type="comment",
                language=language,
                user_id=user_id,
                use_similarity=False,  # Episodic filtered per-node later
            )
            # Procedural rules: distilled by LangMem's consolidation LLM
            procedural_rules = (
                langmem_ctx.get("procedural_project", [])
                + langmem_ctx.get("procedural_global", [])
            )
            # Episodic entries: retrieved in bulk, filtered per-node for efficiency
            episodic_examples = langmem_ctx.get("episodic", [])
            logger.info(
                "CommentAgent: LangMem retrieved %d procedural rules, %d episodic events (bulk)",
                len(procedural_rules), len(episodic_examples),
            )
        except Exception as exc:
            logger.warning("CommentAgent: failed to retrieve LangMem memories: %s", exc)

    flat_memories = langmem_manager.episodic_entries_to_comment_memories(
        episodic_examples,
        default_language=language,
    )

    return {
        "memories": flat_memories,
        "user_preferences": user_prefs,
        "procedural_rules": procedural_rules,
        "current_step": "resolve_nodes_from_uris",
    }


# ============================================================================
# 3. Resolve Nodes from URIs (replaces get_modified_files)
# ============================================================================

def _extract_relative_path(uri: str, repo_id: str) -> str:
    """Extract relative file path from a node URI or a file path that might be a URI."""
    if not uri:
        return ""
    # Strip the fragment identifier (#...)
    path_part = uri.split("#")[0]
    # Strip repo_id prefix if present
    if repo_id:
        repo_prefix = repo_id
        if not repo_prefix.endswith("/"):
            repo_prefix += "/"
        if path_part.startswith(repo_prefix):
            return path_part[len(repo_prefix):]
    # Fallback: remove prefix repo:// and then skip owner/repo
    clean_path = path_part.removeprefix("repo://")
    if "://" in clean_path or not clean_path:
        return clean_path
    parts = clean_path.split("/")
    if len(parts) > 2:
        return "/".join(parts[2:])
    return clean_path


def _truncate_snippet(snippet: str, max_chars: int = _MAX_SNIPPET_CHARS) -> str:
    """Keep batch prompts bounded while preserving the start and end of long snippets."""
    if len(snippet) <= max_chars:
        return snippet

    marker = "\n    # ... (truncated) ...\n"
    available = max_chars - len(marker)
    if available <= 0:
        return snippet[:max_chars]

    head_chars = max(1, available // 2)
    tail_chars = max(1, available - head_chars)
    return snippet[:head_chars] + marker + snippet[-tail_chars:]

async def resolve_nodes_from_uris_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Fetch full node data from the KG for each input URI,
    then derive the unique set of files those nodes belong to.

    This is the main input step — the agent works on these URIs only.
    """
    kg_tool: CommentKGTool = state["config"]["kg_tool"]
    input_uris = state["input_node_uris"]
    repo_id = state.get("repository_id", "")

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

    # Derive unique file paths from the resolved nodes first to prevent function URIs as file paths.
    derived_files = []
    seen_files = set()
    
    # Map input_files to preserve their existing fields (language, state, content)
    input_files_dict = {}
    for f in state.get("input_files") or []:
        if isinstance(f, dict) and f.get("path"):
            input_files_dict[f["path"]] = f
            normalized_p = _extract_relative_path(f["path"], repo_id)
            input_files_dict[normalized_p] = f

    for node in resolved_nodes:
        f_path = node.get("file_path")
        if f_path and f_path not in seen_files:
            seen_files.add(f_path)
            matching_file = input_files_dict.get(f_path)
            if matching_file:
                # Retain the exact dict structure
                derived_files.append(matching_file)
            else:
                derived_files.append({
                    "path": f_path,
                    "language": node.get("language") or "",
                    "state": "MODIFIED",
                })

    # Fallback to input_files if no nodes resolved successfully
    if not derived_files:
        for f in state.get("input_files") or []:
            if isinstance(f, dict) and f.get("path"):
                p = _extract_relative_path(f["path"], repo_id)
                derived_files.append({
                    "path": p,
                    "language": f.get("language") or "",
                    "state": f.get("state") or "MODIFIED",
                })
            elif isinstance(f, str):
                p = _extract_relative_path(f, repo_id)
                derived_files.append({
                    "path": p,
                    "language": "",
                    "state": "MODIFIED",
                })

    modified_files = derived_files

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

    # One-time print so the user can see embedding status without per-node noise
    embedding_checker = comment_config.get("embedding_checker")
    relevance_threshold = comment_config.get("relevance_threshold", 0.5)
    if embedding_checker is not None:
        print(f"  [embedding] checker wired ✅ — threshold={relevance_threshold}, check runs in reflect_node")
    else:
        print(f"  [embedding] checker NOT wired ❌ — semantic check will be skipped")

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
        "memory_entries": [],   # accumulates good_example / failure_pattern entries this run
        "current_step": "prepare_batches",
    }

# ============================================================================
# 4. Prepare Batches
# ============================================================================

async def prepare_batches_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """Group all_filtered_nodes by file_path and split into initial batches.

    Prompt assembly can further subdivide oversized batches at runtime if a
    generated prompt still exceeds the batch token budget.
    """
    all_nodes = state.get("all_filtered_nodes", [])
    comment_config = state["config"]
    BATCH_SIZE = max(1, int(comment_config.get("batch_size", 20)))

    # Group by file_path (assume metadata contains "file_path")
    files = {}
    for node in all_nodes:
        file_path = node.get("file_path")
        files.setdefault(file_path, []).append(node)

    # Create batches per file (no sorting needed for generation)
    batches = []
    for file_path, nodes in files.items():
        for i in range(0, len(nodes), BATCH_SIZE):
            batches.append(nodes[i:i+BATCH_SIZE])

    logger.info("CommentAgent: created %d batches for comment generation", len(batches))

    return {
        "batches": batches,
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
    batches = state["batches"]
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
    memories = list(state.get("memories", [])) + list(state.get("memory_entries", []))
    store = state["config"].get("store")
    repository_id = state["repository_id"]
    project_id = state.get("project_id") or repository_id

    # ── Build per-node memory context using purpose similarity ────────────────
    # For each node, find the memory entries whose purpose is most similar
    # to that node's purpose — so examples are actually relevant, not just
    # same-kind or same-language.
    embedding_checker = state["config"].get("embedding_checker")
    relevance_threshold = state["config"].get("relevance_threshold", 0.4)

    async def _get_relevant_memories(node_purpose: str, function_name: Optional[str] = None) -> tuple:
        """Return (good_examples, failure_patterns) most relevant to node_purpose.
        
        Uses similarity-based search from langmem_manager for efficiency.
        Falls back to in-memory filtering if similarity search fails.
        """
        if not node_purpose:
            return [], []
        
        # Try similarity-based search first
        if store is not None:
            try:
                similar_episodic = await langmem_manager.search_episodic_similar(
                    store=store,
                    project_id=project_id,
                    repo_id=repository_id,
                    query_purpose=node_purpose,
                    function_name=function_name,
                    limit=10,
                )
                # Convert to flat memory format
                flat_similar = langmem_manager.episodic_entries_to_comment_memories(
                    similar_episodic,
                    default_language=state["config"].get("language", "python"),
                )
                good = [m for m in flat_similar if m.get("type") == "good_example"][:2]
                failures = [m for m in flat_similar if m.get("type") == "failure_pattern"][:1]
                if good or failures:
                    return good, failures
            except Exception as exc:
                logger.warning("CommentAgent: similarity search failed, falling back to in-memory filtering: %s", exc)
        
        # Fallback: use in-memory filtering with existing memories
        if not memories:
            return [], []

        scored = []
        for m in memories:
            m_purpose = m.get("purpose", "")
            if not m_purpose:
                continue
            if embedding_checker is not None:
                try:
                    _, score = embedding_checker.is_relevant(
                        comment=node_purpose,
                        reference=m_purpose,
                        threshold=relevance_threshold,
                    )
                    scored.append((score, m))
                except Exception:
                    pass
            else:
                # No embedding checker — fall back to same kind only
                scored.append((0.0, m))

        scored.sort(key=lambda x: x[0], reverse=True)
        sorted_entries = [m for _, m in scored]

        good     = [m for m in sorted_entries if m.get("type") == "good_example"][:2]
        failures = [m for m in sorted_entries if m.get("type") == "failure_pattern"][:1]
        return good, failures

    # Build prompt for all nodes in this batch
    nodes_section = []
    for node in batch:
        summary = node.get("summary", {})
        purpose = summary.get("purpose", "No purpose available")
        snippet = _truncate_snippet(node.get("code_snippet", ""))
        lang    = node.get("language", "text")

        # Per-node memory: find examples relevant to THIS node's purpose
        good, failures = await _get_relevant_memories(purpose, function_name=node.get("name"))
        node_memory = ""
        if good:
            ex = "\n".join(
                f'    - Purpose: "{m.get("purpose","")[:80]}"\n'
                f'      Comment: "{m.get("comment","")[:150]}"'
                for m in good
            )
            node_memory += f"\n  Similar good examples:\n{ex}"
        if failures:
            fa = "\n".join(
                f'    - Failed because: {m.get("failure_reason","")}\n'
                f'      Bad comment: "{m.get("bad_comment","")[:100]}"'
                for m in failures
            )
            node_memory += f"\n  What NOT to do:\n{fa}"

        nodes_section.append(f"""
Node URI: {node['uri']}
Kind: {node['kind']}
Name: {node['name']}
Purpose: {purpose}{node_memory}
Code snippet:
```{lang}
{snippet}
```
""")

    qa_feedback = state.get("qa_feedback")
    feedback_text = ""
    if qa_feedback:
        issues = "\n".join(f"- {issue}" for issue in qa_feedback.get("issues", []))
        feedback_text = (
            f"\n\n### ⚠️ PREVIOUS QA FEEDBACK ⚠️\n"
            f"Your previous attempt failed Quality Assurance validation.\n"
            f"You MUST fix the following issues:\n"
            f"{issues}\n\n"
        )

    # ── LangMem procedural rules — injected as hard constraints ──────────
    procedural_rules = state.get("procedural_rules", [])
    procedural_ctx = ""
    if procedural_rules:
        rules_text = "\n".join(
            f"  - [{r.get('context', '')}] {r.get('instruction', r.get('rule', ''))}"
            for r in procedural_rules
            if isinstance(r, dict)
        )
        procedural_ctx = (
            f"\n\n### Rules You MUST Follow (learned from past failures)\n"
            f"{rules_text}\n"
        )

    prompt = f"""Generate a documentation comment for each of the following code elements.{feedback_text}{procedural_ctx}
Output a JSON object where keys are node URIs and values are the comment text.
Do not include any other text.

{chr(10).join(nodes_section)}
"""

    batch_updates: Dict[str, Any] = {}
    if len(prompt) > _MAX_BATCH_PROMPT_CHARS and len(batch) > 1:
        logger.warning(
            "Batch %d prompt too large (%d chars) — splitting batch before LLM call",
            idx,
            len(prompt),
        )
        half = len(batch) // 2 or 1
        batches = list(state.get("batches", []))
        batches.insert(idx + 1, batch[half:])
        batch = batch[:half]
        nodes_section = nodes_section[:half]
        prompt = f"""Generate a documentation comment for each of the following code elements.{feedback_text}
Output a JSON object where keys are node URIs and values are the comment text.
Do not include any other text.

{chr(10).join(nodes_section)}
"""
        batch_updates["batches"] = batches

    messages = [
        SystemMessage(content=(
            "You are a code documentation specialist. "
            "Output ONLY a valid JSON object — no markdown fences, no preamble, no trailing text. "
            "Write comments that are specific to the code, not generic descriptions."
        )),
        HumanMessage(content=prompt)
    ]

    try:
        # Bind a smaller max_tokens (4096) to prevent sum(input+output) context length limit errors on large prompts
        response = await llm.bind(max_tokens=4096).ainvoke(messages)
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
        exc_str = str(e)
        logger.error("Batch comment generation failed for batch %d: %s", idx, exc_str)
        # If API is fundamentally broken (e.g., HTTP 400 routing error, rate limit, etc.)
        if "400" in exc_str or "Provider returned error" in exc_str or "BadRequestError" in exc_str:
            return {
                "error": f"Fatal API error in batch generation: {exc_str}",
                "current_step": "update_memories"
            }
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
        **batch_updates,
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

    file_path = files[idx].get("path")

    # Pulling content from the Orchestrator's file payload
    input_files = state.get("input_files", [])
    content = ""
    for f in input_files:
        # Account for both 'filename' (gRPC payload style) and 'path'
        f_name = f.get("path") or f.get("filename")
        if f_name:
            if "://" in f_name or "#" in f_name:
                f_name = _extract_relative_path(f_name, state.get("repository_id", ""))
            if f_name == file_path:
                content = f.get("content", "")
                break

    if not content:
        logger.warning("CommentAgent: %s missing from orchestrator file payload", file_path)
        kg_tool: CommentKGTool = state["config"]["kg_tool"]
        content = kg_tool.get_file_content(state["repository_id"], file_path)
        if not content:
            logger.warning("CommentAgent: %s missing from KG file content", file_path)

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
    memories = list(state.get("memories", [])) + list(state.get("memory_entries", []))
    user_prefs = state.get("user_preferences", [])

    summary = node.get("summary", {})
    purpose = summary.get("purpose", "No purpose available")
    feature_domain = summary.get("feature_domain", "")

    # ── User Preferences Context ──
    user_pref_ctx = ""
    if user_prefs:
        user_pref_ctx = memory_manager.build_user_preference_context(user_prefs)
        if user_pref_ctx:
            user_pref_ctx = "\n" + user_pref_ctx + "\n"

    # ── Memory context — find examples relevant to THIS node's purpose ────────
    memory_ctx = ""
    if memories:
        embedding_checker = comment_config.get("embedding_checker")
        relevance_threshold = comment_config.get("relevance_threshold", 0.4)

        scored = []
        for m in memories:
            m_purpose = m.get("purpose", "")
            if not m_purpose:
                continue
            if embedding_checker is not None:
                try:
                    _, score = embedding_checker.is_relevant(
                        comment=purpose,
                        reference=m_purpose,
                        threshold=relevance_threshold,
                    )
                    scored.append((score, m))
                except Exception:
                    pass
            else:
                scored.append((0.0, m))

        scored.sort(key=lambda x: x[0], reverse=True)
        sorted_entries = [m for _, m in scored]

        good     = [m for m in sorted_entries if m.get("type") == "good_example"][:2]
        failures = [m for m in sorted_entries if m.get("type") == "failure_pattern"][:1]

        sections = []
        if good:
            ex = "\n".join(
                f'  - Purpose: "{m.get("purpose","")[:80]}"\n'
                f'    Comment: "{m.get("comment","")[:150]}"'
                for m in good
            )
            sections.append(f"## Good Comment Examples (similar nodes)\n{ex}")
        if failures:
            fa = "\n".join(
                f'  - Failed because: {m.get("failure_reason","")}\n'
                f'    Bad comment: "{m.get("bad_comment","")[:100]}"'
                for m in failures
            )
            sections.append(f"## What NOT to do (past failures on similar nodes)\n{fa}")

        if sections:
            memory_ctx = "\n" + "\n\n".join(sections) + "\n"

    verbosity_instruction = _VERBOSITY_INSTRUCTIONS.get(
        comment_config["verbosity"],
        _VERBOSITY_INSTRUCTIONS[CommentVerbosity.STANDARD],
    )

    # ── Optional: include a truncated code_snippet for context ──
    code_ctx = ""
    snippet = node.get("code_snippet", "")
    if snippet:
        lines = snippet.split("\n")
        # Defensive: truncate extremely long snippets to keep prompt within context budget
        if len(lines) > 80:
            lines = lines[:80] + ["... [code truncated for length] ..."]
        code_ctx = "\n## Code (for context only — do NOT repeat it)\n\n" + "\n".join(lines) + "\n"

    # ── Failure reason (if retrying) ──
    failure_reason = state.get("last_failure_reason")
    failure_instruction = ""
    if failure_reason:
        failure_instruction = f"\n## Previous attempt was rejected because: {failure_reason}\nPlease address this issue in your new comment."

    qa_feedback = state.get("qa_feedback")
    feedback_text = ""
    if qa_feedback:
        issues = "\n".join(f"- {issue}" for issue in qa_feedback.get("issues", []))
        feedback_text = (
            f"\n\n## ⚠️ PREVIOUS QA FEEDBACK ⚠️\n"
            f"Your previous attempt failed Quality Assurance validation.\n"
            f"You MUST fix the following issues:\n"
            f"{issues}\n"
        )

    # ── LangMem procedural rules — injected as hard constraints ──────────
    procedural_rules = state.get("procedural_rules", [])
    procedural_ctx = ""
    if procedural_rules:
        rules_text = "\n".join(
            f"  - [{r.get('context', '')}] {r.get('instruction', r.get('rule', ''))}"
            for r in procedural_rules
            if isinstance(r, dict)
        )
        procedural_ctx = f"\n## Rules You MUST Follow (learned from past failures)\n{rules_text}\n"

    prompt = f"""Generate a comment for this code element.
{failure_instruction}{feedback_text}
{user_pref_ctx}{procedural_ctx}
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
    retry_count = state.get("current_retry_count", 0)

    # If we have a pre‑generated comment (and it's not empty), use it.
    # Strip any comment markers the LLM may have added — reflect_node expects raw text.
    if retry_count == 0 and node["uri"] in batch_comments and batch_comments[node["uri"]]:
        raw_comment = batch_comments[node["uri"]]
        if isinstance(raw_comment, dict):
            raw_comment = raw_comment.get("comment", raw_comment.get("text", str(raw_comment)))
        elif not isinstance(raw_comment, str):
            raw_comment = str(raw_comment)
            
        comment_text = _strip_comment_markers(raw_comment)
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
        is_fatal_error = False
    except Exception as exc:
        exc_str = str(exc)
        logger.error("CommentAgent: LLM generation failed: %s", exc_str)
        comment_text = ""
        # Detect deterministic provider/configuration errors (e.g., HTTP 400, "Provider returned error")
        is_fatal_error = "400" in exc_str or "Provider returned error" in exc_str or "BadRequestError" in exc_str

    result = {
        "generated_comment": comment_text,
        "current_step": "reflect",
    }
    
    if is_fatal_error:
        # Halt the agent across all nodes/files instantly.
        result["error"] = f"Fatal LLM API Error: {exc_str}"

    return result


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
        code_snippet = node.get("code_snippet", "")
        if code_snippet:
            if embedding_checker is not None:
                try:
                    is_relevant, score = embedding_checker.is_relevant(
                        comment=comment_text,
                        reference=code_snippet,
                        threshold=relevance_threshold,
                    )
                    logger.info(
                        "CommentAgent [reflect] cosine similarity for %s '%s': %.4f (threshold=%.2f) → %s",
                        node.get("kind"), node.get("name"),
                        score, relevance_threshold,
                        "PASS" if is_relevant else "FAIL",
                    )
                    print(
                        f"  [embedding] {node.get('kind')} '{node.get('name')}': "
                        f"similarity={score:.4f} threshold={relevance_threshold} → "
                        f"{'✅ PASS' if is_relevant else '❌ FAIL'}"
                    )
                    if not is_relevant:
                        reasons.append(f"Comment is not semantically relevant to code (similarity={score:.3f}, threshold={relevance_threshold})")
                except Exception as exc:
                    logger.warning("CommentAgent: EmbeddingRelevanceChecker failed: %s", exc)
            elif embedding_model is not None:
                try:
                    comment_emb = embedding_model.encode(comment_text, convert_to_numpy=True)
                    purpose = node.get("summary", {}).get("purpose")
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

        # ── Record failure pattern for memory ──────────────────────────────
        memory_entries = list(state.get("memory_entries", []))
        new_failure = {
            "type": "failure_pattern",
            "kind": node.get("kind", ""),
            "language": language,
            "failure_reason": failure_reason,
            "bad_comment": comment_text[:300],
            "purpose": node.get("summary", {}).get("purpose", ""),
        }
        memory_entries.append(new_failure)

        # ── LangMem: record episodic memory for this failure ──────────────────
        store = comment_config.get("store")
        repository_id = state.get("repository_id")
        project_id = state.get("project_id") or repository_id
        node_purpose = node.get("summary", {}).get("purpose", "")
        try:
            recorded = await langmem_manager.record_episodic_memory(
                store=store,
                project_id=project_id,
                repo_id=repository_id,
                content=f"[Quality check failure] {node.get('kind')} '{node.get('name')}': {failure_reason}. Bad comment: {comment_text[:150]}",
                metadata={
                    "agent": "comment",
                    "source": "reflect_node",
                    "kind": node.get("kind", ""),
                    "language": language,
                    "node_uri": node.get("uri", ""),
                    "purpose": node_purpose,
                    "bad_comment": comment_text[:300],
                    "event": "failure",
                },
            )
            if recorded:
                logger.info("CommentAgent: recorded episodic memory for reflect_node failure")
            else:
                logger.warning(
                    "CommentAgent: episodic memory not persisted for reflect_node failure "
                    "(store missing or write failed)"
                )
        except Exception as _lm_exc:
            logger.warning("CommentAgent: failed to record episodic memory: %s", _lm_exc)

        if retry_count >= max_retries:
            logger.warning(
                "CommentAgent: max retries reached for %s '%s' — skipping",
                node.get("kind"), node.get("name")
            )
            return {
                "current_retry_count": retry_count,
                "current_node_index": state.get("current_node_index", 0) + 1,
                "last_failure_reason": None,
                "memory_entries": memory_entries,
                "current_step": "process_node",
            }
        else:
            logger.info(
                "CommentAgent: quality check failed for '%s' (%s) — retrying",
                node.get("name"), failure_reason
            )
            return {
                "current_retry_count": retry_count,
                "last_failure_reason": failure_reason,
                "memory_entries": memory_entries,
                "current_step": "build_prompt",
            }

    # All checks passed — resolve style and format the comment
    style_resolver: CommentStyleResolver = comment_config["style_resolver"]
    style = style_resolver.resolve_style(node, comment_config)
    formatted = style_resolver.format_comment(
        text=comment_text,
        style=style,
        language=language,
    )

    # ── Record good example for memory ─────────────────────────────────────
    # Only store high-confidence passes to keep the example pool high quality.
    memory_entries = list(state.get("memory_entries", []))
    memory_entries.append({
        "type": "good_example",
        "kind": node.get("kind", ""),
        "language": language,
        "purpose": node.get("summary", {}).get("purpose", ""),
        "comment": comment_text[:300],
    })

    # ── LangMem: record episodic memory for this success ──────────────────
    store = comment_config.get("store")
    repository_id = state.get("repository_id")
    project_id = state.get("project_id") or repository_id
    node_purpose = node.get("summary", {}).get("purpose", "")
    node_name = node.get("name", "")
    try:
        recorded = await langmem_manager.record_episodic_memory(
            store=store,
            project_id=project_id,
            repo_id=repository_id,
            content=f"[Quality check success] {node.get('kind')} '{node.get('name')}' passed all checks. Good comment: {comment_text[:150]}",
            metadata={
                "agent": "comment",
                "source": "reflect_node",
                "kind": node.get("kind", ""),
                "language": language,
                "node_uri": node.get("uri", ""),
                "purpose": node_purpose,
                "event": "success",
            },
            function_name=node_name,
        )
        if recorded:
            logger.info("CommentAgent: recorded episodic memory for reflect_node success")
        else:
            logger.warning(
                "CommentAgent: episodic memory not persisted for reflect_node success "
                "(store missing or write failed)"
            )
    except Exception as _lm_exc:
        logger.warning("CommentAgent: failed to record episodic success memory: %s", _lm_exc)

    # ── LangMem: record semantic memory for similarity search ───────────────
    try:
        context = f"{node.get('kind', '')} {node_name}"
        semantic_recorded = await langmem_manager.record_semantic_memory(
            store=store,
            project_id=project_id,
            repo_id=repository_id,
            context=context,
            purpose=node_purpose,
            generated_doc=comment_text,
            language=language,
            code_snippet=node.get("code_snippet", ""),
            metadata={
                "agent": "comment",
                "node_kind": node.get("kind", ""),
                "node_uri": node.get("uri", ""),
                "success": True,
            },
        )
        if semantic_recorded:
            logger.info("CommentAgent: recorded semantic memory for reflect_node success")
        else:
            logger.warning(
                "CommentAgent: semantic memory not persisted for reflect_node success "
                "(store missing or write failed)"
            )
    except Exception as _sem_exc:
        logger.warning("CommentAgent: failed to record semantic memory: %s", _sem_exc)

    return {
        "last_failure_reason": None,
        "current_style": style,
        "formatted_comment": formatted,
        "memory_entries": memory_entries,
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
    
    code_lines = len(node.get("code_snippet").split('\n'))
    
    if node.get("kind") == 'FILE':
        for file in state.get("input_files") or []:
            f_name = file.get("path")
            if f_name:
                if "://" in f_name or "#" in f_name:
                    f_name = _extract_relative_path(f_name, state.get("repository_id", ""))
                if f_name == node.get("file_path"):
                    content = file.get("content", "")
                    code_lines = len(content.split('\n'))
                    break
    raw_end_line   = meta.get("end_line", raw_start_line + code_lines - 1)       # stored in metadata_json same as start_line
    language = node.get("language") or state["config"].get("language", "python")

    # has_existing / existing_start / existing_end are NOT in the KG —
    # scanned from live file content in generate_batch_diff_node.
    edit = {
        "node_uri":          node["uri"],
        "start_line":        raw_start_line,  # raw KG line — offset applied at apply time
        "end_line":          raw_end_line,    # raw KG line — used by inline body scanner
        "language":          language,
        "formatted_comment": formatted,
        "style":             style,
        "replaced_existing": False,           # filled in by scanner
        "existing_start":    None,            # filled in by scanner
        "existing_end":      None,            # filled in by scanner
    }

    pending = list(state.get("pending_edits", []))
    pending.append(edit)

    logger.info(
        "CommentAgent: stored edit for %s '%s' start_line=%d end_line=%s",
        node.get("kind"), node.get("name"), raw_start_line, raw_end_line,
    )

    return {
        "pending_edits": pending,
        "current_node_index": state.get("current_node_index", 0) + 1,
        "current_step": "process_node",
    }


# ============================================================================
# 14. Generate Batch Diff — deterministic diff with runtime existing-comment detection
# ============================================================================

async def generate_batch_diff_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Build a deterministic unified diff from pending_edits — no LLM involved.

    For each edit:
      1. Call PatchApplicator.scan_existing_comment() on the live file content
         to detect any existing comment (block above, inline on same line, or
         inline comments inside the body).
      2. If an existing comment is found → use replace_range() to swap it out.
         If no existing comment        → use apply_patch() to insert fresh.
      3. Maintain a running line_offset so each successive edit targets the
         correct line in the already-modified content.

    After all edits are applied:
      4. Run difflib.unified_diff(original, patched) to produce a well-formed,
         guaranteed-correct unified diff.

    Stores both the diff and the pre-built patched content so apply_batch_diff_node
    can use whichever path succeeds first.
    """
    patch_applicator: PatchApplicator = state["config"]["patch_applicator"]
    original  = state.get("current_file_content", "")
    pending   = state.get("pending_edits", [])
    file_path = state["current_file_path"]
    language  = state["config"].get("language", "java")

    if not pending:
        return {
            "generated_diff": "",
            "_patched_content": None,
            "_deterministic_diff": "",
            "current_step": "apply_batch_diff",
        }

    # ── Phase 1: build patched content + deterministic diff ─────────────────
    sorted_edits = sorted(pending, key=lambda e: e["start_line"])
    content = original
    line_offset = 0

    patches = []

    for edit in sorted_edits:
        offset_line = edit["start_line"] + line_offset
        lang = edit.get("language", language)

        # ── Scan live content for existing comment BEFORE applying offset ─────
        # end_line from KG is raw — adjust with current offset for scanner
        raw_end = edit.get("end_line")
        offset_end = (raw_end + line_offset) if raw_end is not None else None
        existing = patch_applicator.scan_existing_comment(
            file_content=content,
            start_line=offset_line,
            end_line=offset_end,
            style=edit["style"],
            language=lang,
        )
        if existing:
            edit = dict(edit)   # don't mutate the original state listfind_declaration_line(content, offset_line, lang)
            edit["replaced_existing"] = True
            edit["existing_start"]    = existing["existing_start"]
            edit["existing_end"]      = existing["existing_end"]
            edit["is_inline_existing"] = existing.get("inline", False)
            logger.info(
                "CommentAgent: existing comment detected for %s at lines %d-%d — will replace",
                edit["node_uri"].split("#")[-1],
                existing["existing_start"],
                existing["existing_end"],
            )
        # ─────────────────────────────────────────────────────────────────────

        if (edit["replaced_existing"]
                and edit.get("existing_start") is not None
                and edit.get("existing_end") is not None
                and not edit.get("is_inline_existing")):
            adj_start = edit["existing_start"]   # already offset-adjusted by scanner
            adj_end   = edit["existing_end"]
            old_count = adj_end - adj_start + 1
            new_count = edit["formatted_comment"].count("\n") + 1
            content = patch_applicator.replace_range(
                content,
                start_line=adj_start,
                end_line=adj_end,
                new_text=edit["formatted_comment"],
            )
            line_offset += new_count - old_count

        else:
             # Placement rules:
            # - Python docstring/block comments must go INSIDE declarations
            #   (first statement line), not above def/class.
            # - Inline comments append to declaration line.
            # - Other block/docstring comments stay above declaration/annotations.
            if lang.lower() == "python" and edit["style"] in {"docstring", "block"}:
                adjusted_line = _find_declaration_line(content, offset_line, lang) + 1
            elif edit["style"] == "inline":
                adjusted_line = _find_declaration_line(content, offset_line, lang)
            else:
                adjusted_line = _find_insert_line(content, offset_line, lang)

            patch = CommentPatch(
                node_uri=edit["node_uri"],
                file_path=file_path,
                insert_at_line=adjusted_line,
                comment_text=edit["formatted_comment"],
                comment_style=edit["style"],
                replaced_existing=edit["replaced_existing"],
            )
            patches.append(patch)
            content_before = content
            content = patch_applicator.apply_patch(content, patch)
            # Inline appends to an existing line — no new lines added
            inserted = content.count("\n") - content_before.count("\n")
            line_offset += inserted

    # Build the deterministic diff — guaranteed correct, always used as fallback.
    # Normalise both sides to end with \n before diffing: unidiff throws
    # "Hunk is shorter than expected" when the last context line has no \n
    # (which happens whenever the KG-stored file content lacks a trailing newline).
    
    
    # orig_for_diff    = original if original.endswith("\n") else original + "\n"
    # patched_for_diff = content  if content.endswith("\n")  else content  + "\n"
    # det_diff_lines = list(difflib.unified_diff(
    #     orig_for_diff.splitlines(keepends=True),
    #     patched_for_diff.splitlines(keepends=True),
    #     fromfile=f"a/{file_path}",
    #     tofile=f"b/{file_path}",
    # ))
    # deterministic_diff = "".join(det_diff_lines)

    # logger.info(
    #     "CommentAgent [%s]: deterministic diff ready — %d hunk(s)",
    #     file_path, deterministic_diff.count("@@"),
    # )

    # return {
    #     "generated_diff": deterministic_diff,
    #     "_patched_content": content,          # pre-built fallback, no recompute needed
    #     "_deterministic_diff": deterministic_diff,
    #     "current_step": "apply_batch_diff",
    # }

    file_results = list(state.get("file_results", []))
    file_results.append(
        FileResult(
            file_path=file_path,
            original_content=original,
            updated_content=content,
            patches=patches,
            nodes_processed=len(pending),
            nodes_skipped=0,
            errors=[],
            diff="",
            applied_via="",
        )
    )
    
    all_patches = list(state.get("all_patches", []))
    all_patches.extend(patches)

    
    return {
        "file_results": file_results,
        "current_file_index": state.get("current_file_index", 0) + 1,
        "pending_edits": [],
        "current_step": "process_file",
        "all_patches": all_patches,
    }

# ============================================================================
# 15. Apply Batch Diff — diff primary, PatchApplicator fallback
# ============================================================================

async def apply_batch_diff_node(
    state: CommentAgentState,
) -> Dict[str, Any]:
    """
    Apply the deterministic diff built in generate_batch_diff_node.

    Fallback chain:
      1. Apply generated_diff via DiffApplicator (unidiff)
      2. Apply _deterministic_diff via DiffApplicator (same diff, belt-and-suspenders)
      3. Use _patched_content directly — already built, no recompute needed
      4. Return original unchanged (should never happen)

    Existing comment replacement is handled by the diff itself:
      old comment lines appear as '-' lines, new comment as '+' lines.
    """
    diff_applicator: DiffApplicator   = state["config"]["diff_applicator"]
    patch_applicator: PatchApplicator = state["config"]["patch_applicator"]
    original  = state.get("current_file_content", "")
    diff_str  = state.get("generated_diff", "")       # deterministic diff
    det_diff  = state.get("_deterministic_diff", "")  # same diff, second attempt
    pending   = state.get("pending_edits", [])
    file_path = state["current_file_path"]

    # Normalise original for diff application — same normalisation used during
    # diff generation so context lines always match.
    original_for_diff = original if original.endswith("\n") else original + "\n"

    # ── Primary: apply the deterministic diff
    updated = None
    applied_via = "unchanged"
    if diff_str and diff_str.strip():
        updated = diff_applicator.apply_diff(original_for_diff, diff_str)
        if updated is not None and not original.endswith("\n") and updated.endswith("\n"):
            updated = updated[:-1]
        if updated is not None:
            applied_via = "diff"
            logger.info("CommentAgent: diff applied cleanly for %s", file_path)
        else:
            logger.warning(
                "CommentAgent: primary diff failed for %s — trying deterministic diff",
                file_path,
            )

    # ── Second chance: apply the deterministic diff if primary failed ─────────
    if updated is None and det_diff and det_diff.strip() and det_diff != diff_str:
        updated = diff_applicator.apply_diff(original_for_diff, det_diff)
        if updated is not None:
            if not original.endswith("\n") and updated.endswith("\n"):
                updated = updated[:-1]
            applied_via = "diff (deterministic fallback)"
            logger.info("CommentAgent: deterministic diff applied for %s", file_path)
        else:
            logger.warning(
                "CommentAgent: deterministic diff also failed for %s — using pre-built content",
                file_path,
            )

    # ── Final fallback: pre-built patched content (no diff application needed)
    if updated is None:
        updated = state.get("_patched_content")
        if updated is not None:
            applied_via = "pre-built patched content"
            logger.info("CommentAgent: using pre-built patched content for %s", file_path)
        else:
            # Absolute last resort — should never happen
            logger.error("CommentAgent: all strategies failed for %s — file unchanged", file_path)
            updated = original
            applied_via = "unchanged (all strategies failed)"

    # ── Build patch log entries ──────────────────────────────────────────────
    patches: List[CommentPatch] = []
    for edit in pending:
        patches.append(
            CommentPatch(
                node_uri=edit["node_uri"],
                file_path=file_path,
                insert_at_line=edit["start_line"],
                comment_text=edit["formatted_comment"],
                comment_style=edit["style"],
                replaced_existing=edit["replaced_existing"],
            )
        )

    # ── Generate display diff (original → final) ─────────────────────────────
    display_diff_lines = difflib.unified_diff(
        original.splitlines(keepends=True),
        updated.splitlines(keepends=True),
        fromfile=f"a/{file_path}",
        tofile=f"b/{file_path}",
        lineterm="",
    )
    file_diff = "\n".join(display_diff_lines)

    all_patches = list(state.get("all_patches", []))
    all_patches.extend(patches)

    file_results = list(state.get("file_results", []))
    file_results.append(
        FileResult(
            file_path=file_path,
            original_content="",
            updated_content=updated,
            patches=patches,
            nodes_processed=len(pending),
            nodes_skipped=0,
            errors=[],
            diff=file_diff,
            applied_via=applied_via,
        )
    )

    logger.info("CommentAgent: applied %d edits to %s", len(pending), file_path)

    return {
        "current_file_content": updated,
        "all_patches": all_patches,
        "file_results": file_results,
        "pending_edits": [],
        "_patched_content": None,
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
                    exc_str = str(exc)
                    logger.error(
                        "CommentAgent retry: LLM call failed for '%s': %s",
                        node.get("name"), exc_str,
                    )
                    comment_text = ""
                    if "400" in exc_str or "Provider returned error" in exc_str or "BadRequestError" in exc_str:
                        return {
                            "error": f"Fatal API error during handle_retries: {exc_str}",
                            "current_step": "update_memories"
                        }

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
                        reference=node.get("code_snippet", purpose),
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

        # Determine insert position based on language and style:
        # - Python docstring/block: must go INSIDE the body (line after declaration)
        # - Inline: append to the declaration line itself
        # - Other block/docstring: insert above annotations/declarations
        current_content = file_content_map.get(file_path, "")
        if language.lower() == "python" and style in {"docstring", "block"}:
            insert_line = _find_declaration_line(current_content, start_line, language) + 1
        elif style == "inline":
            insert_line = _find_declaration_line(current_content, start_line, language)
        else:
            insert_line = _find_insert_line(current_content, start_line, language)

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
    # Count retry patches per file for accurate nodes_processed
    retry_patches_by_file: Dict[str, List[CommentPatch]] = {}
    for p in new_patches:
        retry_patches_by_file.setdefault(p["file_path"], []).append(p)

    file_results_raw = list(state.get("file_results", []))
    existing_paths = {fr["file_path"] for fr in file_results_raw}

    # Update existing entries
    file_results = []
    for fr in file_results_raw:
        fp = fr["file_path"]
        if fp in file_content_map:
            # Spread into a new dict — never mutate the original state reference
            file_results.append({
                **fr,
                "updated_content": file_content_map[fp],
                "nodes_processed": fr.get("nodes_processed", 0) + len(retry_patches_by_file.get(fp, [])),
                "applied_via": "retry",
            })
        else:
            file_results.append(fr)

    # Create entries for files that had no passing batch edits (all nodes went to retry)
    for fp, content in file_content_map.items():
        if fp not in existing_paths:
            kg_tool: CommentKGTool = state["config"]["kg_tool"]
            original = kg_tool.get_file_content(state["repository_id"], fp)
            display_diff_lines = list(difflib.unified_diff(
                original.splitlines(keepends=True),
                content.splitlines(keepends=True),
                fromfile=f"a/{fp}",
                tofile=f"b/{fp}",
                lineterm="",
            ))
            file_results.append(
                FileResult(
                    file_path=fp,
                    original_content=original,
                    updated_content=content,
                    patches=retry_patches_by_file.get(fp, []),
                    nodes_processed=len(retry_patches_by_file.get(fp, [])),
                    nodes_skipped=0,
                    errors=[],
                    diff="\n".join(display_diff_lines),
                    applied_via="retry",
                )
            )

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
    """
    Trigger LangMem consolidation at the end of the run.

    All episodic memories (successes and failures) were already written
    to the store directly by reflect_node via record_episodic_memory().
    This node's only job is to run consolidation so LangMem distills
    those episodes into actionable ProceduralRules for the next run.

    user_preferences are not managed by LangMem — if needed they are
    handled separately by memory_manager.write_user_preferences().
    """
    store = state["config"].get("store")
    repository_id = state["repository_id"]

    if store is None:
        return {"current_step": "complete"}

    project_id = state.get("project_id") or repository_id
    try:
        consolidated = await langmem_manager.trigger_memory_consolidation(
            store=store,
            project_id=project_id,
            repo_id=repository_id,
            agent_name="comment",
        )
        if consolidated:
            logger.info("CommentAgent: LangMem consolidation complete")
            print("  [langmem] episodic memories consolidated into procedural rules ✅")
        else:
            logger.info("CommentAgent: LangMem consolidation skipped (no episodic memories yet)")
    except Exception as exc:
        logger.warning("CommentAgent: LangMem consolidation failed: %s", exc)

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