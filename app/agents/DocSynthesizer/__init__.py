"""DocSynthesizer - sub-orchestrator for documentation generation."""

from .nodes import build_placeholders
from .state import (
    ContextChunk,
    DiagramPlaceholder,
    DiagramSpec,
    DocSynthesizerState,
    KGSchemaInfo,
    KG_SCHEMA,
    RepositoryContext,
)

__all__ = [
    "ContextChunk",
    "DocSynthesizerAgent",
    "DocSynthesizerState",
    "DiagramPlaceholder",
    "DiagramSpec",
    "KGSchemaInfo",
    "KG_SCHEMA",
    "RepositoryContext",
    "build_placeholders",
]


def __getattr__(name: str):
    if name == "DocSynthesizerAgent":
        from .doc_synthesizer_agent import DocSynthesizerAgent

        return DocSynthesizerAgent
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
