# Node Definitions

The `CommentAgent` defines its distinct state transitions as individual functional nodes over a standard `StateGraph` definition.

## Primary Flow Nodes

- **`retrieve_memories_node`**: Uses the storage abstraction (`namespace=("comment_agent", REPOSITORY_ID)`) to select `good_example` and `failure_pattern` guidelines for format injection.
- **`resolve_nodes_from_uris_node`**: Connects via `CommentKGTool` to the Neo4j backend. Takes input `input_node_uris` and performs bulk graph retrieval for raw code constraints and metadata.
- **`collect_all_nodes_node`**: Validates the retrieved nodes. Applies parameter filtering like `complexity_threshold`, testing if nodes already have existing comments (`has_existing_comment`), or if `comment_public_only` prevents private member documentation.
- **`prepare_cluster_batches_node`**: Bins nodes by domain or their parent target file path. This limits token usage per batch iteration.

## Processing Cycle Nodes

- **`generate_batch_comments_node`**: Sub-graph/loop entry for iterating over a clustered batch.
- **`process_file_node`**: Extracts all grouped functions or endpoints for a specific target source file.
- **`process_node_node`**: Extracts granular details (single method/class).
- **`build_prompt_node`**: Constructs a strict, constrained zero-shot or few-shot context payload.
- **`generate_comment_node`**: Prompts the core LLM implementation to draft documentation in format compliance.
- **`reflect_node`**: Assesses code relevance, accurate description constraints, and grammatical correctness. Will retry or emit failure if unacceptable.
- **`store_edit_node`**: Buffers the textual changes into a `CommentPatch` against the node.
- **`generate_batch_diff_node` / `apply_batch_diff_node`**: Gathers all `CommentPatch`es mapping to the current file and builds/applies a contiguous patch block.
