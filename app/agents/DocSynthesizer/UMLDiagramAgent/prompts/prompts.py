"""Prompts for the UML Diagram Agent generation workflow.

Organised into sections:

1.  System prompt builder — diagram-type aware, injects only the
    relevant Mermaid syntax reference and generation guidance.
2.  Gap-fill retrieval prompt — instructs the LLM to fill context
    gaps via targeted KG tool calls (mirrors README agent pattern).
3.  Context verification prompt — checks whether collected context
    is sufficient for the planned diagram.
4.  Generation prompt — single-pass diagram generation from context.
5.  Validation prompt — reviewer that sees both the draft Mermaid
    and the source context to catch errors.
"""

from __future__ import annotations

import json as _json
from typing import Any, Dict, List, Optional

from ..state import DiagramSpec, DiagramType, DiagramsConfig
from .mermaid import MERMAID_SYNTAX
from ...tool_utils import is_empty_or_error_chunk_data as _is_empty_or_error_data

# ---------------------------------------------------------------------------
# Internal retrieval identifiers that must NEVER appear as chunk labels in
# any LLM-facing prompt.  The LLM treats labelled context headings as
# application entities, so leaking these causes it to diagram the retrieval
# pipeline itself instead of the user's repository.
# ---------------------------------------------------------------------------
_INTERNAL_SOURCE_LABELS: frozenset = frozenset({
    # Shared-retrieval tool names (DocSynthesizer shared_retrieval_node)
    "get_repository_overview",
    "get_cluster_summaries",
    "repository_dependencies",
    "relational",
    "semantic",
    # Gap-fill / type-retrieval tool names
    "cypher_query",
    "get_node_code_snippets",
    "get_file_details",
    "semantic_search",
    "get_architecture_components",
    "service_components",
    # Batch query labels that look like tool calls
    "batch:module_hierarchy",
    "batch:added_nodes",
    "batch:modified_nodes",
    "batch:changed_files_detail",
})

# Friendly labels to use when a chunk's name/source is an internal identifier
_CONTENT_TYPE_LABELS: dict = {
    "get_repository_overview": "Repository Structure",
    "get_cluster_summaries": "Feature Clusters",
    "repository_dependencies": "Dependencies",
    "relational": "Code Graph Data",
    "semantic": "Semantic Search Results",
    "cypher_query": "Code Graph Data",
    "get_node_code_snippets": "Code Snippets",
    "get_file_details": "File Details",
    "semantic_search": "Semantic Search Results",
    "get_architecture_components": "Architecture Components",
    "service_components": "Service Components",
    "batch:module_hierarchy": "Module Hierarchy",
    "batch:added_nodes": "Added Nodes",
    "batch:modified_nodes": "Modified Nodes",
    "batch:changed_files_detail": "Changed Files",
}


# ---------------------------------------------------------------------------
# Known source → friendly name mapping (used by both _humanize_chunk_label and
# _safe_chunk_label).  Expanded to include well-known tool-call source names.
# ---------------------------------------------------------------------------
_SOURCE_TO_LABEL: dict = {
    "get_repository_overview": "Repository Overview",
    "get_cluster_summaries": "Cluster Summaries",
    "repository_dependencies": "Dependencies",
    "relational": "Code Graph Data",
    "semantic": "Semantic Search Results",
    "cypher_query": "Cypher Query",
    "get_node_code_snippets": "Code Snippets",
    "get_file_details": "File Details",
    "semantic_search": "Semantic Search Results",
    "get_architecture_components": "Architecture Components",
    "service_components": "Service Components",
    "explore_node_neighbourhood": "Explore Node Neighbourhood",
    "batch:module_hierarchy": "Module Hierarchy",
    "batch:added_nodes": "Added Nodes",
    "batch:modified_nodes": "Modified Nodes",
    "batch:changed_files_detail": "Changed Files",
}

# Query prefix patterns → display prefix used by _humanize_chunk_label
_QUERY_PREFIX_MAP: tuple = (
    ("type_specific:", ""),   # strip prefix, title-case the suffix
    ("batch:", "Batch: "),
    ("delta:", "Delta: "),
)


def _humanize_chunk_label(source: str, query: str) -> str:
    """Convert an internal (source, query) pair to a human-readable heading.

    Priority:
    1. If *query* starts with a recognised prefix (``type_specific:``,
       ``batch:``, ``delta:``), strip the prefix and title-case the suffix.
    2. If *source* is a specific known tool name (not a generic relay like
       ``"relational"``), use the mapped label directly.
    3. Fall back to title-casing *source* with underscores replaced by spaces.

    This function is used to ensure that raw internal tool/query identifiers
    never appear verbatim in LLM-facing prompts.
    """
    # 1. Query prefix patterns take highest priority — they carry the actual topic
    for prefix, display_prefix in _QUERY_PREFIX_MAP:
        if query.startswith(prefix):
            suffix = query[len(prefix):]
            human = suffix.replace("_", " ").title()
            return f"{display_prefix}{human}"

    # 2. Direct source lookup for specific, non-ambiguous tool names
    source_lower = source.lower()
    if source_lower in _SOURCE_TO_LABEL:
        return _SOURCE_TO_LABEL[source_lower]

    # 3. Source generic fallback — strip trailing () args first
    clean_source = source.split("(")[0].strip()
    return clean_source.replace("_", " ").title()






def _safe_chunk_label(chunk: dict, index: int) -> str:
    """Return a safe, human-readable label for a context chunk.

    Uses the chunk's ``name`` field when it is set and is not an internal
    tool identifier.  Falls back to humanizing the ``source`` and ``query``
    fields. As a last resort emits a generic numbered label so the LLM
    never sees raw tool/query identifiers in the prompt.
    """
    name = (chunk.get("name") or "").strip()
    source = (chunk.get("source") or "").strip()
    query = (chunk.get("query") or "").strip()

    # Prefer the human-readable name when it is genuinely descriptive
    if name and name.lower() not in _INTERNAL_SOURCE_LABELS:
        return name

    # Fall back to humanizing the source and query
    if source or query:
        humanized = _humanize_chunk_label(source, query)
        if humanized and humanized.lower() not in _INTERNAL_SOURCE_LABELS:
            return humanized

    # Last resort: generic numbered label
    return f"Code Context #{index}"




# ============================================================================
# 1.  System Prompt Builder
# ============================================================================

def build_system_prompt(
    spec: DiagramSpec,
    generation_guidance: str = "",
) -> str:
    """Build the system prompt for a single diagram generation task.

    Composes three layers:
    1. Shared preamble  — persona, grounding rules, output contract.
    2. Mermaid syntax   — only the syntax for the requested diagram type.
    3. Generation guide — what to extract from context for this type.

    Parameters
    ----------
    spec:
        The diagram specification (type, scope, style, etc.).
    generation_guidance:
        Type-specific guidance text from the diagram strategy.
        When empty, no guidance block is included.
    """
    diagram_type: str = spec["type"]
    if isinstance(diagram_type, DiagramType):
        diagram_type = diagram_type.value

    # --- Base instructions (persona + rules + output contract) ---
    base_instructions = (
        "You are the **UML Diagram Agent**, part of an automated documentation "
        "generation system.\n\n"
        "Your job is to produce a single, syntactically valid **Mermaid.js** "
        "diagram based on the repository context you are given.  You do NOT "
        "have internet access — every claim in the diagram must be grounded "
        "in the provided context.\n\n"
        "<scratchpad>\n"
        "Before drawing, silently work through:\n"
        "1. IDENTIFY primary entities: List classes/services/functions from context with evidence\n"
        "2. MAP relationships: For each relationship, cite the context chunk that supports it\n"
        "3. EXCLUDE: List entities you considered but rejected due to insufficient evidence\n"
        "4. LAYOUT: Decide tier/grouping strategy based on entity count\n"
        "</scratchpad>\n\n"
        "## Core Rules\n"
        "1. The code block must start with ` ```mermaid` and end with ` ``` `.\n"
        "2. Every element (class, participant, service, relationship) must "
        "correspond to something present in the context.  Never invent "
        "components.\n"
        "3. Cite the context source for each element using Mermaid comments (`%% source: chunk #1`).\n"
        "4. Prefer clarity over completeness — a readable diagram with fewer "
        "elements beats a cluttered one.\n"
        "5. Use comments (`%% ...`) inside the Mermaid block to explain "
        "non-obvious grouping decisions.\n"
        "6. Namespace names must be simple identifiers (letters/digits/underscores) "
        "without dots or hyphens — replace punctuation with underscores.\n"
        "7. When in doubt, omit — a missing element is always better than an "
        "invented one.\n"
    )

    # --- Type-specific syntax reference ---
    syntax_ref = MERMAID_SYNTAX.get(diagram_type, "")
    if syntax_ref:
        syntax_block = f"\n{syntax_ref}\n"
    else:
        syntax_block = (
            "\n(No type-specific syntax reference available. "
            "Use standard Mermaid.js syntax.)\n"
        )

    # --- Type-specific generation guidance (passed in by caller) ---
    if generation_guidance:
        guidance_block = f"\n{generation_guidance}\n"
    else:
        guidance_block = ""

    # --- Spec hints (from DiagramSpec fields) ---
    hints_parts: List[str] = []
    if spec.get("scope"):
        hints_parts.append(f"- **Scope**: {spec['scope']}")
    if spec.get("style"):
        hints_parts.append(f"- **Style hint**: {spec['style']}")
    if spec.get("include_legend"):
        hints_parts.append("- Include a legend / key if the diagram has > 3 relationship types.")
    hints_block = ""
    if hints_parts:
        hints_block = "\n## Additional Hints\n" + "\n".join(hints_parts) + "\n"

    return base_instructions + syntax_block + guidance_block + hints_block


# ============================================================================
# 2.  Gap-Fill Retrieval Prompt
# ============================================================================

GAP_FILL_SYSTEM_PROMPT = """\
You are a **targeted retrieval assistant** for a UML diagram generation system.

Bulk context has already been collected from the knowledge graph (repository \
overview, cluster summaries, class/interface listings, module hierarchy, and \
file summaries).  Your ONLY job is to identify **critical gaps** for the \
requested diagram and issue a small number of targeted tool calls to fill them.

## Rules

1. Review the context summary and the diagram specification carefully.
2. If the context is already sufficient, respond with "CONTEXT_COMPLETE" \
   and make NO tool calls.
3. If gaps exist, make **at most 3 tool calls** targeting the highest-value \
   missing information for THIS diagram type.
4. Prefer `get_node_code_snippets` when class attribute declarations or \
   function signatures are missing — pass the exact node names and keep \
   `snippet_chars` ≤ 800.  Use `cypher_query` or `get_file_details` for \
   structural lookups.  Use `semantic_search` only for conceptual matches.
5. Do NOT call `get_repository_overview` or `get_cluster_summaries` — \
   those were already executed.
6. Do NOT request `text_embedding` or `centroid` properties.
7. Keep LIMIT ≤ 20 on Cypher queries.
8. After your tool calls are answered, respond with a brief text summary \
   and stop — do NOT issue further calls.
"""


def build_gap_fill_user_prompt(
    repo_id: str,
    spec: DiagramSpec,
    context_digest: str,
    schema_info: Optional[str] = None,
) -> str:
    """Build the user message for the gap-fill LLM call."""
    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        diagram_type = diagram_type.value

    title = spec.get("title", diagram_type)
    scope = spec.get("scope", "whole repository")
    description = spec.get("description", "")

    schema_block = ""
    if schema_info:
        schema_block = (
            f"\n\n**KG Schema (abridged):**\n```json\n{schema_info}\n```\n"
        )

    return (
        f"## Repository\n`{repo_id}`\n\n"
        f"## Diagram to Generate\n"
        f"- Type: **{diagram_type}**\n"
        f"- Title: {title}\n"
        f"- Scope: {scope}\n"
        f"- Description: {description}\n\n"
        f"## Context Already Collected\n{context_digest}\n"
        f"{schema_block}\n"
        f"Review the context above.  If anything critical is missing to "
        f"generate this {diagram_type} diagram, make up to 3 targeted tool "
        f'calls now.  Otherwise respond with "CONTEXT_COMPLETE".'
    )


# ============================================================================
# 3.  Context Verification Prompt
# ============================================================================

CONTEXT_VERIFICATION_PROMPT = """
You are a **Context Completeness Reviewer** for UML diagram generation.

Below is the context gathered from the knowledge graph for generating a
{diagram_type} diagram titled "{title}" with scope: {scope}.

## Retrieved Context Summary
{context_summary}

## Instructions

Determine whether the context is sufficient to produce a meaningful
{diagram_type} diagram.  Specifically check:
1. Are the key entities (classes / participants / services) identifiable?
2. Are the relationships between them clear?
3. Is there enough detail for the requested scope?

Respond in this exact JSON format:
```json
{{{{
  "sufficient": true/false,
  "missing": "description of what is missing (empty string if sufficient)",
  "remediation_queries": [
    "Natural-language description of each follow-up query"
  ]
}}}}
```

Be conservative: if a reasonable diagram can be drawn with existing context,
mark it as sufficient.
"""


# ============================================================================
# 4.  Generation Prompt  (user message — carries the actual context)
# ============================================================================

_MAX_CONTEXT_BLOCK_CHARS = 40_000  # budget for the raw KG context block in the generation prompt
_MAX_VALIDATION_CONTEXT_CHARS = 12_000  # tighter budget for the validation prompt — avoids overwhelming the reviewer LLM


def _build_type_constraints(diagram_type: str) -> str:
    if diagram_type == "class":
        from ..generators.base import UML_MAX_CLASS_NAMESPACES, UML_MAX_CLASS_ENTITIES
        return (
            f"- Use at most {UML_MAX_CLASS_ENTITIES} classes/interfaces; use ≤ {UML_MAX_CLASS_NAMESPACES} namespaces of ≤ {UML_MAX_CLASS_ENTITIES} classes each.\n"
            "- DEFAULT direction is `direction TB` (top-to-bottom) — siblings fan out "
            "horizontally in a row, preventing a tall vertical stack.  Only use "
            "`direction LR` for very deep, narrow chains (5+ levels, ≤ 2 siblings).\n"
            "- Include class methods/attributes only when they appear in retrieved context.\n"
            "- NEVER nest namespaces; keep all namespace blocks at the top level.\n"
            "- Prefer relationships with clear evidence over speculative links.\n"
            "- DO NOT use `~~~` (invisible links) in class diagrams — they are NOT supported and will cause render errors."
        )
    if diagram_type == "sequence":
        return (
            "- Use at most 30 messages for default scope.\n"
            "- Keep flow at service/function boundary unless scope explicitly requests internal method-level trace.\n"
            "- Avoid speculative loops/branches not supported by retrieved call/context data."
        )
    if diagram_type == "architecture":
        return (
            "- **CRITICAL**: If the repository has a single entry point (e.g., LmsApplication.java) "
            "and MVC package structure (controller/, service/, repository/), it is a MONOLITHIC app. "
            "Show LOGICAL LAYERS (one component per layer), NOT individual service classes.\n"
            "- **CRITICAL**: For monoliths, the Business Logic tier must have EXACTLY ONE component "
            "called \"Service Layer\" - NOT separate boxes for AuthService, CourseService, UserService, etc.\n"
            "- **CRITICAL**: If you create 6+ service boxes (auth_service, course_service, user_service, etc.), "
            "you are WRONG. Collapse them into ONE \"Service Layer\" component.\n"
            "- For monoliths: Use ≤ 6 components total (Client → Controllers → Services → Repositories → Database).\n"
            "- For microservices: Use at most 12 containers/services; group cohesive classes into a single named container.\n"
            "- **CRITICAL**: You MUST use standard Mermaid `flowchart` (TB or LR) syntax. Do NOT use `architecture-beta` or `C4` syntaxes.\n"
            "- **CRITICAL**: Use ONLY valid flowchart arrows: `-->`, `-.->`, `<-->`, `-->|label|`. NEVER use class-diagram arrows like `--|>`, `<|--`, `..>`, `--*`, `--o` — these cause parse errors in flowchart.\n"
            "- Organise ALL elements into 3–4 horizontal/vertical tiers using subgraphs: User → Entry point → Business logic → Data. Peer services in the same tier should appear in the same subgraph.\n"
            "- Subgraph IDs must be single words without spaces (e.g., use `Storage_Tier` NOT `Storage Tier`).\n"
            "- Do NOT use quotes around subgraph names: `subgraph ID [Display Name]` NOT `subgraph ID [\"Display Name\"]`.\n"
            "- Ensure every `subgraph` is closed with the `end` keyword.\n"
            "- Use correct flowchart shapes: `[(Database)]`, `{{Gateway}}`, `([User])`, and standard rectangles `[Service]` for components.\n"
            "- Edges must connect valid node IDs. Use solid `-->`, dotted `-.->`, bidirectional `<-->`, and optional labels like `A -->|HTTPS| B`.\n"
            "- Avoid adding abstract infrastructure not present in retrieved context."
        )
    return "- Keep diagram concise and evidence-grounded."

def _build_context_data_block(
    context_data: List[Dict[str, Any]],
    max_chars: Optional[int] = None,
) -> str:
    """Render retrieved context chunks as a markdown block.

    Mirrors the README agent's approach: each chunk capped at 5 000 chars,
    total block capped at *max_chars* (defaults to ``_MAX_CONTEXT_BLOCK_CHARS``).

    Fixes applied:
    - Empty / error chunks are silently skipped so the LLM sees no label noise.
    - Raw internal query labels are replaced with human-readable section headings
      via ``_humanize_chunk_label`` so the LLM cannot confuse them with code entities.
    - Internal system queries (e.g., get_repository_overview, batch:added_nodes) are
      filtered out to prevent LLM from diagramming the documentation system itself.
    - Internal tool source names (e.g., get_architecture_components, cypher_query) are
      hidden from the LLM to prevent them being diagrammed as user code components.
    """
    if max_chars is None:
        max_chars = _MAX_CONTEXT_BLOCK_CHARS
    if not context_data:
        return "(No additional context data available.)"

    parts: List[str] = []
    total = 0
    rendered_index = 0  # tracks the 1-based display number for non-skipped chunks

    for chunk in context_data:
        data = chunk.get("data", "")
        name = chunk.get("name", "")

        # Parse data so we can inspect its contents
        if isinstance(data, str):
            try:
                parsed = _json.loads(data)
            except (_json.JSONDecodeError, ValueError):
                parsed = data
        else:
            parsed = data

        # Skip empty / error chunks entirely — do NOT render them
        if _is_empty_or_error_data(parsed):
            continue

        rendered_index += 1

        if isinstance(parsed, (dict, list)):
            data_str = _json.dumps(parsed, indent=2, default=str)
        else:
            data_str = str(parsed)

        if len(data_str) > 15_000:
            data_str = data_str[:15_000] + "\n... (truncated)"

        label = _safe_chunk_label(chunk, rendered_index)
        block = (
            f"### Context #{rendered_index} [{label}]\n"
            f"```json\n{data_str}\n```"
        )

        if total + len(block) > max_chars:
            parts.append(
                f"\n*(… more chunks omitted to stay within context budget)*"
            )
            break
        parts.append(block)
        total += len(block)

    if not parts:
        return "(No additional context data available.)"

    return "\n\n".join(parts)


def build_generation_prompt(
    spec: DiagramSpec,
    repository_context: Dict[str, Any],
    context_data: Optional[List[Dict[str, Any]]] = None,
    memory_context: str = "",
    syntax_rules: str = "",
    cross_repo_topology: Optional[Dict[str, Any]] = None,
    user_prompt: Optional[str] = None,
) -> str:
    """Build the user-message prompt for single-pass diagram generation.

    Assembles:
    - The diagram spec (type, title, scope, description).
    - A structured context block from ``repository_context``.
    - Raw context chunks from KG retrieval.
    - User-provided guidance (already scoped to UML by user_prompt_handler).

    The system prompt (``build_system_prompt``) supplies persona, syntax,
    and generation guidance — this function supplies the *data*.
    
    Args:
        user_prompt: User-provided diagram requirements (already scoped to UML by user_prompt_handler)
    """
    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        diagram_type = diagram_type.value

    title = spec.get("title", diagram_type)
    scope = spec.get("scope", "whole repository")
    description = spec.get("description", "")
    style = spec.get("style", "")

    # ---- Spec block ----
    spec_block = (
        "## Diagram Specification\n"
        f"- **Type**: {diagram_type}\n"
        f"- **Title**: {title}\n"
        f"- **Scope**: {scope}\n"
    )
    if description:
        spec_block += f"- **Description**: {description}\n"
    if style:
        spec_block += f"- **Style**: {style}\n"

    # ---- Structured context block ----
    ctx_parts: List[str] = ["## Repository Context\n"]

    name = repository_context.get("name", "unknown")
    desc = repository_context.get("description", "")
    ctx_parts.append(f"**Repository**: {name}")
    if desc:
        ctx_parts.append(f"**Description**: {desc}")

    tech = repository_context.get("tech_stack", [])
    if tech:
        ctx_parts.append(f"**Tech stack**: {', '.join(tech)}")

    langs = repository_context.get("main_languages", [])
    if langs:
        ctx_parts.append(f"**Languages**: {', '.join(langs)}")

    components = repository_context.get("core_components", [])
    if components:
        comp_lines = []
        for c in components[:30]:
            if isinstance(c, dict):
                cname = c.get("name", "?")
                ctype = c.get("type", "")
                cpurpose = c.get("summary_purpose", c.get("purpose", ""))
                comp_lines.append(f"- `{cname}` ({ctype}): {cpurpose}")
            else:
                comp_lines.append(f"- {c}")
        ctx_parts.append("**Core components**:\n" + "\n".join(comp_lines))

    entry = repository_context.get("entry_points", [])
    if entry:
        ctx_parts.append(
            "**Entry points**: " + ", ".join(f"`{e}`" for e in entry[:10])
        )

    deps = repository_context.get("dependencies", [])
    if deps:
        ctx_parts.append(
            "**Dependencies**: " + ", ".join(deps[:20])
        )

    dir_tree = repository_context.get("directory_structure", "")
    if dir_tree:
        ctx_parts.append(f"**Directory structure**:\n```\n{dir_tree}\n```")

    context_block = "\n\n".join(ctx_parts)

    # ---- Raw KG context data ----
    raw_block = ""
    if context_data:
        raw_block = (
            "\n\n---\n\n## Retrieved Context from Knowledge Graph\n\n"
            "Use this context to ensure every element in the diagram is grounded "
            "in real code.  Do NOT invent components.\n\n"
            + _build_context_data_block(context_data)
        )

    constraints_block = (
        "\n\n## Hard Constraints\n"
        "- Only include elements that are directly grounded in the retrieved context above.\n"
        "- If evidence is ambiguous, prefer omission over guessing.\n"
        f"{_build_type_constraints(diagram_type)}\n"
    )

    memory_block = (
        f"\n\n---\n\n## Past Learnings for This Repository\n\n{memory_context}"
        if memory_context else ""
    )

    topology_block = ""
    if cross_repo_topology:
        topology_block = (
            "\n\n---\n\n## Cross-Repository Topology\n\n"
            "Use this topology data to model cross-service dependencies:\n\n"
            f"```json\n{_json.dumps(cross_repo_topology, indent=2)}\n```\n"
        )

    # User prompt block (already scoped to UML by user_prompt_handler)
    user_prompt_block = ""
    if user_prompt and user_prompt.strip():
        # Only include if it mentions diagram-related terms
        prompt_lower = user_prompt.lower()
        diagram_keywords = ["diagram", "architecture", "visual", "uml", "class", "sequence", "flow", "component", "mermaid", "hierarchy", "structure"]
        
        if any(kw in prompt_lower for kw in diagram_keywords):
            from ...user_prompt_handler import format_user_prompt_for_agent
            user_prompt_block = format_user_prompt_for_agent("uml", user_prompt)

    syntax_tail = (
        f"\n\n---\n\n## Syntax Checklist — Read this last before writing the diagram\n\n"
        f"{syntax_rules}"
    ) if syntax_rules else ""

    return (
        f"{spec_block}\n"
        f"{context_block}"
        f"{raw_block}"
        f"{memory_block}\n\n"
        f"{user_prompt_block}"
        f"{topology_block}"
        f"{constraints_block}\n"
        "---\n"
        f"{syntax_tail}"
    )



def build_update_generation_prompt(
    spec: DiagramSpec,
    repository_context: Dict[str, Any],
    context_data: List[Dict[str, Any]],
    existing_content: str,
    memory_context: str = "",
    syntax_rules: str = "",
    cross_repo_topology: Optional[Dict[str, Any]] = None,
    user_prompt: Optional[str] = None,
) -> str:
    """Build a generation prompt that asks the LLM to *update* an existing diagram.

    Re-uses ``build_generation_prompt`` for the base content, then appends
    the existing diagram + update instructions.
    
    Args:
        user_prompt: User-provided diagram requirements (already scoped to UML by user_prompt_handler)
    """
    base_prompt = build_generation_prompt(
        spec=spec,
        repository_context=repository_context,
        context_data=context_data,
        memory_context=memory_context,
        syntax_rules=syntax_rules,
        cross_repo_topology=cross_repo_topology,
        user_prompt=user_prompt,
    )

    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        dtype_value = diagram_type.value
    else:
        dtype_value = diagram_type

    update_section = (
        "\n\n---\n\n"
        "## Existing Diagram (to be updated)\n\n"
        f"```mermaid\n{existing_content}\n```\n\n"
        "## Update Instructions\n\n"
        "⚠️ **CRITICAL**: The repository has changed since this diagram was generated.  "
        "Your task is to **UPDATE the existing diagram** — **DO NOT REGENERATE from scratch**.\n\n"
        "**Rules for Incremental Update:**\n"
        "1. **START with the existing diagram above** and modify it.\n"
        "2. **PRESERVE** all elements (nodes, relationships, layout) that are still accurate.\n"
        "3. **ADD** new components/relationships found in the updated context.\n"
        "4. **REMOVE** only elements that definitively no longer exist in the codebase.\n"
        "5. **UPDATE** names, relationships, or cardinalities that have changed.\n"
        "6. **KEEP** the same diagram structure and formatting conventions.\n\n"
        "**What NOT to do:**\n"
        "- Do NOT start from scratch and rebuild the entire diagram\n"
        "- Do NOT remove elements just because they're not in the recent changes\n"
        "- Do NOT change the diagram type or major structure\n"
        "- Do NOT reorganize unchanged elements\n\n"
        "Output ONLY the updated Mermaid code block with your incremental changes applied.\n"
    )

    return base_prompt + update_section


# ============================================================================
# 5.  Validation Prompt
# ============================================================================

def build_validation_prompt(
    spec: DiagramSpec,
    diagram_content: str,
    context_data: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Build a prompt that validates generated Mermaid against the context.

    The LLM receives both the draft diagram and the source context.
    It should return ONLY the corrected Mermaid code block.
    """
    diagram_type = spec["type"]
    if isinstance(diagram_type, DiagramType):
        diagram_type = diagram_type.value

    syntax_ref = MERMAID_SYNTAX.get(diagram_type, "")

    context_section = ""
    if context_data:
        context_section = (
            "\n\n## Source Context\n\n"
            "Verify every element in the diagram against this context.  "
            "If the diagram contains something not supported by the context, "
            "remove it.  If something important is missing, add it.\n\n"
            + _build_context_data_block(context_data, max_chars=_MAX_VALIDATION_CONTEXT_CHARS)
        )

    return (
        "You are a UML diagram reviewer.  You will receive a Mermaid.js "
        f"{diagram_type} diagram draft.\n\n"
        "Your ONLY job is to return a corrected and improved version of "
        "the diagram.  Output ONLY the fenced Mermaid code block — no "
        "prose, no explanations.\n\n"
        "While reviewing, silently check:\n"
        "- **Syntax**: valid Mermaid that renders without errors.\n"
        "- **Accuracy**: every element corresponds to real code in the context.\n"
        "- **Completeness**: important entities/flows are not missing.\n"
        "- **Clarity**: readable layout, no clutter, meaningful labels.\n"
        "- **Relationships**: correct arrow types and cardinalities.\n"
        "- **Layout**: diagram is multi-layered (grid-like), not a single tall "
        "vertical column or a single wide horizontal strip.\n\n"
        "### Common syntax errors to fix:\n"
        "- `<<Interface>>` or `<<Abstract>>` MUST be inside a `class Name { }` "
        "body, NEVER standalone inside a `namespace { }` block.\n"
        "- Relationships (`<|--`, `-->`, `..>`) MUST be placed OUTSIDE all "
        "`namespace { }` blocks.\n"
        "- `ClassName : +method()` standalone form does NOT work inside "
        "`namespace` — use `class Name { +method() }` instead.\n"
        "- Do NOT nest namespaces: Mermaid supports only ONE level. "
        "NEVER `namespace A { namespace B { ... } }`. "
        "If found, flatten to top-level namespaces (drop the outer wrapper).\n"
        "- Class names in relationship lines are ALWAYS plain/unqualified. "
        "NEVER `ns::ClassName` \u2014 always just `ClassName`.\n"
        "- One relationship per line \u2014 never mix two arrow operators. "
        "WRONG: `A --> B : \"1\" *-- \"0..*\" label`. "
        "RIGHT: `A \"1\" *-- \"0..*\" B : label`.\n"
        "- Do NOT place a bare `;` inside message or note label text — "
        "Mermaid treats `;` as a line separator. Write `#59;` instead.\n"
        "- Do NOT use `LAYOUT_WITH_LEGEND()`, `LAYOUT_TOP_DOWN()`, or "
        "`LAYOUT_LEFT_RIGHT()` — these cause parse errors.\n"
        "- Do NOT nest `Container_Boundary` inside `System_Boundary`.\n\n"
        "### Layout errors to fix:\n"
        "**Class diagrams:**\n"
        "- If `direction LR` is used AND there are ≥ 3 peer sibling classes at any "
        "level (e.g. multiple implementations of one interface), change to "
        "`direction TB` — `direction LR` stacks siblings into a tall column.\n"
        "- If `~~~` (invisible links) are used anywhere, REMOVE them immediately — "
        "they are NOT supported in Mermaid class diagrams and will crash the renderer.\n"
        "- If there are > 5 namespaces: merge the smallest ones into related "
        "neighbours until ≤ 5 remain.\n"
        "**Architecture diagrams (C4Container):**\n"
        "- If there are 4+ sibling `System_Boundary` blocks at the same nesting "
        "level: wrap peer sections inside ONE inner `System_Boundary` group to "
        "force a horizontal row.  E.g. merge all peer service boundaries into "
        "`System_Boundary(services, \"Services\") { ... }` nested inside the "
        "outer system boundary.\n"
        "- If plain `Rel(...)` calls are present: replace ALL of them with the "
        "appropriate directional variant (`Rel_D`, `Rel_R`, `Rel_L`, `Rel_U`).\n"
        "- If the diagram has > 12 containers: merge the most closely related "
        "ones (e.g. Activations + Loss + Optimizers → \"ML Components\").\n"
        "**Architecture diagrams (`architecture-beta`):**\n"
        "- **CRITICAL**: If the diagram shows 6+ separate service boxes (AuthService, CourseService, etc.) "
        "for a Spring Boot/Django/Rails app with MVC structure, it is COMPLETELY WRONG. "
        "Collapse ALL service classes into ONE \"Service Layer\" component. "
        "The Business Logic tier should have EXACTLY ONE service box, not 8 separate ones.\n"
        "- If connections lack explicit side specs, add them: "
        "`svc1:R --> L:svc2` not `svc1 --> svc2`.\n"
        "- If services are not grouped in tier-named groups, assign them using `in {group_id}` "
        "for user/app/data tiers.\n\n"
        f"{syntax_ref}\n"
        f"{context_section}\n\n"
        "---\n\n"
        "## Current Diagram Draft\n\n"
        f"```mermaid\n{diagram_content}\n```\n\n"
        "---\n\n"
        "Return the corrected Mermaid code block now.\n"
    )


# ============================================================================
# 6.  Render-Fix Prompt  (mmdc hard-failure → LLM must repair syntax)
# ============================================================================

def build_render_fix_prompt(
    broken_diagram: str,
    mmdc_error: str,
    diagram_type: str,
) -> str:
    """Build a LOUD prompt demanding the LLM fix a diagram that mmdc refused to render.

    Parameters
    ----------
    broken_diagram:
        The Mermaid source that failed rendering (raw, no fences needed).
    mmdc_error:
        The exact stderr/stdout output from mmdc.
    diagram_type:
        One of ``"class"``, ``"sequence"``, ``"architecture"`` — used to
        inject the relevant syntax reference.
    """
    syntax_ref = MERMAID_SYNTAX.get(diagram_type, "")
    return (
        "╔══════════════════════════════════════════════════════════════════╗\n"
        "║        !!!   CRITICAL RENDER FAILURE  !!!                      ║\n"
        "║  THE MERMAID DIAGRAM YOU PRODUCED IS COMPLETELY BROKEN.        ║\n"
        "║  mmdc REFUSED TO RENDER IT — IT IS NOT VALID MERMAID CODE.     ║\n"
        "║  YOU FAILED MISERABLY. NOW FIX YOUR MISTAKE.                   ║\n"
        "╚══════════════════════════════════════════════════════════════════╝\n\n"
        "You are a Mermaid.js expert. Your ONLY job right now is to fix the "
        "broken diagram below so that it renders without errors in the "
        "Mermaid CLI (mmdc).\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "BROKEN DIAGRAM (DO NOT COPY THIS AS-IS)\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"```mermaid\n{broken_diagram}\n```\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "EXACT ERROR OUTPUT FROM mmdc\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        f"```\n{mmdc_error}\n```\n\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n"
        "MANDATORY RULES — VIOLATING ANY OF THESE MEANS YOU FAILED AGAIN\n"
        "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━\n\n"
        "1. Fix the diagram so it renders — this may require structural changes\n"
        "   (e.g. changing `C4Context` → `C4Container` if Container elements\n"
        "   are present, or flattening nested boundaries).  Do not be afraid\n"
        "   to change the diagram type declaration when that is the root cause.\n"
        "2. The fixed diagram MUST render in mmdc with exit code 0.\n"
        "3. Output ONLY the fenced ```mermaid ... ``` block — NO prose, "
        "NO apologies, NO explanations, NO commentary.\n"
        "4. If a semicolon appears in message text, replace it with `#59;`.\n"
        "5. Do NOT use `::` qualified names in edges.\n"
        "6. Do NOT nest namespaces.\n"
        "7. For C4 diagrams: `Container`, `Container_Boundary`, `ContainerDb`\n"
        "   require `C4Container` as the diagram type — NOT `C4Context`.\n"
        "8. In flowchart/graph diagrams, inline comments (e.g. `node[Label] %% comment`) are NOT supported and '#' character inside comment lines breaks the parser. Comments must be on their own line starting with `%%` and must NOT contain '#'. Replace or strip '#' and split inline comments into separate lines.\n"
        "9. Do NOT use `else` inside `opt`, `loop`, or `par` blocks. Use `alt` blocks if you need `else` branches.\n\n"
        f"{syntax_ref}\n\n"
        "NOW PRODUCE THE FIXED DIAGRAM AND NOTHING ELSE:\n"
    )