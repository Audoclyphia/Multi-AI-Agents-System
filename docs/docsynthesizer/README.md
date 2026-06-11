# DocSynthesizer Agent

**Location:** `app/agents/DocSynthesizer/`

The DocSynthesizer Agent is a sub-orchestrator that coordinates documentation sub-agents (README, UML Diagrams, API, Comments) in parallel, retrieving context from a Neo4j knowledge graph and assembling comprehensive documentation artifacts.

---

## Documentation Index

| Document | What it covers |
|---|---|
| [architecture.md](architecture.md) | LangGraph graph topology, parallel execution model, workflow |
| [state.md](state.md) | Full `DocSynthesizerState` schema and data structures |
| [nodes.md](nodes.md) | Reference for all DocSynthesizer node functions |
| [memory_manager.md](memory_manager.md) | Hierarchical memory management for sub-agents |

---

## High-Level Summary

The DocSynthesizer implements a **parallel fan-out orchestration pattern** with the following key characteristics:

1. **Shared Retrieval** — Single bulk retrieval pass fetches repository context for all sub-agents
2. **Parallel Execution** — All sub-agents run concurrently via LangGraph's `Send` API
3. **Type-Aware Invocation** — Each sub-agent has a dedicated invoker that knows its specific interface
4. **Diagram Placeholder Binding** — README embeds placeholder image refs that are resolved after diagram generation
5. **QA Verification Gate** — Optional QA verifier can reject outputs and trigger retries
6. **Memory Integration** — Hierarchical memory system for cross-agent learning

### Sub-Agents

| Sub-Agent | Purpose | Output |
|---|---|---|
| `readme` | Generate README and other markdown docs | Markdown content |
| `diagrams` | Generate UML diagrams (class, sequence, architecture) | Mermaid code |
| `api` | Generate API documentation (OpenAPI/YAML) | YAML/JSON spec |
| `comments` | Generate inline code comments | Unified diffs |

---

## Workflow Graph

![mermaid_6e155e0d](..\diagrams\README/mermaid_6e155e0d.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
stateDiagram-v2
    [*] --> shared_retrieval
    shared_retrieval --> analyse
    analyse --> plan
    plan --> agent_lane: fan_out_node Send × N
    plan --> bind_diagrams: no agents to run
    agent_lane --> bind_diagrams
    bind_diagrams --> qa_verify
    qa_verify --> retry_dispatch: verification failed
    qa_verify --> assemble: verification passed
    retry_dispatch --> bind_diagrams
    assemble --> [*]
```

</details>


---

## Quick-Start: Instantiation

```python
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.apiAgent.api_agent import ApiAgent
from app.agents.DocSynthesizer.CommentAgent.comment_agent import CommentAgent

# Create sub-agents
sub_agents = {
    "readme": ReadmeAgent(llm=llm, knowledge_graph=kg),
    "diagrams": UMLDiagramAgent(llm=llm, knowledge_graph=kg),
    "api": ApiAgent(llm=llm, knowledge_graph=kg),
    "comments": CommentAgent(llm=llm, knowledge_graph=kg),
}

# Create DocSynthesizer
doc_synthesizer = DocSynthesizerAgent(
    llm=llm,
    sub_agents=sub_agents,
    store={},  # Shared memory store
)

# Register with orchestrator
orchestrator.register_doc_synthesizer(doc_synthesizer)
```

---

## Graph Topology

The DocSynthesizer uses a LangGraph StateGraph with the following nodes:

| Node | Purpose | LLM Calls |
|---|---|---|
| `shared_retrieval` | Bulk retrieval from KG for all sub-agents | 0 |
| `analyse` | Analyze repository and determine diagram specs | 1 |
| `plan` | Plan which sub-agents should run | 0 |
| `agent_lane` | Execute sub-agents in parallel | Delegates to agents |
| `bind_diagrams` | Resolve diagram placeholders in README | 0 |
| `qa_verify` | Verify output quality (optional) | 1 if enabled |
| `retry_dispatch` | Re-run failed agents with feedback | 0 |
| `assemble` | Assemble final output | 0 |

---

## Parallel Execution Model

The `fan_out_node` uses LangGraph's `Send` API to dispatch parallel sub-agent executions:

```python
def fan_out_node(state: DocSynthesizerState) -> List[Send]:
    sends = []
    for agent_name in planned_agents:
        sends.append(Send("agent_lane", AgentLaneState(
            agent_name=agent_name,
            repository_id=state["repository_id"],
            # ... other state fields
        )))
    return sends
```

LangGraph executes all `Send` targets concurrently, with each lane running independently.

---

## Diagram Placeholder Binding

README and diagram generation run in parallel. The README embeds placeholder image references that are resolved after diagrams are generated:

### Placeholder Generation

```python
def build_placeholders(specs: List[DiagramSpec]) -> List[DiagramPlaceholder]:
    placeholders = []
    for spec in specs:
        key = f"{spec['diagram_type']}_{slugify(spec['label'])}"
        path = f"docs/{key}.svg"
        placeholders.append({
            "key": key,
            "markdown": f"![{spec['label']}]({path})",
            "path": path
        })
    return placeholders
```

### Binding Process

1. `analyse_node` generates diagram specs
2. `plan_node` creates placeholders from specs
3. README agent embeds placeholders in markdown
4. Diagrams agent generates actual Mermaid code
5. `bind_diagrams_node` resolves placeholders to generated paths

---

## Sub-Agent Invoker Registry

Each sub-agent has a dedicated invoker method that knows its specific interface:

```python
_INVOKER_REGISTRY: Dict[str, str] = {
    "readme": "_invoke_readme",
    "diagrams": "_invoke_diagrams",
    "api": "_invoke_api",
    "comments": "_invoke_comments",
}
```

### Adding a New Sub-Agent

1. Create the agent class
2. Add invoker method: `async def _invoke_<name>(self, agent, state) -> Dict[str, Any]`
3. Add to registry: `"<name>": "_invoke_<name>"`
4. Optionally add filtering logic in `_should_run_agent`

---

## Task-Type Awareness

The DocSynthesizer distinguishes between task types and calls appropriate methods on sub-agents:

| Task Type | Sub-Agent Method Called |
|---|---|
| `initialize` | `agent.generate()` |
| `update` | `agent.update(existing_docs, changed_files)` |
| `feedback` | `agent.generate(qa_feedback=feedback)` |

---

## Repository-Type Filtering

The DocSynthesizer can skip agents based on repository characteristics:

```python
def _should_run_agent(name: str, repo_ctx: Dict[str, Any]) -> bool:
    if name == "api":
        if repo_ctx.get("has_api") is False:
            return False
    return True
```

Current filtering rules:
- API agent is skipped when `has_api=False` (e.g., frontend repos)

## Documentation Heuristics

The DocSynthesizer uses KG node count heuristics to limit documentation generation based on repository size:

- **Empty repos** (0 nodes): No documentation generated
- **Config-only repos** (0 code nodes): README only
- **Tiny repos** (≤60 nodes): Min 1 diagram, max 2 diagrams; max 1 additional markdown
- **Small repos** (60-200 nodes): Min 1 diagram, max 3 diagrams; max 2 additional markdowns
- **Medium repos** (200-400 nodes): Min 2 diagrams, max 5 diagrams; max 4 additional markdowns
- **Large repos** (≥400 nodes): Min 3 diagrams, max 8 diagrams; max 6 additional markdowns

Minimums are flexible - the LLM chooses diagram types based on repo structure (clusters/modules). These thresholds are configurable via environment variables (prefix: `DOC_HEURISTICS_`). See `DocumentationHeuristicsSettings` in `app/config/settings.py`.

---

## QA Verification Gate

The optional QA verifier can reject outputs and trigger retries:

![mermaid_90548fb6](..\diagrams\README/mermaid_90548fb6.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[bind_diagrams] --> B[qa_verify]
    B --> C{verification_passed?}
    C -->|Yes| D[assemble]
    C -->|No| E[retry_dispatch]
    E --> F[re-run failed agents]
    F --> A
```

</details>


### QA Result Structure

```python
{
    "verification_passed": bool,
    "overall_score": float,
    "feedback": {
        "readme": {...},
        "diagrams": {...},
        "api": {...},
        "comments": {...}
    }
}
```

---

## Memory Management

The DocSynthesizer uses hierarchical memory organization:

### Namespace Convention

```python
namespace = (agent_name, repository_id, user_id)
# Examples:
("readme", "my-repo", "user-123")
("uml", "my-repo", None)  # Global repo memory
```

### Memory Types

| Agent | Memory Purpose |
|---|---|
| `readme` | Good/bad README examples, style preferences |
| `uml` | Good/bad diagram patterns, user rejections |
| `api` | API documentation patterns |
| `comments` | Comment style preferences |

### Memory Writing

```python
from app.agents.DocSynthesizer.memory_manager import write_memories_hierarchical

write_memories_hierarchical(
    store,
    agent_name="uml",
    repository_id="my-repo",
    memories=[{
        "type": "good_diagram",
        "content": "...",
        "diagram_type": "class",
    }],
    scope="repo",
    user_id=None
)
```

---

## Configuration

### Diagram Specs

```python
diagram_specs = [
    {
        "diagram_type": "class",
        "label": "Class Overview",
        "description": "Main class relationships",
    },
    {
        "diagram_type": "sequence",
        "label": "Authentication Flow",
        "description": "User authentication sequence",
    },
]
```

### Agent Configs

```python
agent_configs = {
    "readme": {
        "audience": "developers",
        "tone": "professional",
        "sections": [...],
    },
    "diagrams": {
        "diagrams": {
            "class_overview": {
                "type": "class",
                "title": "Class Overview",
                "scope": "whole repository",
            }
        }
    },
}
```

---

## Related Papers

The DocSynthesizer's design incorporates concepts from several research papers:

- **DocAgent** (arXiv:2504.08725): Multi-agent documentation generation
- **CodeWiki** (arXiv:2510.24428): Hierarchical rubric design and weighted aggregation
- **Prometheus** (arXiv:2507.19942): Retrieval quality metrics

See [docs/evaluation/references.md](../evaluation/references.md) for complete paper list and implementation details.

---

## File Structure

```
DocSynthesizer/
├── doc_synthesizer_agent.py    # DocSynthesizerAgent class
├── nodes.py                      # Node functions
├── state.py                      # DocSynthesizerState schema
├── memory_manager.py             # Hierarchical memory management
├── prompts.py                    # Prompt builders
├── context_utils.py              # Context processing utilities
├── tool_utils.py                 # Tool utilities
├── graph_tools.py                # Graph-related tools
├── kg_optimization_utils.py      # KG optimization utilities
├── protobuf_utils.py             # Protobuf utilities
├── readmeAgent/                  # README sub-agent
│   ├── readme_agent.py
│   ├── nodes.py
│   ├── state.py
│   ├── prompts.py
│   ├── tools.py
│   └── context_processing.py
├── UMLDiagramAgent/              # UML Diagram sub-agent
│   ├── uml_agent.py
│   ├── nodes.py
│   ├── state.py
│   ├── tools.py
│   ├── sanitize.py
│   ├── checker.py
│   ├── tracer.py
│   ├── generators/
│   └── prompts/
├── apiAgent/                     # API sub-agent
│   ├── api_agent.py
│   ├── nodes.py
│   ├── state.py
│   └── tools.py
└── CommentAgent/                 # Comment sub-agent
    ├── comment_agent.py
    ├── nodes.py
    ├── state.py
    └── tools.py
```
