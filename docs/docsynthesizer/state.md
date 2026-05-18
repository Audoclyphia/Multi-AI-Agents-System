# State — DocSynthesizer Agent

## DocSynthesizerState Schema

The `DocSynthesizerState` is a TypedDict that holds all data flowing through the DocSynthesizer workflow.

```python
from typing import Dict, List, Optional, Any

class DocSynthesizerState(TypedDict):
    # Core identifiers
    agent_type: str
    repository_id: str
    task_id: str
    user_id: Optional[str]
    task_type: str
    
    # Context from orchestrator
    repository_context: Dict[str, Any]
    retrieved_context: List[Dict[str, Any]]
    
    # Change tracking
    added_nodes: List[Any]
    modified_nodes: List[Any]
    deleted_nodes: List[Any]
    files: List[str]
    
    # Planning
    planned_agents: List[str]
    completed_agents: List[str]
    sub_agent_results: Dict[str, Any]
    
    # Configuration
    agent_configs: Dict[str, Any]
    existing_docs: Dict[str, Any]
    agent_feedback: Dict[str, Any]
    
    # Diagrams
    diagram_specs: List[DiagramSpec]
    diagram_placeholders: List[DiagramPlaceholder]
    generated_diagrams: Dict[str, str]
    
    # Output
    documentation_sections: Dict[str, Any]
    final_documentation: Optional[str]
    intermediate_results: List[Dict[str, Any]]
    error: Optional[str]
    metadata: Dict[str, Any]
    
    # QA verification
    qa_attempts: int
    qa_results: Dict[str, Any]
    
    # LangGraph required
    messages: List[Any]
```

---

## DiagramSpec

```python
class DiagramSpec(TypedDict):
    diagram_type: str  # "class", "sequence", "architecture"
    label: str
    description: str
```

---

## DiagramPlaceholder

```python
class DiagramPlaceholder(TypedDict):
    key: str
    markdown: str
    path: str
```

---

## AgentLaneState

State for individual agent execution lanes:

```python
class AgentLaneState(TypedDict):
    agent_name: str
    repository_id: str
    task_id: str
    user_id: Optional[str]
    task_type: str
    repository_context: Dict[str, Any]
    retrieved_context: List[Dict[str, Any]]
    agent_configs: Dict[str, Any]
    agent_feedback: Dict[str, Any]
    # ... other fields as needed
```

---

## Field Descriptions

### Core Identifiers

| Field | Type | Description | Example |
|---|---|---|---|
| `agent_type` | `str` | Agent type identifier | `"DOC_SYNTHESIZER"` |
| `repository_id` | `str` | Repository identifier | `"owner/repo"` |
| `task_id` | `str` | Task identifier | `"task-123"` |
| `user_id` | `Optional[str]` | User identifier for personalization | `"user-456"` |
| `task_type` | `str` | Task type: `initialize`, `update`, `feedback` | `"initialize"` |

### Context from Orchestrator

| Field | Type | Description | Example |
|---|---|---|---|
| `repository_context` | `Dict[str, Any]` | Repository metadata and characteristics | See Repository Context below |
| `retrieved_context` | `List[Dict[str, Any]]` | Retrieved context chunks from KG | See Retrieved Context below |

### Change Tracking

| Field | Type | Description | Example |
|---|---|---|---|
| `added_nodes` | `List[Any]` | KG nodes added in this change | `[{"kind": "CLASS", "uri": "..."}]` |
| `modified_nodes` | `List[Any]` | KG nodes modified in this change | `[{"kind": "FUNCTION", "uri": "..."}]` |
| `deleted_nodes` | `List[Any]` | KG nodes deleted in this change | `[{"kind": "ENDPOINT", "uri": "..."}]` |
| `files` | `List[str]` | File paths changed | `["src/main.py", "tests/test.py"]` |

### Planning

| Field | Type | Description | Example |
|---|---|---|---|
| `planned_agents` | `List[str]` | Agents planned for execution | `["readme", "diagrams", "api"]` |
| `completed_agents` | `List[str]` | Agents that have completed | `["readme", "diagrams"]` |
| `sub_agent_results` | `Dict[str, Any]` | Results from completed agents | See Agent Results below |

### Configuration

| Field | Type | Description | Example |
|---|---|---|---|
| `agent_configs` | `Dict[str, Any]` | Per-agent configuration overrides | `{"readme": {...}, "diagrams": {...}}` |
| `existing_docs` | `Dict[str, Any]` | Existing documentation (for updates) | `{"readme": "content...", "diagrams": {...}}` |
| `agent_feedback` | `Dict[str, Any]` | Feedback from QA verifier or user | `{"diagrams": {"feedback": "..."}}` |

### Diagrams

| Field | Type | Description | Example |
|---|---|---|---|
| `diagram_specs` | `List[DiagramSpec]` | Diagram specifications from analysis | See DiagramSpec above |
| `diagram_placeholders` | `List[DiagramPlaceholder]` | Placeholder image references | See DiagramPlaceholder above |
| `generated_diagrams` | `Dict[str, str]` | Generated Mermaid code by key | `{"class_overview": "classDiagram\n..."}` |

### Output

| Field | Type | Description | Example |
|---|---|---|---|
| `documentation_sections` | `Dict[str, Any]` | Individual documentation sections | `{"readme": "...", "api": "..."}` |
| `final_documentation` | `Optional[str]` | Assembled final documentation | `"# README\n\n..."` |
| `intermediate_results` | `List[Dict[str, Any]]` | Intermediate execution results | `[{"agent": "readme", "status": "success"}]` |
| `error` | `Optional[str]` | Error message if execution failed | `"Agent X failed: ..."` |
| `metadata` | `Dict[str, Any]` | Additional metadata | See Metadata below |

### QA Verification

| Field | Type | Description | Example |
|---|---|---|---|
| `qa_attempts` | `int` | Number of QA verification attempts | `1` |
| `qa_results` | `Dict[str, Any]` | QA verification results | See QA Results below |

---

## Repository Context Structure

```python
{
    "name": str,
    "languages": List[str],
    "deps": List[str],
    "entry_points": List[str],
    "key_features": List[str],
    "core_components": List[Dict[str, Any]],
    "project_types": List[str],
    "tech_stack": List[str],
    "has_api": bool,
    "has_tests": bool,
    "project_id": Optional[str],
    "project_name": Optional[str],
    "project_description": Optional[str],
    "cross_repo_topology": Dict[str, Any],
    "sibling_repositories": List[Dict[str, Any]],
}
```

---

## Retrieved Context Structure

```python
[
    {
        "source": str,  # "repository_overview", "cluster_summaries", etc.
        "query": str,
        "content": str,
        "relevant_sections": List[str],
        "metadata": Dict[str, Any],
    }
]
```

---

## Agent Results Structure

```python
{
    "readme": {
        "status": str,  # "success", "failed", "skipped"
        "content": str,
        "metadata": {
            "readme_outputs": List[Dict[str, str]],
            "project_readme": Optional[str],
            "topology_edge_snapshot": Optional[List[str]],
        },
    },
    "diagrams": {
        "status": str,
        "content": str,  # JSON string of diagram_content dict
        "metadata": {
            "diagrams_generated": List[str],
            "retrieval_rounds": int,
            "context_chunks": int,
        },
    },
    "api": {
        "status": str,
        "content": str,  # YAML/JSON API spec
        "metadata": {...},
    },
    "comments": {
        "status": str,
        "content": str,  # Unified diff string
        "metadata": {...},
    },
}
```

---

## Metadata Structure

```python
{
    "readme_outputs": List[Dict[str, str]],
    "api_documentation": str,
    "diagram_files": Dict[str, str],
    "comment_patches": List[str],
    "retrieved_context": List[Dict[str, Any]],
    "project_readme": Optional[str],
    "topology_edge_snapshot": Optional[List[str]],
}
```

---

## QA Results Structure

```python
{
    "verification_passed": bool,
    "overall_score": float,
    "feedback": {
        "readme": Dict[str, Any],
        "diagrams": Dict[str, Any],
        "api": Dict[str, Any],
        "comments": Dict[str, Any],
    },
}
```

---

## State Transitions

### Initialize Task Flow

```
Initial State
  ↓ (shared_retrieval_node)
retrieved_context = [...], repository_context = {...}
  ↓ (analyse_node)
diagram_specs = [...]
  ↓ (plan_node)
planned_agents = ["readme", "diagrams"], diagram_placeholders = [...]
  ↓ (agent_lane_node × N)
sub_agent_results = {"readme": {...}, "diagrams": {...}}
  ↓ (bind_diagrams_node)
generated_diagrams = {...}, final_documentation = "..."
  ↓ (assemble_node)
final_documentation = complete, metadata = {...}
Final State
```

### Update Task Flow

```
Initial State (with existing_docs, changed_nodes)
  ↓ (shared_retrieval_node)
retrieved_context = [...], repository_context = {...}
  ↓ (analyse_node)
diagram_specs = [...]
  ↓ (plan_node)
planned_agents = ["readme", "diagrams", "comments"]
  ↓ (agent_lane_node × N)
sub_agent_results = {...}
  ↓ (bind_diagrams_node)
final_documentation = "..."
  ↓ (qa_verify_node)
qa_results = {...}
  ↓ (assemble_node)
final_documentation = complete
Final State
```

---

## State Immutability

LangGraph state is immutable between nodes. Each node returns a dictionary of field updates:

```python
async def shared_retrieval_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    # Perform retrieval
    retrieved_context = [...]
    repository_context = {...}
    
    return {
        "retrieved_context": retrieved_context,
        "repository_context": repository_context,
    }
```

---

## Reducers

The DocSynthesizer uses annotated reducers to merge parallel agent lane results:

```python
def _merge_sub_agent_results(existing: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
    return {**existing, **new}

def _merge_generated_diagrams(existing: Dict[str, str], new: Dict[str, str]) -> Dict[str, str]:
    return {**existing, **new}
```

---

## State Persistence

The DocSynthesizer supports state persistence via LangGraph checkpointers:

```python
from langgraph.checkpoint.sqlite import SqliteSaver

checkpointer = SqliteSaver("doc_synthesizer_checkpoints.db")
doc_synthesizer = DocSynthesizerAgent(llm=llm, checkpointer=checkpointer)
```

This enables:
- Resumable execution after failures
- Audit trail of state transitions
- Debugging of intermediate states
