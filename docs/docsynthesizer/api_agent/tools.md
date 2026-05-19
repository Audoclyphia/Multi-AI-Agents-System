# Tools — API Documentation Agent

This document describes the tool classes used by the API Documentation Agent.

---

## Tool Factory

### `create_api_agent_tools(kg_client=None, llm=None, yaml_file_path="api_documentation.yaml")`

Returns the runtime tool registry used by the compiled graph.

Returned keys:

- `kg_tool`
- `doc_generator`
- `formatter`
- `yaml_tool`

---

## Tool Classes

### `YAMLFileTool`

Manages the in-memory OpenAPI spec used by the workflow.

Main methods:

- `default_spec()` — returns a minimal OpenAPI 3.0.3 document.
- `parse_yaml_document(yaml_document)` — parses an existing YAML string into a normalized dict.
- `dump_yaml_document(spec)` — serializes the spec back into YAML.
- `delete_endpoint_in_spec(spec, endpoint_url, method=None)` — removes an endpoint or method.
- `add_endpoint_in_spec(spec, endpoint_url, method, operation)` — adds or updates an endpoint operation.

### `KnowledgeGraphTool`

Fetches endpoint metadata from the Knowledge Graph.

Main methods:

- `get_endpoints_data(limit=25)` — returns endpoint records with summaries and snippets.
- `get_kg()` — returns the underlying KG provider.

### `OutputFormatterTool`

Formats generated documentation into the requested output format.

Supported formats:

- OpenAPI JSON
- OpenAPI YAML
- Markdown

Main method:

- `format_output(endpoint, documentation, output_format)`

### `DocumentationGeneratorTool`

Generates OpenAPI documentation from endpoint metadata plus KG context.

Behavior:

- Uses the prompt builder in `prompts.py`.
- Returns a normalized `GeneratedDocumentation` record.
- Falls back to a mock document when no LLM is configured.

Main method:

- `generate(endpoint, summary, code_snippets="", method="", context_nodes=None, memory_context="")`

---

## Formatting Behavior

The formatter converts the generated documentation into an OpenAPI operation object and merges it into the in-memory YAML spec.

Key behavior:

- path operations are lowercased for OpenAPI output,
- response definitions remain minimal,
- tags are deduplicated at the final document level,
- and the generated YAML is carried in workflow state rather than written directly to disk.