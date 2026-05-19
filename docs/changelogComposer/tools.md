# Tools — Changelog Composer Agent

This document describes the tool classes used by the Changelog Composer workflow.

---

## Tool Factory

### `create_changelog_agent_tools(kg_client=None, llm=None)`

Returns the runtime tool registry used by the compiled graph.

Returned keys:

- `commit_fetcher`
- `kg_query`
- `evaluator`
- `categorizer`
- `description_generator`
- `duplicate_checker`
- `formatter`

If `llm` is `None`, the non-LLM tool paths fall back to deterministic behavior.

---

## Tool Classes

### `CommitFetcherTool`

Extracts commit metadata and changed-file lists from the task payload.

Main method:

- `extract_commit(task_data)`

### `KnowledgeGraphQueryTool`

Wraps the Knowledge Graph provider for file-context lookups.

Main methods:

- `get_context_for_nodes(nodes_uris, repository_id)`
- `get_related_nodes_by_uri(uri)`

### `ChangeEvaluatorTool`

Evaluates whether a commit is worth logging.

Behavior:

- Uses the prompt builder in `prompts.py`.
- Can operate without an LLM by returning a safe default.

Main method:

- `evaluate_worth(commit, kg_context, memory_context="")`

### `CommitCategorizerTool`

Categorizes a commit into one or more logical change groups.

Behavior:

- Uses heuristics first when possible.
- Falls back to LLM categorization.
- Ensures category values stay within the supported enum.

Main method:

- `categorize(commit, kg_context)`

### `DescriptionGeneratorTool`

Generates user-facing descriptions for each change group.

Behavior:

- Prefers KG-summary-based text.
- Uses commit-message extraction when KG context is sparse.
- Falls back to an LLM if one is provided.

Main methods:

- `generate_descriptions_for_groups(commit, change_groups, kg_context, memory_context="")`
- `generate_description(commit, category, kg_context, affected_areas, memory_context="")`

### `DuplicateCheckerTool`

Checks whether a generated entry already exists in the changelog.

Behavior:

- Performs cheap SHA and description checks first.
- Falls back to semantic duplicate detection through the LLM.

Main method:

- `check_duplicate(entry, existing_changelog)`

### `ChangelogFormatterTool`

Formats changelog entries into the requested output style.

Supported styles:

- Keep a Changelog
- Conventional
- Simple bullet list

Main method:

- `format_changelog(entries, version, format_style, existing_content="")`

---

## Formatting Behavior

The formatter:

- groups entries by category for Keep a Changelog output,
- inserts version sections into existing content,
- preserves existing changelog content when no new entries are available,
- and can create a new changelog header when starting from scratch.