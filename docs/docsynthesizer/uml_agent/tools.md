# Tools Reference — UML Diagram Agent

**Source:** `app/agents/DocSynthesizer/UMLDiagramAgent/tools.py` + `app/agents/DocSynthesizer/graph_tools.py`

---

## Overview

All tools are LangChain `@tool`-decorated `async` functions. They are created by the factory function `create_diagram_tools()` and passed to node functions via `config["configurable"]["tools"]`.

### Tool Set Structure

```
create_diagram_tools(kg_client, embed_model, vector_index_name)
  │
  ├── build_common_kg_tools(ctx)      ← shared tools (graph_tools.py)
  │     ├── cypher_query
  │     ├── semantic_search
  │     ├── get_repository_overview
  │     ├── get_cluster_summaries
  │     └── get_file_details
  │
  └── UML-specific tools (tools.py)
        ├── get_class_relationships
        ├── get_call_chain
        └── get_architecture_components
```

All tools close over a `KGContext` instance that holds the Neo4j client and the embedding model.

---

## Common KG Tools (from `graph_tools.py`)

These are shared between the README Agent and the UML Diagram Agent.

### `cypher_query`

Executes an arbitrary Cypher query against Neo4j.

| Parameter | Type | Description |
|---|---|---|
| `query` | `str` | Full Cypher query string |
| `params` | `str` | JSON-encoded dict of query parameters |
| `limit` | `int` | Max result rows (applied inside the tool, default 60) |

**Use in UML agent:** used for type-specific retrieval queries (`classes_and_interfaces`, `class_members`, `entry_points_and_snippets`, `file_summaries`, `module_hierarchy`, `changed_files_detail`) and LLM gap-fill custom queries.

---

### `semantic_search`

Performs vector-similarity search over `text_embedding` properties on Neo4j nodes.

First checks whether a native vector index exists (checks `SHOW INDEXES` and caches the result). If a vector index is present, uses `db.index.vector.queryNodes`. Falls back to brute-force cosine similarity if no index is found.

| Parameter | Type | Description |
|---|---|---|
| `query` | `str` | Natural language search string |
| `repo_id` | `str` | Repository ID to scope the search |
| `node_kind` | `str` | Optional: filter by node label (`CLASS`, `FUNCTION`, etc.) |
| `limit` | `int` | Max results (default 15) |

**Use in UML agent:** available for LLM gap-fill tool calls only. Not called directly by deterministic retrieval.

---

### `get_repository_overview`

Returns a structured overview of the repository from the KG.

| Parameter | Type | Description |
|---|---|---|
| `repo_id` | `str` | Repository ID or name |

Returns a JSON object with keys: `name`, `languages`, `dependencies` (or `deps`), `entry_points`, `core_components`, `files`.

**Use in UML agent:** called by `shared_bulk_retrieval_node` as Step 1.

---

### `get_cluster_summaries`

Returns cluster (feature domain) summaries for a repository.

| Parameter | Type | Description |
|---|---|---|
| `repo_id` | `str` | Repository ID or name |

Returns a JSON array of cluster dicts, each with `feature_domain` or `purpose`.

**Use in UML agent:** called by `shared_bulk_retrieval_node` as Step 2.

---

### `get_file_details`

Returns detailed information about one or more specific files.

| Parameter | Type | Description |
|---|---|---|
| `repo_id` | `str` | Repository ID or name |
| `file_paths` | `List[str]` | Specific file paths to fetch |

**Use in UML agent:** available for LLM gap-fill calls (mentioned in the gap-fill system prompt as a preferred precise lookup tool).

---

## UML-Specific Tools (from `tools.py`)

Created alongside common tools in `create_diagram_tools()`. All have a hard cap of 60 result rows (`_MAX_RESULT_ROWS`).

### `get_class_relationships`

Retrieves class inheritance and usage edges for a target class.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `repo_id` | `str` | — | Repository ID, name, or URI |
| `class_name` | `str` | — | Name or file path of the target class |
| `depth` | `int` | `2` | Relationship traversal depth (clamped to 1–3) |
| `limit` | `int` | `50` | Max relationship rows (clamped to ≤ 60) |

Runs the `class_relationships(depth)` Cypher query from `kg_queries`.

**When used:** type-specific retrieval for `class` diagrams, **only when `spec["scope"]` is a specific class name** (not `"whole repository"` / `"all"` / `""`).

---

### `get_call_chain`

Explores function/method call chains by traversing `USES` edges between `FUNCTION` and `METHOD` nodes.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `repo_id` | `str` | — | Repository ID, name, or URI |
| `function_name` | `str` | — | Starting function/method name or path |
| `direction` | `str` | `"both"` | `"out"` (callees), `"in"` (callers), `"both"` |
| `depth` | `int` | `2` | Traversal hops (clamped to 1–3) |
| `limit` | `int` | `40` | Max result rows (clamped to ≤ 60) |

Runs the `call_chain(direction, depth)` Cypher query from `kg_queries`.

**When used:** type-specific retrieval for `sequence` diagrams, **only when `spec["scope"]` is a specific function name**.

---

### `get_architecture_components`

Retrieves high-level architectural components ranked by connectivity degree.

Finds `MODULE`, `SERVICE`, `PACKAGE`, and `FILE` nodes ranked by the number of `IMPORTS`/`USES`/`DEPENDS_ON` edges, together with their outgoing dependency edges.

| Parameter | Type | Default | Description |
|---|---|---|---|
| `repo_id` | `str` | — | Repository ID, name, or URI |
| `limit` | `int` | `30` | Max top components (clamped to ≤ 60) |

Runs the `architecture_components()` Cypher query from `kg_queries`.

**When used:** always called by type-specific retrieval for `architecture` diagrams.

---

## Tool Invocation

All tools are invoked through `invoke_tool(tool_map, name, args)` defined in `tool_utils.py`:

```python
async def invoke_tool(tool_map, name, args) -> str:
    t = tool_map.get(name)
    if t is None:
        return json.dumps({"error": f"Tool '{name}' not found"})
    try:
        result = await t.ainvoke(args)
        return result if isinstance(result, str) else json.dumps(result, default=str)
    except Exception as exc:
        return json.dumps({"error": str(exc)})
```

- Errors are returned as JSON `{"error": "..."}` strings, never raised.
- Results are always strings (JSON-encoded if the tool returns a non-string).
- `_should_keep_context_chunk()` filters error responses before they land in `retrieved_context`.

---

## `KGContext`

Shared context object that all tool closures capture:

```python
class KGContext:
    kg_client: Optional[Any]        # Neo4j async service; None → all queries return []
    embed_fn: Optional[Any]         # HuggingFaceEmbeddings or sentence-transformers model
    vector_index_name: str          # Neo4j vector index name
    _index_verified: Optional[bool] # cached result of SHOW INDEXES check
```

### Embedding model loading

If `embed_model` is not passed to `create_diagram_tools()`, `KGContext` tries to auto-load one from `settings.llm.embedding_model_name` using `HuggingFaceEmbeddings`. If the setting is missing or the import fails, `embed_fn` is set to `None` and `semantic_search` returns an `"no embedding model available"` note (which `_should_keep_context_chunk` discards).

### `KGContext.embed(text)` resolution

Supports:
1. LangChain embedding model (`embed_query` method)
2. Sentence Transformers model (`encode` method → `.tolist()`)

### `KGContext.has_vector_index()`

Caches the result of `SHOW INDEXES YIELD name, type WHERE type = 'VECTOR'` on first call.
