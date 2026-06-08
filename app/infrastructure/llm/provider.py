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
from typing import Optional, Any, List

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatResult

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
        raw_llm = _build_huggingface(model, temperature, max_tokens)
    elif provider == "openrouter":
        raw_llm = _build_openrouter(model, temperature, max_tokens)
    elif provider == "local":
        raw_llm = _build_local(model, temperature, max_tokens)
    else:
        raise ValueError(
            f"Unknown LLM provider '{provider}'. "
            "Supported: huggingface, openrouter, local"
        )

    # Wrap raw LLM with context budget enforcement dynamically
    return ContextBudgetedLLM(
        wrapped=raw_llm,
        max_input_tokens=settings.llm.context_window,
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
    import os
    from langchain_openai import ChatOpenAI

    settings = get_settings()
    api_key = settings.llm.openrouter_api_key
    if not api_key:
        raise ValueError(
            "OpenRouter API key not configured. "
            "Set LLM_OPENROUTER_API_KEY in your environment."
        )

    # Dynamically resolve referer and app title to prevent hardcoding undeployed production domains
    app_title = getattr(settings, "app_name", "Audoclyphia-AI")
    referer = os.getenv("OPENROUTER_REFERER", "http://localhost:3000")

    headers = {}
    if referer:
        headers["HTTP-Referer"] = referer
    if app_title:
        headers["X-Title"] = app_title

    return ChatOpenAI(
        model=model,
        openai_api_key=api_key,
        openai_api_base="https://openrouter.ai/api/v1",
        temperature=temperature,
        max_tokens=max_tokens,
        max_retries=1,
        default_headers=headers if headers else None,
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


# ---------------------------------------------------------------------------
# Context Budgeted Wrapper
# ---------------------------------------------------------------------------

_CHARS_PER_TOKEN_FALLBACK = 3.5


def _estimate_tokens(text: str) -> int:
    """Estimate token count; uses tiktoken cl100k_base when available."""
    try:
        import tiktoken
        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(str(text)))
    except ImportError:
        return max(1, int(len(str(text)) / _CHARS_PER_TOKEN_FALLBACK))


def _count_message_tokens(messages: List[BaseMessage]) -> int:
    return sum(_estimate_tokens(m.content) for m in messages)


def _enforce_context_budget(messages: List[BaseMessage], max_tokens: int) -> List[BaseMessage]:
    """Drop oldest HumanMessage/AIMessage/ToolMessage entries until within budget."""
    from langchain_core.messages import SystemMessage

    total = _count_message_tokens(messages)
    if total <= max_tokens:
        return messages
    
    # Separate system messages (never truncated) from conversation history
    system_msgs = [m for m in messages if isinstance(m, SystemMessage)]
    history = [m for m in messages if not isinstance(m, SystemMessage)]

    system_tokens = _count_message_tokens(system_msgs)
    allowed = max_tokens - system_tokens

    # Drop from oldest history entries first
    original_len = len(messages)
    while history and _count_message_tokens(history) > allowed:
        history.pop(0)

    truncated_count = original_len - (len(system_msgs) + len(history))
    if truncated_count > 0:
        logger.warning(
            "Context budget exceeded (%d tokens) - truncated %d messages",
            total,
            truncated_count,
        )
    return system_msgs + history


class ContextBudgetedLLM(BaseChatModel):
    """Wraps any BaseChatModel and truncates oldest non-system messages when over budget."""
    
    wrapped: BaseChatModel
    max_input_tokens: int

    @property
    def _llm_type(self) -> str:
        return f"budgeted-{self.wrapped._llm_type}"

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[Any] = None,
        **kwargs: Any,
    ) -> ChatResult:
        budgeted_messages = _enforce_context_budget(messages, self.max_input_tokens)
        return self.wrapped._generate(budgeted_messages, stop=stop, run_manager=run_manager, **kwargs)

    async def _agenerate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[Any] = None,
        **kwargs: Any,
    ) -> ChatResult:
        budgeted_messages = _enforce_context_budget(messages, self.max_input_tokens)
        return await self.wrapped._agenerate(budgeted_messages, stop=stop, run_manager=run_manager, **kwargs)

    def bind_tools(
        self,
        tools: Any,
        **kwargs: Any,
    ) -> Any:
        """Delegate tool binding to the wrapped model and wrap the kwargs on self."""
        bound_wrapped = self.wrapped.bind_tools(tools, **kwargs)
        # bound_wrapped is a RunnableBinding holding the tools in its kwargs.
        # We bind those same kwargs to self so that context budgeting is preserved.
        return self.bind(**bound_wrapped.kwargs)