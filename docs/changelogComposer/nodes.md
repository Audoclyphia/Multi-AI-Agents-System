# Nodes — Changelog Composer Agent

The Changelog Composer workflow is split into small async node functions. Each node receives `ChangelogAgentState` and returns a partial update dictionary.

---

## Node Overview

| Node | Purpose |
|---|---|
| `fetch_commit_node` | Extract the latest commit and change lists from the task payload |
| `query_kg_node` | Resolve changed files into KG context |
| `evaluate_worth_node` | Decide whether the commit should appear in the changelog |
| `categorize_commit_node` | Assign one or more change categories |
| `generate_description_node` | Produce user-facing descriptions for each change group |
| `check_duplicates_node` | Detect duplicate or near-duplicate changelog entries |
| `output_node` | Format the final changelog and package the agent output |

---

## `fetch_commit_node`

Extracts the latest commit from `task_data` and normalizes file changes into:

- `commit`
- `added`
- `modified`
- `deleted`
- `commit_fetched`

If no commit is available, it routes directly toward output.

## `query_kg_node`

Queries the Knowledge Graph for file context using the URIs collected from the task payload.

Writes:

- `kg_context`
- `kg_query_success`
- `current_step`

If the KG tool is missing or fails, the node records an error and continues.

## `evaluate_worth_node`

Evaluates whether the commit is worth logging.

Behavior:

- Uses the LLM-backed evaluator when available.
- Falls back to a safe default if the evaluator throws an error.
- Sets the next step to either `categorize` or `output`.

## `categorize_commit_node`

Determines the logical change groups for the commit.

Behavior:

- Produces one or more `CommitChangeGroup` records.
- Uses heuristic categorization when no LLM is available.
- Normalizes unknown categories to `Changed`.

## `generate_description_node`

Creates a human-friendly description for every change group.

Behavior:

- Uses KG-aware descriptions first.
- Falls back to cleaned commit text when the LLM is unavailable.
- Keeps descriptions concise and user-facing.

## `check_duplicates_node`

Compares each change group against the existing changelog.

Behavior:

- Checks exact SHA and description matches before LLM usage.
- Marks each change group with `is_duplicate`.
- Calculates commit-level duplicate status only when all groups match.

## `output_node`

Formats the final changelog content and returns `AgentOutput`.

Behavior:

- Converts non-duplicate groups into `ChangelogEntry` records.
- Uses `ChangelogFormatterTool` to merge content into the target style.
- Persists memory examples for future runs.

---

## Conditional Routing

Two router helpers control early exits:

- `should_continue_after_fetch` — skips the rest of the pipeline when no commit is found.
- `should_continue_after_evaluate` — skips categorization when the commit is not worth logging.

These keep the workflow short and deterministic when there is nothing useful to log.