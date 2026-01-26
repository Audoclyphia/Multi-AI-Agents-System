from abc import ABC, abstractmethod
from typing import List, Optional, Any
import asyncio
from functools import wraps

from langchain_core.messages import BaseMessage
from langchain_core.language_models import BaseLanguageModel
from langchain_huggingface import HuggingFaceEndpoint, ChatHuggingFace

from app.config.settings import get_settings


def async_retry(max_retries: int = 3, delay: float = 1.0):
    """Decorator for async retry logic."""
    def decorator(func):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            last_exception = None
            for attempt in range(max_retries):
                try:
                    return await func(*args, **kwargs)
                except Exception as e:
                    last_exception = e
                    if attempt < max_retries - 1:
                        await asyncio.sleep(delay * (attempt + 1))
            raise last_exception
        return wrapper
    return decorator


class LLMProvider(ABC):
    """Abstract base class for LLM providers."""
    
    def __init__(self):
        self._model_name: str = "default"
        self._llm: Optional[BaseLanguageModel] = None
    
    @property
    def model_name(self) -> str:
        """Get the model name."""
        return self._model_name
    
    @abstractmethod
    async def acomplete(self, messages: List[BaseMessage]) -> Any:
        """Async complete method for generating responses."""
        pass
    
    @abstractmethod
    def complete(self, messages: List[BaseMessage]) -> Any:
        """Sync complete method for generating responses."""
        pass
    
    def _ensure_initialized(self) -> None:
        """Ensure the LLM is initialized."""
        if self._llm is None:
            raise RuntimeError(
                f"{self.__class__.__name__} not properly initialized. "
                "LLM instance is None."
            )


class HuggingFaceLLMProvider(LLMProvider):
    """HuggingFace implementation of LLM Provider."""
    
    def __init__(self, model_id: Optional[str] = None):
        super().__init__()
        settings = get_settings()
        
        # Get model from parameter, settings, or default
        self._model_name = model_id or getattr(
            settings.llm, 'model_name', 
            "deepseek-ai/DeepSeek-V3.1-Terminus"
        )
        
        # Get API token from settings
        api_token = settings.knowledge_graph.hf_token
        if not api_token:
            raise ValueError(
                "HuggingFace API token not configured. "
                "Set KNOWLEDGEGRAPH_HF_TOKEN in your environment."
            )
        
        endpoint = HuggingFaceEndpoint(
            repo_id=self._model_name,
            task="text-generation",
            huggingfacehub_api_token=api_token
        )
        self._llm = ChatHuggingFace(llm=endpoint)
    
    @async_retry(max_retries=3, delay=1.0)
    async def acomplete(self, messages: List[BaseMessage]) -> Any:
        """Async complete using HuggingFace model.
        
        Runs the sync method in a thread pool to avoid blocking.
        """
        self._ensure_initialized()
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.complete, messages)
    
    def complete(self, messages: List[BaseMessage]) -> Any:
        """Sync complete using HuggingFace model."""
        self._ensure_initialized()
        
        if not messages:
            raise ValueError("Messages list cannot be empty")
        
        return self._llm.invoke(messages)