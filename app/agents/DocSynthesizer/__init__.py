"""DocSynthesizer - sub-orchestrator for documentation generation."""

from .doc_synthesizer_agent import DocSynthesizerAgent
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
