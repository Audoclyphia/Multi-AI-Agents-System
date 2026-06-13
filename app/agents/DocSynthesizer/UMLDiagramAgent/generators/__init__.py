"""Per-diagram-type strategies (retrieval, guidance, context checks).

Each sub-module is a self-contained *strategy* that bundles:

- ``GENERATION_GUIDANCE``   — text injected into the system prompt.
- ``get_retrieval_calls()`` — deterministic KG queries for this type.
- ``is_context_sufficient()`` — lightweight sanity check before
  sending the context to the LLM.

``STRATEGY_REGISTRY`` maps ``DiagramType`` → ``DiagramStrategy`` so
the shared pipeline in ``nodes.py`` can dispatch without importing
concrete strategies.

``PROMPT_BUILDER_REGISTRY`` maps ``DiagramSyntax`` → a shared
``DiagramPromptBuilder`` singleton.  Use ``get_prompt_builder()``
to resolve the right builder from a ``DiagramSpec`` or a syntax string.

To add a new diagram type:
1. Create ``generators/<type>.py`` following the existing modules.
2. Register it in ``STRATEGY_REGISTRY`` below.

To add a new rendering syntax:
1. Create ``generators/<syntax>.py`` implementing ``DiagramPromptBuilder``.
2. Add it to ``DiagramSyntax`` in ``state.py``.
3. Register it in ``PROMPT_BUILDER_REGISTRY`` below.
"""
from __future__ import annotations

from typing import Dict

from ..state import DiagramSyntax, DiagramSpec, DiagramType, DiagramStrategy

from .class_ import (
    get_retrieval_calls as class_retrieval,
    is_context_sufficient as class_ctx_check,
    is_affected_by_changes as class_affected,
    GENERATION_GUIDANCE as CLASS_GUIDANCE,
    SYNTAX_RULES as CLASS_SYNTAX_RULES,
)
from .sequence import (
    get_retrieval_calls as sequence_retrieval,
    is_context_sufficient as sequence_ctx_check,
    is_affected_by_changes as sequence_affected,
    GENERATION_GUIDANCE as SEQUENCE_GUIDANCE,
)
from .architecture import (
    get_retrieval_calls as architecture_retrieval,
    is_context_sufficient as architecture_ctx_check,
    is_affected_by_changes as architecture_affected,
    GENERATION_GUIDANCE as ARCHITECTURE_GUIDANCE,
    SYNTAX_RULES as ARCHITECTURE_SYNTAX_RULES,
)
from .base import DiagramPromptBuilder
from .mermaid import MermaidGenerator
from .plantuml import PlantUMLGenerator


# --------------------------------------------------------------------------
# Strategy registry  (DiagramType → retrieval / guidance / context logic)
# --------------------------------------------------------------------------
STRATEGY_REGISTRY: Dict[DiagramType, DiagramStrategy] = {
    DiagramType.CLASS: DiagramStrategy(
        get_retrieval_calls=class_retrieval,
        generation_guidance=CLASS_GUIDANCE,
        is_context_sufficient=class_ctx_check,
        is_affected_by_changes=class_affected,
        syntax_rules=CLASS_SYNTAX_RULES, 
    ),
    DiagramType.SEQUENCE: DiagramStrategy(
        get_retrieval_calls=sequence_retrieval,
        generation_guidance=SEQUENCE_GUIDANCE,
        is_context_sufficient=sequence_ctx_check,
        is_affected_by_changes=sequence_affected,
    ),
    DiagramType.ARCHITECTURE: DiagramStrategy(
        get_retrieval_calls=architecture_retrieval,
        generation_guidance=ARCHITECTURE_GUIDANCE,
        is_context_sufficient=architecture_ctx_check,
        is_affected_by_changes=architecture_affected,
        syntax_rules=ARCHITECTURE_SYNTAX_RULES,
    ),
}


# --------------------------------------------------------------------------
# Prompt-builder registry  (DiagramSyntax → DiagramPromptBuilder singleton)
# --------------------------------------------------------------------------

# Singletons — instantiated once and shared across all lanes.
_MERMAID_BUILDER = MermaidGenerator()
_PLANTUML_BUILDER = PlantUMLGenerator()

PROMPT_BUILDER_REGISTRY: Dict[DiagramSyntax, DiagramPromptBuilder] = {
    DiagramSyntax.MERMAID:  _MERMAID_BUILDER,
    DiagramSyntax.PLANTUML: _PLANTUML_BUILDER,
}

_DEFAULT_BUILDER: DiagramPromptBuilder = _MERMAID_BUILDER


def get_prompt_builder(spec_or_syntax: "DiagramSpec | DiagramSyntax | str | None") -> DiagramPromptBuilder:
    """Factory function: return the correct ``DiagramPromptBuilder`` for a spec.

    Resolves in order:
    1. If *spec_or_syntax* is a ``DiagramSpec`` dict, read its ``syntax`` field.
    2. If it is a ``DiagramSyntax`` enum value or a plain string, use it directly.
    3. Falls back to ``MermaidGenerator`` (backwards-compatible default).

    Parameters
    ----------
    spec_or_syntax:
        A ``DiagramSpec`` TypedDict, a ``DiagramSyntax`` enum member, a raw
        syntax string (``"mermaid"`` / ``"plantuml"``), or ``None``.

    Returns
    -------
    DiagramPromptBuilder
        Shared singleton for the resolved syntax.
    """
    syntax: DiagramSyntax | None = None

    if isinstance(spec_or_syntax, dict):
        # DiagramSpec — read the optional ``syntax`` field
        raw = spec_or_syntax.get("syntax")
        if raw is not None:
            syntax = DiagramSyntax(raw) if isinstance(raw, str) else raw
    elif isinstance(spec_or_syntax, DiagramSyntax):
        syntax = spec_or_syntax
    elif isinstance(spec_or_syntax, str):
        try:
            syntax = DiagramSyntax(spec_or_syntax)
        except ValueError:
            syntax = None

    return PROMPT_BUILDER_REGISTRY.get(syntax, _DEFAULT_BUILDER)  # type: ignore[arg-type]


__all__ = [
    "STRATEGY_REGISTRY",
    "PROMPT_BUILDER_REGISTRY",
    "DiagramPromptBuilder",
    "get_prompt_builder",
]
