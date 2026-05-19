# Prompts — API Documentation Agent

The API Documentation Agent relies on a single prompt builder that asks the LLM to infer a complete OpenAPI operation from minimal input.

---

## System Prompt

The system prompt instructs the LLM to behave like an expert API documentation writer specializing in OpenAPI 3.0.

It emphasizes:

- inferring the HTTP method from endpoint naming and code context,
- extracting parameters and request bodies from code snippets,
- using related KG context when code snippets are incomplete,
- and returning only valid JSON.

---

## Prompt Builder

### `build_endpoint_prompt(endpoint, summary, code_snippets="", method="", context_nodes=None, memory_context="")`

Builds the user prompt that the LLM uses to infer the complete OpenAPI operation.

The prompt includes:

- the endpoint path,
- the known or inferred HTTP method,
- the implementation summary,
- code snippets for parameter and body inference,
- related KG context nodes,
- and repository memory context.

The expected output schema is a full OpenAPI 3.0.3 document with a single `paths` entry.

---

## Output Contract

The LLM must return valid JSON containing:

- `openapi`
- `paths`
- `summary`
- `description`
- `operationId`
- `tags`
- `parameters`
- `requestBody` when applicable
- `responses`

The tool layer then extracts the first path/method pair and normalizes it into `GeneratedDocumentation`.