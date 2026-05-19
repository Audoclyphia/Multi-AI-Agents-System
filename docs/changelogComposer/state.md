# State — Changelog Composer Agent

This document defines the TypedDicts and enums used by the Changelog Composer workflow.

---

## Enums

### `ChangeCategory`

Keep-a-Changelog categories used by the agent:

- `Added`
- `Changed`
- `Removed`

### `FormatStyle`

Supported output styles:

- `keepachangelog`
- `conventional`
- `simple`

---

## Core Data Types

### `CommitData`

Represents the latest commit extracted from the task payload.

| Field | Type | Purpose |
|---|---|---|
| `sha` | `str` | Commit SHA |
| `message` | `str` | Commit message |

### `KGNodeContext`

Knowledge Graph context for a changed file or node.

| Field | Type | Purpose |
|---|---|---|
| `uri` | `str` | Node URI |
| `name` | `str` | File or symbol name |
| `kind` | `str` | Node kind such as `FILE`, `FUNCTION`, or `CLASS` |
| `summary_purpose` | `str` | Short natural-language purpose summary |
| `status` | `str` | `ADDED`, `MODIFIED`, or `DELETED` |
| `old_summary` | `Optional[str]` | Previous summary for modified nodes |

### `CommitChangeGroup`

One logical change group within a single commit.

| Field | Type | Purpose |
|---|---|---|
| `category` | `str` | Change category label |
| `description` | `str` | LLM-generated user-facing description |
| `affected_areas` | `List[str]` | List of impacted domains or components |
| `is_duplicate` | `bool` | Whether this group already exists in the changelog |

### `ProcessedCommit`

Normalized commit structure used after evaluation, categorization, and description generation.

| Field | Type | Purpose |
|---|---|---|
| `sha` | `str` | Commit SHA |
| `message` | `str` | Original commit message |
| `change_groups` | `List[CommitChangeGroup]` | All logical groups derived from the commit |
| `is_worth_logging` | `bool` | Whether the commit should be logged |
| `is_duplicate` | `bool` | Commit-level duplicate flag |

### `ChangelogEntry`

Final changelog output entry.

| Field | Type | Purpose |
|---|---|---|
| `category` | `str` | `Added`, `Changed`, or `Removed` |
| `description` | `str` | Human-friendly entry text |
| `commit_sha` | `str` | Reference commit SHA |
| `affected_areas` | `List[str]` | Optional impacted areas |

### `AgentOutput`

Payload returned to the orchestrator.

| Field | Type | Purpose |
|---|---|---|
| `agent` | `str` | Agent identifier |
| `version` | `Optional[str]` | Target version being documented |
| `changelog_content` | `str` | Updated changelog text |
| `entries_added` | `int` | Number of entries added |
| `entries_skipped` | `int` | Number of entries skipped |
| `status` | `str` | `success` or `error` |
| `processing_time_ms` | `int` | Runtime in milliseconds |
| `error_message` | `Optional[str]` | Optional error message |

---

## Workflow State

### `ChangelogAgentState`

The state object passed between LangGraph nodes.

Important state groups:

- **Input:** `repository_id`, `task_id`, `user_id`, `version`, `format_style`
- **Commit ingestion:** `commit`, `added`, `modified`, `deleted`, `commit_fetched`
- **KG context:** `kg_context`, `kg_query_success`
- **Processing stages:** `evaluated_commit`, `categorized_commit`, `described_commit`, `final_commit`
- **Output:** `changelog_entries`, `updated_changelog`, `agent_output`
- **Control:** `current_step`, `errors`, `start_time`

The state is intentionally permissive (`total=False`) so each node can write only the keys it owns.