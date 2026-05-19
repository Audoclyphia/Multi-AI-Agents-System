# Architecture — DocSynthesizer Agent

## Graph Topology

The DocSynthesizer uses a LangGraph StateGraph with parallel fan-out execution.

![mermaid_fd7dddfc](..\diagrams\architecture/mermaid_fd7dddfc.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
stateDiagram-v2
    [*] --> shared_retrieval: execute()
    
    state shared_retrieval {
        [*] --> get_repository_overview
        get_repository_overview --> get_cluster_summaries
        get_cluster_summaries --> [*]
    }
    
    shared_retrieval --> analyse
    
    state analyse {
        [*] --> call_llm_analyze
        call_llm_analyze --> extract_diagram_specs
        extract_diagram_specs --> [*]
    }
    
    analyse --> plan
    
    state plan {
        [*] --> determine_agents
        determine_agents --> build_placeholders
        build_placeholders --> [*]
    }
    
    plan --> agent_lane: fan_out_node Send × N
    plan --> bind_diagrams: no agents
    
    state agent_lane {
        [*] --> invoke_sub_agent
        invoke_sub_agent --> collect_result
        collect_result --> [*]
    }
    
    agent_lane --> bind_diagrams
    
    state bind_diagrams {
        [*] --> resolve_placeholders
        resolve_placeholders --> merge_diagram_content
        merge_diagram_content --> [*]
    }
    
    bind_diagrams --> qa_verify
    
    state qa_verify {
        [*] --> call_qa_verifier
        call_qa_verifier --> check_passed
        check_passed --> [*]
    }
    
    qa_verify --> retry_dispatch: verification failed
    qa_verify --> assemble: verification passed
    
    state retry_dispatch {
        [*] --> extract_failed_agents
        extract_failed_agents --> dispatch_retry
        dispatch_retry --> [*]
    }
    
    retry_dispatch --> bind_diagrams
    
    state assemble {
        [*] --> merge_outputs
        merge_outputs --> build_final_content
        build_final_content --> [*]
    }
    
    assemble --> [*]
```

</details>


---

## Node Functions

| Node | Purpose | LLM Calls | Parallel |
|---|---|---|---|
| `shared_retrieval_node` | Bulk KG retrieval for all sub-agents | 0 | No |
| `analyse_node` | Analyze repo and determine diagram specs | 1 | No |
| `plan_node` | Plan which agents to run, build placeholders | 0 | No |
| `agent_lane_node` | Execute sub-agents (via Send) | Delegates | Yes |
| `bind_diagrams_node` | Resolve diagram placeholders | 0 | No |
| `qa_verify_node` | Verify output quality | 1 | No |
| `retry_dispatch_node` | Re-run failed agents | 0 | No |
| `assemble_node` | Assemble final output | 0 | No |

---

## Shared Retrieval Phase

The `shared_retrieval_node` performs a single bulk retrieval pass that benefits all sub-agents:

### Retrieval Steps

![mermaid_19c8adb6](..\diagrams\architecture/mermaid_19c8adb6.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[shared_retrieval_node] --> B[get_repository_overview]
    B --> C[get_cluster_summaries]
    C --> D[get_entry_points]
    D --> E[Build repository_context]
    E --> F[Build retrieved_context]
    F --> G[Write to state]
```

</details>


### Retrieved Context Structure

```python
retrieved_context = [
    {
        "source": "repository_overview",
        "query": "overview",
        "content": "...",
        "relevant_sections": [...],
    },
    {
        "source": "cluster_summaries",
        "query": "features",
        "content": "...",
        "relevant_sections": [...],
    },
]
```

### Repository Context Structure

```python
repository_context = {
    "name": str,
    "languages": List[str],
    "deps": List[str],
    "entry_points": List[str],
    "key_features": List[str],
    "core_components": List[Dict],
    "project_types": List[str],
    "tech_stack": List[str],
    "has_api": bool,
    "has_tests": bool,
}
```

---

## Analysis Phase

The `analyse_node` uses LLM to analyze repository and determine diagram specifications:

### Analysis Logic

1. **Build analysis prompt** with repository context
2. **Call LLM** to generate diagram specs
3. **Extract diagram specs** from LLM response
4. **Return specs** for planning phase

### Diagram Spec Structure

```python
DiagramSpec = {
    "diagram_type": str,  # "class", "sequence", "architecture"
    "label": str,
    "description": str,
}
```

---

## Planning Phase

The `plan_node` determines which agents should run and builds diagram placeholders:

### Planning Logic

![mermaid_f626a6ca](..\diagrams\architecture/mermaid_f626a6ca.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[plan_node] --> B{repository_context.has_api?}
    B -->|False| C[Skip api agent]
    B -->|True| D[Include api agent]
    C --> E[Build agent list]
    D --> E
    E --> F{diagram_specs present?}
    F -->|Yes| G[Include diagrams agent]
    F -->|No| H[Skip diagrams agent]
    G --> I[Build placeholders]
    H --> I
    I --> J[Return planned_agents and placeholders]
```

</details>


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

---

## Agent Lane Execution

The `agent_lane_node` executes sub-agents via the invoker registry:

### Execution Flow

![mermaid_2d26f8f0](..\diagrams\architecture/mermaid_2d26f8f0.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[agent_lane_node] --> B{agent_name in registry?}
    B -->|Yes| C[Call registered invoker]
    B -->|No| D[Call generic invoker]
    C --> E[Invoke sub-agent]
    D --> E
    E --> F{task_type?}
    F -->|initialize| G[Call agent.generate]
    F -->|update| H[Call agent.update]
    F -->|feedback| I[Call agent.generate with feedback]
    G --> J[Collect result]
    H --> J
    I --> J
    J --> K[Return agent result]
```

</details>


### Invoker Registry

```python
_INVOKER_REGISTRY: Dict[str, str] = {
    "readme": "_invoke_readme",
    "diagrams": "_invoke_diagrams",
    "api": "_invoke_api",
    "comments": "_invoke_comments",
}
```

---

## Diagram Binding Phase

The `bind_diagrams_node` resolves diagram placeholders in README content:

### Binding Logic

![mermaid_01e75bd6](..\diagrams\architecture/mermaid_01e75bd6.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[bind_diagrams_node] --> B[Get README content]
    B --> C[Get generated diagrams]
    C --> D[Get placeholders]
    D --> E[For each placeholder]
    E --> F{diagram exists?}
    F -->|Yes| G[Replace placeholder with actual path]
    F -->|No| H[Keep placeholder]
    G --> I[Next placeholder]
    H --> I
    I --> J{more placeholders?}
    J -->|Yes| E
    J -->|No| K[Return updated README]
```

</details>


---

## QA Verification Phase

The `qa_verify_node` optionally verifies output quality:

### Verification Logic

![mermaid_dbc83881](..\diagrams\architecture/mermaid_dbc83881.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[qa_verify_node] --> B{qa_verifier registered?}
    B -->|No| C[Skip verification]
    B -->|Yes| D[Call qa_verifier]
    D --> E[Get verification result]
    E --> F{verification_passed?}
    F -->|Yes| G[Return passed=True]
    F -->|No| H[Return passed=False with feedback]
    C --> I[Return passed=True]
    G --> I
    H --> I
```

</details>


---

## Retry Dispatch Phase

The `retry_dispatch_node` re-runs failed agents with feedback:

### Retry Logic

![mermaid_97ddc4be](..\diagrams\architecture/mermaid_97ddc4be.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[retry_dispatch_node] --> B[Get qa_feedback]
    B --> C[Extract failed agents]
    C --> D[For each failed agent]
    D --> E[Dispatch with feedback]
    E --> F[Next agent]
    F --> G{more agents?}
    G -->|Yes| D
    G -->|No| H[Return retry results]
```

</details>


---

## Assembly Phase

The `assemble_node` merges all agent outputs into final documentation:

### Assembly Logic

![mermaid_6cfdf275](..\diagrams\architecture/mermaid_6cfdf275.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[assemble_node] --> B[Get sub_agent_results]
    B --> C[Extract README content]
    C --> D[Extract diagrams]
    D --> E[Extract API docs]
    E --> F[Extract comments]
    F --> G[Merge into final_documentation]
    G --> H[Build metadata]
    H --> I[Return final output]
```

</details>


### Output Structure

```python
{
    "content": str,  # Final documentation
    "metadata": {
        "readme_outputs": List[Dict],
        "api_documentation": str,
        "diagram_files": Dict[str, str],
        "comment_patches": List[str],
        "retrieved_context": List[Dict],
    },
    "intermediate_steps": List[Dict],
}
```

---

## Parallel Execution Model

LangGraph executes all `Send` targets from `fan_out_node` concurrently:

### Send Dispatch

```python
def fan_out_node(state: DocSynthesizerState) -> List[Send]:
    sends = []
    for agent_name in planned_agents:
        sends.append(Send("agent_lane", AgentLaneState(
            agent_name=agent_name,
            repository_id=state["repository_id"],
            task_id=state["task_id"],
            # ... other state fields
        )))
    return sends
```

### Concurrent Execution

- All `agent_lane` nodes run in parallel
- Each lane has its own state copy
- Results are merged via reducers
- Exceptions in one lane don't affect others

---

## Memory Integration

The DocSynthesizer uses hierarchical memory management:

### Memory Hierarchy

![mermaid_a83a9c62](..\diagrams\architecture/mermaid_a83a9c62.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[Shared Store] --> B[Repo-level memory]
    A --> C[User-level memory]
    B --> D[Agent-specific memory]
    C --> D
    D --> E[readme memory]
    D --> F[uml memory]
    D --> G[api memory]
    D --> H[comments memory]
```

</details>


### Memory Writing

Sub-agents write memories via the shared store:

```python
namespace = (agent_name, repository_id, user_id)
store.put(namespace, "_entries", {"entries": memories})
```

---

## Configuration Flow

![mermaid_f676d4ab](..\diagrams\architecture/mermaid_f676d4ab.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[Task arrives] --> B[Extract repository_context]
    B --> C[Load documentation_config]
    C --> D{agent_configs present?}
    D -->|Yes| E[Use agent_configs]
    D -->|No| F[Use defaults]
    E --> G[Apply repo-type filtering]
    F --> G
    G --> H[Pass to sub-agents]
```

</details>


---

## Performance Characteristics

| Phase | Typical Duration | Bottlenecks |
|---|---|---|
| Shared retrieval | 0.5-2s | KG query latency |
| Analysis | 2-5s | LLM call |
| Planning | <10ms | None |
| Agent execution | Variable | Sub-agent execution time |
| Diagram binding | <10ms | None |
| QA verification | 5-15s | LLM call (if enabled) |
| Assembly | <10ms | None |

---

## Error Handling

1. **Agent-level errors**: Caught and recorded in `sub_agent_results`
2. **Missing agents**: Logged but execution continues
3. **Retries**: Failed agents can be retried via `retry_dispatch`
4. **Fallbacks**: LLM failures have deterministic fallbacks
