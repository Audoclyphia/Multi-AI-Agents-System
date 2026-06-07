# State — API Documentation Agent

This document defines the TypedDicts and enums used by the API Documentation Agent workflow.

---

## Enums

### `OutputFormat`

Supported output formats:

- `openapi_json`
- `openapi_yaml`
- `markdown`

### `OperationType`

Supported endpoint operations:

- `add`
- `modify`
- `delete`

---

## Core Data Types

### `EndpointOperation`

Represents an operation the agent should apply to an endpoint.

| Field | Type | Purpose |
|---|---|---|
| `operation` | `OperationType` | Add, modify, or delete |
| `endpoint` | `str` | Endpoint URL |
| `method` | `Optional[str]` | HTTP method |
| `old_endpoint` | `Optional[str]` | Old endpoint for modify operations |
| `new_endpoint` | `Optional[str]` | New endpoint for modify operations |
| `old_method` | `Optional[str]` | Old HTTP method for modify operations |
| `uri` | `Optional[str]` | KG node URI |
| `summary` | `Optional[str]` | Endpoint summary from KG or input |
| `code_snippets` | `Optional[str]` | Code snippets used for inference |

### `EndpointData`

Endpoint metadata retrieved from the Knowledge Graph.

| Field | Type | Purpose |
|---|---|---|
| `uri` | `str` | KG node URI |
| `endpoint` | `str` | Endpoint path |
| `summary` | `str` | Implementation summary |
| `codeSnippets` | `str` | Optional code snippets |
| `method` | `Optional[str]` | Known HTTP method |

### `GeneratedDocumentation`

OpenAPI documentation inferred by the LLM.

| Field | Type | Purpose |
|---|---|---|
| `method` | `str` | HTTP method |
| `summary` | `str` | Short summary |
| `description` | `str` | Detailed documentation |
| `operation_id` | `str` | OpenAPI operationId |
| `tags` | `List[str]` | API tags |
| `parameters` | `List[Dict[str, Any]]` | Path/query/header parameters |
| `request_body` | `Optional[Dict[str, Any]]` | Request body schema |
| `responses` | `Dict[str, Any]` | Response definitions |
| `examples` | `Optional[Dict[str, Any]]` | Examples for requests/responses |

### `ReflectionIssue`

A single issue reported by the reflector.

| Field | Type | Purpose |
|---|---|---|
| `endpoint` | `str` | Endpoint being checked |
| `issue_type` | `str` | `missing_field`, `mismatch`, `hallucination`, or `inconsistency` |
| `severity` | `str` | `error`, `warning`, or `info` |
| `field` | `str` | Field where the issue occurred |
| `expected` | `str` | Expected value |
| `actual` | `str` | Actual value |
| `message` | `str` | Human-readable explanation |

### `ReflectionResult`

Aggregated validation result from the reflector.

| Field | Type | Purpose |
|---|---|---|
| `is_valid` | `bool` | True when no critical errors remain |
| `issues` | `List[ReflectionIssue]` | All validation issues |
| `endpoints_validated` | `int` | Number of endpoints checked |
| `endpoints_passed` | `int` | Number of endpoints that passed |
| `needs_regeneration` | `List[str]` | Endpoints that need regeneration |

### `AgentOutput`

Final payload returned to the orchestrator.

| Field | Type | Purpose |
|---|---|---|
| `agent` | `str` | Agent identifier |
| `endpoint` | `str` | Endpoint or summary label |
| `documentation` | `Dict[str, Any]` | Final YAML/JSON/Markdown output |
| `status` | `str` | `success` or `error` |
| `processing_time_ms` | `int` | Execution time |
| `error_message` | `Optional[str]` | Error details |
| `operations_completed` | `Optional[List[str]]` | Completed action log |

---

## Workflow State

### `ApiAgentState`

State passed through the LangGraph workflow.

Important state groups:

- **Input:** `endpoint_path`, `repository_id`, `user_id`, `existing_api_document`, `api_yaml_spec`
- **Operations:** `endpoint_operations`
- **KG query:** `endpoint_data`, `kg_context_nodes`, `kg_query_success`
- **LLM generation:** `generated_docs`, `llm_success`
- **Reflection:** `reflection_result`, `reflection_passed`, `endpoints_to_regenerate`, `regeneration_count`, `max_regenerations`
- **Output:** `output_format`, `formatted_output`, `agent_output`, `operations_completed`
- **Control:** `current_step`, `errors`, `start_time`

The state is `total=False`, which allows each node to write only the subset of fields it owns.