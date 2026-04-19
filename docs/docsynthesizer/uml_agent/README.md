# UML Diagram Agent

**Location:** `app/agents/DocSynthesizer/UMLDiagramAgent/`

The UML Diagram Agent is a LangGraph-based sub-agent inside the DocSynthesizer system. It generates syntactically valid [Mermaid.js](https://mermaid.js.org/) diagrams for software repositories by querying a Neo4j knowledge graph (KG), optionally running LLM gap-fill retrieval, generating diagram code, validating it, sanitizing it, and verifying it renders correctly.

---

## Documentation Index

| Document | What it covers |
|---|---|
| [architecture.md](architecture.md) | LangGraph graph topology, parallelism model, the per-diagram pipeline, state diagram |
| [state.md](state.md) | Full `UMLDiagramAgentState` schema and `DiagramSpec` fields |
| [nodes.md](nodes.md) | Reference for `shared_bulk_retrieval_node`, `triage_node`, and `fan_out_node` |
| [tools.md](tools.md) | KG retrieval tools — common tools and UML-specific tools |
| [generators.md](generators.md) | Per-type strategy registry: class, sequence, architecture |
| [prompts.md](prompts.md) | Prompt builder functions and their composition |
| [sanitizer.md](sanitizer.md) | Post-generation Mermaid sanitization passes |
| [checker.md](checker.md) | Syntax checking backends (mmdc → Kroki → structural → pass-through) |
| [tracer.md](tracer.md) | Pipeline observability with `PipelineTracer` |

---

## High-Level Summary

The agent implements **Option C (Hybrid Architecture)**:

1. **Shared bulk retrieval** — one deterministic pass that fetches repository overview and cluster summaries, plus changed-file detail in update mode, with **zero LLM calls**.
2. **Triage** — in delta-update mode, resolves `changed_node_uris` → `KGChangeSet` and classifies which diagrams are affected. Unaffected diagrams pass through unchanged. In full-generate mode this is a no-op.
3. **Fan-out generation** — `fan_out_node` dispatches one `Send("diagram_lane", ...)` per affected diagram; LangGraph runs all lanes **in parallel**. Each lane executes its own type-specific retrieval → gap-fill → generation → validation → sanitization → render-check pipeline.

### Supported Diagram Types

| Type | `DiagramType` value | Mermaid variant |
|---|---|---|
| Class diagram | `class` | `classDiagram` with namespace grouping |
| Sequence diagram | `sequence` | `sequenceDiagram` with lifeline activation |
| Architecture diagram | `architecture` | `C4Context` / `C4Container` / `architecture-beta` |

### LLM Budget per Diagram

| Phase | LLM calls |
|---|---|
| Type-specific retrieval (gap-fill) | 0 or 1 |
| Generation | 1 |
| Validation / self-correction | 1 |
| Render-fix loop (on failure) | 0 – 2 |
| **Total per diagram** | **2 – 5** |

Shared bulk retrieval always uses **0 LLM calls**.

---

## Quick-Start: Instantiation

```python
from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent

agent = UMLDiagramAgent(
    llm=llm,                         # any BaseChatModel
    knowledge_graph=neo4j_service,   # async Neo4j client with execute_query()
    embed_model=embed_model,         # optional — enables semantic_search tool
    vector_index_name="kg_node_embeddings",
    checkpointer=checkpointer,       # optional LangGraph checkpointer
    store=store,                     # optional LangGraph BaseStore
)

result = await agent.execute(
    repository_id="my-repo",
    task_id="task-123",
    config={
        "diagrams": {
            "class_overview": {
                "type": "class",
                "title": "Class Overview",
                "scope": "whole repository",
                "style": "detailed",
            },
            "main_sequence": {
                "type": "sequence",
                "title": "Main Flow",
                "scope": "main",
            },
            "system_arch": {
                "type": "architecture",
                "title": "System Architecture",
                "scope": "deployment view",
                "include_in_readme": True,
            },
        }
    },
)

# result.content is a JSON string mapping diagram key → Mermaid code
import json
diagrams = json.loads(result.content)
print(diagrams["class_overview"])
```

### Update Mode

Pass `existing_diagram_content` and `changed_files` to trigger targeted incremental updates:

```python
result = await agent.execute(
    repository_id="my-repo",
    task_id="task-456",
    config={"diagrams": {...}},
    existing_diagram_content={"class_overview": "classDiagram\n..."},
    changed_files=["src/models/user.py", "src/services/auth.py"],
)
```

---

## File Structure

```
UMLDiagramAgent/
├── uml_agent.py          # UMLDiagramAgent class — graph construction & BaseAgent hooks
├── state.py              # UMLDiagramAgentState, DiagramSpec, DiagramType, DiagramStrategy
├── nodes.py              # shared_bulk_retrieval_node, triage_node, fan_out_node
├── tools.py              # create_diagram_tools() factory
├── context_processing.py # re-exports build_context_digest from tool_utils
├── sanitize.py           # sanitize_mermaid() — post-generation fixes
├── checker.py            # check_mermaid_syntax() — tiered render backends
├── tracer.py             # PipelineTracer — structured event log
├── generators/
│   ├── __init__.py       # STRATEGY_REGISTRY
│   ├── class_.py         # Class diagram strategy
│   ├── sequence.py       # Sequence diagram strategy
│   └── architecture.py   # Architecture diagram strategy
└── prompts/
    ├── __init__.py
    ├── prompts.py         # build_system_prompt, build_generation_prompt, etc.
    └── mermaid.py         # MERMAID_SYNTAX — per-type syntax reference strings
```
