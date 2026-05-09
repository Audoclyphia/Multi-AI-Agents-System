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

**CRITICAL ACCURACY RULES: Limit the diagram to 10-12 high-level bounded contexts. Only map explicitly provided core data flows. Do NOT fabricate missing services. Enforce strict Top-to-Bottom processing to minimize crossing edges.**

You may use **either** the C4 model syntax or the `architecture-beta` syntax,
whichever best fits the requested scope.

### Option A: C4 Diagrams — CRITICAL element-to-diagram-type mapping

Each C4 diagram type only supports a specific set of elements.  Mixing
elements from the wrong level causes a hard mmdc crash.  Follow this table
exactly:

| Diagram type | Allowed boundary | Allowed elements |
|---|---|---|
| `C4Context` | `System_Boundary` ONLY | `Person`, `System`, `System_Ext` |
| `C4Container` | `System_Boundary`, `Container_Boundary` | `Person`, `System_Ext`, `Container`, `ContainerDb`, `ContainerQueue` |
| `C4Component` | `Container_Boundary` | `Person`, `System_Ext`, `Container`, `Component` |

**Rule: if you need `Container`, `ContainerDb`, `Container_Boundary`, or
`Component` elements, you MUST use `C4Container` (or `C4Component`) as the
diagram type — NEVER `C4Context`.**

**`C4Context` example (system-level overview — NO containers):**
```
C4Context
    title System Overview
    Person(user, "User", "Description")
    System(sysA, "System A", "Description")
    System_Ext(extB, "External B", "Description")
    System_Boundary(boundary1, "Boundary") {
        System(internal, "Internal", "Description")
    }
    Rel(user, sysA, "Uses")
```

**`C4Container` example (container-level — USE THIS for showing subsystems):**
```
C4Container
    title Container View
    Person(user, "User", "Description")
    System_Boundary(sys, "My System") {
        Container(web, "Web App", "Java", "Handles requests")
        ContainerDb(db, "Database", "PostgreSQL", "Stores data")
    }
    System_Ext(ext, "External", "Third-party service")
    Rel(user, web, "Uses", "HTTPS")
    Rel(web, db, "Reads/Writes", "JDBC")
```

**Relationships:**
`Rel(from, to, "Label", "Technology/Protocol")`
Directional: `Rel_R`, `Rel_L`, `Rel_U`, `Rel_D`

**Boundary nesting:** You can nest `System_Boundary` inside `System_Boundary`
to create peer groups (useful for forcing sibling containers onto the same
horizontal row — see Visual Layout Tips). Do NOT nest `Container_Boundary`
inside `System_Boundary` or vice-versa.

**Layout directives are NOT supported in Mermaid C4:**
Do NOT use `LAYOUT_TOP_DOWN()`, `LAYOUT_LEFT_RIGHT()`, or
`LAYOUT_WITH_LEGEND()` — these are PlantUML-only and will crash the renderer.

---

### Option B: Architecture Beta (`architecture-beta`)

**Declaration:** `architecture-beta`

**CRITICAL — `title` is NOT supported in `architecture-beta`.**
Do NOT add a `title` line.  Use a `%%` comment if you need a caption.
- WRONG: `architecture-beta\n    title My Architecture`
- RIGHT:  `architecture-beta\n    %% My Architecture`

**Elements:**
- `service <id>(<icon>)[Label text]`  -- default icons: `database`, `disk`, `cloud`, `server`, `internet`.
- **EXPERT TIP:** You can use 200,000+ icons from Iconify using `pack:icon` (e.g. `logos:python`, `mdi:docker`, `logos:aws-lambda`).
- `group <id>[Label text]`  (groups have NO icon).
- `junction <id>` (4-way edge connector).
- `service svc in grp` (nesting).

**CRITICAL label syntax:**
- Labels use `[Unquoted text]` — do NOT put quotes inside the brackets.
- WRONG: `service api(server)["API Gateway"]`
- RIGHT: `service api(server)[API Gateway]`
- WRONG: `group app_tier["Application Tier"]`
- RIGHT: `group app_tier[Application Tier]`
- **Label character restriction — NO special characters in labels.**
  Labels must contain ONLY letters, digits, spaces, hyphens, and underscores.
  The `/` character is **confirmed** to cause a Mermaid lexer crash
  (`unexpected character` parse error).  Also forbidden: `(`, `)`, `<`, `>`,
  `"`, `\`, `:`.
- WRONG: `service gw(server)[API / Auth]`   (slash breaks the lexer)
- RIGHT:  `service gw(server)[API Auth]`
- WRONG: `service c(internet)[Web Browser / Mobile]`
- RIGHT:  `service c(internet)[Web Browser Mobile]`

**Connections:**
- `element1:SIDE <arrow> SIDE:element2`
- Sides: `L` (left), `R` (right), `T` (top), `B` (bottom).
- Arrows: `--` (line), `-->` (arrow), `<--` (reverse), `<-->` (bidirectional).
- **Group-level edges:** To connect to/from a group boundary, use `service_id{group}`.
- RIGHT: `svc1{group}:R --> L:svc2` (edge starts at group boundary of svc1).
- **Edge labels are NOT supported.** Do NOT append `["label"]` after a connection.
- WRONG: `webapp:R --> L:api ["HTTP/JSON"]`
- RIGHT: `webapp:R --> L:api`

**Comments:** `%% comment text`

### Visual Layout Tips

**PREFER `architecture-beta` over C4 for any system with multiple peer
subsystems.**  `architecture-beta` provides explicit side-based routing
(`svc:R --> L:svc2`) which gives deterministic, grid-like layouts with
zero crossing lines.  C4Container's auto-router frequently produces
crossing diagonal lines when there are more than ~6 containers.

---

**`architecture-beta` canonical 3-tier grid pattern:**

Organise all services into exactly 3 `group` layers.  Use **`B`/`T` sides**
for inter-tier (vertical) connections and **`R`/`L` sides** for intra-tier
(horizontal) peer connections.

**CRITICAL GROUP SYNTAX:** `architecture-beta` does NOT support the `end` keyword for groups! Do NOT use `group ... end` blocks! Just declare `group <id>[Label]` on a single line, and then use `in <id>` when declaring services.

Example:
```
architecture-beta
    group user_tier[User Tier]
    service client(internet)[Browser Mobile] in user_tier

    group app_tier[Application Tier]
    service api(server)[API Gateway] in app_tier
    service auth(server)[Auth Service] in app_tier
    service biz(server)[Business Logic] in app_tier

    group data_tier[Data Tier]
    service db(database)[PostgreSQL] in data_tier
    service cache(disk)[Redis Cache] in data_tier

    %% Inter-tier: always B (source bottom) --> T (target top)
    client:B --> T:api
    api:B --> T:biz
    biz:B --> T:db

    %% Intra-tier peers: R --> L (left-to-right within same group)
    api:R --> L:auth
    biz:R --> L:cache
```

Result: `client` at top → `api`, `auth`, `biz` side-by-side in a row →
`db`, `cache` at the bottom.  No crossing lines.

---

**C4Container — forced horizontal rows via nested `System_Boundary`:**

NEVER place 4+ sibling `System_Boundary` blocks at the same level — they
stack into a tall vertical column.  Instead, wrap peer containers inside ONE
inner boundary group to force them onto the same horizontal row:

```
C4Container
    title System Architecture
    Person(user, "User", "End user")
    System_Boundary(sys, "My System") {
        Container(gateway, "Gateway", "Spring Boot", "Routing")
        System_Boundary(services_row, "Core Services") {
            Container(authSvc,  "Auth",    "Java", "Authentication")
            Container(bizSvc,   "Business","Java", "Core Logic")
            Container(notifSvc, "Notify",  "Java", "Alerts")
        }
        ContainerDb(db, "Database", "PostgreSQL", "Persistence")
    }
    System_Ext(ext, "External API", "Third-party payments")

    Rel_D(user, gateway, "Uses", "HTTPS")
    Rel_D(gateway, authSvc, "Delegates auth", "HTTP")
    Rel_R(gateway, bizSvc, "Forwards request", "HTTP")
    Rel_D(bizSvc, db, "Reads/Writes", "JDBC")
    Rel_R(bizSvc, ext, "Calls", "REST")
    Rel_D(bizSvc, notifSvc, "Triggers alerts", "HTTP")
```

This renders: `gateway` (row 1) → [`authSvc`, `bizSvc`, `notifSvc`]
side-by-side (row 2) → `db` (row 3).

---

**MANDATORY — NEVER use plain `Rel()`:** Plain `Rel()` lets the layout
engine choose placement freely, which produces crossing diagonal lines with
≥ 4 containers.  ALWAYS use a directional variant:
- `Rel_D(from, to, ...)` — downward (tier N → tier N+1 below)
- `Rel_U(from, to, ...)` — upward (reply paths, data tier → logic tier)
- `Rel_R(from, to, ...)` — rightward peer connection
- `Rel_L(from, to, ...)` — leftward peer connection

**Max sibling groups:** Never place more than 3 `System_Boundary` blocks at
the same nesting level.  If you have 5+ subsystems, merge the most closely
related ones (e.g. Activations + Loss + Optimizers → "ML Components") or
switch to `architecture-beta` groups.

**Element description budget — 2 to 4 words max:** Long descriptions widen
nodes and push neighbours apart.  Write `"Routing"` not `"Handles all
incoming HTTP requests and routes them to the appropriate backend service"`.

**`Rel` label budget — 1 to 3 words max:** Move protocol/technology info
into the element description field, not the relationship label.
"""


# =====================================================================
# Public mapping -- keyed by the DiagramType enum values
# =====================================================================

MERMAID_SYNTAX: Dict[str, str] = {
    "class":        _CLASS_DIAGRAM_SYNTAX,
    "sequence":     _SEQUENCE_DIAGRAM_SYNTAX,
    "architecture": _ARCHITECTURE_DIAGRAM_SYNTAX,
}
