# Syntax Checker — Mermaid Render Verification

**Source:** `app/agents/DocSynthesizer/UMLDiagramAgent/checker.py`

---

## Purpose

The checker validates that a generated Mermaid diagram actually renders correctly before the agent returns it. It runs after `sanitize_mermaid()` and drives the **render-fix loop** in `_generate_single_diagram`:

- On success `(True, "")`: the pipeline moves on or exits the retry loop
- On failure `(False, error_text)`: the error message is forwarded to the LLM as a render-fix prompt

---

## Public API

```python
from .checker import check_mermaid_syntax

ok, error_text = check_mermaid_syntax(content, diagram_type="class")
```

| Parameter | Type | Description |
|---|---|---|
| `content` | `str` | Mermaid source (may include fences; stripped internally) |
| `diagram_type` | `Optional[str]` | `"class"`, `"sequence"`, `"architecture"` — used by structural backend |

Returns `(bool, str)`: `(True, "")` means valid or unchecked; `(False, error_text)` means invalid, `error_text` capped at 800 characters.

---

## Backend Priority

![mermaid_a2c9530d](..\..\diagrams\checker/mermaid_a2c9530d.svg)

<details>
<summary>View Mermaid Source</summary>

```mermaid
flowchart TD
    A[check_mermaid_syntax called] --> B{MERMAID_CHECKER\nenv var set?}

    B -->|"mmdc"| C[_check_mmdc]
    B -->|"kroki"| D[_check_kroki]
    B -->|"structural"| E[_check_structural]
    B -->|"none"| F[return True, '']
    B -->|not set| G{mmdc in PATH?}

    G -->|yes| C
    G -->|no| H{KROKI_URL not\ndisabled?}
    H -->|yes| D
    H -->|no| E

    C --> I{result}
    D --> I
    E --> I
    I -->|ok| J[return True, '']
    I -->|fail| K[return False, error_text]
```

</details>


The `MERMAID_CHECKER` environment variable overrides the auto-detection:

| Value | Effect |
|---|---|
| `mmdc` | Force mmdc backend |
| `kroki` | Force Kroki backend |
| `structural` | Force Python structural backend |
| `none` | Disable all checking; always returns `(True, "")` |

---

## Backend 1 — mmdc (Mermaid CLI)

**Ground-truth renderer. Highest accuracy.**

Requires:
- Node.js installed
- `mmdc` available in PATH or at `C:\Program Files\nodejs\mmdc.cmd`

### How it works

1. Writes the Mermaid source to a temp `.mmd` file
2. Runs: `mmdc -i check.mmd -o check.svg`
3. If exit code 0 and `.svg` file created → `(True, "")`
4. If non-zero exit → `(False, stderr[:800])`
5. Timeout after 30 seconds → `(False, "mmdc timed out after 30 s")`
6. Any unexpected exception → `(True, "")` (fail-open, don't block on env issues)

`_find_mmdc()` result is cached in module-level variables after first call.

---

## Backend 2 — Kroki HTTP API

**No local dependencies. Works anywhere with outbound HTTPS.**

Uses Python stdlib `urllib` only (no `requests` required).

**Endpoint:**  
`POST {KROKI_URL}/mermaid/svg`  
Content-Type: `text/plain; charset=utf-8`  
Body: raw Mermaid source

| `KROKI_URL` value | Behavior |
|---|---|
| Not set | Uses `https://kroki.io` |
| Custom URL | Uses that URL as the base |
| `disabled`, `false`, `0`, `off` | Skips Kroki entirely |

### How it works

- HTTP 200 with SVG body → `(True, "")`
- HTTP 4xx → body contains error description → `(False, body[:800])`
- Network error or timeout (10 s) → `(True, "")` (fail-open)

---

## Backend 3 — Structural (Python Regex Heuristics)

**Zero dependencies, zero network. Catches ~80% of actual LLM mistakes.**

A purely syntactic pass that checks for patterns known to cause Mermaid parse failures. Catches structural issues rather than semantic ones.

### Checks performed

All diagram types:
- Unbalanced curly braces `{}` — `open_count ≠ close_count`
- Stripped fences that still contain ` ```mermaid ` or ` ``` ` (leftover fence inside body)

Class diagrams:
- Annotations used outside class body: standalone lines matching `<<\w+>>\s+\w+` inside namespace scope
- Missing `classDiagram` header declaration
- `::` in relationship lines (qualified class names are invalid in Mermaid edges)
- Nested namespace blocks (`namespace` keyword found inside a `namespace { }` body)
- Unknown arrow operators other than: `<|--`, `<|..`, `..|>`, `-->`, `--*`, `--o`, `..>`, `--`, `<--`
- Bare semicolons in class member lines (`;` is a Mermaid line separator)

Sequence diagrams:
- Missing `sequenceDiagram` header declaration
- Bare semicolons in message labels or note text

Architecture diagrams:
- PlantUML `LAYOUT_*()` directives (already stripped by sanitizer, but checked as defence-in-depth)
- `Container_Boundary` nested inside `System_Boundary`

### Error message format

Error messages from the structural backend describe the specific line and rule that triggered, e.g.:
```
Unbalanced braces: 3 open, 2 close
Line 15: nested namespace detected (Mermaid supports only 1 level)
Line 23: '::' in class relationship (use plain class names)
```

---

## Backend 4 — Pass-Through

If `mmdc` is not found AND Kroki is disabled AND none of the structural checks match the diagram type, the checker returns `(True, "")`. This ensures the agent never blocks on checker unavailability.

---

## Integration: Render-Fix Loop

The render-fix loop in `_generate_single_diagram` (in `nodes.py`) uses the checker as follows:

```python
for _fix_attempt in range(_MAX_RENDER_FIX_RETRIES + 1):  # 3 iterations max
    render_ok, render_err = check_mermaid_syntax(diagram_content, dtype_value)

    if render_ok:
        break  # done

    if _fix_attempt >= _MAX_RENDER_FIX_RETRIES:
        # log error, return current content anyway — never discard
        break

    # Ask LLM to fix
    fix_prompt = build_render_fix_prompt(diagram_content, render_err, dtype_value)
    fix_response = await llm.ainvoke([HumanMessage(fix_prompt)])
    diagram_content = sanitize_mermaid(fix_response.content, dtype_value)
    # → loop again for next check
```

The last version of the diagram is always returned even if all fix attempts fail.
