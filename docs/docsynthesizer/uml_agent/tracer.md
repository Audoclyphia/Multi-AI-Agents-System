# Pipeline Tracer — Observability

**Source:** `app/agents/DocSynthesizer/UMLDiagramAgent/tracer.py`

---

## Purpose

`PipelineTracer` is an opt-in structured event log that captures every significant event during a diagram generation run: tool calls and results, LLM prompts and responses, context sufficiency decisions, sanitization diffs, and render-check outcomes.

When no tracer is attached, the pipeline behaves identically with zero overhead — all `if tracer:` guards short-circuit.

---

## Enabling the Tracer

```python
from app.agents.DocSynthesizer.UMLDiagramAgent.tracer import PipelineTracer

tracer = PipelineTracer()
agent.set_tracer(tracer)

result = await agent.execute(...)

# Human-readable text dump
print(tracer.dump_text())

# Structured JSON for downstream tools
import json
data = tracer.dump_json()  # returns dict
```

The tracer is passed to node functions via `config["configurable"]["tracer"]` by `_get_run_config()`. `set_tracer(None)` disables it.

---

## `TraceEvent` Structure

Each event is a `@dataclass`:

| Field | Type | Description |
|---|---|---|
| `timestamp` | `str` | Wall-clock time formatted as `HH:MM:SS.mmm` |
| `elapsed_ms` | `float` | Milliseconds since tracer creation |
| `phase` | `str` | Which pipeline phase emitted this event |
| `diagram_key` | `str` | The diagram being processed (`""` for shared/global steps) |
| `event_type` | `str` | Category of the event (see table below) |
| `title` | `str` | Short human-readable label |
| `data` | `Dict[str, Any]` | Phase-specific payload |

### Event Types

| `event_type` | Emitted by | `data` keys |
|---|---|---|
| `tool_call` | Before each tool invocation | `tool`, `args` |
| `tool_result` | After each tool invocation | `tool`, `result` |
| `llm_prompt` | Before each LLM call | `messages` (list of `{role, content}`) |
| `llm_response` | After each LLM call | `content`, optionally `tool_calls` |
| `context_check` | After sufficiency check | `sufficient`, `reason` |
| `sanitization` | After `sanitize_mermaid()` | `before`, `after` |
| `info` | General status messages | varies |
| `error` | Exception or failure events | `error` (traceback or message) |

---

## Pipeline Phases

Events are tagged with the `phase` they belong to:

| Phase | When emitted |
|---|---|
| `shared_retrieval` | Inside `shared_bulk_retrieval_node` |
| `type_retrieval` | Phase 1 of `_type_specific_retrieval` (deterministic KG calls) |
| `gap_fill` | Phase 2 of `_type_specific_retrieval` (LLM gap-fill tool loop) |
| `generation` | Single-pass LLM generation in `_generate_single_diagram` |
| `validation` | LLM reviewer call in `_generate_single_diagram` |
| `sanitization` | After `sanitize_mermaid()` in `_generate_single_diagram` |
| `render_check` | After each `check_mermaid_syntax()` call |
| `render_fix` | LLM render-fix call when checker returns failure |
| `context_check` | After `strategy.is_context_sufficient()` |

---

## Convenience Recording Methods

### `tracer.record(phase, event_type, title, *, diagram_key="", data=None)`

Base method. Appends a `TraceEvent` to the internal list.

### `tracer.tool_call(phase, tool_name, args, *, diagram_key="")`

Shorthand for recording a `tool_call` event:
```python
data = {"tool": tool_name, "args": args}
```

### `tracer.tool_result(phase, tool_name, result, *, diagram_key="")`

Shorthand for recording a `tool_result` event:
```python
data = {"tool": tool_name, "result": result}
```

### `tracer.llm_prompt(phase, messages, *, diagram_key="", label="")`

Records all messages sent to the LLM in one event:
```python
data = {"messages": [{"role": ..., "content": ...}, ...]}
```

### `tracer.llm_response(phase, content, *, diagram_key="", label="", tool_calls=None)`

Records the LLM response:
```python
data = {"content": content}  # + "tool_calls" if present
```

### `tracer.context_check(diagram_key, sufficient, reason)`

Records a context sufficiency decision:
```python
data = {"sufficient": bool, "reason": str}
```
Title is `"Context SUFFICIENT for {key}"` or `"Context INSUFFICIENT for {key}"`.

### `tracer.sanitization(diagram_key, before, after)`

Records the before/after of a `sanitize_mermaid()` call:
```python
data = {"before": str, "after": str}
```

---

## Thread Safety

`PipelineTracer` is safe for concurrent use from `asyncio.gather` coroutines. Python's CPython list `append` is atomic, so events from parallel diagram pipelines are interleaved in wall-clock order without locks.

---

## Output Formats

### `tracer.dump_text() -> str`

Produces a readable multi-section text report:
- Header with total event count and elapsed time
- Events grouped by `diagram_key` (global first, then per-diagram)
- Each event formatted as: `[HH:MM:SS.mmm | +Xms] PHASE · event_type  title`
- `data` fields rendered as indented JSON

### `tracer.dump_json() -> dict`

Returns a raw dict:
```json
{
  "total_events": 42,
  "elapsed_ms": 3247.8,
  "events": [
    {
      "timestamp": "14:32:01.123",
      "elapsed_ms": 12.4,
      "phase": "shared_retrieval",
      "diagram_key": "",
      "event_type": "tool_call",
      "title": "TOOL → get_repository_overview",
      "data": {"tool": "get_repository_overview", "args": {"repo_id": "my-repo"}}
    },
    ...
  ]
}
```

---

## Example Trace Sequence for One Diagram

A typical `class` diagram trace (events in order):

```
[shared_retrieval] info          Starting shared bulk retrieval
[shared_retrieval] tool_call     TOOL → get_repository_overview
[shared_retrieval] tool_result   TOOL ← get_repository_overview
[shared_retrieval] tool_call     TOOL → get_cluster_summaries
[shared_retrieval] tool_result   TOOL ← get_cluster_summaries
[shared_retrieval] tool_call     TOOL → cypher_query  (_label: module_hierarchy)
[shared_retrieval] tool_result   TOOL ← cypher_query:module_hierarchy
[shared_retrieval] info          Shared retrieval complete: 3 chunks

[type_retrieval]   tool_call     TOOL → cypher_query  (_label: classes_and_interfaces)
[type_retrieval]   tool_result   TOOL ← cypher_query:classes_and_interfaces
[type_retrieval]   tool_call     TOOL → cypher_query  (_label: class_members)
[type_retrieval]   tool_result   TOOL ← cypher_query:class_members

[gap_fill]         llm_prompt    Gap-fill LLM prompt
[gap_fill]         llm_response  Gap-fill LLM response (round 1) — no tool_calls
                                 (LLM responded CONTEXT_COMPLETE)

[context_check]    context_check Context SUFFICIENT for class_overview

[generation]       info          Starting pipeline for 'class_overview' (class)
[generation]       llm_prompt    Generation LLM prompt for class_overview
[generation]       llm_response  Generation LLM response for class_overview

[validation]       llm_prompt    Validation LLM prompt for class_overview
[validation]       llm_response  Validation LLM response for class_overview

[sanitization]     sanitization  (before → after diff)

[render_check]     info          Diagram 'class_overview' renders OK
```
