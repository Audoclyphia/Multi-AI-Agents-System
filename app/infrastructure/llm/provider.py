"""
Configurable LLM Provider Factory.

Supports:
  - HuggingFace Inference API (default)
  - Local models (e.g. Qwen2.5-3B-Instruct via Ollama / vLLM)
  - OpenRouter (via ChatOpenAI with custom base_url)

Usage::

    from app.infrastructure.llm.provider import get_chat_model

    llm = get_chat_model()                          # uses settings defaults
    llm = get_chat_model(provider="openrouter")      # override provider
    llm = get_chat_model(model="qwen/qwen-2.5")     # override model
"""

from __future__ import annotations

import logging
from typing import Optional

from langchain_core.language_models import BaseChatModel

from app.config.settings import get_settings

logger = logging.getLogger(__name__)


def get_chat_model(
    *,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    temperature: Optional[float] = None,
    max_tokens: Optional[int] = None,
) -> BaseChatModel:
    """
    Factory that returns a ``BaseChatModel`` for the requested provider.

    Parameters are resolved in order:
      1. Explicit argument
      2. ``Settings.llm.*``
      3. Hard-coded default

    Returns:
        A ready-to-use ``BaseChatModel`` instance.
    """
    settings = get_settings()
    llm_cfg = settings.llm

    provider = (provider or llm_cfg.provider).lower()
    model = model or llm_cfg.model_name
    temperature = temperature if temperature is not None else llm_cfg.temperature
    max_tokens = max_tokens or llm_cfg.max_tokens

    logger.info("Creating LLM  provider=%s  model=%s", provider, model)

    if provider == "huggingface":
        return _build_huggingface(model, temperature, max_tokens)
    elif provider == "openrouter":
        return _build_openrouter(model, temperature, max_tokens)
    elif provider == "local":
        return _build_local(model, temperature, max_tokens)
    else:
        raise ValueError(
            f"Unknown LLM provider '{provider}'. "
            "Supported: huggingface, openrouter, local"
        )


# ---------------------------------------------------------------------------
# Provider builders
# ---------------------------------------------------------------------------

def _build_huggingface(
    model: str,
    temperature: float,
    max_tokens: int,
) -> BaseChatModel:
    """HuggingFace Inference API via ``langchain-huggingface``."""
    from langchain_huggingface import HuggingFaceEndpoint, ChatHuggingFace

    settings = get_settings()
    api_token = settings.llm.hf_token
    if not api_token:
        raise ValueError(
            "HuggingFace API token not configured. "
            "Set LLM_HF_TOKEN in your environment."
        )

    endpoint = HuggingFaceEndpoint(
        repo_id=model,
        task="text-generation",
        huggingfacehub_api_token=api_token,
        temperature=temperature,
        max_new_tokens=max_tokens,
    )
    return ChatHuggingFace(llm=endpoint)


def _build_openrouter(
    model: str,
    temperature: float,
    max_tokens: int,
) -> BaseChatModel:
    """OpenRouter via ``ChatOpenAI`` with a custom ``base_url``."""
    from langchain_openai import ChatOpenAI

    settings = get_settings()
    api_key = settings.llm.openrouter_api_key
    if not api_key:
        raise ValueError(
            "OpenRouter API key not configured. "
            "Set LLM_OPENROUTER_API_KEY in your environment."
        )

    return ChatOpenAI(
        model=model,
        openai_api_key=api_key,
        openai_api_base="https://openrouter.ai/api/v1",
        temperature=temperature,
        max_tokens=max_tokens,
    )


def _build_local(
    model: str,
    temperature: float,
    max_tokens: int,
) -> BaseChatModel:
    """Local model served via an OpenAI-compatible endpoint (Ollama, vLLM …)."""
    from langchain_openai import ChatOpenAI

    settings = get_settings()
    base_url = settings.llm.local_base_url or "http://localhost:11434/v1"

    return ChatOpenAI(
        model=model,
        openai_api_key="not-needed",
        openai_api_base=base_url,
        temperature=temperature,
        max_tokens=max_tokens,
    )