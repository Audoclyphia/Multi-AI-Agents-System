"""
Ragas LLM Setup Module.

This module configures the LLM for Ragas evaluation metrics using OpenRouter API.
Uses OpenAI client with OpenRouter's OpenAI-compatible endpoint.
"""

import os
from typing import Optional
from dotenv import load_dotenv
from openai import OpenAI
from langchain_openai import ChatOpenAI
from ragas.llms import LangchainLLMWrapper

# Load environment variables
load_dotenv()

# OpenRouter base URL (OpenAI-compatible)
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"


def get_openrouter_api_key() -> str:
    """Get the OpenRouter API key from environment."""
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        raise ValueError("OPENROUTER_API_KEY environment variable is not set")
    return api_key


def get_openrouter_model() -> str:
    """Get the OpenRouter model for evaluation from environment."""
    # Use eval model if available, otherwise fall back to default model
    return os.getenv("OPENROUTER_EVAL_MODEL", os.getenv("OPENROUTER_MODEL", "meta-llama/llama-3.3-70b-instruct:free"))


def create_openai_client(api_key: Optional[str] = None) -> OpenAI:
    """
    Create an OpenAI client configured for OpenRouter.
    
    Args:
        api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY env var)
    
    Returns:
        OpenAI client configured for OpenRouter
    """
    _api_key = api_key or get_openrouter_api_key()
    
    return OpenAI(
        base_url=OPENROUTER_BASE_URL,
        api_key=_api_key,
        default_headers={
            "HTTP-Referer": "https://github.com/multi-ai-agents-system",
            "X-Title": "Multi-AI-Agents-System Tests"
        }
    )


def create_evaluation_llm(
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    temperature: float = 0.1,
):
    """
    Create an LLM instance for Ragas evaluation using OpenAI client with OpenRouter.
    
    Args:
        model: Model name (defaults to OPENROUTER_EVAL_MODEL env var)
        api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY env var)
        temperature: Temperature for generation (default: 0.1 for consistency)
    
    Returns:
        LangchainLLMWrapper instance compatible with Ragas metrics
    """
    _model = model or get_openrouter_model()
    _api_key = api_key or get_openrouter_api_key()
    
    # Create ChatOpenAI configured for OpenRouter
    langchain_llm = ChatOpenAI(
        model=_model,
        api_key=_api_key,
        base_url=OPENROUTER_BASE_URL,
        temperature=temperature,
        default_headers={
            "HTTP-Referer": "https://github.com/multi-ai-agents-system",
            "X-Title": "Multi-AI-Agents-System Tests"
        }
    )
    
    # Wrap with Ragas LangchainLLMWrapper for metric compatibility
    return LangchainLLMWrapper(langchain_llm)


def create_langchain_llm(
    model: Optional[str] = None,
    api_key: Optional[str] = None,
    temperature: float = 0.1,
):
    """
    Create a LangChain-compatible LLM instance for the API Agent.
    Uses OpenRouter through LangChain's ChatOpenAI.
    
    Args:
        model: Model name (defaults to OPENROUTER_MODEL env var)
        api_key: OpenRouter API key (defaults to OPENROUTER_API_KEY env var)
        temperature: Temperature for generation
    
    Returns:
        LangChain ChatOpenAI instance configured for OpenRouter
    """
    _model = model or os.getenv("OPENROUTER_MODEL", "arcee-ai/trinity-large-preview:free")
    _api_key = api_key or get_openrouter_api_key()
    
    llm = ChatOpenAI(
        model=_model,
        api_key=_api_key,
        base_url=OPENROUTER_BASE_URL,
        temperature=temperature,
        default_headers={
            "HTTP-Referer": "https://github.com/multi-ai-agents-system",
            "X-Title": "Multi-AI-Agents-System Tests"
        }
    )
    
    return llm


class OpenRouterConfig:
    """Configuration class for OpenRouter settings."""
    
    def __init__(self):
        load_dotenv()
        self.api_key = get_openrouter_api_key()
        self.model = os.getenv("OPENROUTER_MODEL", "arcee-ai/trinity-large-preview:free")
        self.eval_model = os.getenv("OPENROUTER_EVAL_MODEL", "meta-llama/llama-3.3-70b-instruct:free")
        self.base_url = OPENROUTER_BASE_URL
    
    def get_openai_client(self):
        """Get raw OpenAI client configured for OpenRouter."""
        return create_openai_client(self.api_key)
    
    def get_eval_llm(self, **kwargs):
        """Get LLM for evaluation metrics (wrapped for Ragas)."""
        return create_evaluation_llm(model=self.eval_model, **kwargs)
    
    def get_agent_llm(self, **kwargs):
        """Get LangChain LLM for the API Agent."""
        return create_langchain_llm(model=self.model, **kwargs)
