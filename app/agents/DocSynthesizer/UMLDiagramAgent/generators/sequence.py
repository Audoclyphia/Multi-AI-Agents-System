"""Sequence-diagram strategy — retrieval, guidance, and context checks.

Bundles everything the shared pipeline needs to know about sequence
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
    "## Generation Guidance — Sequence Diagram\n\n"
    "CRITICAL PROMPT SAFETY: You MUST ONLY include participants, classes, functions, and modules that explicitly exist in the provided repository context. "
    "DO NOT invent or assume generic actors, web servers, databases, client endpoints, or third-party gateways (e.g. 'Web Server', 'Browser', 'Client', 'Database', 'API Gateway') unless they are explicitly defined in the provided context or entry points. "
    "The sequence must strictly represent simple classes/functions calling one another starting from the entry point. "
    "If the scope or code is completely irrelevant to sequence flows, or if there are no dynamic object invocations to trace, you must skip generating this sequence diagram entirely.\n\n"
    "Extract the following from the repository context:\n"
    "- **Participants**: user/s, modules, services, classes, or external systems involved "
    "in the flow described by the scope.\n"
    "- **Call chains**: function/method invocations and their order.\n"
    "- **Returns & callbacks**: reply messages, especially async patterns.\n"
    "- **Branching**: conditional paths (`alt`/`opt`), loops, parallel execution.\n\n"
    "### Using the scope_function_body context chunk\n\n"
    "The `scope_function_body` chunk contains the **raw source code** of the "
    "scope function (the entry point of this sequence).  This is the most "
    "reliable source for call **ordering** and **parameters**:\n"
    "- Read the function body top-to-bottom — the order of call expressions "
    "(`foo()`, `self.bar()`, `await baz()`) defines the left-to-right message "
    "sequence in the diagram.\n"
    "- Extract argument names and values passed into each call for message labels "
    "(e.g., `A->>B: processRequest(userId, payload)`).\n"
    "- Identify `if`/`else` / `try`/`except` / `switch` blocks → `alt`/`opt` "
    "frames.\n"
    "- Identify `for`/`while` loops → `loop` frames.\n"
    "- Identify `async`/`await` patterns or callbacks → note with `note over`.\n"
    "- Use `call_chain` context for the names of deeper callees (hops ≥ 2) "
    "that aren't directly visible in the scope function body.\n\n"
    "Presentation rules:\n"
    "- Use `participant` with short aliases and descriptive names.\n"
    "- Activate lifelines for synchronous calls; deactivate on return.\n"
    "- Limit the diagram to ≤ 30 messages; summarise repetitive patterns.\n"
    "- Add `autonumber` if the flow has more than 8 messages.\n"
    "- Use `note over` to annotate key decisions or data transformations.\n"
    "- NEVER use a bare `;` in message or note text — Mermaid treats `;` as a "
    "line separator. Write `#59;` instead of `;` in all label text.\n"
)


# ── Retrieval calls ──────────────────────────────────────────────────

def get_retrieval_calls(repo_id: str, spec: DiagramSpec) -> List[tuple]:
    """Return targeted tool calls for sequence diagram context.

    Always fetches entry-point functions with code snippets.  When the
    *scope* targets a specific function, also fetches its outgoing call
    chain so the full execution flow can be rendered.
    """
    scope = spec.get("scope", "")
    calls: List[tuple] = [
        ("entry_points", "cypher_query", {
            "query": kg_queries.entry_points_and_snippets(),
            "params": json.dumps({"repo_id": repo_id}),
        }),
    ]
    if scope and scope.lower() not in ("whole repository", "whole repo", "all", ""):
        # Fetch the scope function's full body FIRST so the LLM can read call
        # ordering and parameter values directly from the source.  This is a
        # single-row query (LIMIT 1) — cost is negligible, benefit is large.
        calls.append(
            ("scope_function_body", "cypher_query", {
                "query": kg_queries.function_body_by_name(),
                "params": json.dumps({"repo_id": repo_id, "function_name": scope}),
            }),
        )
        calls.append(
            ("call_chain", "get_call_chain", {
                "repo_id": repo_id,
                "function_name": scope,
                "direction": "outbound",
                "depth": 3,
                "limit": 40,
            }),
        )
    return calls


# ── Context sufficiency check ────────────────────────────────────────

# Keywords expected inside context chunk *data* for a sequence diagram.
_REQUIRED_KEYWORDS = ("function", "method", "call", "entry")


def is_context_sufficient(
    context_chunks: List[ContextChunk],
) -> Tuple[bool, str]:
    """Check whether the collected context is sufficient for a sequence diagram.

    Looks for at least one chunk whose data mentions functions, methods,
    or call chains — the minimum data needed to draw a sequence flow.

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
        "No function or call-chain data found in the retrieved context. "
        "The knowledge graph may lack FUNCTION nodes or call relationships "
        "for this repository.",
    )


_SEQ_SENSITIVE_KINDS: Set[str] = {"FUNCTION", "METHOD", "CLASS"}


def is_affected_by_changes(changeset: KGChangeSet, spec: DiagramSpec) -> bool:
    """Return True when the changeset affects this sequence diagram instance.

    First checks that at least one FUNCTION/METHOD/CLASS node changed. When the
    diagram targets a specific function or module scope, also verifies that at
    least one changed node's name or file path contains that scope string.
    """
    changed_kinds = set(changeset.get("changed_kinds") or [])
    if not (changed_kinds & _SEQ_SENSITIVE_KINDS):
        return False
    scope = (spec.get("scope") or "").strip().lower()
    if not scope or scope in ("whole repository", "whole repo", "all"):
        return True
    changes = changeset.get("changes") or []
    return any(
        scope in (c.get("name") or "").lower()
        or scope in (c.get("file_path") or "").lower()
        for c in changes
    )
