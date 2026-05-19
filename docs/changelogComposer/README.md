# Changelog Composer Agent

**Location:** `app/agents/changelogComposer/`

The Changelog Composer agent is a LangGraph-based sub-agent that turns the latest Git commit into a changelog entry. It fetches commit metadata from the task payload, pulls file context from the Knowledge Graph, evaluates whether the change is worth logging, categorizes the change, generates human-friendly descriptions, checks for duplicates, and formats the updated changelog output.

---

## Documentation Index

| Document | What it covers |
|---|---|
| [architecture.md](architecture.md) | LangGraph workflow topology, routing, early exits, and the rendered workflow image |
| [state.md](state.md) | `ChangelogAgentState` and all supporting TypedDict / enum definitions |
| [nodes.md](nodes.md) | Workflow node-by-node reference for fetch, KG query, evaluation, categorization, description, duplicate check, and output |
| [tools.md](tools.md) | Tool classes, tool factory, and formatter behavior |
| [prompts.md](prompts.md) | Prompt builders and JSON schemas used by the LLM-backed tools |

---

## High-Level Summary

The workflow is implemented as a **7-step LangGraph pipeline**:

1. **fetch_commit** — extract the latest commit and changed files from the task payload.
2. **query_kg** — resolve file URIs into Knowledge Graph context.
3. **evaluate_worth** — decide whether the commit is changelog-worthy.
4. **categorize** — assign one or more change categories.
5. **generate_description** — create user-facing descriptions per change group.
6. **check_duplicates** — compare against existing changelog content.
7. **output** — format the final changelog and return `AgentOutput`.

The final workflow image is included here:

- [workflow.png](workflow.png)

---

## File Structure

```text
changelogComposer/
├── README.md          # Documentation index and high-level overview
├── architecture.md    # LangGraph workflow architecture and diagram
├── state.md           # State and data model reference
├── nodes.md           # Node-by-node workflow reference
├── tools.md           # Tool reference and formatter behavior
├── prompts.md         # Prompt builders and response schemas
├── workflow.png       # Rendered compiled graph image
└── DOCUMENTATION.md   # Backward-compatible pointer to this layout
```