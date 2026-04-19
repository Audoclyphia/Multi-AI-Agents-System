# Comment Agent Architecture

The `CommentAgent` architecture is built upon a directed acyclic graph (using LangGraph), establishing a deterministic state machine for generating inline code comments and docstrings. This isolates reasoning cycles (LLM prompting) from execution cycles (retrieval, filtering, patch generation), preventing cascading failures.

## System Overview

The Agent operates strictly over pre-indexed structural facts from the Neo4j Knowledge Graph (KG) rather than naive textual parsing. It leverages LLMs purely for their semantic translation and generation strengths. Instead of granting the LLM direct write access to the source code, the system produces surgical differential patches (`.diff` blocks) and cleanly applies them via a deterministic integration layer. This guarantees syntactical safety.

## Detailed Execution Workflow

The state machine progresses linearly with nested iterators for clustered generation. 

```mermaid
flowchart TD
    Start([Start]) --> M[retrieve_memories]
    M --> R[resolve_nodes_from_uris]
    R --> V[collect_all_nodes: Validation & Filtering]
    V --> C[prepare_cluster_batches]
    
    C --> LoopStart{More Clusters?}
    LoopStart -- Yes --> F[process_file]
    
    F --> NLoop{More Nodes in File?}
    NLoop -- Yes --> P[process_node]
    P --> BP[build_prompt]
    BP --> GC[generate_comment]
    GC --> Ref[reflect]
    
    Ref -- "Rejected (Retry < Max)" --> BP
    Ref -- "Accepted / Fail" --> SE[store_edit]
    SE --> NLoop
    
    NLoop -- No --> GD[generate_batch_diff]
    GD --> AD[apply_batch_diff]
    AD --> LoopStart
    
    LoopStart -- No --> UM[update_memories]
    UM --> End([__end__])
```

### 1. Memory Retrieval Phase (`retrieve_memories`)
- Interfaces with the external key-value `store` partitioned by `namespace=("comment_agent", REPOSITORY_ID)`.
- Pulls `good_example` documents (verified pristine comments matching project style).
- Pulls `failure_pattern` documents (historical LLM hallucinations, such as inventing parameters or writing excessively verbose descriptions).
- Over-time, the agent self-corrects its few-shot context across runs on the same repository without manual developer intervention.

### 2. Graph Resolution Phase (`resolve_nodes_from_uris`)
- Interfaces strictly via the `CommentKGTool`.
- If tracking a git diff: Iterates through modified files and gathers their constituent node URIs.
- If called manually: Resolves each requested URI into a `KGNodeData` struct containing exact block boundaries (`start_line`, `end_line`), the raw `code_snippet`, and relationship vectors (e.g. `BELONGS_TO` -> `FILE`).

### 3. Validation & Filtering Phase (`collect_all_nodes`)
Applies the deterministic policy engine dictated by `CommentConfig`. Nodes are skipped (pruned from the queue) gracefully if they breach constraints:
- **Complexity Filter:** Checks `complexity_score` or `cyclomatic_complexity`. Skips trivial functions like basic property getters/setters unless explicitly overridden.
- **Pre-existing Comments:** Checks the `has_existing_comment` metadata flag. Skips modifying already established documentation to prevent overwriting user-authored comments.
- **Visibility Constraints:** If `comment_public_only` is true, the node's `is_public` flag must be set. Private/internal module utilities (`_my_private_func`) are ignored to keep output minimal.

### 4. Cluster Preparation & Batching (`prepare_cluster_batches`)
This is a critical contextual boundary. Generating comments one-by-one is token-inefficient and strips the LLM of sibling-node context. Sending entire files at once frequently explodes the context window.
- **Semantic & Spatial Locality:** Nodes are gathered using their `file_path` and organizational `cluster_id`.
- **Token Windows:** The nodes inside a file are collected into `cluster_batches` block objects. The system splits them into safe batch sizes (e.g., defaulting to 20 nodes per cluster block) based on configurability.
- **Context Preservation:** By grouping nodes belonging to the same file together, the generated prompt includes the surrounding code skeleton and class structures, ensuring the LLM drafts cohesive definitions that align with sibling method signatures.
- **Sequential Line Ordering:** Clusters and subsequent execution patches are actually sorted strictly **bottom-to-top (descending `start_line` order)** to prepare a reverse patch workflow. By inserting text backwards, the patch engine entirely avoids line-number drifting for code above the active insertion point.

### 5. Generation Loop (`build_prompt` → `generate_comment`)
Loops over each node inside the active `CommentCluster`:
- **Style Resolution:** Detects the target language (e.g. Python -> Sphinx/Google, Java/TS -> Javadoc style, C++ -> Doxygen) automatically or dictates explicit overrides.
- **Prompt Construction:** Binds the `System Prompt` + `Memory Guidelines` + `Semantic Context` (purpose, domain) + `Raw Code Snippet`.
- **LLM Inference:** Requests the standalone documentation string from the underlying language model, generating strictly the comment block, avoiding rewriting the actual code execution block.

### 6. Self-Reflection (`reflect`)
An autonomous quality assurance layer:
- **Criteria Eval:** Verifies the generated comment hasn't hallucinated `@param` tags that don't exist in the function signature.
- **Verbosity Eval:** Checks if the requested `CommentVerbosity` (Minimal, Standard, Extended) was respected.
- **Output:** Emits a `Pass` or `Reject` signal. If rejected, constructs a critique prompt detailing exactly *why* it failed, and routes the edge back to `build_prompt` until `max_retries` is breached.

### 7. Patch Assembly & Application (`store_edit` → `generate_batch_diff` → `apply_batch_diff`)
Crucial for repository safety:
- **Buffer Storage (`store_edit`):** Accepted comments wait in local buffers wrapped in `CommentPatch` records mapping to their respective line indices.
- **Differential Compilation (`generate_batch_diff`):** Groups all edits for a single file cluster, loads the absolute raw `file_content` via `CommentKGTool`, and safely computes unified diff hunks encapsulating the new lines. 
- **Application (`apply_batch_diff`):** The patch engine strictly searches for the target baseline signature context. If the file has changed on disk mismatching the context lines, that individual diff hunk safely skips over rather than corrupting neighbor logic.

### 8. Memory Writeback & Termination (`update_memories`)
- The run concludes by tracking any node failures during the `reflect` loop. If an error or hallucination type consecutively repeats, an automatic rule is appended to the `namespace=("comment_agent", REPOSITORY_ID)` memory.
- Transitions to the LangGraph `__end__` state, yielding the modified diff arrays back to the orchestrator.
