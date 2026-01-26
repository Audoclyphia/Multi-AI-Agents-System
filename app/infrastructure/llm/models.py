from typing import Optional
from functools import lru_cache

from chromadb.utils import embedding_functions
from langchain_huggingface import HuggingFaceEndpoint, ChatHuggingFace

from app.config.settings import get_settings


class LLMModel:
    _instance: Optional["LLMModel"] = None
    
    def __init__(self):
        settings = get_settings()
        
        # Get API token from settings
        api_token = settings.knowledge_graph.hf_token
        if not api_token:
            raise ValueError(
                "HuggingFace API token not configured. "
                "Set KNOWLEDGEGRAPH_HF_TOKEN in your environment."
            )
        
        # Get model from settings or use default
        model_id = getattr(settings.llm, 'model_name', "deepseek-ai/DeepSeek-V3.1-Terminus")
        
        endpoint = HuggingFaceEndpoint(
            repo_id=model_id,
            task="text-generation",
            huggingfacehub_api_token=api_token
        )
        
        self._llm = ChatHuggingFace(llm=endpoint)
        self._embeddings = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )
    
    def chat(self, prompt: str) -> str:
        """Send a prompt to the LLM and return the response."""
        if not prompt:
            raise ValueError("Prompt cannot be empty")
        response = self._llm.invoke(prompt)
        return response.content
    
    def get_embeddings(self):
        """Get the embedding function."""
        return self._embeddings
    
    def get_llm(self):
        """Get the underlying LLM instance."""
        return self._llm


@lru_cache()
def get_llm_model() -> LLMModel:
    """Get or create the singleton LLM model instance."""
    return LLMModel()