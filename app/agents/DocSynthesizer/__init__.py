"""DocSynthesizer - sub-orchestrator for documentation generation."""

from .doc_synthesizer_agent import DocSynthesizerAgent, build_placeholders
from .state import DiagramPlaceholder, DiagramSpec, DocSynthesizerState

__all__ = [
    "DocSynthesizerAgent",
    "DocSynthesizerState",
    "DiagramPlaceholder",
    "DiagramSpec",
    "build_placeholders",
]
