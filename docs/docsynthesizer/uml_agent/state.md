# State Schema — UML Diagram Agent

**Source:** `app/agents/DocSynthesizer/UMLDiagramAgent/state.py`

---

## `UMLDiagramAgentState`

The single TypedDict that flows through the entire LangGraph workflow (`total=False` — all fields are optional at construction time).

### Input Fields

| Field | Type | Description |
|---|---|---|
| `repository_id` | `str` | Repository identifier as stored in the Neo4j knowledge graph |
| `task_id` | `str` | Task identifier, used for tracing and logging |

### Configuration Fields

| Field | Type | Description |
|---|---|---|
| `config` | `DiagramsConfig` | Holds a `diagrams` dict mapping string keys to `DiagramSpec` dicts |

### LLM Message History

| Field | Type | Reducer | Description |
|---|---|---|---|
| `messages` | `list[AnyMessage]` | `add_messages` | LangChain message list; accumulates using LangGraph's built-in `add_messages` reducer |

### Agentic Retrieval Fields

| Field | Type | Description |
|---|---|---|
| `retrieved_context` | `List[ContextChunk]` | All raw KG retrieval results, shared and type-specific |
| `retrieval_rounds` | `int` | How many shared retrieval rounds have completed (always 1 after `shared_bulk_retrieval_node`) |
| `context_sufficient` | `bool` | Set by per-type `is_context_sufficient()` check before generation |
| `repository_context` | `RepositoryContext` | Structured dict built from raw context chunks; used by all prompt builders |

### Generation State

| Field | Type | Allowed Values | Description |
|---|---|---|---|
| `current_step` | `Literal[...]` | `"shared_retrieval"`, `"fan_out"`, `"done"`, `None` | Tracks which top-level workflow step is active |

### Output Fields

| Field | Type | Description |
|---|---|---|
| `diagram_content` | `Dict[str, str]` | Maps diagram key (from config) → raw Mermaid code string |
| `diagram_files` | `Dict[str, str]` | Maps diagram key → generated file path (populated by caller if persisting to disk) |

### Update Mode Fields

| Field | Type | Description |
|---|---|---|
| `update_mode` | `bool` | `True` when `existing_diagram_content` was passed to `execute()` |
| `existing_diagram_content` | `Dict[str, str]` | Diagram key → current Mermaid source (used by update prompt) |
| `changed_files` | `Optional[List[str]]` | File paths that changed; drives `changed_files_detail` Cypher query in shared retrieval |

### Delta-Update Fields

Populated only during a KG-changeset-aware update (when `changed_node_uris` is provided).

| Field | Type | Description |
|---|---|---|
| `changed_node_uris` | `Optional[List[str]]` | Raw KG node URIs supplied by the upstream indexer for this commit |
| `kg_changeset` | `Optional[KGChangeSet]` | Resolved changeset built by `triage_node` from the raw URIs |
| `diagrams_to_skip` | `Optional[Dict[str, str]]` | Diagrams triage determined are unaffected — their existing content is pre-filled into `diagram_content` and they are never sent to a lane |

### Error / Retry Fields

| Field | Type | Description |
|---|---|---|
| `error` | `Optional[str]` | Joined error messages from failed diagram pipelines |
| `retry_count` | `int` | Managed by `BaseAgent.execute()` retry loop (max 3 attempts) |

---

## `DiagramSpec`

TypedDict (`total=False`) describing a single diagram to generate.

| Field | Type | Default | Description |
|---|---|---|---|
| `type` | `DiagramType` | **required** | One of `class`, `sequence`, `architecture` |
| `title` | `str` | — | Human-readable title injected into both the prompt and diagram comments |
| `description` | `str` | — | Optional free-text description; included in the generation user prompt |
| `include_in_readme` | `bool` | `False` | Hint for the DocSynthesizer orchestrator — whether to embed this diagram in the README |
| `include_legend` | `bool` | — | When `True`, the system prompt tells the LLM to add a legend if > 3 relationship types exist |
| `style` | `Optional[str]` | — | Free-form style hint such as `"simple"`, `"detailed"`, `"include attributes"` |
| `scope` | `str` | `"whole repository"` | Narrows retrieval and generation: e.g. `"whole repository"`, `"src/models"`, `"process_payment"` |
| `whole_project` | `Optional[bool]` | — | Flag for multi-repo contexts; tells architecture diagrams to include sibling repos |

### `scope` Semantics by Diagram Type

| Diagram type | Example scope values | Effect on retrieval |
|---|---|---|
| `class` | `"whole repository"`, `"src/models"`, `"UserService"` | Non-whole scopes also call `get_class_relationships(class_name=scope)` |
| `sequence` | `"whole repository"`, `"process_payment"` | Non-whole scopes also call `get_call_chain(function_name=scope, direction="out")` |
| `architecture` | `"deployment view"`, `"logical view"` | Scope is injected into the prompt as a description hint; no extra KG calls |

---

## `DiagramType`

`str` enum (`DiagramType(str, Enum)`):

| Member | Value | Mermaid Variant |
|---|---|---|
| `CLASS` | `"class"` | `classDiagram` |
| `SEQUENCE` | `"sequence"` | `sequenceDiagram` |
| `ARCHITECTURE` | `"architecture"` | `C4Context` / `C4Container` / `architecture-beta` |

---

## `DiagramsConfig`

TypedDict with one required field:

```python
class DiagramsConfig(TypedDict):
    diagrams: Dict[str, DiagramSpec]
```

The string keys are arbitrary names chosen by the caller (e.g. `"class_overview"`, `"main_flow"`). They become the keys in the `diagram_content` output dict.

---

## `DiagramStrategy`

`NamedTuple` stored in the `STRATEGY_REGISTRY` (see [generators.md](generators.md)):

```python
class DiagramStrategy(NamedTuple):
    get_retrieval_calls: RetrievalCallsFn   # (repo_id, spec) -> List[tuple]
    generation_guidance: str                # text injected into system prompt
    is_context_sufficient: ContextCheckFn  # (chunks) -> (bool, str)
    is_affected_by_changes: AffectedFn     # (changeset, spec) -> bool
```

`AffectedFn = Callable[[KGChangeSet, DiagramSpec], bool]` — given the resolved changeset and diagramspec, returns `True` if this diagram needs regenerating.

---

## `KGNodeChange`

TypedDict (`total=False`) representing one changed KG node, as resolved by `triage_node`:

| Field | Type | Description |
|---|---|---|
| `uri` | `str` | Unique URI of the KG node |
| `kind` | `str` | Node label — `CLASS`, `FUNCTION`, `METHOD`, `MODULE`, `FILE`, etc. |
| `name` | `str` | Simple name of the node |
| `file_path` | `str` | Source file that contains the node |
| `change_type` | `str` | `"added"`, `"modified"`, or `"deleted"` |

---

## `KGChangeSet`

TypedDict (`total=False`) holding the full resolved set of KG changes for one commit or update request:

| Field | Type | Description |
|---|---|---|
| `changes` | `List[KGNodeChange]` | All resolved changed nodes |
| `changed_kinds` | `List[str]` | De-duplicated list of unique node kinds that changed (e.g. `["CLASS", "FUNCTION"]`) |

---

## `SpecificDiagramState`

TypedDict (`total=False`) that flows through the compiled **lane subgraph** for a single diagram spec. Created by `fan_out_node` and passed via `Send("diagram_lane", ...)` for each diagram.

### Input Fields (set by `fan_out_node`)

| Field | Type | Description |
|---|---|---|
| `repository_id` | `str` | Repository identifier |
| `diagram_key` | `str` | Config key for this diagram |
| `spec` | `DiagramSpec` | Diagram spec from config |
| `shared_context` | `List[ContextChunk]` | Shared retrieval results from `shared_bulk_retrieval_node` |
| `repository_context` | `RepositoryContext` | Structured context dict |
| `update_mode` | `bool` | Whether this is an update run |
| `existing_content` | `Optional[str]` | Current Mermaid source for this diagram (update mode only) |
| `change_type` | `Literal["full_generate", "delta_update"]` | `"delta_update"` when delta-update mode is active; `"full_generate"` otherwise |
| `changed_uris` | `Optional[List[str]]` | KG node URIs that changed (passed through for delta-update neighbourhood queries) |

### Pipeline Fields

| Field | Type | Description |
|---|---|---|
| `full_context` | `List[ContextChunk]` | Grows as type-specific and gap-fill retrieval adds chunks |
| `diagram_content` | `str` | Raw Mermaid string produced by the generation node |
| `render_fix_attempts` | `int` | Count of render-fix loop iterations |
| `render_error` | `Optional[str]` | Last render error message (passed into the fix prompt) |

### Output Fields

| Field | Type | Description |
|---|---|---|
| `result_key` | `str` | Diagram key echoed from `collect_result_node` |
| `result_content` | `str` | Final validated Mermaid string |
| `result_error` | `Optional[str]` | Error reason if the lane failed |

---

## `ContextChunk`

Imported from `app/agents/DocSynthesizer/state.py`. TypedDict representing one unit of retrieved KG data:

| Field | Type | Description |
|---|---|---|
| `source` | `str` | `"relational"` (Cypher), `"semantic"` (vector search), or tool name |
| `query` | `str` | The Cypher query text or natural language search used |
| `data` | `Any` | Raw result rows (list of dicts) or serialized JSON string |
| `relevant_sections` | `List[str]` | Which documentation sections this chunk serves (filled at orchestrator level) |

---

## `RepositoryContext`

Imported from `app/agents/DocSynthesizer/state.py`. Structured dict built from raw `ContextChunk` data during `shared_bulk_retrieval_node`:

| Field | Type | Description |
|---|---|---|
| `name` | `str` | Repository name |
| `description` | `Optional[str]` | Repository description if available |
| `tech_stack` | `List[str]` | Technologies detected |
| `main_languages` | `List[str]` | Programming languages |
| `entry_points` | `List[str]` | Entry point file paths |
| `files` | `List[str]` | File list |
| `dependencies` | `List[str]` | External library dependencies |
| `core_components` | `List[Dict[str, Any]]` | High-level component descriptors with `name`, `type`, `summary_purpose` |
| `key_features` | `List[str]` | Feature domain names from cluster summaries (max 25) |

---

## Initial State Construction

`create_initial_state(**kwargs)` (in `uml_agent.py`) maps `execute()` keyword arguments to state fields:

```python
{
    "repository_id":            kwargs.get("repository_id", ""),
    "task_id":                  kwargs.get("task_id", ""),
    "config":                   kwargs.get("config") or {"diagrams": {}},
    "messages":                 [],
    "retrieved_context":        [],
    "retrieval_rounds":         0,
    "context_sufficient":       False,
    "repository_context":       {},
    "current_step":             "shared_retrieval",
    "diagram_content":          {},
    "diagram_files":            {},
    "update_mode":              bool(existing_diagram_content),
    "existing_diagram_content": kwargs.get("existing_diagram_content") or {},
    "changed_files":            kwargs.get("changed_files") or None,
    "changed_node_uris":        kwargs.get("changed_node_uris") or None,
    "kg_changeset":             None,
    "diagrams_to_skip":         None,
    "error":                    None,
    "retry_count":              0,
}
```
