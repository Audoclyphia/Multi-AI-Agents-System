"""
DEPRECATED — Use ``app.infrastructure.llm.provider.get_chat_model()`` instead.

This module is kept as a thin compatibility shim. It will be removed in a
future release.
"""

from app.infrastructure.llm.provider import get_chat_model

__all__ = ["get_chat_model"]