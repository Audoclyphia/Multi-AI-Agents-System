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
    "## Architecture Diagram — Detection\n\n"
    "Before drawing, classify the repository architecture type:\n\n"
    "**Monolithic** (single entry point + MVC packages like controller/, service/, repository/):\n"
    "- Show logical layers only. One component per layer, max 6 components total.\n"
    "- NEVER create one box per service class. All services → one 'Service Layer' box.\n"
    "- Required layers: Client → Controllers → Service Layer → Repository Layer → Database.\n\n"
    "**Microservices** (multiple entry points, docker-compose/k8s, inter-service APIs):\n"
    "- One service node per deployed service. Max 12 nodes total.\n"
    "- Group related services into tier groups.\n\n"
    "**Format choice**:\n"
    "- Use `architecture-beta` when the system has 3+ peer subsystems (preferred).\n"
    "- Use `C4Container` only when formal Person() actors or container boundaries are required.\n"
)

SYNTAX_RULES: str = (
    "## architecture-beta — hard syntax rules (any violation breaks rendering)\n\n"
    "1. NO `title` keyword. Use `%% My Title` comment instead.\n"
    "2. NO `end` keyword. Groups are single-line: `group id[Label]`\n"
    "   Services nest with: `service id(icon)[Label] in group_id`\n"
    "3. Labels are UNQUOTED: `[Label text]` never `[\"Label text\"]`\n"
    "4. Label characters: letters, digits, spaces, hyphens, underscores ONLY.\n"
    "   Forbidden: / ( ) < > \" \\ :\n"
    "5. Icons: database | disk | cloud | server | internet  (or Iconify: logos:python)\n"
    "   Groups have NO icon: `group id[Label]` not `group id(icon)[Label]`\n"
    "6. Connections need explicit sides: `svc1:R --> L:svc2`\n"
    "   NO edge labels: `svc1:R --> L:svc2` not `svc1:R --> L:svc2 [\"HTTP\"]`\n\n"
    "## C4Container — hard syntax rules\n\n"
    "1. NO plain `Rel()`. Always use `Rel_D`, `Rel_R`, `Rel_L`, `Rel_U`.\n"
    "2. NO `LAYOUT_WITH_LEGEND()`, `LAYOUT_TOP_DOWN()`, `LAYOUT_LEFT_RIGHT()`.\n"
    "3. NO `Container_Boundary` nested inside `System_Boundary`.\n"
    "4. Max 3 sibling `System_Boundary` blocks at same nesting level.\n"
)


# Currently not used (might get deleted soon)
DETECTION_GUIDANCE = """
## Architecture type detection
- Single entry point + MVC packages (controller/service/repository) → MONOLITHIC
- Multiple entry points + docker-compose/k8s + inter-service comms → MICROSERVICES
- Monolithic: use architecture-beta with exactly 5 components (one per layer)
- Microservices: use architecture-beta with one service node per deployed service
"""

# (Might get deleted soon too) Injected only in the render prompt, not system prompt
# SYNTAX_RULES = """
# ## architecture-beta hard rules (violations break rendering):
# - No `title` keyword. No `end` keyword. Use `service x in group_id` not block groups.
# - Labels: unquoted only → [Label text] not ["Label text"]
# - Icons: database | disk | cloud | server | internet  (nothing else)
# - No edge labels → `a:R --> L:b`  not  `a:R --> L:b ["HTTP"]`
# - No special chars in labels: / < > ( ) " \\ :
# - Groups: `group id[Label]` never `group id(icon)[Label]`
# """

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
