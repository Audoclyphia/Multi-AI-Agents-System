# Architecture — API Documentation Agent

The API Documentation Agent is a compact LangGraph workflow for turning a single endpoint into OpenAPI-style documentation. It is intentionally conservative: the Knowledge Graph provides only endpoint metadata and summaries, and the LLM infers the rest while the reflector checks for mismatches.

---

## Workflow Topology

The compiled graph follows this shape:

```text
process_deletes → query_kg → llm_processing → reflector → output → END
```

The reflector can route back to `llm_processing` when regeneration is needed, producing a small validation loop.

### Rendered Workflow

- [workflow.png](workflow.png)

The image above is the rendered compiled graph for the agent.

---

## Workflow Diagram

```mermaid
flowchart TD
    start([start]) --> process_deletes[process_deletes]
    process_deletes --> query_kg[query_kg]
    query_kg --> llm_processing[llm_processing]
    llm_processing --> reflector[reflector]
    reflector --> output[output]
    output --> end([__end__])

    reflector -. regeneration needed .-> llm_processing
```

---

## Execution Model

### 1. `process_deletes`
Pre-processes DELETE and MODIFY operations by removing old endpoint definitions from the in-memory OpenAPI spec.

### 2. `query_kg`
Loads endpoint metadata from the Knowledge Graph and collects related context nodes.

### 3. `llm_processing`
Uses the prompt builder and LLM to infer method, parameters, request bodies, responses, tags, and examples.

### 4. `reflector`
Validates generated documentation against KG data and routes endpoints back for regeneration if needed.

### 5. `output`
Applies generated operations to the in-memory YAML spec, formats the final output, and returns `AgentOutput`.

---

## Design Notes

- **Single endpoint focus:** The workflow documents one endpoint request at a time.
- **KG-light architecture:** The KG provides only minimal context; the LLM does the rest.
- **Validation loop:** The reflector catches hallucinated methods, missing fields, and path-parameter mismatches.
- **In-memory YAML:** The agent updates the OpenAPI spec in workflow state rather than writing files directly.
- **Regeneration control:** The workflow can re-run documentation generation for failed endpoints up to a configurable limit.