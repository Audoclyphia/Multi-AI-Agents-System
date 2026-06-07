# Generators — Per-Type Strategies

**Source:** `app/agents/DocSynthesizer/UMLDiagramAgent/generators/`

---

## Strategy Pattern

Each diagram type is encapsulated as a `DiagramStrategy` NamedTuple:

```python
class DiagramStrategy(NamedTuple):
    get_retrieval_calls: RetrievalCallsFn   # (repo_id, spec) -> List[(label, tool_name, args)]
    generation_guidance: str                # injected into system prompt
    is_context_sufficient: ContextCheckFn  # (chunks) -> (bool, reason_str)
    is_affected_by_changes: AffectedFn     # (changeset, spec) -> bool
```

All strategies are registered in `STRATEGY_REGISTRY`:

```python
STRATEGY_REGISTRY: Dict[DiagramType, DiagramStrategy] = {
    DiagramType.CLASS:        DiagramStrategy(...),
    DiagramType.SEQUENCE:     DiagramStrategy(...),
    DiagramType.ARCHITECTURE: DiagramStrategy(...),
}
```

The shared pipeline in `nodes.py` dispatches via `STRATEGY_REGISTRY.get(diagram_type)`. Adding a new diagram type requires only creating a new module and registering it here.

---

## Class Diagram Strategy

**Source:** `generators/class_.py`

### Retrieval Calls

Always fetches:

| Label | Tool | Query / Args |
|---|---|---|
| `classes_and_interfaces` | `cypher_query` | `kg_queries.classes_and_interfaces()` — all CLASS and INTERFACE nodes with relationships |
| `class_members` | `cypher_query` | `kg_queries.class_members()` — FUNCTION children (methods) + `code_fragment` for field extraction |

When `spec["scope"]` is not `"whole repository"` / `"whole repo"` / `"all"` / `""`:

| Label | Tool | Args |
|---|---|---|
| `class_relationships` | `get_class_relationships` | `repo_id`, `class_name=scope`, `depth=2`, `limit=50` |

### Context Sufficiency Check

Passes when at least one chunk's data contains any of the keywords: `"class"`, `"interface"`, `"name"`.

Failure reason: *"No class or interface data found in the retrieved context. The knowledge graph may lack CLASS / INTERFACE nodes for this repository."*

### Change Classification (`is_affected_by_changes`)

Sensitive node kinds: `CLASS`, `INTERFACE`, `FUNCTION`, `METHOD`.

1. If none of those kinds appear in `changeset["changed_kinds"]` → **not affected**.
2. If the diagram scope is whole-repository (`"whole repository"`, `"whole repo"`, `"all"`, or empty) → **affected**.
3. Otherwise, check whether any changed node's `name` or `file_path` contains the scope string (case-insensitive) → affected only if a match is found.

### Generation Guidance (key rules injected into system prompt)

- Extract classes, interfaces, attributes, methods from `class_members` context (FUNCTION children → methods; `code_fragment` → fields via source code parsing)
- Use `namespace` blocks to group by module / package
- Whole-repo scope: ≤ 25 most important classes
- **Critical namespace rules:**
  - Annotations (`<<Interface>>`, `<<Abstract>>`) must be inside `class Name { }` body, never standalone
  - Relationships must be placed **outside** all namespace blocks
  - No nested namespaces (only ONE level supported)
  - Class names in relationships are always plain (unqualified), never `module::ClassName`
  - One relationship per line
- Omit trivial getters/setters unless style is `"detailed"`
- Max 8 attributes and 10 methods per class; add `...` if more exist

---

## Sequence Diagram Strategy

**Source:** `generators/sequence.py`

### Retrieval Calls

Always fetches:

| Label | Tool | Query / Args |
|---|---|---|
| `entry_points` | `cypher_query` | `kg_queries.entry_points_and_snippets()` — entry-point functions with code snippets |

When `spec["scope"]` is not a whole-repo scope:

| Label | Tool | Args |
|---|---|---|
| `call_chain` | `get_call_chain` | `repo_id`, `function_name=scope`, `direction="out"`, `depth=3`, `limit=40` |

### Context Sufficiency Check

Passes when at least one chunk's data contains any of the keywords: `"function"`, `"method"`, `"call"`, `"entry"`.

Failure reason: *"No function or call-chain data found in the retrieved context. The knowledge graph may lack FUNCTION nodes or call relationships for this repository."*

### Change Classification (`is_affected_by_changes`)

Sensitive node kinds: `FUNCTION`, `METHOD`, `CLASS`.

1. If none of those kinds changed → **not affected**.
2. If the diagram scope is whole-repository → **affected**.
3. Otherwise, check whether any changed node's `name` or `file_path` contains the scope string (case-insensitive).

### Generation Guidance (key rules injected into system prompt)

- Use `participant` with short aliases and descriptive names
- Activate lifelines for synchronous calls; deactivate on return
- Limit to ≤ 30 messages; summarize repetitive patterns
- Add `autonumber` for flows with > 8 messages
- Use `note over` to annotate key decisions
- **Critical:** never use a bare `;` in message or note text — use `#59;` instead

---

## Architecture Diagram Strategy

**Source:** `generators/architecture.py`

### Retrieval Calls

Always fetches both:

| Label | Tool | Args |
|---|---|---|
| `architecture_components` | `get_architecture_components` | `repo_id`, `limit=30` |
| `file_summaries` | `cypher_query` | `kg_queries.file_summaries()` — per-file summaries for module/package grouping |

No scope-conditional extra calls (scope is used as a description hint in the prompt only).

### Context Sufficiency Check

Passes when at least one chunk's data contains any of the keywords: `"module"`, `"component"`, `"service"`, `"file"`, `"package"`.

Failure reason: *"No module, component, or file-structure data found in the retrieved context."*

### Change Classification (`is_affected_by_changes`)

Sensitive node kinds: `MODULE`, `FILE`, `CLASS`, `FUNCTION`, `METHOD` — i.e., any structural change.

No scope narrowing is applied: if any sensitive kind changed in the repository, the architecture diagram is always regenerated regardless of the `scope` hint (which is only a prompt description hint, not a retrieval filter).

### Generation Guidance (key rules injected into system prompt)

- Choose Mermaid variant based on scope:
  - Logical / deployment view → `C4Context` or `C4Container`
  - Infrastructure / service mesh → `architecture-beta`
- Operate at **module / subsystem level** — never one container per class
- Target ≤ 15 containers total; merge closely related classes
- Name containers after subsystem responsibility (e.g. `Optimizer`, `LossFunction`)
- **Critical C4 rules:**
  - Do NOT use `LAYOUT_WITH_LEGEND()`, `LAYOUT_TOP_DOWN()`, or `LAYOUT_LEFT_RIGHT()` (PlantUML-only)
  - Do NOT nest `Container_Boundary` inside `System_Boundary`
  - `architecture-beta` icons must be one of: `database`, `disk`, `cloud`, `server`, `internet`
- Keep total diagram ≤ 20 elements
- Label every relationship with protocol or data flow
- Use `System_Ext` for third-party dependencies

---

## Strategy Dispatch Flow

![mermaid_410b1b83](..\..\diagrams\generators/mermaid_410b1b83.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[_type_specific_retrieval called\nwith diagram_type] --> B{STRATEGY_REGISTRY.get\ndiagram_type}
    B -->|DiagramType.CLASS| C[class_.py strategy]
    B -->|DiagramType.SEQUENCE| D[sequence.py strategy]
    B -->|DiagramType.ARCHITECTURE| E[architecture.py strategy]
    B -->|None - unknown type| F[no retrieval calls,\nno guidance,\nno sufficiency check]

    C --> G[strategy.get_retrieval_calls\nrepo_id, spec]
    D --> G
    E --> G

    G --> H[invoke each\ntool call]
    H --> I[_should_keep_context_chunk\nfilter]
    I --> J[Phase 2: optional\nLLM gap-fill]
    J --> K[return full_context list]

    K --> L[strategy.is_context_sufficient\nfull_context]
    L -->|True| M[proceed to generation]
    L -->|False| N[return error result]
```

</details>


---

## Adding a New Diagram Type

1. Create `generators/<new_type>.py` with:
   - `GENERATION_GUIDANCE: str`
   - `get_retrieval_calls(repo_id, spec) -> List[tuple]`
   - `is_context_sufficient(chunks) -> Tuple[bool, str]`
   - `is_affected_by_changes(changeset, spec) -> bool`
2. Add a new member to `DiagramType` enum in `state.py`
3. Register in `STRATEGY_REGISTRY` in `generators/__init__.py`
4. Add a Mermaid syntax reference block to `prompts/mermaid.py` under `MERMAID_SYNTAX[<new_value>]`
