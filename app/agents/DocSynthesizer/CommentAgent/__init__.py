"""Comment Agent — policy-based code comment generation.

Consumes precomputed KG Node data (uri, name, kind, summary,
code_snippet, metadata) and enforces documentation policy.
"""

from .commentAgent import CommentAgent
from .state import (
    CommentAgentState,
    CommentConfig,
    CommentStyle,
    CommentVerbosity,
    KGNodeData,
    CommentPatch,
    FileResult,
)

__all__ = [
    "CommentAgent",
    "CommentAgentState",
    "CommentConfig",
    "CommentStyle",
    "CommentVerbosity",
    "KGNodeData",
    "CommentPatch",
    "FileResult",
]