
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

**Comments:** `%% This is a comment`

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

