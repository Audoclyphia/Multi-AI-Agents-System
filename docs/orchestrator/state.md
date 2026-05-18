# State — Orchestrator Agent

## OrchestratorState Schema

The `OrchestratorState` is a TypedDict that holds all data flowing through the orchestrator workflow.

```python
from typing import Dict, List, Optional, Any

class OrchestratorState(TypedDict):
    # Core task identifiers
    task_id: str
    repository_id: str
    user_id: Optional[str]
    task_type: str
    
    # Task data and context
    task_data: Dict[str, Any]
    added_nodes: List[Any]
    modified_nodes: List[Any]
    deleted_nodes: List[Any]
    files: List[str]
    
    # Intent classification
    intent_type: Optional[str]
    intent_metadata: Dict[str, Any]
    
    # Planning and scheduling
    plan: Dict[str, Any]
    agents_to_run: List[str]
    agent_results: Dict[str, Any]
    
    # Documentation configuration
    documentation_config: Dict[str, Any]
    artifact_plan: List[Dict[str, Any]]
    existing_docs: Dict[str, Any]
    
    # Feedback and verification
    agent_feedback: Dict[str, Any]
    pr_review_comments: Optional[List[Dict[str, Any]]]
    targeted_agents: Optional[List[str]]
    
    # Output
    final_output: Optional[Dict[str, Any]]
    error: Optional[str]
    
    # LangGraph required fields
    messages: List[Any]
```

---

## Field Descriptions

### Core Task Identifiers

| Field | Type | Description | Example |
|---|---|---|---|
| `task_id` | `str` | Unique identifier for this task | `"task-123"` |
| `repository_id` | `str` | Repository identifier (e.g., GitHub repo) | `"owner/repo"` |
| `user_id` | `Optional[str]` | User requesting the task (for personalization) | `"user-456"` |
| `task_type` | `str` | Type of task: `initialize`, `update`, `feedback`, `status`, `health`, `config` | `"initialize"` |

### Task Data and Context

| Field | Type | Description | Example |
|---|---|---|---|
| `task_data` | `Dict[str, Any]` | Raw task payload from external system | `{"repository": {...}, "commits": [...]}` |
| `added_nodes` | `List[Any]` | KG nodes added in this change | `[{"kind": "CLASS", "uri": "..."}]` |
| `modified_nodes` | `List[Any]` | KG nodes modified in this change | `[{"kind": "FUNCTION", "uri": "..."}]` |
| `deleted_nodes` | `List[Any]` | KG nodes deleted in this change | `[{"kind": "ENDPOINT", "uri": "..."}]` |
| `files` | `List[str]` | File paths changed in this task | `["src/main.py", "tests/test.py"]` |

### Intent Classification

| Field | Type | Description | Example |
|---|---|---|---|
| `intent_type` | `Optional[str]` | Classified intent: `documentation`, `feedback`, `system_query` | `"documentation"` |
| `intent_metadata` | `Dict[str, Any]` | Additional intent classification data | `{"confidence": 0.95, "feedback": "..."}` |

### Planning and Scheduling

| Field | Type | Description | Example |
|---|---|---|---|
| `plan` | `Dict[str, Any]` | Execution plan with steps and dependencies | `{"steps": [{"agent_name": "doc_synthesizer", "dependencies": []}]}` |
| `agents_to_run` | `List[str]` | Agents scheduled for current execution batch | `["doc_synthesizer", "changelog"]` |
| `agent_results` | `Dict[str, Any]` | Results from completed agents | `{"doc_synthesizer": {"status": "success", "content": "..."}}` |

### Documentation Configuration

| Field | Type | Description | Example |
|---|---|---|---|
| `documentation_config` | `Dict[str, Any]` | Repository-specific documentation settings | See Configuration Structure below |
| `artifact_plan` | `List[Dict[str, Any]]` | Planned documentation artifacts | See Artifact Plan Structure below |
| `existing_docs` | `Dict[str, Any]` | Existing documentation (for updates) | `{"readme": "content...", "diagrams": {...}}` |

### Feedback and Verification

| Field | Type | Description | Example |
|---|---|---|---|
| `agent_feedback` | `Dict[str, Any]` | User feedback for specific agents | `{"diagrams": {"feedback": "Too complex"}}` |
| `pr_review_comments` | `Optional[List[Dict[str, Any]]]` | PR review comments as feedback source | `[{"body": "Fix diagram", "path": "..."}]` |
| `targeted_agents` | `Optional[List[str]]` | Agents to re-run in feedback mode | `["diagrams", "readme"]` |

### Output

| Field | Type | Description | Example |
|---|---|---|---|
| `final_output` | `Optional[Dict[str, Any]]` | Final aggregated output | See Output Structure below |
| `error` | `Optional[str]` | Error message if execution failed | `"Agent X failed: ..."` |

### LangGraph Required Fields

| Field | Type | Description |
|---|---|---|
| `messages` | `List[Any]` | Message history (required by LangGraph) |

---

## Configuration Structure

```python
{
    "format": "MARKDOWN",
    "doc_types": ["README", "API_REFERENCE", "CONTRIBUTING_GUIDE"],
    "artifact_policy": {
        "full_project_mode": False,
        "initialize_infer_baseline": True,
        "update_allow_additive_inference": True,
    },
    "artifact_plan": [...],
    "inference_metadata": {
        "baseline_initialized": True,
        "baseline_inferred_at": "2026-04-01T12:00:00Z",
        "inference_version": 1,
        "artifact_count": 5,
    },
    "readme": {
        "audience": "developers",
        "tone": "professional",
        "sections": [...],
        "markdown": [...],
    },
    "api": {
        "output_format": "yaml",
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
    "comments": {
        "policy": "docstring_only",
    }
}
```

---

## Artifact Plan Structure

```python
[
    {
        "doc_type": "README",
        "file_path": "README.md",
        "title": "README",
        "owner_agent": "readme",
        "required": True,
        "priority": "high",
        "rationale": "Primary entry-point documentation.",
        "sections": ["title_description", "features", "installation", "usage"],
    },
    {
        "doc_type": "ARCHITECTURE",
        "file_path": "docs/ARCHITECTURE.md",
        "title": "Architecture Guide",
        "owner_agent": "readme",
        "required": True,
        "priority": "high",
        "rationale": "Cross-module architecture context needed.",
        "sections": ["project_overview", "architecture", "project_structure"],
    }
]
```

---

## Output Structure

```python
{
    "task_id": "task-123",
    "repository_id": "owner/repo",
    "task_type": "initialize",
    "agents_ran": ["doc_synthesizer", "changelog"],
    "agents_succeeded": ["doc_synthesizer", "changelog"],
    "agents_failed": [],
    "documentation": "# README\n\n...",
    "changelog": "## Changelog\n\n...",
    "verification_passed": True,
    "overall_score": 0.85,
    "qa_feedback": "Documentation looks good",
    "agent_results": {
        "doc_synthesizer": {
            "status": "success",
            "content": "...",
            "metadata": {...}
        },
        "changelog": {
            "status": "success",
            "changelog_content": "...",
        }
    }
}
```

---

## State Transitions

### Initialize Task Flow

```
Initial State
  ↓ (intent_node)
intent_type = "documentation"
  ↓ (planner_node)
plan = {...}, artifact_plan = [...]
  ↓ (scheduler_node)
agents_to_run = ["doc_synthesizer"]
  ↓ (execute_node)
agent_results = {"doc_synthesizer": {...}}
  ↓ (scheduler_node)
agents_to_run = [] (no more steps)
  ↓ (assemble_node)
final_output = {...}
  ↓ (persist_node)
Final State
```

### Update Task Flow

```
Initial State (with commits/changes)
  ↓ (intent_node)
intent_type = "documentation"
  ↓ (planner_node)
plan = {...}, existing_docs = {...}
  ↓ (scheduler_node)
agents_to_run = ["doc_synthesizer", "changelog"]
  ↓ (execute_node)
agent_results = {"doc_synthesizer": {...}, "changelog": {...}}
  ↓ (scheduler_node)
agents_to_run = ["qa_verifier"]
  ↓ (execute_node)
agent_results = {..., "qa_verifier": {...}}
  ↓ (scheduler_node)
agents_to_run = []
  ↓ (assemble_node)
final_output = {...}
  ↓ (persist_node)
Final State
```

### Feedback Task Flow

```
Initial State (with agent_feedback)
  ↓ (intent_node)
intent_type = "feedback"
  ↓ (feedback_prep_node)
targeted_agents = ["diagrams"], negative memory written
  ↓ (scheduler_node)
agents_to_run = ["diagrams"]
  ↓ (execute_node)
agent_results = {"diagrams": {...}}
  ↓ (scheduler_node)
agents_to_run = []
  ↓ (assemble_node)
final_output = {...}
  ↓ (persist_node)
Final State
```

---

## State Immutability

LangGraph state is immutable between nodes. Each node returns a dictionary of field updates:

```python
async def planner_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    # Compute plan
    plan = {...}
    
    # Return only the fields that changed
    return {
        "plan": plan,
        "documentation_config": updated_config,
        "artifact_plan": artifact_plan,
    }
```

---

## State Persistence

The orchestrator supports state persistence via LangGraph checkpointers:

```python
from langgraph.checkpoint.sqlite import SqliteSaver

checkpointer = SqliteSaver("orchestrator_checkpoints.db")
orchestrator = OrchestratorAgent(llm=llm, checkpointer=checkpointer)
```

This enables:
- Resumable execution after failures
- Audit trail of state transitions
- Debugging of intermediate states
