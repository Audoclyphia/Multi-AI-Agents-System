# Nodes Reference — UML Diagram Agent

**Source:** `app/agents/DocSynthesizer/UMLDiagramAgent/nodes.py`

---

## Overview

`nodes.py` contains the top-level graph nodes and the routing function. Per-diagram pipeline nodes live in `generators/nodes.py` and are wired into the compiled lane subgraph in `generators/lane_graph.py`.

```
Public nodes / routing functions:
  shared_bulk_retrieval_node()   ← LangGraph node (step 1)
  triage_node()                  ← LangGraph node (step 2, delta-update only)
  fan_out_node()                 ← routing function; returns List[Send]

Private helper:
  _get_tracer()                  ← config → PipelineTracer | None
```

---

## `shared_bulk_retrieval_node`

**Signature:**
```python
async def shared_bulk_retrieval_node(
    state: UMLDiagramAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]
```

**LLM calls: 0. Always runs regardless of diagram type or count.**

Runs four deterministic retrieval steps:

### Step 1 — Repository Overview

Calls `get_repository_overview(repo_id=...)`.

Merges the result into `repository_context`:
- `name` — repository name
- `files` — file list
- `main_languages` — languages
- `dependencies` — from `dependencies` or `deps` key
- `entry_points`
- `core_components`

### Step 2 — Cluster Summaries

Calls `get_cluster_summaries(repo_id=...)`.

Extracts `feature_domain` or `purpose` from each cluster dict, up to 25 entries, and stores them as `repository_context["key_features"]`.

### Step 3 — Module Hierarchy (Cypher)

Runs the `module_hierarchy()` Cypher query via the `cypher_query` tool.

This is the only entry from `_SHARED_BULK_QUERIES`:
```python
_SHARED_BULK_QUERIES = [
    ("module_hierarchy", kg_queries.module_hierarchy()),
]
```

### Step 4 — Changed Files Detail (update mode only)

When `state["changed_files"]` is non-empty, runs `changed_files_detail()` Cypher query with `params={"repo_id": ..., "file_paths": [...]}`.

### Return Value

```python
{
    "retrieved_context": [ContextChunk, ...],  # accumulated chunks
    "repository_context": {...},               # merged structured dict
    "retrieval_rounds": previous + 1,
    "current_step": "fan_out",
}
```

---

## `triage_node`

**Signature:**
```python
async def triage_node(
    state: UMLDiagramAgentState,
    config: RunnableConfig,
) -> Dict[str, Any]
```

**LLM calls: 0. Runs only in delta-update mode.**

Classifies which diagrams need regeneration when `changed_node_uris` is provided.

**In full-generate mode** (no `changed_node_uris` or `update_mode=False`): returns `{}` immediately.

**In delta-update mode:**

### Step 1 — Resolve URIs

Calls `nodes_by_uris()` Cypher query with `{"uris": changed_node_uris}` to fetch each changed node’s `uri`, `kind`, `name`, and `file_path`.

### Step 2 — Build `KGChangeSet`

Constructs a `KGChangeSet` containing the resolved `changes` list and a de-duplicated `changed_kinds` list.

### Step 3 — Classify each diagram

For each diagram spec in `config["diagrams"]`, calls `strategy.is_affected_by_changes(kg_changeset, spec)` (see [generators.md](generators.md)). Diagrams that return `False` are added to `diagrams_to_skip` and their existing Mermaid content is pre-filled into `diagram_content` via the `_merge_diagram_results` reducer so they pass through unchanged.

### Return Value (delta-update mode)

```python
{
    "kg_changeset": KGChangeSet(...),
    "diagrams_to_skip": {"key": "reason", ...},
    "diagram_content": {"unaffected_key": "existing_mermaid", ...},
}
```

---

## `fan_out_node`

**Signature:**
```python
def fan_out_node(state: UMLDiagramAgentState) -> List[Send]
```

**Synchronous routing function (not `async`). LLM calls: 0.**

Dispatches one `Send("diagram_lane", SpecificDiagramState(...))` per diagram that is NOT in `diagrams_to_skip`. LangGraph executes all resulting `diagram_lane` invocations in parallel.

**Guard:** if `config["diagrams"]` is empty, returns `[]`.

### Key fields set on each `SpecificDiagramState`

| Field | Value |
|---|---|
| `repository_id` | from `state["repository_id"]` |
| `diagram_key` | the config key for this diagram |
| `spec` | the `DiagramSpec` for this diagram |
| `shared_context` | copy of `state["retrieved_context"]` |
| `repository_context` | copy of `state["repository_context"]` |
| `update_mode` | `state["update_mode"]` |
| `existing_content` | `state["existing_diagram_content"].get(key, "")` |
| `change_type` | `"delta_update"` if delta mode, else `"full_generate"` |
| `changed_uris` | `state["changed_node_uris"]` (delta mode only, else `[]`) |
| `full_context` | copy of `shared_context` (starting point for lane retrieval) |

### Return Value

```python
[Send("diagram_lane", SpecificDiagramState(...)), ...]   # one per non-skipped diagram
```

---

## Per-Diagram Lane Pipeline

Each `Send` dispatch triggers the compiled lane subgraph (`generators/lane_graph.py`), which runs the following 8-node pipeline for each diagram:

```
type_retrieval → gap_fill → generate → validate → sanitize
    → render_check ──(fix)──> render_fix ──┐
                  └──(correct)──> collect_result → END
```

| Phase | LLM calls | Description |
|---|---|---|
| `type_retrieval` | 0 | Runs strategy `get_retrieval_calls`; deterministic KG queries |
| `gap_fill` | 0 or 1 | Optional LLM gap-fill round to supplement context |
| `generate` | 1 | Single-pass LLM generation; produces raw Mermaid string |
| `validate` | 1 | LLM self-review; corrects the generated diagram |
| `sanitize` | 0 | `sanitize_mermaid()` applies type-specific fixes |
| `render_check` | 0 | `check_mermaid_syntax()` tests actual render |
| `render_fix` | 0–2 | LLM fix prompt if render fails; loops back to `render_check` |
| `collect_result` | 0 | Packages `result_key` / `result_content` / `result_error` |

The lane’s terminal `result_key` / `result_content` are merged back into
`UMLDiagramAgentState.diagram_content` via the `_merge_diagram_results` reducer.

See [architecture.md](architecture.md) for the workflow diagram and [generators.md](generators.md) for per-type strategy details.

---

## Lane Pipeline — `generators/nodes.py`

> The per-diagram pipeline nodes (`type_retrieval_node`, `gap_fill_node`, `generate_node`, etc.) have moved to `generators/nodes.py` and are compiled into the lane subgraph (`generators/lane_graph.py`). The step descriptions below remain accurate.

### `type_retrieval_node` (type-specific retrieval)

Starts with a copy of `shared_context` and adds type-specific chunks.

### Phase 1 — Deterministic queries

Looks up the `DiagramStrategy` from `STRATEGY_REGISTRY[diagram_type]` and calls `strategy.get_retrieval_calls(repo_id, spec)`. Each call returns a list of `(label, tool_name, args)` tuples. Each is executed via `invoke_tool()`.

Chunks that `_should_keep_context_chunk()` rejects (empty arrays, error dicts, neo4j "no data" messages, "no embedding model available" messages) are silently dropped.

### Phase 2 — LLM gap-fill (conditional)

Only runs when **both** `llm` and `all_tools` are provided.

1. Builds a `build_context_digest()` — compact text summary of collected chunks
2. Builds a `build_gap_fill_user_prompt()` with repo and spec details
3. Binds tools to the LLM via `llm.bind_tools(all_tools)`
4. Invokes up to `_MAX_GAP_FILL_ROUNDS = 1` LLM round:
   - If response has `tool_calls`: normalizes args via `_normalize_gap_fill_args()`, executes each tool, appends `ToolMessage` to gap messages, adds valid results as new `ContextChunk`s
   - If no `tool_calls`: breaks immediately (LLM decided context is complete)
5. On any exception: logs a warning and continues with deterministic context only

**Gap-fill is wrapped in a broad `try/except` — it never blocks diagram generation.**

---

### `generate_node`

Returns `{"content": mermaid_code, "error": ""}` on success or `{"content": "", "error": reason}` on failure.

### Step 1 — Type-specific retrieval

Calls `_type_specific_retrieval(...)` to get the full context list.

**No-LLM shortcut:** if `llm is None`, returns a placeholder string immediately:
```
```mermaid
%% Placeholder {dtype_value} diagram
```
```

### Step 1b — Context sufficiency check

Calls `strategy.is_context_sufficient(full_context) → (bool, reason)`.

If insufficient: returns `{"content": "", "error": "Insufficient context: {reason}"}`.

### Step 2 — Generation

Builds:
- `system_prompt = build_system_prompt(spec, generation_guidance=strategy.generation_guidance)`
- `user_prompt` = `build_update_generation_prompt(...)` (update mode) or `build_generation_prompt(...)` (fresh generation)

Calls `llm.ainvoke([SystemMessage, HumanMessage])`.

If the response is < 20 characters: returns an insufficient-output error.

### Step 3 — Validation

Builds `build_validation_prompt(spec, diagram_content, full_context)`.

Calls `llm.ainvoke([SystemMessage(validation_prompt), HumanMessage("Review and correct the diagram.")])`.

If the validated response is ≥ 20 characters, it replaces `diagram_content`. On any exception, the original generation output is kept.

### Step 4 — Sanitize

Calls `sanitize_mermaid(diagram_content, dtype_value)`.

This strips fences and applies diagram-type-specific fixes (see [sanitizer.md](sanitizer.md)).

### Step 5 — Render check + LLM fix loop

Runs up to `_MAX_RENDER_FIX_RETRIES + 1 = 3` times:

```
check_mermaid_syntax(diagram_content, dtype_value)
  → (True, "")   → break (success)
  → (False, err) → if attempts remain:
                      build_render_fix_prompt(diagram_content, err, dtype_value)
                      llm.ainvoke([HumanMessage(fix_prompt)])
                      sanitize_mermaid(fixed, dtype_value)
                      → loop again
                   else:
                      log error, return current content anyway
```

Even if render check fails after all retries, the last Mermaid string is returned in `content` rather than discarded. The diagram is never silently dropped due to render failures.

---

## Helper Functions

### `_should_keep_context_chunk(result)`

Returns `False` (discard chunk) when:
- The result parses as a dict with `"error"` key
- The result parses as a dict where `"note"` starts with `"no "`
- The result parses as an empty list
- The result string contains `"no embedding model available"`
- The result string is `"[]"`, `"{}"`, or empty

### `_normalize_gap_fill_args(tool_name, args)`

For `cypher_query`: if `params` is a dict, serializes it to JSON string (the tool signature expects a string, not a dict).

### `_safe_json_loads(value)`

Tries `json.loads(value)` if value is a string; returns `None` on failure. Returns non-strings unchanged.

### `_to_list(value)`

Coerces `None` → `[]`, single values → `[value]`, lists → pass-through.
