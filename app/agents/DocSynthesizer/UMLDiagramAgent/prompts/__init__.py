"""Prompt templates for the UML Diagram Agent."""

from .prompts import (
    build_system_prompt,
    build_gap_fill_user_prompt,
    build_generation_prompt,
    build_update_generation_prompt,
    build_validation_prompt,
    build_render_fix_prompt,
    GAP_FILL_SYSTEM_PROMPT,
    CONTEXT_VERIFICATION_PROMPT,
    _INTERNAL_TOOL_SOURCES,
)
from .mermaid import MERMAID_SYNTAX

__all__ = [
    "build_system_prompt",
    "build_gap_fill_user_prompt",
    "build_generation_prompt",
    "build_update_generation_prompt",
    "build_validation_prompt",
    "build_render_fix_prompt",
    "GAP_FILL_SYSTEM_PROMPT",
    "CONTEXT_VERIFICATION_PROMPT",
    "MERMAID_SYNTAX",
    "_INTERNAL_TOOL_SOURCES",
]
