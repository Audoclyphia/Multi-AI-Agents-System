# Nodes — DocSynthesizer Agent

## Node Functions Reference

This document provides detailed reference information for all DocSynthesizer node functions.

---

## shared_retrieval_node

**Purpose:** Perform bulk retrieval from Neo4j knowledge graph for all sub-agents

**LLM Calls:** 0

**Input State:** `DocSynthesizerState` with `repository_id`, `task_type`, `added_nodes`, `modified_nodes`, `deleted_nodes`, `files`

**Output:** Updates `retrieved_context`, `repository_context`

### Logic

```python
async def shared_retrieval_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    kg_client = config["configurable"]["kg_client"]
    repo_id = state["repository_id"]
    
    # Get repository overview
    overview = await kg_client.execute_query(get_repository_overview(), {"repo_id": repo_id})
    
    # Get cluster summaries
    clusters = await kg_client.execute_query(get_cluster_summaries(), {"repo_id": repo_id})
    
    # Build repository context
    repository_context = build_repository_context(overview, clusters)
    
    # Build retrieved context chunks
    retrieved_context = build_retrieved_context(overview, clusters)
    
    return {
        "retrieved_context": retrieved_context,
        "repository_context": repository_context,
    }
```

### Retrieval Queries

| Query | Purpose | Returns |
|---|---|---|
| `get_repository_overview` | Repository metadata | Name, languages, deps, entry points |
| `get_cluster_summaries` | Feature domain clusters | Key features, core components |
| `get_entry_points` | Entry point details | Main functions, classes |

---

## analyse_node

**Purpose:** Analyze repository and determine diagram specifications using LLM

**LLM Calls:** 1

**Input State:** `DocSynthesizerState` with `repository_context`, `retrieved_context`

**Output:** Updates `diagram_specs`

### Logic

```python
async def analyse_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    llm = config["configurable"]["llm"]
    repository_context = state["repository_context"]
    
    # Build analysis prompt
    prompt = build_analysis_prompt(repository_context)
    
    # Call LLM
    response = await llm.ainvoke([SystemMessage(content=ANALYSIS_SYSTEM_PROMPT), HumanMessage(content=prompt)])
    
    # Extract diagram specs
    diagram_specs = extract_diagram_specs(response.content)
    
    return {"diagram_specs": diagram_specs}
```

### Diagram Spec Extraction

The LLM returns diagram specs in JSON format:

```json
{
  "diagrams": [
    {
      "diagram_type": "class",
      "label": "Class Overview",
      "description": "Main class relationships"
    }
  ]
}
```

---

## plan_node

**Purpose:** Plan which sub-agents should run and build diagram placeholders

**LLM Calls:** 0

**Input State:** `DocSynthesizerState` with `repository_context`, `diagram_specs`, `agent_configs`

**Output:** Updates `planned_agents`, `diagram_placeholders`

### Logic

```python
async def plan_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    repository_context = state["repository_context"]
    diagram_specs = state.get("diagram_specs") or []
    agent_configs = state.get("agent_configs") or {}
    
    # Determine which agents should run
    planned_agents = []
    
    # README always runs
    planned_agents.append("readme")
    
    # API agent if has_api
    if repository_context.get("has_api") is not False:
        planned_agents.append("api")
    
    # Diagrams agent if specs present
    if diagram_specs:
        planned_agents.append("diagrams")
    
    # Comments agent if changed nodes
    if state.get("added_nodes") or state.get("modified_nodes"):
        planned_agents.append("comments")
    
    # Build placeholders
    placeholders = build_placeholders(diagram_specs)
    
    return {
        "planned_agents": planned_agents,
        "diagram_placeholders": placeholders,
    }
```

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

## agent_lane_node

**Purpose:** Execute a single sub-agent via the invoker registry

**LLM Calls:** Delegates to sub-agent

**Input State:** `AgentLaneState` with `agent_name`, `repository_id`, `task_type`, etc.

**Output:** Updates `sub_agent_results` via reducer

### Logic

```python
async def agent_lane_node(state: AgentLaneState, config: RunnableConfig) -> Dict[str, Any]:
    agent_name = state["agent_name"]
    sub_agents = config["configurable"]["sub_agents"]
    run_single_agent = config["configurable"]["run_single_agent"]
    
    agent = sub_agents.get(agent_name)
    if not agent:
        return {"error": f"Agent {agent_name} not found"}
    
    # Run the agent
    result = await run_single_agent(agent_name, agent, state)
    
    return {
        "agent_name": agent_name,
        "result": result,
    }
```

### Invoker Dispatch

The `run_single_agent` function dispatches to the appropriate invoker:

```python
async def _run_single_agent(name: str, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
    method_name = self._INVOKER_REGISTRY.get(name)
    if method_name:
        return await getattr(self, method_name)(agent, state)
    return await self._invoke_generic(name, agent, state)
```

---

## bind_diagrams_node

**Purpose:** Resolve diagram placeholders in README content with actual generated paths

**LLM Calls:** 0

**Input State:** `DocSynthesizerState` with `sub_agent_results`, `diagram_placeholders`, `generated_diagrams`

**Output:** Updates `final_documentation`, `generated_diagrams`

### Logic

```python
async def bind_diagrams_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    readme_result = state["sub_agent_results"].get("readme", {})
    diagrams_result = state["sub_agent_results"].get("diagrams", {})
    placeholders = state.get("diagram_placeholders") or []
    
    readme_content = readme_result.get("content", "")
    
    # Parse diagrams result
    if isinstance(diagrams_result.get("content"), str):
        generated_diagrams = json.loads(diagrams_result["content"])
    else:
        generated_diagrams = diagrams_result.get("content") or {}
    
    # Resolve placeholders
    updated_content = readme_content
    for placeholder in placeholders:
        key = placeholder["key"]
        if key in generated_diagrams:
            # Replace placeholder with actual path
            updated_content = updated_content.replace(
                placeholder["markdown"],
                f"![{placeholder['label']}]({placeholder['path']})"
            )
    
    return {
        "final_documentation": updated_content,
        "generated_diagrams": generated_diagrams,
    }
```

---

## qa_verify_node

**Purpose:** Verify output quality using QA verifier (optional)

**LLM Calls:** 1 (if QA verifier is registered)

**Input State:** `DocSynthesizerState` with `sub_agent_results`, `final_documentation`

**Output:** Updates `qa_results`, `qa_attempts`

### Logic

```python
async def qa_verify_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    qa_verifier = config["configurable"].get("qa_verifier")
    
    if not qa_verifier:
        return {"qa_results": {"verification_passed": True}}
    
    # Call QA verifier
    qa_result = await qa_verifier.verify(
        repository_id=state["repository_id"],
        documentation=state["final_documentation"],
        agent_results=state["sub_agent_results"],
    )
    
    return {
        "qa_results": qa_result,
        "qa_attempts": state.get("qa_attempts", 0) + 1,
    }
```

---

## retry_dispatch_node

**Purpose:** Re-run failed agents with feedback from QA verifier

**LLM Calls:** 0 (delegates to sub-agents)

**Input State:** `DocSynthesizerState` with `qa_results`, `sub_agent_results`

**Output:** Updates `sub_agent_results` for failed agents

### Logic

```python
async def retry_dispatch_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    qa_results = state.get("qa_results", {})
    feedback = qa_results.get("feedback", {})
    
    # Extract failed agents
    failed_agents = []
    for agent_name, agent_feedback in feedback.items():
        if agent_feedback.get("status") == "failed":
            failed_agents.append(agent_name)
    
    if not failed_agents:
        return {}
    
    # Re-run failed agents with feedback
    sub_agents = config["configurable"]["sub_agents"]
    run_single_agent = config["configurable"]["run_single_agent"]
    
    retry_results = {}
    for agent_name in failed_agents:
        agent = sub_agents.get(agent_name)
        if agent:
            # Add feedback to state
            retry_state = {**state, "agent_feedback": {agent_name: feedback[agent_name]}}
            result = await run_single_agent(agent_name, agent, retry_state)
            retry_results[agent_name] = result
    
    return {"sub_agent_results": retry_results}
```

---

## assemble_node

**Purpose:** Assemble final output from all agent results

**LLM Calls:** 0

**Input State:** `DocSynthesizerState` with `sub_agent_results`, `final_documentation`, `generated_diagrams`

**Output:** Updates `final_documentation`, `metadata`

### Logic

```python
async def assemble_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    sub_agent_results = state.get("sub_agent_results", {})
    final_documentation = state.get("final_documentation", "")
    generated_diagrams = state.get("generated_diagrams", {})
    
    # Build metadata
    metadata = {}
    
    # Extract README outputs
    readme_result = sub_agent_results.get("readme", {})
    if readme_result.get("metadata"):
        metadata.update(readme_result["metadata"])
    
    # Extract API documentation
    api_result = sub_agent_results.get("api", {})
    if api_result.get("content"):
        metadata["api_documentation"] = api_result["content"]
    
    # Extract diagram files
    if generated_diagrams:
        metadata["diagram_files"] = generated_diagrams
    
    # Extract comment patches
    comments_result = sub_agent_results.get("comments", {})
    if comments_result.get("content"):
        metadata["comment_patches"] = comments_result["content"]
    
    return {
        "final_documentation": final_documentation,
        "metadata": metadata,
    }
```

---

## Helper Functions

### _slugify

Converts text to filesystem-safe slug:

```python
def _slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "diagram"
```

### _should_run_agent

Determines if an agent should run based on repository context:

```python
def _should_run_agent(name: str, repo_ctx: Dict[str, Any], state: Optional[DocSynthesizerState] = None) -> bool:
    if name == "api":
        if repo_ctx.get("has_api") is False:
            return False
        if state and state.get("task_type") == "update":
            # Check for ENDPOINT changes
            for node in state.get("added_nodes", []):
                if node.get("kind") == "ENDPOINT":
                    return True
            return False
    return True
```

### build_placeholders

Derives diagram placeholders from specs (see plan_node above).

---

## Reducers

### _merge_sub_agent_results

Merges parallel agent lane results:

```python
def _merge_sub_agent_results(existing: Dict[str, Any], new: Dict[str, Any]) -> Dict[str, Any]:
    return {**existing, **new}
```

### _merge_generated_diagrams

Merges generated diagram dictionaries:

```python
def _merge_generated_diagrams(existing: Dict[str, str], new: Dict[str, str]) -> Dict[str, str]:
    return {**existing, **new}
```

---

## Configuration Constants

```python
_MAX_CONTEXT_BLOCK_CHARS = 40000
_MAX_GAP_FILL_ROUNDS = 1
_MAX_RENDER_FIX_RETRIES = 2
```
