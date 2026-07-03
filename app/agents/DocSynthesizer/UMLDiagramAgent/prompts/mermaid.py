"""Mermaid syntax reference -- per diagram-type snippets.

Only the diagram types supported by the UML Diagram Agent are included.
Each entry is a concise but complete syntax reference that gets injected
into the system prompt so the LLM can produce syntactically valid Mermaid.

Sourced from the official Mermaid.js documentation and trimmed to the
subset this agent actually generates.
"""

from __future__ import annotations

from typing import Dict


# =====================================================================
# Per-type syntax references  (extracted from official Mermaid docs)
# =====================================================================

_CLASS_DIAGRAM_SYNTAX = r"""\
## Mermaid Syntax Reference -- Class Diagrams

**Declaration:** `classDiagram`
- Optional direction: `direction LR` or `direction TB` (default `TB`).

**Class definition:**
```
class ClassName {
    <<Annotation>>
    <visibility>attributeName: Type
    <visibility>methodName(param: Type): ReturnType
}
```
- Visibility: `+` public, `-` private, `#` protected, `~` package/internal.
- Static: suffix with `$`  (e.g. `staticMethod()$`).
- Abstract: suffix with `*`  (e.g. `abstractMethod()*`).
- Generics: `ClassName~T~`, `List~String~`, `Map~K,V~`.
- Annotations: `<<Interface>>`, `<<Enumeration>>`, `<<Abstract>>`, `<<Service>>`, etc.

**Relationships (arrow direction: left <- right):**
| Syntax | Meaning |
|--------|---------|
| `A <\|-- B` | B inherits from A |
| `A <\|.. B` | B implements/realizes A (dashed) |
| `A --* B` | A composes B (filled diamond) |
| `A --o B` | A aggregates B (empty diamond) |
| `A --> B` | A associates with B (arrow) |
| `A -- B` | undirected association |
| `A ..> B` | A depends on B (dashed arrow) |
| `bar ()-- foo` | Lollipop interface: foo provides bar |
| `foo --() bar` | Lollipop interface: foo requires bar |

**Labels & cardinality:**
`ClassA "1" -- "0..*" ClassB : association label`

**Styling:**
- `classDef className fill:#hex,stroke:#hex,...`
- `nodeId:::className`

**Interaction:** `click ClassName href "URL" "Tooltip"`

**Namespaces (grouping — ONE level only):**
```
namespace ModuleName {
    class ClassA {
        <<Interface>>
        +methodA(): void
    }
    class ClassB {
        +methodB(): void
    }
}
```

### CRITICAL Namespace Rules (common mistakes to avoid)

1. **Annotations (`<<Interface>>`, `<<Abstract>>`, etc.) MUST be placed
   INSIDE a `class ClassName { }` body**, never as standalone lines.
   WRONG: `namespace X { <<interface>> Foo }`
   RIGHT: `namespace X { class Foo { <<Interface>> } }`

2. **Relationships (`<|--`, `-->`, `..>` etc.) MUST be placed OUTSIDE
   all namespace blocks.**  Mermaid's parser rejects edges inside a
   `namespace { }` body.
   WRONG: `namespace X { A <|-- B }`
   RIGHT: `namespace X { class A {} class B {} }` then `A <|-- B`

3. **Attribute syntax inside namespaces** must use the `class Name { ... }`
   block form.  The standalone `ClassName : +method()` form does NOT work
   inside namespaces.
   WRONG: `namespace X { Foo : +bar() }`
   RIGHT: `namespace X { class Foo { +bar() } }`

4. **No nested namespaces.** Mermaid only supports ONE level of namespace
   nesting inside `classDiagram`.  Never place a `namespace` block inside
   another `namespace` block.
   WRONG: `namespace outer { namespace inner { class Foo {} } }`
   RIGHT: `namespace inner { class Foo {} }` (flat list of namespaces)

5. **Class names in relationships are ALWAYS plain (unqualified).**
   Mermaid has no `namespace::ClassName` syntax.  Namespaces are purely
   visual; they do NOT change how class names are written in edges.
   WRONG: `activations::Linear ..|> activations::ActivationFunction`
   RIGHT: `Linear ..|> ActivationFunction`
   If two modules each define a class with the same short name,
   disambiguate by giving them distinct class names inside their
   respective namespace blocks (e.g. `class ActivationsLinear`).

6. **One relationship per line — never mix two arrow operators.**
   WRONG: `A --> B : "1" *-- "0..*" label`
   RIGHT: `A "1" *-- "0..*" B : label`

**Comments:** `%% comment text`

### Visual Layout Tips

- **Direction — DEFAULT `direction TB`:** `direction TB` renders inheritance
  top-to-bottom and places sibling nodes (e.g. 4 implementations of one
  interface) **side-by-side in a horizontal row**.  This is the correct
  default for almost every class diagram and prevents the diagram from
  becoming an unreadably tall vertical stack.

- **When to use `direction LR`:** ONLY when the diagram has a very deep,
  narrow inheritance chain (5+ levels, ≤ 2 siblings per level) AND no wide
  sibling groups.  `direction LR` renders relationships left-to-right, which
  compacts deep chains horizontally but stacks all sibling classes into a
  single tall vertical column — the worst choice whenever many peers exist.

- **Limit diagram size — ≤ 5 namespaces, ≤ 5 classes per namespace:**
  A diagram with 7+ large namespaces will be unreadably wide or tall
  regardless of direction.  Merge trivial helpers into their primary-user
  namespace; omit private implementation details.

- **Inheritance vs associations:** Place interface/abstract classes at the
  "source" end of the flow (top for TB, left for LR).  Keep association
  arrows (`-->`, `..>`) pointing toward their targets without crossing
  inheritance lines.  If arrows cross, adjust your layout direction or
  flip a non-critical association to undirected `--`.

- **Avoid circular webs:** If two classes associate in both directions, show
  only the dominant direction or use single undirected `A -- B` to avoid a
  closed loop.

- **Short labels:** Keep relationship labels to 1–3 words; long labels push
  nodes far apart and cause the layout to balloon.
"""

_SEQUENCE_DIAGRAM_SYNTAX = r"""\
## Mermaid Syntax Reference -- Sequence Diagrams

**CRITICAL READABILITY RULES: Limit the diagram to a maximum of 5-7 core participants. Group minor background utilities into a single generalized participant. Do NOT model trivial function calls (getters/setters). Restrict message labels to under 5 words to prevent visual clutter.**

**Declaration:** `sequenceDiagram`

**Participants:**
- `participant Alias as "Descriptive Name"`
- `actor Alias as "Actor Name"`
- Implicit definition: participants appear automatically if used in messages.

**Messages:**
| Syntax | Meaning |
|--------|---------|
| `A->>B: text` | synchronous call (solid line, solid arrow) |
| `B-->>A: text` | reply / return (dotted line, solid arrow) |
| `A->>+B: text` | call that activates B |
| `B-->>-A: text` | reply that deactivates B |
| `A-xB: text` | lost message (cross) |
| `A-)B: text` | async message (open arrow) |

**Activations:** `activate P` / `deactivate P`, or shorthand `+`/`-` on arrows.

**Control flow blocks:**
```
loop Condition
    A->>B: msg
end

alt Condition
    A->>B: msg
else Other
    A->>C: msg
end

opt Optional
    A->>B: msg
end

par Thread 1
    A->>B: msg
and Thread 2
    A->>C: msg
end

critical Atomic Operation
    A->>B: call
option Timeout
    A->>A: log error
end
```
Blocks can be nested.

**Lifecycle:**
- `create participant Alias` (before a message to it)
- `destroy Alias` (after a message that kills it)

**Notes:**
- `note left of P: text`
- `note right of P: text`
- `note over P1,P2: spanning note`

**CRITICAL — Semicolons in label text:**
Mermaid treats `;` as a line/statement separator.  A bare `;` inside any
message label or note text WILL break parsing.
- WRONG: `note over P: step one; step two`
- RIGHT:  `note over P: step one#59; step two`
Always write `#59;` instead of `;` in any text that appears after `:`.

**CRITICAL — `opt` blocks have no `else` branches:**
`opt` is a unary block. You can NOT write `opt ... else ... end`. To model conditional branches, you MUST use `alt` and `else` instead (e.g. `alt Condition ... else Other ... end`).

**Numbering:** `autonumber` (place at top to number messages).

**Actor grouping:**
When there are many participants, use `box` to cluster related actors and reduce visual width:
```
box "Backend Services"
    participant ServiceA
    participant ServiceB
end
box "Client"
    actor User
end
```

**Comments:** `%% comment text`
"""

_ARCHITECTURE_DIAGRAM_SYNTAX = r"""\
## Mermaid Syntax Reference -- Architecture Diagrams

**CRITICAL RULE: USE STANDARD FLOWCHART SYNTAX.**
Do NOT use `architecture-beta`, `C4Container`, or `C4Context`. They are brittle. You MUST use standard `flowchart` syntax.

**Declaration:** `flowchart TB` (Top to Bottom) or `flowchart LR` (Left to Right)

**Nodes and Shapes:**
| Syntax | Shape | Usage |
|--------|-------|-------|
| `id1[Name]` | Rectangle | Standard components, services, classes |
| `id2[(Database)]` | Cylinder | Databases, storage, caches |
| `id3([User])` | Pill/Stadium | Users, external actors, external APIs |
| `id4{{Gateway}}` | Hexagon | API Gateways, message queues, brokers |

**Subgraphs (Boundaries):**
To group elements into boundaries, tiers, or modules:
```
subgraph Tier_ID [Display Name]
    node1[Node 1]
    node2[(Database)]
end
```
*CRITICAL: Subgraph IDs must be single words without spaces (e.g., `Data_Tier`). You can provide a display name in brackets.*
*CRITICAL: Do NOT use quotes around subgraph names.*

**Edges (Connections):**
- Solid link: `A --> B`
- Dotted link: `A -.-> B`
- Bidirectional: `A <--> B`
- With label: `A -->|Protocol/Action| B` or `A -.->|Async Event| B`

**Comments:**
- `%% This is a comment`
- *CRITICAL: Comments MUST be on their own line starting with `%%` (do NOT write inline comments like `node[Label] %% comment`).*
- *CRITICAL: '#' inside flowchart comments breaks the parser. Replace '#' with 'number' or strip it.*

**Example:**
```mermaid
flowchart TB
    user([End User]) -->|HTTPS| gateway{{API Gateway}}
    
    subgraph Backend_Services [Backend Services]
        gateway --> auth[Auth Service]
        gateway --> logic[Core Logic]
    end
    
    subgraph Storage_Tier [Storage Tier]
        auth --> session[(Redis)]
        logic --> db[(PostgreSQL)]
    end
```
"""


# =====================================================================
# Public mapping -- keyed by the DiagramType enum values
# =====================================================================

MERMAID_SYNTAX: Dict[str, str] = {
    "class":        _CLASS_DIAGRAM_SYNTAX,
    "sequence":     _SEQUENCE_DIAGRAM_SYNTAX,
    "architecture": _ARCHITECTURE_DIAGRAM_SYNTAX,
}
