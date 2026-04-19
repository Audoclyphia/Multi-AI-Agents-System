# State & Models Reference — Comment Agent

**Source:** `app/agents/DocSynthesizer/CommentAgent/state.py`

---

## State Diagram (`CommentAgentState`)

The state dictionary is the backbone of the Comment Agent. Rather than retaining transient internal variables, the LangGraph process relies entirely on this class flowing through each independent node structure.

```python
class CommentAgentState(TypedDict):
    task_id: str                      # UUID tracking execution loop
    repository_id: str                # Scoped Knowledge Graph namespace
    input_node_uris: List[str]        # Strict, targeted string mappings explicitly provided to process
    input_file_paths: List[str]       # Array of paths if working via delta modifications 

    # Populated by the KG retrieval phase
    repository_context: Dict[str, Any] # Hydrated mapping with features, base languages, overall metrics
    resolved_nodes: List[KGNodeData]   # Raw output from CommentKGTool bulk-fetches

    # Orchestration and batching
    clusters: List[CommentCluster]
    current_cluster_index: int
    current_file_index: int
    current_node_index: int

    # Editing buffers
    active_patches: List[CommentPatch] # Diff representations awaiting file insertion
    file_results: List[FileResult]     # End-report tracking node successes, failures, error counts

    # Execution memory & system state
    memories: dict                     # Transient mappings (good_example, failure_pattern) from store
    config: "CommentConfig"            # Policy directives over comment rendering
    current_step: str                  # Fallback edge tracking property
    errors: List[str]                  # Aggregated execution failures
```

---

## Configurations: `CommentConfig`

`CommentConfig` is a dataclass containing strict policy implementations that control structural, syntactical, and threshold bounds of operation. By passing these across nodes, generation constraints remain unified and agnostic.

- `language` (`str`): Primary language context overriding default repo state.
- `verbosity` (`CommentVerbosity`): Determines output expansion. `MINIMAL`, `STANDARD` (baseline default), `EXTENDED` (comprehensive examples and edge cases).
- `comment_style` (`CommentStyle`): Syntax generation bounds (`AUTO`, `JAVADOC`, `DOXYGEN`, `SPHINX`, `INLINE`).
- `comment_public_only` (`bool`): Determines whether `_private` attributes / functions undergo documentation or are silently passed.
- `complexity_threshold` (`int`): If cyclomatic complexity is below this boundary, agent skips node as explicitly trivial (e.g. `getter`/`setter` properties).
- `max_retries` (`int`): Bounding the `generate_comment` → `reflect` loop to avoid infinite LLM ping-pongs.
- `check_grammar` (`bool`): Adds semantic checking validation during `reflect_node` processing to catch hallucinations.

---

## Patch State (`CommentPatch`)

Because the system manages source chunks deterministically rather than overwriting files entirely, the `active_patches` property holds instances of `CommentPatch`.

- `node_uri` (`str`): The target reference to bind to.
- `file_path` (`str`): Target string representation of the source document.
- `diff` (`str`): A strict formatting diff output matching unified `.diff` or `.patch` constructs showing unchanged code bounds wrapping modifications.
- `updated_snippet` (`str`): Transient buffer containing the current code snippet instance locally mutated until full execution wraps and drops to disk.
