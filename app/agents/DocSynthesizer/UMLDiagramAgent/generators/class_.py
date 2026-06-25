"""Class-diagram strategy — retrieval, guidance, and context checks.

Bundles everything the shared pipeline needs to know about class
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
    "## Generation Guidance — Class Diagram\n\n"
    "Extract the following from the repository context:\n"
    "- **Classes & interfaces**: names, visibility, key attributes and methods.\n"
    "- **Inheritance & implementations**: `<|--` and `..|>` relationships.\n"
    "- **Composition & aggregation**: ownership semantics (`*--`, `o--`).\n"
    "- **Dependencies**: imports / usage links (`..>`).\n"
    "- **Cardinality**: where the context makes it clear (e.g. 1-to-many).\n\n"
    "### MANDATORY: Direction selection — choose before writing the diagram\n\n"
    "**DEFAULT: use `direction TB` (top-to-bottom).**\n"
    "`direction TB` places sibling classes (e.g. 4 implementations of one "
    "interface) side-by-side in a horizontal row.  This prevents the diagram "
    "from becoming an unreadably tall vertical stack — which is the most common "
    "layout failure.\n\n"
    "Use `direction LR` ONLY when the diagram has a very deep, narrow "
    "inheritance chain (5+ levels deep, ≤ 2 siblings per level) AND no wide "
    "groups of peer classes.  `direction LR` stacks siblings into a single "
    "tall column — it is the WRONG choice whenever many peer classes exist.\n\n"
    "Quick rule: count the maximum number of siblings at any one level.  "
    "If that number is ≥ 3, use `direction TB`.  If ≤ 2, `direction LR` may "
    "be acceptable for deep chains.\n\n"
    "### Layout alignment tip\n\n"
    "Mermaid's `classDiagram` does not support invisible links (`~~~`). "
    "To prevent sibling nodes from stacking vertically in a `direction TB` "
    "layout, rely on `direction TB` itself together with `namespace` grouping. "
    "Grouping peer classes under the same `namespace` block is the correct "
    "way to keep them on the same horizontal row without adding `~~~` links.\n\n"
    "### Using the class_members context\n\n"
    "The `class_members` context chunk contains:\n"
    "- `methods`: list of `{name, purpose}` dicts — these are the FUNCTION children\n"
    "  of each class (i.e. its actual methods). Use them for `+methodName()` entries.\n"
    "- `code_fragment`: first ~800 chars of the class source code. This typically\n"
    "  contains the class header and **all** field/attribute declarations. Parse\n"
    "  field names and types from lines like `private Tensor weights;`,\n"
    "  `double learningRate;`, `x: int`, or `readonly name: string` to produce\n"
    "  `-fieldName: Type` entries.  For large classes the fragment may truncate\n"
    "  before all fields appear — only include attributes that are visible in the\n"
    "  fragment; do NOT invent the rest.\n"
    "- If attributes are still unclear after reading `code_fragment`, the gap-fill\n"
    "  tool `get_node_code_snippets` can be called with the specific class name and\n"
    "  `snippet_chars=800` to retrieve more of its body.\n"
    "- Only include members that appear in the context. Do NOT invent signatures.\n\n"
    "Grouping rules:\n"
    "- Use `namespace` blocks to group classes by module / package.\n"
    "- Keep namespaces FLAT — NEVER nest a `namespace` inside another "
    "`namespace`.  Mermaid only supports one level of nesting and will "
    "silently mis-render nested blocks.\n"
    "- If a Java/Python package hierarchy is deeply nested "
    "(e.g. `fcai.sclibrary.nn.activations`), use only the LEAF name as "
    "the namespace identifier: `namespace activations { ... }`.  "
    "Drop all parent package segments.\n"
    "- If the scope targets a single module, show all classes in that module.\n"
    "- If the scope is the whole repository, show only the most important "
    "classes (≤ 50) and group by module.\n"
    "- Max 5 namespaces of max 10 classes each.  Merge trivial helpers into "
    "their primary-user namespace.\n\n"
    "### CRITICAL syntax rules for namespace blocks\n\n"
    "- **Annotations** (`<<Interface>>`, `<<Abstract>>`) MUST be placed INSIDE "
    "a `class Name { <<Interface>> }` body. NEVER write a standalone "
    "`<<interface>> Foo` line inside a namespace.\n"
    "- **Relationships** (`<|--`, `-->`, `..>`, etc.) MUST be placed **outside** "
    "all namespace blocks. Put them after all namespaces are closed.\n"
    "- **Members** inside a namespace MUST use the `class Name { +method() }` "
    "block form. Do NOT use `ClassName : +method()` inside a namespace.\n"
    "- **No nested namespaces.** Mermaid supports only ONE level of namespace. "
    "NEVER place a `namespace` block inside another `namespace` block. "
    "WRONG: `namespace A { namespace B { class Foo {} } }` "
    "RIGHT: keep all namespaces at the top level.\n"
    "- **Plain class names in relationships — no `::` qualification.** "
    "Mermaid class names are always unqualified. NEVER write "
    "`activations::Linear ..|> activations::ActivationFunction`. "
    "Always write `Linear ..|> ActivationFunction`. "
    "If two modules share a class name, rename one inside its namespace block "
    "(e.g. `class ActivationsLinear`).\n"
    "- **One relationship per line.** NEVER mix two arrow operators on one line. "
    "WRONG: `A --> B : \"1\" *-- \"0..*\" label`. "
    "RIGHT: `A \"1\" *-- \"0..*\" B : label`.\n\n"
    "Filtering rules:\n"
    "- Omit trivial getter/setter methods unless the style hint says 'detailed'.\n"
    "- Omit private helper classes unless they are central to the design.\n"
    "- Show at most 8 attributes and 10 methods per class; add `...` if more exist.\n"
)


SYNTAX_RULES: str = (
    "## classDiagram — hard syntax rules (any violation breaks rendering)\n\n"
    "1. **No nested namespaces.** Mermaid supports ONE level only.\n"
    "   WRONG: `namespace A { namespace B { class Foo {} } }`\n"
    "   RIGHT: `namespace B { class Foo {} }` (flat list)\n\n"
    "2. **Annotations INSIDE class bodies only.**\n"
    "   WRONG: `namespace X { <<interface>> Foo }`\n"
    "   RIGHT: `namespace X { class Foo { <<Interface>> } }`\n\n"
    "3. **Relationships OUTSIDE all namespace blocks.**\n"
    "   WRONG: `namespace X { A <|-- B }`\n"
    "   RIGHT: close all namespaces first, then: `A <|-- B`\n\n"
    "4. **Plain class names in all relationship lines — never qualified.**\n"
    "   WRONG: `pkg::Linear ..|> pkg::Base`\n"
    "   RIGHT: `Linear ..|> Base`\n\n"
    "5. **One relationship per line — never mix two arrow operators.**\n"
    "   WRONG: `A --> B : \"1\" *-- \"0..*\" label`\n"
    "   RIGHT: `A \"1\" *-- \"0..*\" B : label`\n\n"
    "6. **No `~~~` invisible links** — they are flowchart-only and crash "
    "the classDiagram renderer.\n\n"
    "7. **Members inside namespaces must use block form.**\n"
    "   WRONG: `namespace X { Foo : +bar() }`\n"
    "   RIGHT: `namespace X { class Foo { +bar() } }`\n"
)


# ── Retrieval calls ──────────────────────────────────────────────────

def get_retrieval_calls(repo_id: str, spec: DiagramSpec) -> List[tuple]:
    """Return targeted tool calls for class diagram context.

    Always fetches the full classes-and-interfaces listing and relationships.
    When the *scope* targets a specific class, also fetches that class's
    inheritance / usage edges with higher depth.
    """
    scope = spec.get("scope", "")
    calls: List[tuple] = [
        # List of all classes/interfaces with hierarchy relationships.
        ("classes_and_interfaces", "cypher_query", {
            "query": kg_queries.classes_and_interfaces(),
            "params": json.dumps({"repo_id": repo_id}),
        }),
        ("module_hierarchy", "cypher_query", {
            "query": kg_queries.module_hierarchy(),
            "params": json.dumps({"repo_id": repo_id}),
        }),
        # Methods (FUNCTION children) + class code fragments (field declarations).
        # This is the primary source for +method() / -field: Type entries.
        ("class_members", "cypher_query", {
            "query": kg_queries.class_members(),
            "params": json.dumps({"repo_id": repo_id}),
        }),
    ]
    # Always fetch class relationships for whole repo to prevent floating classes
    if scope and scope.lower() not in ("whole repository", "whole repo", "all", ""):
        # Specific class scope - fetch with higher depth
        calls.append(
            ("class_relationships", "get_class_relationships", {
                "repo_id": repo_id,
                "class_name": scope,
                "depth": 2,
                "limit": 50,
            }),
        )
    else:
        # Whole repository scope - fetch all relationships to ensure proper connections
        calls.append(
            ("class_relationships", "cypher_query", {
                "query": kg_queries.class_relationships(depth=2),
                "params": json.dumps({"repo_id": repo_id}),
            }),
        )
    return calls


# ── Context sufficiency check ────────────────────────────────────────

# Keywords expected inside context chunk *data* for a class diagram.
_REQUIRED_KEYWORDS = ("class", "interface", "name")


def is_context_sufficient(
    context_chunks: List[ContextChunk],
) -> Tuple[bool, str]:
    """Check whether the collected context is sufficient for a class diagram.

    Looks for at least one chunk whose data mentions classes or interfaces.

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
        "No class or interface data found in the retrieved context. "
        "The knowledge graph may lack CLASS / INTERFACE nodes for this repository.",
    )


_CLASS_SENSITIVE_KINDS: Set[str] = {"CLASS", "INTERFACE", "FUNCTION", "METHOD"}


def is_affected_by_changes(changeset: KGChangeSet, spec: DiagramSpec) -> bool:
    """Return True when the changeset affects this class diagram instance.

    First checks that at least one CLASS/INTERFACE/FUNCTION/METHOD node changed.
    When the diagram has a specific module or class scope, also verifies that at
    least one changed node's name or file path contains that scope string.
    """
    changed_kinds = set(changeset.get("changed_kinds") or [])
    if not (changed_kinds & _CLASS_SENSITIVE_KINDS):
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
