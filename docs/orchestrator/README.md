# Orchestrator Agent

**Location:** `app/agents/orchestrator/`

The Orchestrator Agent is the top-level workflow coordinator that receives repository tasks, plans which sub-agents to run, and aggregates their results into a unified output.

---

## Documentation Index

| Document | What it covers |
|---|---|
| [architecture.md](architecture.md) | LangGraph graph topology, state machine, and execution flow |
| [state.md](state.md) | Full `OrchestratorState` schema and data structures |
| [nodes.md](nodes.md) | Reference for all orchestrator node functions |

---

## High-Level Summary

The orchestrator implements a **multi-agent coordination pattern** with the following key characteristics:

1. **Intent Classification** — Determines the type of request (documentation generation, feedback, system query)
2. **Dynamic Planning** — Uses LLM-based planning to determine which agents should run based on task type and repository context
3. **Parallel Execution** — Runs DocSynthesizer and ChangelogComposer concurrently when both are needed
4. **Result Assembly** — Aggregates outputs from all sub-agents into a unified response
5. **Memory Management** — Provides shared memory store across all sub-agents for cross-agent learning

### Supported Task Types

| Task Type | Description | Typical Agents Run |
|---|---|---|
| `initialize` | Generate initial documentation for a repository | DocSynthesizer |
| `update` | Update documentation based on code changes | DocSynthesizer, ChangelogComposer, QAVerifier |
| `feedback` | Re-run specific agents with user feedback | Targeted agents from feedback |
| `status` | System health check | None (fast exit) |
| `health` | Health check endpoint | None (fast exit) |
| `config` | Configuration query | None (fast exit) |

---

## Quick-Start: Instantiation

```python
from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent

# Create sub-agents
doc_synthesizer = DocSynthesizerAgent(llm=llm, sub_agents={...})
changelog_agent = ChangelogComposerAgent(llm=llm)

# Create orchestrator
orchestrator = OrchestratorAgent(
    llm=llm,
    doc_synthesizer=doc_synthesizer,
    changelog_agent=changelog_agent,
    store={},  # Shared memory store (use persistent store for production)
)

# Run a task
result = await orchestrator.run(
    task_id="task-123",
    repository_id="my-repo",
    task_type="initialize",
    task_data={
        "repository": {...},
        "repository_context": {...}
    }
)
```

---

## Graph Topology

The orchestrator uses a LangGraph StateGraph with the following structure:

![mermaid_10b65579](..\diagrams\README/mermaid_10b65579.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
stateDiagram-v2
    [*] --> intent
    intent --> planner: documentation task
    intent --> status: system query
    intent --> feedback_prep: feedback task
    status --> [*]
    feedback_prep --> scheduler
    planner --> scheduler
    scheduler --> execute: agents to run
    execute --> scheduler
    scheduler --> assemble: no agents left
    assemble --> persist
    persist --> [*]
```

</details>


### Node Functions

| Node | Purpose | LLM Calls |
|---|---|---|
| `intent_node` | Classify request intent | 0 (deterministic) |
| `feedback_prep_node` | Prepare execution plan for feedback | 0 |
| `status_node` | Fast exit for system queries | 0 |
| `planner_node` | Plan which agents to run | 1 (with fallback) |
| `scheduler_node` | Schedule next batch of agents | 0 |
| `execute_node` | Run planned agents in parallel | 0 (delegates to agents) |
| `assemble_node` | Aggregate results | 0 |
| `persist_node` | Persist state (currently no-op) | 0 |

---

## Artifact Planning

The orchestrator includes intelligent artifact planning that infers which documentation artifacts should be generated based on repository characteristics:

### Inference Rules

| Repository Signal | Inferred Artifacts |
|---|---|
| Has API or tests | CONTRIBUTING.md |
| Has API or 3+ core components | ARCHITECTURE.md |
| Has security/auth signals | SECURITY.md |
| Has infrastructure (Docker/K8s) | DEPLOYMENT.md |
| Has tests, API, or infra | TROUBLESHOOTING.md |
| Feature modules detected | Module guides |

### Lifecycle Management

- **Initialize mode**: Infers baseline artifact plan if not already initialized
- **Update mode**: Allows additive inference (adds new artifacts as repo evolves)
- **Debouncing**: Project README generation is debounced to avoid excessive updates

### Size-Based Capping

Artifact planning uses KG node count heuristics to limit markdown generation based on repository size:

- **Empty repos** (0 nodes): No artifacts
- **Config-only repos** (0 code nodes): README only
- **Tiny repos** (≤60 nodes): Min 0, max 1 additional markdown
- **Small repos** (60-200 nodes): Min 0, max 2 additional markdowns
- **Medium repos** (200-400 nodes): Min 1, max 4 additional markdowns
- **Large repos** (≥400 nodes): Min 2, max 6 additional markdowns

If KG query fails, falls back to default behavior without heuristics. Minimums are enforced deterministically by adding default artifacts (CONTRIBUTING.md, ARCHITECTURE.md) when below threshold, since the Orchestrator uses deterministic rule-based planning (unlike DocSynthesizer which uses LLM-based planning with prompt hints).

---

## Memory Management

The orchestrator provides a shared memory store that all sub-agents can access:

```python
# Memory is organized by (agent_name, repository_id) namespaces
namespace = ("readme", "my-repo")
store.put(namespace, "_entries", {"entries": [...]})

# Sub-agents can read/write memories
entries = store.get(namespace, "_entries")
```

### Memory Types

| Agent | Memory Purpose |
|---|---|
| `readme` | Good/bad README examples, style preferences |
| `uml` | Good/bad diagram patterns, user rejections |
| `api` | API documentation patterns |
| `comment` | Comment style preferences |
| `changelog` | Changelog format preferences |

---

## Integration with Sub-Agents

### DocSynthesizer

The orchestrator passes the following to DocSynthesizer:
- Repository context (name, languages, dependencies, key features)
- Task type (initialize/update)
- Existing documentation (for updates)
- Changed nodes/files (for updates)
- Artifact plan (which docs to generate)
- Agent-specific configurations

### ChangelogComposer

The orchestrator invokes ChangelogComposer when:
- Task type is `update`
- Commits are provided in task_data
- File changes are detected

### QAVerifier

The orchestrator invokes QAVerifier when:
- Task type is `update` with commits
- User requests verification
- Feedback loop is triggered

---

## Error Handling

The orchestrator implements graceful error handling:

1. **Agent-level errors**: Caught and recorded in `agent_results` without failing other agents
2. **Planner fallback**: If LLM planning fails, uses deterministic fallback plan
3. **Missing agents**: Logs warning but continues with available agents
4. **Memory errors**: Logged but don't block execution

---

## Configuration

Repository-specific configuration is stored and retrieved via `RepositoryStore`:

```python
# Configuration structure
{
    "format": "MARKDOWN",
    "doc_types": ["README", "API_REFERENCE"],
    "artifact_policy": {
        "full_project_mode": False,
        "initialize_infer_baseline": True,
        "update_allow_additive_inference": True,
    },
    "artifact_plan": [...],
    "readme": {...},
    "api": {...},
    "diagrams": {...},
    "comments": {...}
}
```

---

## Related Papers

The orchestrator's design incorporates concepts from several research papers:

- **DocAgent** (arXiv:2504.08725): Multi-agent coordination for documentation tasks
- **CodeWiki** (arXiv:2510.24428): Hierarchical planning and weighted aggregation
- **Prometheus** (arXiv:2507.19942): Retrieval quality and ablation framing

See [docs/evaluation/references.md](../evaluation/references.md) for complete paper list and implementation details.

---

## File Structure

```
orchestrator/
├── orchestrator_agent.py    # OrchestratorAgent class — graph construction
├── nodes.py                  # All node functions (intent, planner, scheduler, etc.)
├── state.py                  # OrchestratorState schema
├── intent_classifier.py      # Intent classification logic
└── prompts.py                # Planner prompts
```
