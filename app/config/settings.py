import os
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
from functools import lru_cache


class RabbitMQSettings(BaseSettings):
    url: str = Field(default="amqp://localhost", alias="RABBITMQ_URL")
    task_queue: str = Field(default="ai_doc_tasks")
    result_queue: str = Field(default="ai_doc_results")
    prefetch_count: int = Field(default=1)

    class Config:
        env_prefix = "RABBITMQ_"


class LLMSettings(BaseSettings):
    """LLM provider configuration.

    Supported providers: ``huggingface`` (default), ``openrouter``, ``local``.
    """
    provider: str = Field(
        default="huggingface",
        description="LLM provider: huggingface | openrouter | local",
    )
    model_name: str = Field(
        default="deepseek-ai/DeepSeek-V3.1-Terminus",
        alias="LLM_MODEL",
    )
    temperature: float = Field(default=0.7)
    max_tokens: int = Field(default=4096)

    # --- HuggingFace ---
    hf_token: Optional[str] = Field(default=None, description="HuggingFace API token")

    # --- OpenRouter ---
    openrouter_api_key: Optional[str] = Field(default=None, description="OpenRouter API key")

    # --- Local (Ollama / vLLM) ---
    local_base_url: Optional[str] = Field(
        default="http://localhost:11434/v1",
        description="Base URL for a local OpenAI-compatible server",
    )

    class Config:
        env_prefix = "LLM_"
        populate_by_name = True


class LangchainSettings(BaseSettings):
    provider: str = Field(default="langchain")
    tracing_v2: bool = Field(default=True)
    api_key: Optional[str] = Field(default=None)
    project: str = Field(default="AutoDoc-AI")

    class Config:
        env_prefix = "LANGCHAIN_"


class KnowledgeGraphSettings(BaseSettings):
    neo4j_uri: Optional[str] = Field(default=None)
    neo4j_username: Optional[str] = Field(default=None)
    neo4j_password: Optional[str] = Field(default=None)
    neo4j_database: Optional[str] = Field(default=None)
    aura_instanceid: Optional[str] = Field(default=None)
    aura_instancename: Optional[str] = Field(default=None)

    class Config:
        env_prefix = "KNOWLEDGEGRAPH_"

class RelationalDBSettings(BaseSettings):
    """Supabase / PostgreSQL database."""
    url: Optional[str] = Field(default=None)
    username: Optional[str] = Field(default=None)
    password: Optional[str] = Field(default=None)
    database: Optional[str] = Field(default=None)

    class Config:
        env_prefix = "RELATIONALDB_"


class CheckpointSettings(BaseSettings):
    """LangGraph checkpoint persistence.

       backend: memory (default / dev) or postgres (prod).
    """
    backend: str = Field(default="memory", description="memory | postgres")
    postgres_uri: Optional[str] = Field(
        default=None,
        description="PostgreSQL connection string for PostgresSaver",
    )

    class Config:
        env_prefix = "CHECKPOINT_"


class MemoryStoreSettings(BaseSettings):
    """LangGraph BaseStore for long-term agent memory.

       backend: memory (default / dev) or postgres (prod).
    """
    backend: str = Field(default="memory", description="memory | postgres")
    postgres_uri: Optional[str] = Field(
        default=None,
        description="PostgreSQL connection string for PostgresStore",
    )

    class Config:
        env_prefix = "MEMORYSTORE_"


class Settings(BaseSettings):
    app_name: str = "Audoclyphia-AI"
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    rabbitmq: RabbitMQSettings = Field(default_factory=RabbitMQSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    knowledge_graph: KnowledgeGraphSettings = Field(default_factory=KnowledgeGraphSettings)
    langchain: LangchainSettings = Field(default_factory=LangchainSettings)
    relational_db: RelationalDBSettings = Field(default_factory=RelationalDBSettings)
    checkpoint: CheckpointSettings = Field(default_factory=CheckpointSettings)
    memory_store: MemoryStoreSettings = Field(default_factory=MemoryStoreSettings)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()