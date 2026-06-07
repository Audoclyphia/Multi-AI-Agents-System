# Nodes — Orchestrator Agent

## Node Functions Reference

This document provides detailed reference information for all orchestrator node functions.

---

## intent_node

**Purpose:** Classify the intent of the incoming request

**LLM Calls:** 0 (deterministic)

**Input State:** `OrchestratorState` with `task_type`, `task_data`, `agent_feedback`, `pr_review_comments`

**Output:** Updates `intent_type` and `intent_metadata`

### Logic

```python
async def intent_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    intent_data = classify_intent(state)
    return intent_data
```

### Intent Classification Rules

| Condition | Intent Type |
|---|---|
| `task_type` in `["status", "health", "config"]` | `system_query` |
| `task_type == "feedback"` or `agent_feedback` present | `feedback` |
| `task_type` in `["initialize", "update"]` | `documentation` |

---

## feedback_prep_node

**Purpose:** Prepare execution plan for feedback tasks, skipping the standard planner

**LLM Calls:** 0

**Input State:** `OrchestratorState` with `targeted_agents`, `task_type`, `task_data`, `agent_feedback`

**Output:** Updates `agents_to_run`, `plan`, `documentation_config`, `artifact_plan`

### Logic

1. Extract `targeted_agents` from state
2. If empty, infer agents based on task type:
   - `update` with commits/changes → `["doc_synthesizer", "changelog"]`
   - Otherwise → `["doc_synthesizer"]`
3. Write negative memory for rejected outputs (e.g., bad diagrams)
4. Load documentation configuration
5. Return agent list and configuration

### Memory Writing

When feedback is provided for diagrams:

```python
if feedback_text and repo_id:
    write_memories_hierarchical(store, "uml", repo_id, [{
        "type": "bad_diagram",
        "feedback": feedback_text[:500],
        "diagram_type": "unknown",
        "scope": "user_rejection",
    }], scope="repo", user_id=state.get("user_id"))
```

---

## status_node

**Purpose:** Fast-exit node for system queries without triggering document generation

**LLM Calls:** 0

**Input State:** `OrchestratorState` with `task_type`

**Output:** Returns `final_output` with status message

### Logic

```python
async def status_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    return {
        "final_output": {"status": "ok", "message": "System query processed."}
    }
```

---

## planner_node

**Purpose:** Plan which agents should run based on task type and repository context

**LLM Calls:** 1 (with deterministic fallback)

**Input State:** `OrchestratorState` with `task_type`, `task_data`, `repository_id`

**Output:** Updates `plan`, `documentation_config`, `artifact_plan`, `existing_docs`

### Logic Flow

1. **Extract repository context** from `task_data["repository_context"]` or proto repository
2. **Load documentation configuration** from database or use defaults
3. **Apply artifact planning** based on repository characteristics
4. **Extract existing docs** if task type is `update`
5. **Build planning prompt** with repository info and task details
6. **Call LLM** to generate execution plan (JSON format)
7. **Fallback to deterministic plan** if LLM fails

### LLM Prompt Structure

```python
messages = [
    SystemMessage(content=PLAN_SYSTEM_PROMPT),
    HumanMessage(content=build_plan_prompt(
        task_type, task_id, repo_id, repo_context, existing_docs, task_data
    ))
]
```

### Fallback Plan

```python
def _fallback_plan(task_type: str, task_data: Dict[str, Any]) -> Dict[str, Any]:
    steps = [{"agent_name": "doc_synthesizer", "dependencies": [], "parameters": {}}]
    if task_type == "update" and task_data.get("commits"):
        steps.append({"agent_name": "changelog", "dependencies": ["doc_synthesizer"], "parameters": {}})
        steps.append({"agent_name": "qa_verifier", "dependencies": ["changelog"], "parameters": {}})
    return {"steps": steps}
```

### Artifact Planning

See `architecture.md` for detailed artifact planning logic.

---

## scheduler_node

**Purpose:** Evaluate plan and determine which agents to execute next

**LLM Calls:** 0

**Input State:** `OrchestratorState` with `plan`, `agent_results`

**Output:** Updates `agents_to_run`, `plan` (with remaining steps)

### Logic

```python
async def scheduler_node(state: OrchestratorState) -> Dict[str, Any]:
    plan_steps = state.get("plan", {}).get("steps", [])
    agents_ran = set(state.get("agent_results", {}).keys())
    
    next_steps = []
    remaining_steps = []
    
    for step in plan_steps:
        deps = step.get("dependencies", [])
        if all(d in agents_ran for d in deps):
            next_steps.append(step)
        else:
            remaining_steps.append(step)
    
    agents_to_run = [
        s.get("agent_name") for s in next_steps 
        if s.get("agent_name") and s.get("agent_name") not in agents_ran
    ]
    
    return {
        "agents_to_run": agents_to_run,
        "plan": {"steps": remaining_steps}
    }
```

### Dependency Resolution

Agents only run when all their dependencies have completed successfully.

---

## execute_node

**Purpose:** Fan-out: run all planned agents concurrently and collect results

**LLM Calls:** 0 (delegates to sub-agents)

**Input State:** `OrchestratorState` with `agents_to_run`

**Output:** Updates `agent_results`

### Logic

```python
async def execute_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    agents_to_run = state.get("agents_to_run") or []
    
    tasks = {}
    if "doc_synthesizer" in agents_to_run and doc_agent:
        tasks["doc_synthesizer"] = _run_doc_synthesizer(doc_agent, state)
    if "changelog" in agents_to_run and changelog_agent:
        tasks["changelog"] = _run_changelog(changelog_agent, state)
    if "qa_verifier" in agents_to_run and qa_verifier:
        tasks["qa_verifier"] = _run_qa_verifier(qa_verifier, state)
    
    if not tasks:
        return {"agent_results": {}, "error": "No agents registered to run"}
    
    raw_results = await asyncio.gather(*tasks.values(), return_exceptions=True)
    
    agent_results = {}
    for name, raw in zip(tasks.keys(), raw_results):
        if isinstance(raw, BaseException):
            agent_results[name] = {"status": "failed", "error": str(raw), "content": ""}
        else:
            agent_results[name] = raw
    
    return {"agent_results": agent_results}
```

### Error Handling

- Individual agent failures are caught and recorded
- Other agents continue running even if one fails
- Results include status: `success`, `failed`, `skipped`, `complete`

---

## assemble_node

**Purpose:** Build the final output dict from all agent results

**LLM Calls:** 0

**Input State:** `OrchestratorState` with `agent_results`

**Output:** Updates `final_output`

### Logic

```python
async def assemble_node(state: OrchestratorState) -> Dict[str, Any]:
    results = state.get("agent_results") or {}
    
    documentation_content = results.get("doc_synthesizer", {}).get("content", "")
    changelog_content = results.get("changelog", {}).get("changelog_content", "")
    qa_result = results.get("qa_verifier", {})
    
    final = {
        "task_id": state.get("task_id"),
        "repository_id": state.get("repository_id"),
        "task_type": state.get("task_type"),
        "agents_ran": list(results.keys()),
        "agents_succeeded": [n for n, r in results.items() if r.get("status") in ("success", "skipped", "complete")],
        "agents_failed": [n for n, r in results.items() if r.get("status") in ("failed", "error")],
        "documentation": documentation_content,
        "changelog": changelog_content,
        "verification_passed": qa_result.get("verification_passed"),
        "overall_score": qa_result.get("overall_score"),
        "qa_feedback": qa_result.get("feedback"),
        "agent_results": results,
    }
    
    return {"final_output": final}
```

---

## persist_node

**Purpose:** Persist state (currently no-op)

**LLM Calls:** 0

**Input State:** `OrchestratorState`

**Output:** Empty dict

### Logic

```python
async def persist_node(state: OrchestratorState, config: RunnableConfig) -> Dict[str, Any]:
    logger.info("Orchestrator: running persist_node (persistence disabled)")
    return {}
```

**Note:** Persistence is disabled in current implementation. Can be enabled with LangGraph checkpointers for production use.

---

## Private Helper Functions

### _run_doc_synthesizer

Invokes DocSynthesizer agent with appropriate parameters based on task type.

### _run_changelog

Invokes ChangelogComposer agent with commit data.

### _run_qa_verifier

Invokes QAVerifier agent with documentation results.

### _extract_repository_context

Extracts repository context from task_data with fallback to proto repository.

### _extract_project_id

Extracts project_id from task_data with fallback to DB lookup.

### _get_documentation_config_with_fallback

Gets documentation config from state with fallback to database.

### _is_full_project_mode

Checks if full project mode is enabled in configuration.

### _infer_artifact_plan

Infers which documentation artifacts should be generated based on repository characteristics.

### _prepare_lifecycle_artifact_plan

Applies lifecycle-aware artifact planning (initialize vs update).

### _extract_agent_configs

Extracts sub-agent-specific config slices from documentation config.

---

## Helper Functions for Artifact Planning

### _infer_feature_modules

Extracts feature/module names from repository context.

### _sections_for_doc_type

Returns default sections for a given document type.

### _artifact_to_markdown_output

Converts artifact spec to markdown output format.

### _merge_markdown_outputs

Merges user-provided and inferred markdown outputs.

### _apply_artifact_plan_to_config

Applies artifact plan to documentation configuration.

---

## Configuration Constants

```python
_README_TOP_LEVEL_KEYS = {
    "audience", "goal", "verbosity", "tone", "include_badges", "custom_badges",
    "sections", "project_scope", "mode", "markdown",
}
```

These keys are extracted from top-level config and merged into readme config.
