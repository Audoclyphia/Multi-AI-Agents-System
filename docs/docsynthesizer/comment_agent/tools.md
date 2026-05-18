# Tools Reference — Comment Agent

**Source:** `app/agents/DocSynthesizer/CommentAgent/tools.py`

---

## Overview

The `CommentAgent` relies on deterministic, pre-built tools that interact with the system's Knowledge Graph via `Neo4jKG`. These tools isolate the retrieval logic from the core LLM reasoning nodes, fetching strict, schema-compliant Code Nodes (`NodeKind`, `SemanticSummary`, `metadata_json`). 

Unlike agents that parse live code streams or ASTs directly, the Comment Agent trusts the precomputed facts inside the KG. It uses these facts to understand complex relationships, determine if documentation is already present, decide comment applicability, and apply patching.

All tools are primarily encapsulated within the `CommentKGTool`, `CommentDecisionEngine`, and `PatchApplicator` classes.

---

## `CommentKGTool` Class

`CommentKGTool` is initialized with an instance of `KnowledgeGraphProvider` (usually `Neo4jKG`). If no client is passed, it manages a graceful fallback to a mocked internal dataset, allowing off-line logic testing. 

### Methods

#### `get_node_by_uri(uri: str)`
Resolves a precise location in the code graph (such as a specific Function, Class, Endpoint, etc.). Returns a fully hydrated `KGNodeData` dictionary containing the `code_snippet`, semantic summaries, and internal metrics (`start_line`, `end_line`, `is_public`, `has_existing_comment`).

#### `get_nodes_by_uris(repository_id: str, uris: List[str])`
A batched bulk-fetch method. Optimized to minimize Cypher round-trips for the agent when working off a provided array of identifiers.



#### `get_file_content(repository_id: str, file_path: str)`
Acts as a fallback utility for the final patching phase. The agent natively receives the raw file payloads directly from the `DocSynthesizer` orchestrator in state (`input_files`). This KG tool is only invoked to pull the absolute raw multi-line file artifact if the orchestrator fails to provide it.

---

## `CommentDecisionEngine`

Determines whether a KG node needs a comment based strictly on metadata—**no LLM required**. 

### Rule Hierarchy
1. **Public-only mode:** If `comment_public_only` is true and the node is private, skip.
2. **Complexity:** If the `complexity_score` breaches the config threshold, comment.
3. **Naming Heuristics:** If the node's name does not clearly reflect its `summary.purpose`, comment.

*(Note: `is_modified` is intentionally excluded from this engine, as the orchestrator pre-filters the input URIs to only modified nodes prior to agent invocation.)*

---

## `PatchApplicator` & `DiffApplicator`

The Comment Agent utilizes deterministic tools for string diffing and patching, preventing the LLM from hallucinating destructive codebase rewrites.

### Standard Patch Workflows
- **`PatchApplicator`:** Handles the surgical insertion of comment text. It contains language-aware heuristics (e.g., `_find_insert_line`) to avoid injecting Javadocs *inside* `@PreAuthorize` annotation blocks, ensuring comments land safely above decorators.
- **Scanning Existing:** The `scan_existing_comment` method determines if a block or inline comment already exists, calculating bounds so the patch can replace rather than duplicate documentation.
- **`DiffApplicator` / `generate_batch_diff`:** Once all patches for a file are buffered, they are aggregated into a standard unified `.diff`. 
- **Safety First:** The Comment Agent intentionally **bypasses direct file-system application** (`apply_batch_diff`), preferring to yield these `.diff` blocks back to the orchestrator for downstream PR creation or staged approval.
