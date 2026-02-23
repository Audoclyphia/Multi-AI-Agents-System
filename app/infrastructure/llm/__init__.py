"""LLM infrastructure — configurable model factory."""

from app.infrastructure.llm.provider import get_chat_model

__all__ = ["get_chat_model"]
