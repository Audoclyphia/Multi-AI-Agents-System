# Architecture — Orchestrator Agent

## Graph Topology

The orchestrator uses a LangGraph StateGraph with conditional routing based on intent type.

![mermaid_c5f3d7b9](..\diagrams\architecture/mermaid_c5f3d7b9.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
stateDiagram-v2
    [*] --> intent: orchestrator.run()
    
    state intent {
        [*] --> classify_intent
        classify_intent --> [*]: returns intent_type
    }
    
    intent --> planner: documentation task
    intent --> status: system_query
    intent --> feedback_prep: feedback task
    
    status --> [*]: fast exit
    
    state feedback_prep {
        [*] --> extract_targeted_agents
        extract_targeted_agents --> write_negative_memory
        write_negative_memory --> [*]
    }
    
    feedback_prep --> scheduler
    planner --> scheduler
    
    state scheduler {
        [*] --> check_dependencies
        check_dependencies --> [*]: returns agents_to_run
    }
    
    scheduler --> execute: agents_to_run non-empty
    scheduler --> assemble: agents_to_run empty
    
    state execute {
        [*] --> fan_out_to_agents
        fan_out_to_agents --> gather_results
        gather_results --> [*]
    }
    
    execute --> scheduler: loop for next batch
    assemble --> persist
    persist --> [*]
```

</details>


---

## Intent Classification

The `intent_node` uses deterministic rules to classify incoming requests:

| Intent Type | Trigger | Behavior |
|---|---|---|
| `system_query` | Task type in `status`, `health`, `config` | Fast exit via `status_node` |
| `feedback` | Task type `feedback` or PR review comments | Route to `feedback_prep_node` |
| `documentation` | Task type `initialize` or `update` | Route to `planner_node` |

---

## Planning Phase

The `planner_node` performs LLM-based planning with deterministic fallback:

### Planning Steps

1. **Load repository context** from task_data or database
2. **Load documentation configuration** from database or defaults
3. **Apply artifact planning** based on repository characteristics
4. **Build planning prompt** with repository info and task details
5. **Call LLM** to generate execution plan
6. **Fallback to deterministic plan** if LLM fails

### Artifact Planning Logic

![mermaid_42e9b927](..\diagrams\architecture/mermaid_42e9b927.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[Start Planning] --> B{Full Project Mode?}
    B -->|No| C[Use existing artifact plan]
    B -->|Yes| D{Task Type?}
    D -->|initialize| E{Baseline Initialized?}
    E -->|No| F[Infer baseline from repo context]
    E -->|Yes| C
    D -->|update| G{Allow Additive Inference?}
    G -->|Yes| H[Add new artifacts from repo context]
    G -->|No| C
    F --> I[Persist to database]
    H --> I
    C --> J[Return artifact plan]
    I --> J
```

</details>


---

## Scheduling Phase

The `scheduler_node` manages incremental execution of planned agents:

### Scheduling Logic

1. **Check completed agents** from `agent_results`
2. **Find next steps** whose dependencies are satisfied
3. **Extract agent names** from ready steps
4. **Return agents_to_run** for execution

### Dependency Management

Agents can specify dependencies in the plan:

```json
{
  "steps": [
    {
      "agent_name": "doc_synthesizer",
      "dependencies": [],
      "parameters": {}
    },
    {
      "agent_name": "changelog",
      "dependencies": ["doc_synthesizer"],
      "parameters": {}
    },
    {
      "agent_name": "qa_verifier",
      "dependencies": ["changelog"],
      "parameters": {}
    }
  ]
}
```

---

## Execution Phase

The `execute_node` runs planned agents in parallel using `asyncio.gather`:

### Execution Flow

![mermaid_403aeeb6](..\diagrams\architecture/mermaid_403aeeb6.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[Execute Node] --> B[Get agents_to_run]
    B --> C{doc_synthesizer in list?}
    C -->|Yes| D[Schedule doc_synthesizer]
    C -->|No| E[Skip doc_synthesizer]
    D --> F{changelog in list?}
    E --> F
    F -->|Yes| G[Schedule changelog]
    F -->|No| H[Skip changelog]
    G --> I{qa_verifier in list?}
    H --> I
    I -->|Yes| J[Schedule qa_verifier]
    I -->|No| K[Skip qa_verifier]
    J --> L[Run all tasks concurrently]
    K --> L
    L --> M[Collect results]
    M --> N[Handle exceptions]
    N --> O[Return agent_results]
```

</details>


### Error Handling

- Individual agent failures are caught and recorded
- Other agents continue running even if one fails
- Results include status: `success`, `failed`, `skipped`, `complete`

---

## Assembly Phase

The `assemble_node` aggregates results from all agents:

### Output Structure

```python
{
    "task_id": str,
    "repository_id": str,
    "task_type": str,
    "agents_ran": List[str],
    "agents_succeeded": List[str],
    "agents_failed": List[str],
    "documentation": str,           # From doc_synthesizer
    "changelog": str,                # From changelog
    "verification_passed": bool,     # From qa_verifier
    "overall_score": float,          # From qa_verifier
    "qa_feedback": str,              # From qa_verifier
    "agent_results": Dict[str, Any]  # Full per-agent results
}
```

---

## Memory Architecture

The orchestrator provides a shared memory store accessible to all sub-agents:

### Namespace Convention

```python
namespace = (agent_name, repository_id)
# Examples:
("readme", "my-repo")
("uml", "my-repo")
("api", "my-repo")
```

### Memory Entry Structure

```python
{
    "type": "good_example" | "bad_example" | "bad_diagram" | ...,
    "content": str,
    "feedback": str,
    "timestamp": str,
    "user_id": str  # Optional
}
```

### Memory Operations

| Operation | Method | Purpose |
|---|---|---|
| Write | `store.put(namespace, "_entries", {"entries": [...]})` | Add memories |
| Read | `store.get(namespace, "_entries")` | Retrieve memories |
| Clear | `store.put(namespace, "_entries", {"entries": []})` | Clear memories |

---

## Configuration Flow

![mermaid_9cbb8af2](..\diagrams\architecture/mermaid_9cbb8af2.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[Task Arrives] --> B[Extract repository_context from task_data]
    B --> C{repository_context in task_data?}
    C -->|Yes| D[Use task_data context]
    C -->|No| E[Load from RepositoryStore]
    D --> F[Load documentation_config from state]
    E --> F
    F --> G{config exists?}
    G -->|Yes| H[Use loaded config]
    G -->|No| I[Use default config]
    H --> J[Apply artifact planning]
    I --> J
    J --> K[Extract agent_configs]
    K --> L[Pass to sub-agents]
```

</details>


---

## Feedback Loop

When feedback is provided, the orchestrator:

1. **Classifies intent** as `feedback`
2. **Extracts targeted agents** from feedback or runs all previous agents
3. **Writes negative memory** for rejected outputs (e.g., bad diagrams)
4. **Routes to scheduler** with targeted agent list
5. **Re-runs agents** with feedback in their state

---

## Performance Characteristics

| Phase | Typical Duration | Bottlenecks |
|---|---|---|
| Intent classification | <10ms | None (deterministic) |
| Planning | 1-3s | LLM call (with fallback) |
| Scheduling | <10ms | None (deterministic) |
| Execution | Variable | Sub-agent execution time |
| Assembly | <10ms | None (deterministic) |

---

## Scalability Considerations

1. **Parallel execution**: Multiple agents run concurrently
2. **Memory persistence**: Use persistent store (e.g., SqliteStore) for production
3. **State persistence**: LangGraph checkpointer for long-running workflows
4. **Artifact planning**: Cached in database to avoid re-inference
5. **Debouncing**: Project README generation debounced to avoid excessive updates
