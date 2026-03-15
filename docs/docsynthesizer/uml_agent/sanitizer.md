# Sanitizer — Post-Generation Mermaid Fixes

**Source:** `app/agents/DocSynthesizer/UMLDiagramAgent/sanitize.py`

---

## Purpose

The sanitizer is a **deterministic post-processing step** applied to every LLM output — both after generation/validation and after each render-fix LLM call. It corrects the most common Mermaid syntax errors that language models produce, reducing the number of render-check failures that require additional LLM calls.

---

## Public API

```python
from .sanitize import sanitize_mermaid

cleaned: str = sanitize_mermaid(content, diagram_type)
```

| Parameter | Type | Description |
|---|---|---|
| `content` | `str` | Raw LLM output; may include ` ```mermaid ` fences |
| `diagram_type` | `Optional[str]` | `"class"`, `"sequence"`, `"architecture"`, or `None` for auto-detect |

Returns: raw Mermaid source string **without fences**.

---

## Processing Passes

```mermaid
flowchart TD
    A[raw LLM output] --> B[_strip_fences\nremove ```mermaid ... ```]
    B --> C{diagram_type?}
    C -->|class| D[_fix_class_diagram]
    C -->|sequence| E[_fix_sequence_diagram]
    C -->|architecture| F[_fix_architecture_diagram]
    C -->|unknown / None| G[_detect_type\nfrom first line]
    G --> C
    D --> H[_strip_layout_functions\nuniversal]
    E --> H
    F --> H
    H --> I[_collapse_blank_lines\nuniversal]
    I --> J[.strip()]
    J --> K[clean Mermaid string]
```

---

## Pass 1 — Fence Stripping

`_strip_fences(text)` removes the opening ` ```mermaid` and closing ` ``` ` Mermaid code fences using two regex substitutions:

```python
text = re.sub(r'^```mermaid\s*\n?', '', text, count=1)
text = re.sub(r'\n?```\s*$', '', text, count=1)
```

---

## Pass 2 — Type Auto-Detection

`_detect_type(text)` reads the first non-empty line of the stripped content:

| First line prefix | Detected type |
|---|---|
| `classdiagram` | `"class"` |
| `sequencediagram` | `"sequence"` |
| `c4context`, `c4container`, `c4component`, `architecture-beta` | `"architecture"` |
| anything else | `"unknown"` |

---

## Pass 3a — Class Diagram Fixes (`_fix_class_diagram`)

The most complex pass. Iterates lines with namespace depth tracking.

### Fix 1 — Standalone Annotations inside Namespaces

LLMs frequently emit:
```
namespace MyModule {
    <<interface>> Foo
    Foo : +bar()
}
```

The sanitizer converts this to:
```
namespace MyModule {
    class Foo {
        <<Interface>>
        +bar()
    }
}
```

Matching regex: `r'^(\s*)<<(\w+)>>\s+(\w+)\s*$'` — detects `<<annotation>> ClassName` lines inside a namespace block. Absorbs subsequent `ClassName : member` lines into the class body.

### Fix 2 — Relationships inside Namespace Blocks

LLMs emit relationships inside `namespace { }` bodies even though Mermaid requires them to be outside. The sanitizer detects arrow operators inside namespace scope and defers them:

Relationship patterns detected: `<|--`, `<|..`, `--*`, `--o`, `-->`, `..>`, `--`, `..|>`

Deferred lines are appended after all namespace blocks are closed.

### Fix 3 — Standalone `ClassName : +method()` inside Namespaces

Converts:
```
namespace X {
    Foo : +bar()
}
```
To:
```
namespace X {
    class Foo {
        +bar()
    }
}
```

### Fix 4 — Namespace Identifier Sanitization

`_sanitize_namespace_identifier(name)` replaces dots and hyphens in namespace names with underscores, since Mermaid requires identifiers to be `[a-zA-Z0-9_]` only.

Example: `namespace app.models` → `namespace app_models`

---

## Pass 3b — Sequence Diagram Fixes (`_fix_sequence_diagram`)

Removes any `` ```mermaid `` or `` ``` `` fence lines that may have survived inside the sequence body (defensive pass).

---

## Pass 3c — Architecture Diagram Fixes (`_fix_architecture_diagram`)

Calls `_strip_layout_functions` immediately (PlantUML layout directives are common in architecture LLM output).

Then flattens nested `Container_Boundary` inside `System_Boundary` — Mermaid C4 only supports one nesting level. The flattening moves the inner boundary's contents up one level.

---

## Universal Pass — Layout Function Stripping (`_strip_layout_functions`)

Removes PlantUML-only directives using a regex:

```python
r'^\s*(LAYOUT_WITH_LEGEND|LAYOUT_TOP_DOWN|LAYOUT_LEFT_RIGHT|LAYOUT_LANDSCAPE|LAYOUT_AS_SKETCH|SHOW_PERSON_OUTLINE|UpdateElementStyle|UpdateRelStyle|UpdateLayoutConfig)\s*\(.*?\)\s*$'
```

Applied to all diagram types since the LLM sometimes emits these directives outside of architecture diagrams.

---

## Universal Pass — Blank Line Collapse (`_collapse_blank_lines`)

Collapses three or more consecutive blank lines into two, preventing excessively sparse Mermaid output.

---

## Integration in the Pipeline

```
                        ┌─────────────────────────────────────────┐
                        │          _generate_single_diagram        │
                        │                                         │
    generation LLM ──→ diagram_content                          │
                        │       ↓                                 │
    validation LLM ──→ diagram_content (if ≥ 20 chars)          │
                        │       ↓                                 │
                        │  sanitize_mermaid()  ←── Pass 4        │
                        │       ↓                                 │
                        │  check_mermaid_syntax()                 │
                        │       ↓ on FAIL                         │
    render-fix LLM ──→ fixed                                    │
                        │  sanitize_mermaid()  ←── re-sanitize   │
                        │       ↓                                 │
                        │  check_mermaid_syntax() (retry)         │
                        └─────────────────────────────────────────┘
```
