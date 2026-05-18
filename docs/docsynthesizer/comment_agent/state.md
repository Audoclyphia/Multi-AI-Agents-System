# State & Models Reference — Comment Agent

**Source:** `app/agents/DocSynthesizer/CommentAgent/state.py`

---

## State Diagram (`CommentAgentState`)

The state dictionary is the backbone of the Comment Agent. Rather than retaining transient internal variables, the LangGraph process relies entirely on this class flowing through each independent node structure. Recent updates have introduced keys to support batch generation pipelines.

```python
class CommentAgentState(TypedDict):
    task_id: str                      # UUID tracking execution loop
    repository_id: str                # Scoped Knowledge Graph namespace
    input_node_uris: List[str]        # Strict, targeted string mappings explicitly provided to process
    input_files: List[Dict[str, Any]] # Raw file payloads injected by orchestrator

    # Pipeline nodes (Post-filtering)
    all_filtered_nodes: List[KGNodeData] # All valid nodes needing comments across all files
    
    # Batch Generation Loop State
    batches: List[List[KGNodeData]]      # Nodes partitioned into chunks (e.g. 20 per chunk)
    current_batch_index: int             # Tracks LLM batch generation progress
    batch_comments: Dict[str, str]       # Output buffer mapping node_uri -> generated raw comment

    # File & Node Verification Loop State
    current_file_index: int
    current_node_index: int
    current_file_path: Optional[str]
    current_file_content: Optional[str]
    filtered_nodes: List[KGNodeData]     # Nodes scoped specifically to the current_file_path

    # Editing buffers
    pending_edits: List[Dict[str, Any]]  # Active edits building up for the current file
    generated_diff: Optional[str]        # The unified diff created by PatchApplicator
    file_results: List[FileResult]       # End-report tracking node successes, diffs, error counts
    all_patches: List[CommentPatch]      # Flat list of all successful patches

    # Execution memory & system state
    memories: List[Dict[str, Any]]       # Transient mappings (good_example, failure_pattern) from store
    config: "CommentConfig"              # Policy directives over comment rendering
    current_step: str                    # State tracking router edge 
    errors: Optional[str]                # Aggregated execution failures
```

---

## Configurations: `CommentConfig`

`CommentConfig` is a dataclass containing strict policy implementations that control structural, syntactical, and threshold bounds of operation. By passing these across nodes, generation constraints remain unified and agnostic.

- `language` (`str`): Primary language context overriding default repo state.
- `verbosity` (`CommentVerbosity`): Determines output expansion. `MINIMAL`, `STANDARD` (baseline default), `EXTENDED` (comprehensive examples and edge cases).
- `comment_style` (`CommentStyle`): Syntax generation bounds (`AUTO`, `JAVADOC`, `DOXYGEN`, `SPHINX`, `INLINE`).
- `comment_public_only` (`bool`): Determines whether `_private` attributes / functions undergo documentation or are silently passed.
- `complexity_threshold` (`int`): If cyclomatic complexity is below this boundary, agent skips node as explicitly trivial (e.g. `getter`/`setter` properties).
- `batch_size` (`int`): Number of nodes bundled into a single LLM prompt during `generate_batch_comments`.
- `relevance_threshold` (`float`): Minimum cosine similarity score required for an historical memory (via `embedding_checker`) to be included in the LLM prompt.
- `max_retries` (`int`): Bounding the `generate_comment` → `reflect` loop to avoid infinite LLM ping-pongs.

---

## Batch Integration (`batch_comments`)

The transition to batch-generation deeply relies on the `batch_comments` dictionary. 
1. The `generate_batch_comments_node` populates `batch_comments` with raw LLM responses.
2. The `generate_comment_node` inside the file loop simply pulls from `batch_comments[node_uri]` instead of hitting the LLM API. 
3. Only if a node fails the `reflect_node` evaluation does the `current_retry_count` increment, forcing `generate_comment_node` to bypass `batch_comments` and invoke a targeted, single-shot LLM correction.

---

## Patch State (`CommentPatch`)

Because the system manages source chunks deterministically rather than overwriting files entirely, the agent builds `CommentPatch`es before converting them to `.diff` strings.

- `node_uri` (`str`): The target reference to bind to.
- `file_path` (`str`): Target string representation of the source document.
- `insert_at_line` (`int`): Safely calculated insertion boundary (avoids decorators/annotations).
- `comment_text` (`str`): The verified, syntax-formatted comment block.
- `replaced_existing` (`bool`): Indicates if a previous comment was overwritten.
