# API Documentation Agent

**Location:** `app/agents/DocSynthesizer/apiAgent/`

The API Documentation Agent is a LangGraph-based sub-agent inside the DocSynthesizer system. It turns a single endpoint plus minimal Knowledge Graph context into OpenAPI-style documentation. The agent handles endpoint deletion/modification cleanup, KG lookup, LLM-based documentation synthesis, reflection-based validation, and final YAML formatting.

---

## Documentation Index

| Document | What it covers |
|---|---|
| [architecture.md](architecture.md) | LangGraph workflow topology, regeneration loop, and the rendered workflow image |
| [state.md](state.md) | `ApiAgentState` and all supporting TypedDict / enum definitions |
| [nodes.md](nodes.md) | Workflow node-by-node reference for delete handling, KG lookup, generation, reflection, and output |
| [tools.md](tools.md) | Tool classes, YAML/OpenAPI helpers, KG query tool, and output formatter behavior |
| [prompts.md](prompts.md) | Prompt builder and response schema for LLM-generated documentation |

---

## High-Level Summary

The workflow is implemented as a **5-step LangGraph pipeline** with a regeneration loop:

1. **process_deletes** — remove old endpoint definitions for DELETE/MODIFY operations.
2. **query_kg** — fetch endpoint records and related KG context.
3. **llm_processing** — generate OpenAPI documentation from endpoint + summary + context.
4. **reflector** — validate generated output against KG data and detect mismatches.
5. **output** — merge the result into YAML and return the final agent output.

The rendered workflow image is included here:

- [workflow.png](workflow.png)

---

## File Structure

```text
api_agent/
├── README.md          # Documentation index and high-level overview
├── architecture.md    # LangGraph workflow architecture and diagram
├── state.md           # State and data model reference
├── nodes.md           # Node-by-node workflow reference
├── tools.md           # Tool reference and formatter behavior
├── prompts.md         # Prompt builders and response schemas
└── workflow.png       # Rendered compiled graph image
```