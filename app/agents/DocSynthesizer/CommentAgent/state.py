"""State definitions for Comment Agent workflow.

Aligned with the project's Knowledge Graph Node schema:
- Node.uri, Node.name, Node.kind, Node.code_snippet, Node.summary
- Node.metadata dict for is_public, complexity_cyclomatic, has_existing_comment, is_modified
"""

from typing import TypedDict, Optional, List, Dict, Any, Literal
from enum import Enum


# ============================================================================
# Configuration Enums
# ============================================================================

class CommentStyle(str, Enum):
    """Style of comments to generate."""
    DOCSTRING = "docstring"
    INLINE = "inline"
    BLOCK = "block"
    AUTO = "auto"  # Decide based on node kind + language


class CommentVerbosity(str, Enum):
    """How detailed generated comments should be."""
    MINIMAL = "minimal"      # One-liner only
    STANDARD = "standard"    # Purpose + params
    DETAILED = "detailed"    # Purpose + params + examples + edge cases


# ============================================================================
# TypedDicts — mirror the KG Node shape (flattened for agent state)
# ============================================================================

class CommentConfig(TypedDict, total=False):
    """User-supplied configuration for comment generation."""
    comment_style: CommentStyle
    verbosity: CommentVerbosity
    complexity_threshold: int          # Cyclomatic complexity above which to comment
    comment_public_only: bool          # If True, skip private/internal nodes
    max_retries: int                   # Per-node LLM retry limit
    language: str                      # Target language (python, typescript, etc.)
    embedding_model_name: str
    check_grammar: Optional[bool]      # Whether to enforce basic grammar (capitalization/punctuation)
    relevance_threshold: Optional[float]  # Threshold for semantic similarity (0-1)
    batch_size: int                    # Number of nodes per batch for cluster-based generation
    # ── Runtime tools injected by CommentAgent.generate() ──
    kg_tool: Any
    llm: Any
    store: Any
    decision_engine: Any
    style_resolver: Any
    patch_applicator: Any
    diff_applicator: Any
    embedding_checker: Any
    embedding_model: Any


class KGNodeData(TypedDict, total=False):
    """A code node as returned by the Knowledge Graph.

    Maps 1-to-1 with the project's ``Node`` Pydantic model:
    - uri:          repo://<repo_id>/<file_path>#<signature>
    - name:         symbol name (e.g. 'processRequest')
    - kind:         NodeKind enum value (FUNCTION, CLASS, METHOD, …)
    - file_path:    relative path from repo root
    - language:     python | typescript | go | …
    - code_snippet: raw source code text
    - summary:      SemanticSummary dict (purpose, feature_domain)
    - metadata:     flexible dict (is_public, complexity_cyclomatic,
                    has_existing_comment, is_modified, start_line, end_line, …)
    """
    uri: str
    name: str
    kind: str                          # FUNCTION | CLASS | METHOD | MODULE | …
    file_path: str
    language: str
    code_snippet: str
    code_hash: str
    summary: Dict[str, Any]            # {"purpose": "...", "feature_domain": "..."}
    metadata: Dict[str, Any]           # has_existing_comment, is_public, complexity_cyclomatic, is_modified, start_line, …
    # Additional optional keys for comment replacement:
    #   existing_comment_start_line: int  (1‑based, inclusive)
    #   existing_comment_end_line: int    (1‑based, inclusive)
    # Optional embeddings (used in semantic checks)
    code_embedding: Optional[List[float]]


class CommentPatch(TypedDict):
    """A single comment insertion instruction."""
    node_uri: str
    file_path: str
    insert_at_line: int
    comment_text: str
    comment_style: str
    replaced_existing: bool


class FileResult(TypedDict):
    """Result of processing a single file."""
    file_path: str
    original_content: str
    updated_content: str
    patches: List[CommentPatch]
    nodes_processed: int
    nodes_skipped: int
    errors: List[str]
    diff: str                  # unified diff of the changes applied
    applied_via: str           # "diff" | "patched_content" | "unchanged"


class CommentAgentState(TypedDict, total=False):
    """Full state for the Comment Agent LangGraph workflow."""

    # ── Task identifiers ──
    repository_id: str
    task_id: str
    user_id: Optional[str]
    project_id: str

    # ── Configuration ──
    config: CommentConfig

    # ── Memory (from LangMem) ──
    memories: List[Dict[str, Any]]
    user_preferences: List[Dict[str, Any]]

    # ── Memory entries collected during this run (written to store at the end) ──
    memory_entries: List[Dict[str, Any]]

    # ── Files to process ──
    modified_files: List[str]
    current_file_index: int

    # ── Global nodes across all files (after filtering) ──
    all_filtered_nodes: List[KGNodeData]          # all nodes needing comments
    input_node_uris: List[str]                        # for quick lookup of which nodes to comment on
    input_files: List[Dict[str, Any]]                 # for receiving the literal file payload from orchestrator

    # ── Cluster batching ──
    batches: List[List[KGNodeData]]       # list of batches (each batch = nodes to generate together)
    current_batch_index: int
    batch_comments: Dict[str, str]                # node_uri -> generated comment

    # ── Nodes that need individual retry (failed quality) ──
    nodes_to_retry: List[KGNodeData]

    # ── Current file processing ──
    current_file_path: Optional[str]
    current_file_content: Optional[str]
    current_nodes: List[KGNodeData]        # All nodes for current file from KG
    filtered_nodes: List[KGNodeData]       # Nodes needing comments (sorted bottom→top)
    current_node_index: int

    # ── Current node processing ──
    current_node: Optional[KGNodeData]
    current_prompt: Optional[str]
    generated_comment: Optional[str]
    current_retry_count: int
    last_failure_reason: Optional[str]     # reason for last rejection (used in retry prompt)
    current_style: Optional[str]           # resolved style (docstring/inline/block)
    formatted_comment: Optional[str]       # comment after formatting

    # ── Pending edits for current file (accumulated before batch diff) ──
    pending_edits: List[Dict[str, Any]]   # each dict: {node_uri, start_line, formatted_comment, style, replaced_existing, existing_start, existing_end}

    # ── Batch diff ──
    generated_diff: Optional[str]          # unified diff from LLM

    # ── Accumulated results ──
    file_results: List[FileResult]
    all_patches: List[CommentPatch]

    # ── Workflow control ──
    current_step: Literal[
        "retrieve_memories",
        "get_modified_files",
        "collect_all_nodes",
        "prepare_batches",
        "generate_batch_comments",
        "process_file_loop",          # after batches, start file loop
        "process_file",
        "query_kg",
        "filter_nodes",
        "process_node",
        "build_prompt",
        "generate_comment",
        "reflect",
        "store_edit",
        "generate_batch_diff",
        "apply_batch_diff",
        "handle_retries",
        "apply_patch",                # kept for fallback (not used in main flow)
        "next_node",
        "next_file",
        "update_memories",
        "complete",
    ]

    # ── Error handling ──
    error: Optional[str]
    qa_feedback: Optional[Dict[str, Any]]