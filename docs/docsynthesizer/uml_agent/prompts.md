# Prompts — UML Diagram Agent

**Source:** `app/agents/DocSynthesizer/UMLDiagramAgent/prompts/prompts.py` + `prompts/mermaid.py`

---

## Prompt Architecture

The diagram generation pipeline uses five distinct prompt functions plus one constant system prompt string:

```
build_system_prompt()            ← System message for generation and validation LLM calls
GAP_FILL_SYSTEM_PROMPT           ← System message constant for gap-fill LLM calls
build_gap_fill_user_prompt()     ← User message for gap-fill LLM call
build_generation_prompt()        ← User message for fresh generation
build_update_generation_prompt() ← User message for incremental update generation
build_validation_prompt()        ← System+user messages for validation call
build_render_fix_prompt()        ← User message when render check fails
```

---

## `build_system_prompt(spec, generation_guidance="")`

**Used in:** generation step and validation step of `_generate_single_diagram`.

Composes three ordered layers:

### Layer 1 — Base Instructions (persona + grounding rules + output contract)

Fixed preamble that establishes:
- Persona: `"You are the UML Diagram Agent, part of an automated documentation generation system."`
- No internet access; every claim must be grounded in provided context
- **Output contract:** output ONLY a fenced Mermaid code block — no prose, no explanations

Core rules injected:
1. Output only a fenced code block starting with ` ```mermaid`
2. Every element must appear in the context; never invent components
3. Prefer clarity over completeness
4. Use `%% ...` comments for non-obvious grouping decisions
5. Namespace names must use only `[a-zA-Z0-9_]` — replace dots and hyphens with underscores
6. When in doubt, omit

### Layer 2 — Mermaid Syntax Reference

Pulls the type-specific entry from `MERMAID_SYNTAX[diagram_type]` in `prompts/mermaid.py`.

If no entry found for the type, falls back to a generic note.

### Layer 3 — Type-Specific Generation Guidance

Injected from the `DiagramStrategy.generation_guidance` string (e.g. class diagram guidance, sequence diagram guidance). If empty, no block is added.

### Layer 4 — Spec Hints

Adds an `## Additional Hints` block with:
- `scope` field from `DiagramSpec` (if set)
- `style` field from `DiagramSpec` (if set)
- Legend instruction (if `include_legend=True`)

---

## `GAP_FILL_SYSTEM_PROMPT` (constant)

Used as the system message for the LLM gap-fill call in `_type_specific_retrieval`.

Key rules it establishes:
- Bulk context (overview, clusters, class listings, module hierarchy, file summaries) is already collected — do NOT call repeat tools
- If context is sufficient: respond with `"CONTEXT_COMPLETE"` and make **no tool calls**
- If gaps exist: make **at most 3 tool calls** targeting the highest-value missing information
- Prefer `cypher_query` or `get_file_details` for precise lookups; `semantic_search` only for conceptual matches
- Do NOT request `text_embedding` or `centroid` properties
- Keep `LIMIT ≤ 20` on Cypher queries
- After tool results arrive: respond with a brief text summary and stop

---

## `build_gap_fill_user_prompt(repo_id, spec, context_digest, schema_info=None)`

**Used in:** `_type_specific_retrieval` Phase 2 (gap-fill).

Assembles:
- Repository ID
- Diagram specification: type, title, scope, description
- `context_digest` — compact text summary produced by `build_context_digest()` from `tool_utils.py`
- Optional KG schema block (passed as JSON when `KG_SCHEMA` is available)

Ends with: *"Review the context above. If anything critical is missing to generate this {diagram_type} diagram, make up to 3 targeted tool calls now. Otherwise respond with 'CONTEXT_COMPLETE'."*

---

## `build_generation_prompt(spec, repository_context, context_data=None)`

**Used in:** fresh generation (when `update_mode=False`).

Assembles a user message with:

### Diagram Specification Block

```
## Diagram Specification
- Type: ...
- Title: ...
- Scope: ...
- Description: ...   (only if non-empty)
- Style: ...         (only if non-empty)
```

### Repository Context Block

Structured rendering of `repository_context`:
- Repository name and description
- Tech stack and main languages
- Core components (up to 30, with `name`, `type`, `summary_purpose`)
- Entry points (up to 15)
- Dependencies (up to 20)
- Key features from clusters (up to 15)

### KG Context Block

Rendered by `_build_context_data_block(context_data)`:
- Each `ContextChunk` shown as a fenced JSON block with source label and query string
- Individual chunks capped at **5 000 characters** each
- Total block budget: **40 000 characters** (`_MAX_CONTEXT_BLOCK_CHARS`)
- Surplus chunks are replaced by a `"… N more chunks omitted"` notice

### Type Constraints Block

Added via `_build_type_constraints(diagram_type)`:

| Diagram type | Constraints |
|---|---|
| `class` | ≤ 25 classes, include members only from context, prefer evidenced relationships |
| `sequence` | ≤ 30 messages, keep at service/function boundary unless scope demands otherwise |
| `architecture` | ≤ 15 containers, module-level granularity, no abstract infrastructure |

### Final Instruction

Ends with: *"Generate only the Mermaid diagram code block, nothing else."*

---

## `build_update_generation_prompt(spec, repository_context, context_data, existing_content)`

**Used in:** incremental update (when `update_mode=True` and `existing_content` is provided).

Adds an additional section before the type constraints:

```
## Existing Diagram (to Update)
...existing Mermaid code...

Instructions:
- Preserve all parts of the existing diagram that are still accurate.
- Update only the parts that are directly affected by the newly-retrieved context.
- Do not remove elements that are not mentioned in the changed-files context.
```

Otherwise identical structure to `build_generation_prompt`.

---

## `build_validation_prompt(spec, diagram_content, context_data)`

**Used as the system message** for the validation LLM call.

The corresponding user message is the fixed string: `"Review and correct the diagram."`

The system prompt instructs the LLM to act as a **Mermaid diagram reviewer**:
1. Check every element against the retrieved context — remove invented elements
2. Verify Mermaid syntax correctness for the specific diagram type
3. Fix syntax errors, especially namespace rule violations for class diagrams
4. If the diagram is already correct, return it unchanged
5. Output ONLY a fenced Mermaid code block (same output contract as generation)

---

## `build_render_fix_prompt(diagram_content, render_error, diagram_type)`

**Used in:** the render-fix loop when `check_mermaid_syntax()` returns `(False, error)`.

A user message whose content is:
- The current Mermaid source
- The exact error message from the checker backend (mmdc, Kroki, or structural)
- Instruction to fix the specific error while keeping all valid elements
- Output contract: a fenced Mermaid code block only

---

## `MERMAID_SYNTAX` Dictionary

**Source:** `prompts/mermaid.py`

Maps `DiagramType` value strings to detailed Mermaid syntax reference blocks:

| Key | Covers |
|---|---|
| `"class"` | `classDiagram` — visibility, relationships table, cardinality, namespaces, critical namespace rules |
| `"sequence"` | `sequenceDiagram` — participants, arrows, activation/deactivation, `alt`/`opt`/`loop`, notes, `autonumber` |
| `"architecture"` | C4 Model (`C4Context`, `C4Container`) and `architecture-beta` — allowed elements, icons, boundary nesting rules |

Each syntax block is injected verbatim into Layer 2 of `build_system_prompt`. This gives the LLM a concise, type-appropriate reference without requiring it to recall Mermaid syntax from pre-training.
