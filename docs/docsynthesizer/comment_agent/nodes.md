# Node Definitions

The `CommentAgent` defines its distinct state transitions as individual functional nodes over a standard `StateGraph` definition. The workflow follows a two-phase approach: Bulk LLM Generation followed by granular, node-by-node verification and formatting.

## Primary Initialization Nodes

- **`retrieve_memories_node`**: Uses the storage abstraction (`namespace=("comment_agent", REPOSITORY_ID)`) to load `good_example` and `failure_pattern` guidelines for format injection.
- **`resolve_nodes_from_uris_node`**: Connects via `CommentKGTool` to the Neo4j backend. Takes input `input_node_uris` and performs bulk graph retrieval for raw code constraints and metadata.
- **`collect_all_nodes_node`**: Validates the retrieved nodes. Applies parameter filtering like `complexity_threshold` or checking if `comment_public_only` prevents private member documentation. Uses the deterministic `CommentDecisionEngine`.

## Batch Generation Nodes (Phase 1)

- **`prepare_batches_node`**: Bins all filtered nodes into arrays (default chunk size of 20) grouped by their parent file paths.
- **`generate_batch_comments_node`**: The core LLM driver. Iterates over the batches, leveraging semantic memory (`embedding_checker`) to build context-aware prompts for multiple nodes at once. Returns a JSON mapping of `node_uri` to the generated raw comment string. Loops until all batches are resolved.

## Verification & Formatting Loop (Phase 2)

- **`process_file_node`**: Extracts the generated batch nodes for a specific target source file. It also pulls the raw file content directly from the orchestrator's `input_files` payload (falling back to the KG if necessary). If all files are processed, routes to `handle_retries`.
- **`process_node_node`**: Extracts granular details for a single method or class from the active file. If all nodes in the file are processed, routes to `generate_batch_diff`.
- **`build_prompt_node`**: Constructs a constrained zero-shot or few-shot context payload. In the primary pass, this acts mostly as a formatting pass-through. If a node is being retried due to a reflection failure, this builds the corrective prompt.
- **`generate_comment_node`**: Pulls the pre-generated text from `batch_comments`. Only invokes the LLM if the node is explicitly retrying.
- **`reflect_node`**: Assesses code relevance, accurate description constraints, and grammatical correctness. Emits a pass/reject signal.
- **`store_edit_node`**: Buffers the textual changes and formatting boundaries into a `CommentPatch` against the node.
- **`generate_batch_diff_node`**: Gather all `CommentPatch`es mapped to the current file and builds a unified contiguous `.diff` block. Emits this diff to `file_results`.
- **`apply_batch_diff_node`**: **(Deprecated/Bypassed)** The agent no longer mutates the filesystem inline. Execution routes around this node, leaving the orchestrator to handle the `.diff` arrays.

## Finalization

- **`handle_retries_node`**: Catches any nodes that entirely failed the generation or reflection pipeline for final logging.
- **`update_memories_node`**: Commits new failure patterns or excellent examples back to the LangMem key-value store for future runs.
