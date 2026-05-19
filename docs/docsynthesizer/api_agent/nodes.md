# Nodes — API Documentation Agent

The API Documentation Agent workflow is split into a small number of async nodes. Each node consumes `ApiAgentState` and returns a partial update dictionary.

---

## Node Overview

| Node | Purpose |
|---|---|
| `process_deletes_node` | Remove old endpoint definitions for DELETE/MODIFY operations |
| `query_knowledge_graph_node` | Fetch endpoint data and related KG context |
| `llm_processing_node` | Generate OpenAPI documentation with the LLM |
| `reflector_node` | Validate generated documentation against KG data |
| `output_node` | Merge generated docs into YAML and build the final output |

---

## `process_deletes_node`

Runs before generation to handle destructive changes.

Behavior:

- Deletes endpoints for `DELETE` operations.
- Removes old endpoints first for `MODIFY` operations.
- Updates the in-memory YAML spec in workflow state.

Writes:

- `api_yaml_spec`
- `existing_api_document`
- `operations_completed`
- `errors`
- `current_step`

## `query_knowledge_graph_node`

Loads endpoint metadata from the Knowledge Graph and augments it with operation-supplied data.

Behavior:

- Fetches endpoint records.
- Filters stale delete targets.
- Appends operation-provided endpoints not already present in KG results.
- Collects related context nodes per endpoint URI.

Writes:

- `endpoint_data`
- `kg_context_nodes`
- `kg_query_success`
- `current_step`

## `llm_processing_node`

Generates full OpenAPI documentation for each endpoint.

Behavior:

- Uses `DocumentationGeneratorTool`.
- Supports regeneration mode when the reflector requests fixes.
- Loads repository memory examples to improve output quality.

Writes:

- `generated_docs`
- `llm_success`
- `endpoints_to_regenerate`
- `regeneration_count`
- `current_step`

## `reflector_node`

Validates generated docs against KG data before final output.

Checks include:

- endpoint mismatch,
- HTTP method mismatch,
- missing fields,
- low summary relevance,
- missing path parameters.

If critical issues are found and regeneration is still allowed, the node routes back to `llm_processing`.

Writes:

- `reflection_result`
- `reflection_passed`
- `endpoints_to_regenerate`
- `current_step`
- `errors`

## `output_node`

Builds the final YAML output and wraps it in `AgentOutput`.

Behavior:

- Adds generated endpoints to the in-memory OpenAPI spec.
- Merges tags.
- Serializes the final YAML document.
- Sets the final status and processing metadata.

Writes:

- `api_yaml_spec`
- `existing_api_document`
- `formatted_output`
- `output_format`
- `agent_output`
- `operations_completed`
- `current_step`

---

## Conditional Routing

The workflow contains a regeneration loop:

- `reflector` routes to `llm_processing` when endpoints need regeneration and the maximum regeneration count has not been reached.
- Otherwise it routes to `output`.

This gives the agent a lightweight self-correction pass without making the graph complex.