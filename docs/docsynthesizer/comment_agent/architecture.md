# Comment Agent Architecture

The `CommentAgent` architecture is built upon a directed acyclic graph (using LangGraph), establishing a deterministic state machine for generating inline code comments and docstrings. This isolates reasoning cycles (LLM prompting) from execution cycles (retrieval, filtering, patch generation), preventing cascading failures.

## System Overview

The Agent operates strictly over pre-indexed structural facts from the Neo4j Knowledge Graph (KG) rather than naive textual parsing. It leverages LLMs purely for their semantic translation and generation strengths. Instead of granting the LLM direct write access to the source code, the system produces surgical differential patches (`.diff` blocks) and cleanly applies them via a deterministic integration layer. This guarantees syntactical safety.

Recent architectural changes have introduced **Upfront Batch Generation** and **Semantic Memory Retrieval** to drastically improve token efficiency, coherence, and performance while bypassing direct-to-disk patching in favor of orchestrator-handled diffs.

## Detailed Execution Workflow

The state machine progresses linearly with nested iterators. Crucially, the LLM work is bulk-executed upfront via `generate_batch_comments`, and a subsequent per-file/per-node loop consumes, formats, and verifies those generated comments.

```mermaid
flowchart TD
    Start([Start]) --> M[retrieve_memories]
    M --> R[resolve_nodes_from_uris]
    R --> V[collect_all_nodes: Validation & Filtering]
    V --> C[prepare_batches]
    
    C --> BatchLoop{More Batches?}
    BatchLoop -- Yes --> GBC[generate_batch_comments]
    GBC --> BatchLoop
    
    BatchLoop -- No --> F[process_file]
    
    F -- "More Files" --> NLoop{More Nodes?}
    F -- "No More Files" --> HR[handle_retries]
    
    NLoop -- "Yes" --> P[process_node]
    P --> BP[build_prompt]
    BP --> GC[generate_comment: Fetch from Batch]
    GC --> Ref[reflect]
    
    Ref -- "Rejected (Retry < Max)" --> BP
    Ref -- "Accepted / Fail" --> SE[store_edit]
    SE --> NLoop
    
    NLoop -- "No" --> GD[generate_batch_diff]
    GD --> F
    
    HR --> UM[update_memories]
    UM --> End([__end__])
```

### Compiled LangGraph Execution

The exact execution graph as compiled by the `CommentAgent`:

```mermaid
---
config:
  layout: elk
---
graph TD

    __start__([__start__]):::first
    retrieve_memories(retrieve_memories)
    resolve_nodes_from_uris(resolve_nodes_from_uris)
    collect_all_nodes(collect_all_nodes)
    prepare_batches(prepare_batches)
    generate_batch_comments(generate_batch_comments)
    process_file(process_file)
    process_node(process_node)
    build_prompt(build_prompt)
    generate_comment(generate_comment)
    reflect(reflect)
    store_edit(store_edit)
    generate_batch_diff(generate_batch_diff)
    apply_batch_diff(apply_batch_diff)
    handle_retries(handle_retries)
    update_memories(update_memories)
    __end__([__end__]):::last

    __start__ --> retrieve_memories
    retrieve_memories --> resolve_nodes_from_uris

    resolve_nodes_from_uris -.-> collect_all_nodes
    resolve_nodes_from_uris -.-> handle_retries

    collect_all_nodes -.-> prepare_batches
    collect_all_nodes -.-> handle_retries

    prepare_batches --> generate_batch_comments

    generate_batch_comments -.-> process_file
    generate_batch_comments -.-> generate_batch_comments

    process_file -.-> process_node
    process_file -.-> generate_batch_diff
    process_file -.-> handle_retries

    process_node -.-> build_prompt
    process_node -.-> generate_batch_diff
    process_node -.-> process_file

    build_prompt --> generate_comment

    generate_comment --> reflect

    reflect -.-> build_prompt
    reflect -.-> process_node
    reflect -.-> store_edit

    store_edit --> process_node

    generate_batch_diff --> apply_batch_diff
    apply_batch_diff --> process_file

    handle_retries --> update_memories
    update_memories --> __end__

    classDef default fill:#f2f0ff
    classDef first fill-opacity:0
    classDef last fill:#bfb6fc
```

### 1. Memory Retrieval Phase (`retrieve_memories`)
- Interfaces with the external key-value `store` partitioned by `namespace=("comment_agent", REPOSITORY_ID)`.
- Pulls `good_example` and `failure_pattern` documents. Over time, the agent self-corrects its few-shot context across runs.

### 2. Graph Resolution Phase (`resolve_nodes_from_uris`)
- Accepts a strict list of `input_node_uris` and the raw `input_files` payload directly from the `DocSynthesizer` orchestrator. The agent does not need to fetch the file contents from the KG or disk unless the orchestrator fails to provide them.
- Fetches fully hydrated `KGNodeData` structs from Neo4j (via `CommentKGTool`), resolving code boundaries, original raw snippets, and relational contexts without re-parsing files.

### 3. Validation & Filtering Phase (`collect_all_nodes`)
Applies the deterministic policy engine dictated by `CommentConfig`. Nodes are pruned if they breach constraints:
- **Complexity Filter:** Skips trivial methods if their complexity falls below `complexity_threshold`.
- **Visibility Constraints:** If `comment_public_only` is true, private/internal properties are ignored.

### 4. Cluster Preparation & Batching (`prepare_batches`)
- Grouping nodes by `file_path` allows for sequential processing.
- The system splits nodes into safe batch chunks (e.g., defaulting to 20 nodes per batch).

### 5. Upfront Batch Generation (`generate_batch_comments`)
This is the core LLM execution loop. Instead of making one LLM call per node, it batches multiple nodes to radically reduce prompt overhead and context thrashing.
- **Semantic Locality:** Uses the `embedding_checker` to retrieve contextually relevant memories specific to each node's **purpose**.
- **JSON Batch Emission:** The LLM returns a structured JSON mapping of `node_uri` -> `generated_comment`.
- **Token Efficiency:** By generating comments for up to 20 nodes in a single prompt, the time-to-completion drops significantly.

### 6. File & Node Verification Loop (`process_file` -> `process_node`)
Once the batches are fully generated, the graph iterates over the files and nodes.
- **Consumption:** `generate_comment` pulls the pre-generated text from the `batch_comments` dictionary instead of making a new LLM call (unless it's retrying a failed comment).
- **Style Resolution:** Formats the raw text into the appropriate syntax (e.g., `/** Javadoc */`, `""" Python docstrings """`, `// Inline`).

### 7. Self-Reflection (`reflect`)
An autonomous quality assurance layer:
- **Criteria Eval:** Verifies the generated comment aligns semantically with the node's purpose.
- **Output:** Emits a `Pass` or `Reject` signal. If rejected, it records the failure reason and routes the edge back to `build_prompt` for a targeted, single-node fallback LLM generation.

### 8. Diff Compilation (`store_edit` → `generate_batch_diff`)
- **Buffer Storage (`store_edit`):** Validated comments wait in local buffers wrapped in `CommentPatch` records mapping to their respective line indices.
- **Differential Compilation (`generate_batch_diff`):** Once a file's nodes are fully processed, the agent leverages `DiffApplicator` to compute a strict, unified `.diff` patch.
- **In-Memory Diff Application (`apply_batch_diff`):** The compiled `.diff` is applied in-memory to the virtual file state using the `DiffApplicator` (with sequential fallbacks to the pre-built `_patched_content` if diff-application fails). The resulting patched contents, patches log, and display diff are packaged into `FileResult` structures and aggregated inside the `file_results` array. This maintains pure functional boundaries and avoids mid-flight physical disk mutation (no files are written to disk directly by the agent).

### 9. Memory Writeback & Termination (`handle_retries` -> `update_memories`)
- Resolves any remaining nodes that failed batch generation.
- Records any new `good_example` or `failure_pattern` instances derived from the `reflect` cycle into long-term memory.
- Transitions to the LangGraph `__end__` state, yielding the accumulated diffs.
