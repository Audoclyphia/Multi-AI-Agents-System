# Architecture — Changelog Composer Agent

The Changelog Composer agent is built as a linear LangGraph workflow with a small amount of conditional routing. It is designed to be safe, deterministic, and easy to reason about: each node reads a small slice of state, enriches it, and returns only the fields it owns.

---

## Workflow Topology

The compiled graph follows this shape:

```text
fetch_commit → query_kg → evaluate_worth → categorize → generate_description → check_duplicates → output → END
```

### Rendered Workflow

- [workflow.png](workflow.png)

The image above is the rendered compiled graph for the agent.

---

## Workflow Diagram

```mermaid
flowchart TD
    start([start]) --> fetch_commit[fetch_commit]
    fetch_commit --> query_kg[query_kg]
    query_kg --> evaluate_worth[evaluate_worth]
    evaluate_worth --> categorize[categorize]
    categorize --> generate_description[generate_description]
    generate_description --> check_duplicates[check_duplicates]
    check_duplicates --> output[output]
    output --> end([__end__])

    fetch_commit -. no commit .-> output
    evaluate_worth -. not worth logging .-> output
```

---

## Execution Model

### 1. `fetch_commit`
Extracts the latest commit and file changes from the task payload.

### 2. `query_kg`
Loads Knowledge Graph context for added, modified, and deleted files.

### 3. `evaluate_worth`
Uses heuristics or an LLM-backed evaluator to decide whether the commit should appear in the changelog.

### 4. `categorize`
Assigns one or more categories to the commit, such as `Added`, `Changed`, or `Removed`.

### 5. `generate_description`
Builds user-facing descriptions for each logical change group.

### 6. `check_duplicates`
Detects whether the generated entry already exists in the changelog.

### 7. `output`
Formats the final changelog content and returns the agent output payload.

---

## Design Notes

- **Single-pass workflow:** The agent focuses on one commit at a time, using the last commit in the payload.
- **Knowledge Graph first:** File context comes from graph data instead of raw text parsing.
- **LLM fallback safety:** If an LLM is unavailable, the tools fall back to deterministic behavior.
- **Separate change groups:** A single commit can produce multiple changelog entries when it spans multiple change types.
- **Duplicate-aware output:** The formatter only emits entries that are not already documented.