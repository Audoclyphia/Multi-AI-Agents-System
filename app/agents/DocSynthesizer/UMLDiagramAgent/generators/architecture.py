"""Architecture-diagram strategy — retrieval, guidance, and context checks.

Bundles everything the shared pipeline needs to know about architecture
diagrams so adding a new diagram type is a single-file operation.
"""
from __future__ import annotations

import json
from typing import Dict, List, Set, Tuple

from app.infrastructure.knowledge_graph import queries as kg_queries
from ..state import DiagramSpec, KGChangeSet
from ...state import ContextChunk


# ── Generation guidance (injected into the system prompt) ─────────────

GENERATION_GUIDANCE: str = (
    "## Generation Guidance — Architecture Diagram\n\n"
    "### CRITICAL: Detect Monolithic vs Microservices Architecture\n\n"
    "**BEFORE generating the diagram, analyze the repository context to determine "
    "the deployment architecture:**\n\n"
    "**Monolithic Application Indicators:**\n"
    "- Single entry point (e.g., `LmsApplication.java`, `main.py`, `app.js`)\n"
    "- MVC/layered package structure: `controller/`, `service/`, `repository/`, `model/`\n"
    "- Spring Boot, Django, Rails, Express.js with standard layered architecture\n"
    "- All code in one repository with no deployment/infrastructure files\n"
    "- Service classes are **business logic layers**, NOT separate deployed services\n\n"
    "**Microservices Architecture Indicators:**\n"
    "- Multiple entry points in separate directories (e.g., `auth-service/`, `user-service/`)\n"
    "- Docker Compose, Kubernetes manifests, or service mesh configs\n"
    "- Inter-service communication (REST APIs, message queues between services)\n"
    "- Separate databases per service\n"
    "- Infrastructure-as-code files (Terraform, CloudFormation)\n\n"
    "### For MONOLITHIC Applications (Spring Boot, Django, Rails, etc.)\n\n"
    "**CRITICAL: DO NOT create separate service boxes for each business logic class.**\n"
    "**CRITICAL: DO NOT show AuthenticationService, CourseService, UserService as separate boxes.**\n"
    "**CRITICAL: All service classes belong to ONE \"Service Layer\" component.**\n\n"
    "Instead, show **logical layers** as single grouped components:\n\n"
    "**MANDATORY Structure for Monolithic Apps (EXACTLY 5-6 components):**\n"
    "```\n"
    "architecture-beta\n"
    "    group client[Client Layer]\n"
    "        service browser(internet)[Web Browser]\n"
    "    end\n\n"
    "    group presentation[Presentation Layer]\n"
    "        service controllers(server)[REST Controllers]\n"
    "    end\n\n"
    "    group business[Business Logic Layer]\n"
    "        service services(server)[Service Layer]\n"
    "    end\n\n"
    "    group persistence[Persistence Layer]\n"
    "        service repositories(server)[Repository Layer]\n"
    "    end\n\n"
    "    group data[Data Layer]\n"
    "        service db(database)[Database]\n"
    "    end\n\n"
    "    %% Lateral constraints %%\n"
    "    %% (none needed - single component per tier)\n\n"
    "    %% Vertical flow %%\n"
    "    browser:B --> T:controllers\n"
    "    controllers:B --> T:services\n"
    "    services:B --> T:repositories\n"
    "    repositories:B --> T:db\n"
    "```\n\n"
    "**WRONG Examples (DO NOT DO THIS):**\n"
    "```\n"
    "❌ WRONG: Multiple service boxes\n"
    "    group business[Business Logic Layer]\n"
    "        service auth_service(server)[Authentication Service]\n"
    "        service course_service(server)[Course Service]\n"
    "        service user_service(server)[User Service]\n"
    "    end\n\n"
    "✅ CORRECT: Single service layer\n"
    "    group business[Business Logic Layer]\n"
    "        service services(server)[Service Layer]\n"
    "    end\n"
    "```\n\n"
    "**For Spring Boot specifically:**\n"
    "- `controller/` package → ONE \"REST Controllers\" component (NOT separate controllers)\n"
    "- `service/` package → ONE \"Service Layer\" component (NOT AuthService, CourseService, etc.)\n"
    "- `repository/` package → ONE \"Repository Layer\" component (NOT separate repos)\n"
    "- `model/` package → part of Service Layer (domain logic)\n"
    "- `config/` package → part of Controllers (security, filters)\n\n"
    "**Optional additions for monoliths (MAX 2 extra components):**\n"
    "- Add \"Security Filter\" component if JWT/auth config exists\n"
    "- Add \"Email Service\" as external system if email integration exists\n"
    "- ABSOLUTE MAXIMUM: 7 components total for monolithic apps\n"
    "- If you have 8+ components, you are doing it WRONG - collapse to layers\n\n"
    "### For MICROSERVICES Architectures\n\n"
    "Only use this pattern when you find CLEAR EVIDENCE of separate deployed services:\n\n"
    "Extract the following from the repository context:\n"
    "- **High-level components**: services, databases, message queues, "
    "external systems, user-facing apps.\n"
    "- **Technology stack**: languages, frameworks, protocols.\n"
    "- **Boundaries**: logical groupings (e.g. frontend / backend / data layer).\n"
    "- **Data flows**: which component talks to which and via what protocol.\n\n"
    "### Preferred diagram format — `architecture-beta` vs C4\n\n"
    # "**PREFER `architecture-beta` for most repositories.**\n\n"
    "Use `architecture-beta` when the system has:\n"
    "- 3 or more peer services / subsystems.\n"
    "- A need for a clean multi-row grid (user tier → service tier → data tier).\n"
    "- Side-by-side components that should not stack into a vertical column.\n\n"
    "`architecture-beta` explicit side routing (`svc1:R --> L:svc2`) prevents "
    "ALL crossing lines.  Use it as the default choice.\n\n"
    "Use `C4Container` when:\n"
    "- The project specifically targets a C4 model deliverable.\n"
    "- There are formal `Person()` actors that must be shown.\n"
    "- There are fewer than ~8 containers total.\n"
    "Use `C4Context` ONLY for a system-level black-box overview with NO "
    "internal containers visible.\n\n"
    "### MANDATORY: 3-tier layout — apply to EVERY architecture diagram\n\n"
    "Regardless of format, ALWAYS organise elements into exactly **3–4 "
    "horizontal tiers** from top to bottom:\n"
    "1. **User / Client tier** — `Person`, `actor`, browser, mobile app.\n"
    "2. **Entry-point tier** — API Gateway, web server, load balancer, "
    "message broker entry.\n"
    "3. **Business-logic tier** — application services, workers, processors.  "
    "Peer services in this tier MUST appear side-by-side, NOT stacked.\n"
    "4. **Data tier** — databases, caches, queues, file stores.\n\n"
    "For `architecture-beta`: group each tier in its own `group` block.  Use "
    "`B`/`T` sides between tiers and `R`/`L` sides between peers in the same "
    "tier to force them to sit side-by-side without overlapping:\n"
    "```\n"
    "architecture-beta\n"
    "    group user_tier[User Tier]\n"
    "        service client(internet)[Browser]\n"
    "        service mobile(internet)[Mobile App]\n"
    "    end\n"
    "    group app_tier[Application Tier]\n"
    "        service api(server)[API Gateway]\n"
    "        service svcA(server)[Service A]\n"
    "        service svcB(server)[Service B]\n"
    "    end\n"
    "    group data_tier[Data Tier]\n"
    "        service db(database)[Database]\n"
    "    end\n\n"
    "    %% Lateral constraints inside tiers (prevents node overlapping) %%\n"
    "    client:R -- L:mobile\n"
    "    svcA:R -- L:svcB\n\n"
    "    %% Vertical data flows %%\n"
    "    client:B --> T:api\n"
    "    mobile:B --> T:api\n"
    "    api:B --> T:svcA\n"
    "    api:B --> T:svcB\n"
    "    svcA:B --> T:db\n"
    "    svcB:B --> T:db\n"
    "```\n\n"
    "For `C4Container`: wrap peer sibling containers inside ONE inner "
    "`System_Boundary` to force a horizontal row.  NEVER place 4+ sibling "
    "`System_Boundary` blocks at the same nesting level — they stack vertically.  "
    "Example structure:\n"
    "```\n"
    "System_Boundary(sys, \"My System\") {\n"
    "    Container(gateway, \"Gateway\", \"Java\", \"Routing\")\n"
    "    System_Boundary(services_row, \"Services\") {\n"
    "        Container(svcA, \"Service A\", \"Java\", \"Auth\")\n"
    "        Container(svcB, \"Service B\", \"Java\", \"Logic\")\n"
    "    }\n"
    "    ContainerDb(db, \"Database\", \"PostgreSQL\", \"Storage\")\n"
    "}\n"
    "```\n\n"
    "### Choosing the right C4 diagram type — READ THIS CAREFULLY\n\n"
    "**Most repositories need `C4Container`, NOT `C4Context`.**\n\n"
    "- Use `C4Context` ONLY when the diagram shows the system as a single black\n"
    "  box among external actors/systems, with NO internal containers visible.\n"
    "  `C4Context` only supports `Person`, `System`, `System_Ext`, and\n"
    "  `System_Boundary`.  It does NOT support `Container`, `ContainerDb`,\n"
    "  or `Container_Boundary` — using them in `C4Context` crashes the renderer.\n"
    "- Use `C4Container` when showing the internal subsystems (modules, layers,\n"
    "  services) of the repository grouped inside a `System_Boundary`.\n"
    "- Use `architecture-beta` for infrastructure / service-mesh views.\n\n"
    "**Decision rule**: if your diagram will contain `Container`, `ContainerDb`,\n"
    "`Container_Boundary`, or `Component` elements, declare `C4Container`.\n\n"
    "### MANDATORY: NEVER use plain `Rel()` in C4 diagrams\n\n"
    "Plain `Rel()` lets the layout engine place containers freely, which "
    "ALWAYS produces crossing diagonal lines with ≥ 4 containers.  "
    "EVERY relationship MUST use a directional variant:\n"
    "- `Rel_D(from, to, label, protocol)` — downward flow "
    "(current tier → tier below).\n"
    "- `Rel_R(from, to, label, protocol)` — rightward peer connection "
    "(same tier, left → right).\n"
    "- `Rel_L(from, to, label, protocol)` — leftward peer connection "
    "(same tier, right → left).\n"
    "- `Rel_U(from, to, label, protocol)` — upward reply "
    "(data tier → logic tier, use sparingly).\n"
    "Plain `Rel()` is FORBIDDEN.\n\n"
    "### Grouping level\n\n"
    "Operate at **module / subsystem level**, NOT at individual-class level:\n"
    "- One `Container` (or `service`) should represent a cohesive group of classes "
    "with a shared responsibility (e.g. 'Neural Network Core', 'Data Pipeline').\n"
    "- Never create one container per class — that belongs in a class diagram.\n"
    "- Target ≤ 12 containers total; merge closely related classes into a single "
    "named group.\n"
    "- Name containers after the subsystem (e.g. `Optimizer`, `LossFunction`), "
    "not after individual class names.\n"
    "- For `architecture-beta`, ALWAYS use lateral constraints (`A:R -- L:B`) between "
    "all peer services in the same group to absolutely prevent them from stacking "
    "on top of one another and overlapping text.\n\n"
    "### CRITICAL syntax rules\n\n"
    "- Do NOT use `LAYOUT_WITH_LEGEND()`, `LAYOUT_TOP_DOWN()`, or "
    "`LAYOUT_LEFT_RIGHT()` — these are PlantUML-only and will cause parse errors "
    "in Mermaid.\n"
    "- Do NOT nest `Container_Boundary` inside `System_Boundary`.  Mermaid C4 "
    "supports only one level of boundary nesting.\n"
    "- When using `architecture-beta`, icons must be one of: `database`, "
    "`disk`, `cloud`, `server`, `internet`.\n\n"
    "Presentation rules:\n"
    "- Keep the diagram at ≤ 15 elements; merge minor services into groups.\n"
    "- Label every relationship with the protocol or data flowing through it "
    "(1–3 words max).\n"
    "- Use `System_Ext` / external groups for third-party dependencies.\n"
    "- Element descriptions: 2–4 words max.  Do NOT write full sentences.\n"
)


# ── Retrieval calls ──────────────────────────────────────────────────

# Scope keywords that describe a *view type* rather than a named subsystem;
# no targeted KG query is possible for these.
_ARCH_VIEW_KEYWORDS: set = {
    "whole repository", "whole repo", "all", "",
    "deployment view", "logical view", "container view", "context view",
    "c4 context", "c4 container", "c4context", "c4container",
    "deployment", "logical", "container", "context",
}


def get_retrieval_calls(repo_id: str, spec: DiagramSpec) -> List[tuple]:
    """Return targeted tool calls for architecture diagram context.

    Fetches high-level components ranked by connectivity (degree) plus
    per-file summaries for module/package grouping.

    When the diagram scope names a specific subsystem rather than a
    conceptual view type (e.g. \"messaging layer\"), also fetches a
    fuzzy-matched component set for that subsystem.
    """
    scope = spec.get("scope", "")
    calls = [
        ("architecture_components", "get_architecture_components", {
            "repo_id": repo_id,
            "limit": 30,
        }),
        ("module_hierarchy", "cypher_query", {
            "query": kg_queries.module_hierarchy(),
            "params": json.dumps({"repo_id": repo_id}),
        }),
        ("file_summaries", "cypher_query", {
            "query": kg_queries.file_summaries(),
            "params": json.dumps({"repo_id": repo_id}),
        }),
    ]
    if scope and scope.lower() not in _ARCH_VIEW_KEYWORDS:
        # Scope looks like a named subsystem — add a scope-targeted query.
        calls.append(
            ("scoped_components", "cypher_query", {
                "query": kg_queries.scoped_architecture_components(),
                "params": json.dumps({"repo_id": repo_id, "scope_path": scope, "limit": 20}),
            }),
        )
    return calls


# ── Context sufficiency check ────────────────────────────────────────

# Keywords expected inside context chunk *data* for an architecture diagram.
_REQUIRED_KEYWORDS = ("module", "component", "service", "file", "package")


def is_context_sufficient(
    context_chunks: List[ContextChunk],
) -> Tuple[bool, str]:
    """Check whether the collected context is sufficient for an architecture diagram.

    Looks for at least one chunk whose data mentions modules, components,
    services, or file structures — the minimum data needed to draw an
    architecture overview.

    Returns
    -------
    (sufficient, reason)
        *sufficient* is ``True`` when the context passes the check.
        *reason* explains what is missing when it doesn't.
    """
    for chunk in context_chunks:
        data = str(chunk.get("data", "")).lower()
        if any(kw in data for kw in _REQUIRED_KEYWORDS):
            return True, ""
    return (
        False,
        "No module, component, or file-structure data found in the retrieved "
        "context. The knowledge graph may lack MODULE / FILE nodes for this "
        "repository.",
    )


# ── Change-triage ────────────────────────────────────────────────────

# Architecture diagrams can be affected by changes to any structural node kind.
_ARCH_SENSITIVE_KINDS: Set[str] = {"MODULE", "FILE", "CLASS", "FUNCTION", "METHOD"}


def is_affected_by_changes(changeset: KGChangeSet, spec: DiagramSpec) -> bool:
    """Return True when the changeset may affect this architecture diagram.

    Uses kind-level filtering only.  Architecture scopes describe conceptual
    view types (deployment, logical, C4Container) rather than named KG
    entities, so per-instance scope narrowing is not applied.
    """
    changed_kinds = set(changeset.get("changed_kinds") or [])
    return bool(changed_kinds & _ARCH_SENSITIVE_KINDS)
