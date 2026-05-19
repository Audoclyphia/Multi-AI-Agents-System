# Prompts — Changelog Composer Agent

The Changelog Composer agent uses prompt builders for evaluation, categorization, description generation, duplicate checking, and changelog formatting.

---

## System Prompt

The shared system prompt instructs the LLM to behave like an expert changelog writer and to return valid JSON matching the requested schema.

Supported categories:

- `Added`
- `Changed`
- `Removed`

---

## Prompt Builders

### `build_worth_evaluation_prompt(commit_message, kg_context, memory_context="")`

Builds the evaluation prompt that decides whether a commit should be logged.

It includes:

- the commit message,
- file status groups (`ADDED`, `MODIFIED`, `DELETED`),
- KG context summaries,
- and memory-based examples or false-positive patterns.

### `build_categorization_prompt(commit_message, kg_context)`

Builds the prompt that asks the model to identify every distinct change type in the commit.

The output schema includes:

- `change_groups`
- `category`
- `affected_areas`
- `reasoning`

### `build_description_prompt(commit_message, category, kg_context, affected_areas, memory_context="")`

Builds the prompt used to produce a user-friendly description for one change group.

It emphasizes:

- specific component names,
- concise language,
- and end-user relevance.

### `build_duplicate_check_prompt(new_entry, existing_changelog)`

Builds the prompt used to compare a candidate entry against the changelog history.

The prompt asks the model to return:

- `is_duplicate`
- `matching_entry`
- `similarity`
- `reason`

### `build_changelog_format_prompt(entries, version, format_style, existing_content="")`

Builds the prompt used when formatting entries into a final changelog section.

It supports:

- Keep a Changelog formatting,
- conventional style formatting,
- and simple bullet-list formatting.

---

## Output Contract

All LLM-facing prompts are designed to return JSON-only output so the tool layer can parse results deterministically and safely.