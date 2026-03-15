"""Per-diagram-type strategies (retrieval, guidance, context checks).

Each sub-module is a self-contained *strategy* that bundles:

- ``GENERATION_GUIDANCE``   — text injected into the system prompt.
- ``get_retrieval_calls()`` — deterministic KG queries for this type.
- ``is_context_sufficient()`` — lightweight sanity check before
  sending the context to the LLM.

``STRATEGY_REGISTRY`` maps ``DiagramType`` → ``DiagramStrategy`` so
the shared pipeline in ``nodes.py`` can dispatch without importing
concrete strategies.

To add a new diagram type:
1. Create ``generators/<type>.py`` following the existing modules.
2. Register it in ``STRATEGY_REGISTRY`` below.
"""
from __future__ import annotations

from typing import Dict

from ..state import DiagramType, DiagramStrategy

from .class_ import (
    get_retrieval_calls as class_retrieval,
    is_context_sufficient as class_ctx_check,
    is_affected_by_changes as class_affected,
    GENERATION_GUIDANCE as CLASS_GUIDANCE,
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
)


# --------------------------------------------------------------------------
# Registry
# --------------------------------------------------------------------------
STRATEGY_REGISTRY: Dict[DiagramType, DiagramStrategy] = {
    DiagramType.CLASS: DiagramStrategy(
        get_retrieval_calls=class_retrieval,
        generation_guidance=CLASS_GUIDANCE,
        is_context_sufficient=class_ctx_check,
        is_affected_by_changes=class_affected,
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
    ),
}

__all__ = [
    "STRATEGY_REGISTRY",
]
