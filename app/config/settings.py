import os
from pathlib import Path
from functools import lru_cache
from typing import Optional

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings

# Load .env into os.environ BEFORE any BaseSettings subclass is instantiated.
# Nested BaseSettings models can only read from os.environ, not from the
# parent's env_file, so this is essential for correct env-var resolution.
try:
    from dotenv import load_dotenv

    _env_path = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(_env_path, override=False)
except ImportError:
    pass  # python-dotenv is optional; env vars must then be set externally


class RabbitMQSettings(BaseSettings):
    url: str = Field(
        default="amqp://localhost",
        validation_alias=AliasChoices("RABBITMQ_URL", "RABBITMQ_URL"),
    )
    task_queue: str = Field(default="ai_doc_tasks")
    result_queue: str = Field(default="ai_doc_results")
    prefetch_count: int = Field(default=1)

    class Config:
        env_prefix = "RABBITMQ_"
        populate_by_name = True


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
        validation_alias=AliasChoices("LLM_MODEL", "LLM_MODEL_NAME"),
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
    neo4j_uri: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("NEO4J_URI", "KNOWLEDGEGRAPH_NEO4J_URI"),
    )
    neo4j_username: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("NEO4J_USERNAME", "KNOWLEDGEGRAPH_NEO4J_USERNAME"),
    )
    neo4j_password: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("NEO4J_PASSWORD", "KNOWLEDGEGRAPH_NEO4J_PASSWORD"),
    )
    neo4j_database: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("NEO4J_DATABASE", "KNOWLEDGEGRAPH_NEO4J_DATABASE"),
    )
    aura_instanceid: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("AURA_INSTANCEID", "KNOWLEDGEGRAPH_AURA_INSTANCEID"),
    )
    aura_instancename: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("AURA_INSTANCENAME", "KNOWLEDGEGRAPH_AURA_INSTANCENAME"),
    )

    class Config:
        env_prefix = "KNOWLEDGEGRAPH_"
        populate_by_name = True

class RelationalDBSettings(BaseSettings):
    """Supabase / PostgreSQL database.

    Primary: ``DATABASE_URL`` (full connection string from .env).
    Fallback: individual ``RELATIONALDB_HOST``, ``RELATIONALDB_PORT``,
    ``RELATIONALDB_USERNAME``, ``RELATIONALDB_PASSWORD``, ``RELATIONALDB_DATABASE``
    fields for manual URI construction.
    """
    database_url: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("DATABASE_URL", "RELATIONALDB_DATABASE_URL"),
        description="Full PostgreSQL connection string (preferred).",
    )
    host: Optional[str] = Field(default=None)
    port: int = Field(default=5432)
    username: Optional[str] = Field(default=None)
    password: Optional[str] = Field(default=None)
    database: Optional[str] = Field(default=None)

    def get_connection_string(self) -> Optional[str]:
        """Return a usable connection string, preferring ``database_url``."""
        if self.database_url:
            return self.database_url
        if self.host and self.username and self.password and self.database:
            return (
                f"postgresql://{self.username}:{self.password}"
                f"@{self.host}:{self.port}/{self.database}"
            )
        return None

    class Config:
        env_prefix = "RELATIONALDB_"
        populate_by_name = True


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