# Architecture — UML Diagram Agent

## Option C: Hybrid Architecture

The agent is described in its docstring as **"Option C — Hybrid Architecture"**: one shared bulk-retrieval node feeds a fan-out node that runs each diagram pipeline in parallel.

---

## LangGraph Graph Topology

The compiled `StateGraph` has **three top-level nodes** and a conditional fan-out edge:

```
shared_bulk_retrieval  →  triage  →×N  diagram_lane  →  END
```

Built in `uml_agent.py → _build_workflow()`:

```python
workflow = StateGraph(UMLDiagramAgentState)
workflow.add_node("shared_bulk_retrieval", shared_bulk_retrieval_node)
workflow.add_node("triage", triage_node)
workflow.add_node("diagram_lane", diagram_lane_node)

workflow.set_entry_point("shared_bulk_retrieval")
workflow.add_edge("shared_bulk_retrieval", "triage")
workflow.add_conditional_edges(
    "triage",
    fan_out_node,          # routing fn — returns List[Send]
    ["diagram_lane"],
)
workflow.add_edge("diagram_lane", END)
```

All branching happens via LangGraph’s `Send` API. `fan_out_node` returns one `Send("diagram_lane", SpecificDiagramState(...))` per diagram spec, and LangGraph executes all lanes in parallel.

---

## Overall Workflow State Diagram

![mermaid_522c8c8f](..\..\diagrams\architecture/mermaid_522c8c8f.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
stateDiagram-v2

    [*] --> shared_bulk_retrieval : agent.execute()

    shared_bulk_retrieval --> triage : retrieved_context + repository_context written

    state triage {
        direction TB
        [*] --> classify : changed_node_uris present?
        classify --> skip_unaffected : delta-update mode
        classify --> pass_through : full-generate mode
        skip_unaffected --> [*] : diagrams_to_skip + kg_changeset written
        pass_through --> [*] : no-op
    }

    triage --> diagram_lane : fan_out_node Send × N

    state diagram_lane {
        direction TB
        [*] --> type_retrieval
        type_retrieval --> gap_fill
        gap_fill --> generate
        generate --> validate
        validate --> sanitize
        sanitize --> render_check
        render_check --> render_fix : FAILED (attempts < 2)
        render_fix --> render_check : re-sanitized
        render_check --> collect_result : OK
        collect_result --> [*]
    }

    diagram_lane --> [*] : diagram_content merged via reducer
```

</details>


---

## Parallelism Model

LangGraph executes all `Send` targets in parallel at the framework level. `fan_out_node` returns one `Send` per non-skipped diagram spec, and LangGraph invokes all resulting `diagram_lane` nodes concurrently. Exceptions from individual lanes are captured inside `collect_result_node`; they do not abort other lanes. The `_merge_diagram_results` reducer accumulates all lane outputs into the parent `UMLDiagramAgentState.diagram_content`.

---

## Per-Diagram Pipeline

Each coroutine runs `_generate_single_diagram()`, which is an internal sequential pipeline of five phases:

![mermaid_a4e0dc8e](..\..\diagrams\architecture/mermaid_a4e0dc8e.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
stateDiagram-v2
    direction TB

    [*] --> type_retrieval : Start (SpecificDiagramState)

    state type_retrieval {
        direction LR
        det_queries : deterministic KG queries
        context_check : is_context_sufficient()
        det_queries --> context_check
    }

    type_retrieval --> gap_fill : Phase 1 done
    gap_fill --> generate : gap-fill LLM call (0 or 1)

    generate --> validate : raw Mermaid string
    validate --> sanitize : reviewed Mermaid string
    sanitize --> render_check : sanitize_mermaid()

    state render_fix_loop {
        direction LR
        render_check_inner : check_mermaid_syntax()
        llm_fix : LLM render-fix prompt
        render_check_inner --> llm_fix : FAILED (attempt < 2)
        llm_fix --> render_check_inner : re-sanitized
    }

    render_check --> render_fix_loop : Initial check
    render_fix_loop --> collect_result : Render OK or max retries

    collect_result --> [*] : result_key / result_content
```

</details>


### Phase Details

| Phase | LLM calls | Key code location |
|---|---|---|
| **1 — Shared bulk retrieval** | 0 | `shared_bulk_retrieval_node()` in `nodes.py` |
| **2 — Triage / changeset classification** | 0 | `triage_node()` in `nodes.py` |
| **3a — Type-specific retrieval** | 0 | `type_retrieval_node()` in `generators/nodes.py` |
| **3b — LLM gap-fill** | 0 or 1 | `gap_fill_node()` in `generators/nodes.py` |
| **4 — Context sufficiency check** | 0 | `strategy.is_context_sufficient()` inside `type_retrieval_node` |
| **5 — Generation** | 1 | `generate_node()` in `generators/nodes.py` |
| **6 — Validation** | 1 | `validate_node()` in `generators/nodes.py` |
| **7 — Sanitize** | 0 | `sanitize_node()` → `sanitize_mermaid()` in `sanitize.py` |
| **8 — Render check + fix loop** | 0 – 2 | `render_check_node` + `render_fix_node` in `generators/nodes.py` |

---

## `shared_bulk_retrieval_node`

**LLM calls: 0. Cypher queries: 2–3.**

Runs the following retrieval calls (missing chunks only):

| Step | Tool | What it fetches |
|---|---|---|
| 1 | `get_repository_overview` | name, languages, deps, entry points, core components |
| 2 | `get_cluster_summaries` | feature domain cluster list → `key_features` |
| 3 *(update mode only)* | `cypher_query` (changed files detail) | nodes representing changed files for targeted updates |

Results are accumulated into:
- `state["retrieved_context"]` — list of `ContextChunk` dicts
- `state["repository_context"]` — structured dict used by prompt builders

On exit: `current_step` is set to `"fan_out"` and `retrieval_rounds` is incremented by 1.

---

## `triage_node`

**LLM calls: 0. Runs only when `changed_node_uris` is non-empty and `update_mode=True`.**

In full-generate mode: returns `{}` immediately (no-op).

In delta-update mode:
1. Calls `nodes_by_uris()` Cypher query to resolve raw URIs → `KGNodeChange` records.
2. Builds a `KGChangeSet` with resolved changes and de-duplicated `changed_kinds`.
3. For each configured diagram, calls `strategy.is_affected_by_changes(kg_changeset, spec)`. Unaffected diagrams are added to `diagrams_to_skip` and their existing content is pre-filled into `diagram_content`.

**Reads:** `state["changed_node_uris"]`, `state["config"]`, `state["existing_diagram_content"]`, `state["update_mode"]`.

**Writes:** `state["kg_changeset"]`, `state["diagrams_to_skip"]`, partial `state["diagram_content"]` (unaffected diagrams only).

---

## `fan_out_node` (routing function)

**Reads:** `state["repository_id"]`, `state["retrieved_context"]`, `state["repository_context"]`, `state["config"]["diagrams"]`, `state["update_mode"]`, `state["existing_diagram_content"]`, `state["diagrams_to_skip"]`, `state["kg_changeset"]`, `state["changed_node_uris"]`.

**Returns:** `List[Send]` — one `Send("diagram_lane", SpecificDiagramState(...))` per diagram not in `diagrams_to_skip`.

Each `Send` seeds a `SpecificDiagramState` whose `change_type` is `"delta_update"` (delta mode) or `"full_generate"` (fresh generation). LangGraph executes all lanes concurrently.

---

## Update Mode

When `existing_diagram_content` is passed to `execute()`, the agent enters update mode:

- `state["update_mode"] = True`
- `state["changed_files"]` drives the `changed_files_detail` Cypher query in shared bulk retrieval
- Each diagram’s generation uses `build_update_generation_prompt()` instead of `build_generation_prompt()`, instructing the LLM to preserve unchanged parts

### Delta-Update Mode

When `changed_node_uris` is also provided, the agent activates the full delta-update path:

1. **`triage_node`** resolves URIs → `KGChangeSet`, then classifies each diagram via `strategy.is_affected_by_changes()`. Unaffected diagrams are passed through unchanged.
2. **`fan_out_node`** sets `change_type = "delta_update"` on each dispatched lane, enabling the lane’s type-specific retrieval to scope its queries to the changed nodes’ neighbourhood.
3. Only affected diagrams are regenerated, reducing LLM cost proportionally.

---

## Runtime Configuration

`_get_run_config()` builds the LangGraph `RunnableConfig` passed to `ainvoke`:

```python
{
    "run_name": "UMLDiagramAgent",
    "tags": ["uml-agent", "langgraph", "doc-synthesizer"],
    "metadata": {
        "agent": "UMLDiagramAgent",
        "workflow": "shared_bulk_retrieval → triage → diagram_lane×N",
    },
    "configurable": {
        "llm": <BaseChatModel>,
        "tools": [<LangChain tools>],
        "tracer": <PipelineTracer | None>,   # only when set_tracer() was called
    },
}
```

Node functions extract `llm` and `tools` from `config["configurable"]` at runtime. This means node functions are stateless closures — they never hold references to the model or tools directly.

---

## Key Constants

Defined at the top of `nodes.py`:

| Constant | Value | Purpose |
|---|---|---|
| `_MAX_GAP_FILL_ROUNDS` | `1` | Maximum LLM gap-fill rounds per diagram |
| `_MAX_RENDER_FIX_RETRIES` | `2` | Maximum render-fix attempts per diagram |
| `_MAX_CONTEXT_BLOCK_CHARS` | `40 000` | Context budget in generation user prompt |

---

## Execution Flow with `BaseAgent`

`UMLDiagramAgent` inherits from `BaseAgent[UMLDiagramAgentState]`. The execution template is:

```
agent.execute(**kwargs)
    └─ create_initial_state(**kwargs)
    └─ _pre_process(state)          # returns state unchanged (skips default prompt injection)
    └─ compiled_graph.ainvoke(state, config)
          └─ shared_bulk_retrieval_node
          └─ triage_node
          └─ diagram_lane ×N  (fan_out_node Send dispatch)
    └─ _post_process(final_state)   # returns {content: JSON string, metadata: {...}}
    └─ AgentResult(content, metadata, status)
```

`_post_process` returns:
- `content`: JSON string of `diagram_content` dict (key → Mermaid code)
- `metadata.retrieval_rounds`: number of shared retrieval rounds
- `metadata.context_chunks`: total context chunks collected
- `metadata.diagrams_generated`: list of diagram keys that succeeded
- `metadata.update_mode`: whether the run was an incremental update
