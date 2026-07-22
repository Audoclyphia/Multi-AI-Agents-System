import os
from pathlib import Path
from functools import lru_cache
from typing import Optional

from pydantic import AliasChoices, Field, ConfigDict, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Load .env into os.environ BEFORE any BaseSettings subclass is instantiated.
# Nested BaseSettings models can only read from os.environ, not from the
# parent's env_file, so this is essential for correct env-var resolution.
try:
    from dotenv import load_dotenv

    _env_path = Path(__file__).resolve().parents[2] / ".env"
    load_dotenv(_env_path, override=False)
except ImportError:
    pass  # python-dotenv is optional; env vars must then be set externally

try:
    import yaml
    # Config path resolution order:
    # 1. Explicit override via CONFIG_PATH env var
    # 2. app/config/config.yaml (next to this file)
    # 3. Legacy repo-root config.yaml for backward compatibility
    _env_override = os.environ.get("CONFIG_PATH")
    candidates = []
    if _env_override:
        candidates.append(Path(_env_override))
    candidates.append(Path(__file__).resolve().parent / "config.yaml")
    candidates.append(Path(__file__).resolve().parents[2] / "config.yaml")

    for _config_path in candidates:
        try:
            _config_path = Path(_config_path)
            if _config_path.exists():
                with open(_config_path, "r", encoding="utf-8") as f:
                    config_data = yaml.safe_load(f) or {}
                    for k, v in config_data.items():
                        if k.upper() not in os.environ:
                            if isinstance(v, bool):
                                os.environ[k.upper()] = str(v).lower()
                            else:
                                os.environ[k.upper()] = str(v)
                break
        except Exception:
            # Ignore malformed files or permission issues and try next candidate
            continue
except ImportError:
    pass


class RabbitMQSettings(BaseSettings):
    url: str = Field(
        default="amqp://localhost",
        validation_alias=AliasChoices("RABBITMQ_URL"),
    )
    input_queue: str = Field(default="audoc_generation")
    output_queue: str = Field(default="audoc_results")
    backend_queue: str = Field(default="audoc_backend")
    prefetch_count: int = Field(default=10)
    retry_delay_seconds: int = Field(default=5)

    model_config = SettingsConfigDict(
        env_prefix="RABBITMQ_",
        populate_by_name=True,
    )


class LLMSettings(BaseSettings):
    """LLM provider configuration.

    Supported providers: ``huggingface`` (default), ``openrouter``, ``local``.
    """
    provider: str = Field(
        default="openrouter",
        description="LLM provider: openrouter",
    )
    model_name: str = Field(
        default="google/gemini-2.5-flash-lite",
        validation_alias=AliasChoices("LLM_MODEL", "LLM_MODEL_NAME", "OPENROUTER_MODEL"),
    )
    temperature: float = Field(default=0.7)
    max_tokens: int = Field(default=16_384)
    context_window: int = Field(
        default=128_000,
        description="Max INPUT tokens allowed per request. Enforced client-side before sending.",
    )

    # --- Embeddings ---
    embedding_model_name: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_MODEL_NAME", "LLM_EMBEDDING_MODEL_NAME"),
        description="HuggingFace sentence-transformer name used for semantic search.",
    )

    # --- HuggingFace ---
    hf_token: Optional[str] = Field(default=None, description="HuggingFace API token")

    # --- OpenRouter ---
    openrouter_api_key: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("OPENROUTER_API_KEY", "LLM_OPENROUTER_API_KEY"),
        description="OpenRouter API key",
    )

    # --- Local (Ollama / vLLM) ---
    local_base_url: Optional[str] = Field(
        default="http://localhost:11434/v1",
        description="Base URL for a local OpenAI-compatible server",
    )

    model_config = SettingsConfigDict(
        env_prefix="LLM_",
        populate_by_name=True,
    )


class LangchainSettings(BaseSettings):
    provider: str = Field(default="langchain")
    tracing_v2: bool = Field(default=True)
    api_key: Optional[str] = Field(
        default=None,
        # Accept both LANGCHAIN_API_KEY and LANGSMITH_API_KEY
        validation_alias=AliasChoices("LANGCHAIN_API_KEY", "LANGSMITH_API_KEY"),
    )
    project: str = Field(default="audoclyphia-agents")

    model_config = SettingsConfigDict(
        env_prefix="LANGCHAIN_",
        populate_by_name=True,
    )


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
    neo4j_query_timeout_seconds: float = Field(
        default=30.0,
        validation_alias=AliasChoices(
            "NEO4J_QUERY_TIMEOUT_SECONDS",
            "KNOWLEDGEGRAPH_NEO4J_QUERY_TIMEOUT_SECONDS",
        ),
        description="Timeout for async Neo4j query calls. Use 0 to disable timeout.",
    )
    neo4j_max_query_retries: int = Field(
        default=2,
        validation_alias=AliasChoices(
            "NEO4J_MAX_QUERY_RETRIES",
            "KNOWLEDGEGRAPH_NEO4J_MAX_QUERY_RETRIES",
        ),
        description="Number of retries for transient Neo4j query errors.",
    )
    neo4j_query_retry_backoff_seconds: float = Field(
        default=0.25,
        validation_alias=AliasChoices(
            "NEO4J_QUERY_RETRY_BACKOFF_SECONDS",
            "KNOWLEDGEGRAPH_NEO4J_QUERY_RETRY_BACKOFF_SECONDS",
        ),
        description="Base backoff delay between Neo4j retry attempts.",
    )
    neo4j_bootstrap_schema: bool = Field(
        default=False,
        validation_alias=AliasChoices(
            "NEO4J_BOOTSTRAP_SCHEMA",
            "KNOWLEDGEGRAPH_NEO4J_BOOTSTRAP_SCHEMA",
        ),
        description="When enabled, attempts idempotent KG index/constraint bootstrap on startup.",
    )
    aura_instanceid: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("AURA_INSTANCEID", "KNOWLEDGEGRAPH_AURA_INSTANCEID"),
    )
    aura_instancename: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("AURA_INSTANCENAME", "KNOWLEDGEGRAPH_AURA_INSTANCENAME"),
    )

    model_config = SettingsConfigDict(
        env_prefix="KNOWLEDGEGRAPH_",
        populate_by_name=True,
    )

    embedding_model: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("EMBEDDING_MODEL_NAME", "KNOWLEDGEGRAPH_EMBEDDING_MODEL"),
    )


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

    model_config = SettingsConfigDict(
        env_prefix="RELATIONALDB_",
        populate_by_name=True,
    )


class CheckpointSettings(BaseSettings):
    """LangGraph checkpoint persistence.

       backend: memory (default / dev) or postgres (prod).
    """
    backend: str = Field(default="memory", description="memory | postgres")
    postgres_uri: Optional[str] = Field(
        default=None,
        description="PostgreSQL connection string for PostgresSaver",
    )

    model_config = SettingsConfigDict(env_prefix="CHECKPOINT_")


class MemoryStoreSettings(BaseSettings):
    """LangGraph BaseStore for long-term agent memory.

       backend: memory (default / dev) or postgres (prod).
    """
    backend: str = Field(default="memory", description="memory | postgres")
    postgres_uri: Optional[str] = Field(
        default=None,
        validation_alias=AliasChoices("MEMORYSTORE_POSTGRES_URI", "DATABASE_URL"),
        description="PostgreSQL connection string for SupabaseMemoryStore. "
                    "Falls back to DATABASE_URL if MEMORYSTORE_POSTGRES_URI is not set.",
    )

    model_config = SettingsConfigDict(env_prefix="MEMORYSTORE_")


class LangMemSettings(BaseSettings):
    """Settings for LangMem agent memory client."""
    api_url: Optional[str] = Field(default=None, validation_alias=AliasChoices("LANGMEM_API_URL"))
    api_key: Optional[str] = Field(default=None, validation_alias=AliasChoices("LANGMEM_API_KEY"))

    model_config = SettingsConfigDict(env_prefix="LANGMEM_")


class DocumentationHeuristicsSettings(BaseSettings):
    """Heuristic thresholds for documentation generation based on KG node counts."""
    
    # Normalized node count thresholds (based on production statistics)
    tiny_repo_max_nodes: int = Field(
        default=60,
        validation_alias=AliasChoices("TINY_REPO_MAX_NODES"),
        description="Max nodes for 'tiny' repo classification"
    )
    small_repo_max_nodes: int = Field(
        default=200,
        validation_alias=AliasChoices("SMALL_REPO_MAX_NODES"),
        description="Max nodes for 'small' repo classification"
    )
    medium_repo_max_nodes: int = Field(
        default=400,
        validation_alias=AliasChoices("MEDIUM_REPO_MAX_NODES"),
        description="Max nodes for 'medium' repo classification"
    )
    
    # Diagram caps by repo size (README is always generated separately)
    tiny_repo_max_diagrams: int = Field(
        default=2,
        validation_alias=AliasChoices("TINY_REPO_MAX_DIAGRAMS"),
        description="Max diagrams for tiny repos (≤60 nodes): 1 class + 1 sequence max"
    )
    small_repo_max_diagrams: int = Field(
        default=3,
        validation_alias=AliasChoices("SMALL_REPO_MAX_DIAGRAMS"),
        description="Max diagrams for small repos (60-200 nodes)"
    )
    medium_repo_max_diagrams: int = Field(
        default=5,
        validation_alias=AliasChoices("MEDIUM_REPO_MAX_DIAGRAMS"),
        description="Max diagrams for medium repos (200-400 nodes)"
    )
    large_repo_max_diagrams: int = Field(
        default=8,
        validation_alias=AliasChoices("LARGE_REPO_MAX_DIAGRAMS"),
        description="Max diagrams for large repos (≥400 nodes)"
    )
    
    # Markdown caps by repo size (excluding README which is always generated)
    tiny_repo_max_markdowns: int = Field(
        default=1,
        validation_alias=AliasChoices("TINY_REPO_MAX_MARKDOWNS"),
        description="Max additional markdown files for tiny repos (≤60 nodes, e.g., CONTRIBUTING.md)"
    )
    small_repo_max_markdowns: int = Field(
        default=2,
        validation_alias=AliasChoices("SMALL_REPO_MAX_MARKDOWNS"),
        description="Max additional markdown files for small repos (60-200 nodes)"
    )
    medium_repo_max_markdowns: int = Field(
        default=4,
        validation_alias=AliasChoices("MEDIUM_REPO_MAX_MARKDOWNS"),
        description="Max additional markdown files for medium repos (200-400 nodes)"
    )
    large_repo_max_markdowns: int = Field(
        default=6,
        validation_alias=AliasChoices("LARGE_REPO_MAX_MARKDOWNS"),
        description="Max additional markdown files for large repos (≥400 nodes)"
    )
    
    # Minimum diagrams by repo size (flexible, not hard types)
    tiny_repo_min_diagrams: int = Field(
        default=1,
        validation_alias=AliasChoices("TINY_REPO_MIN_DIAGRAMS"),
        description="Minimum diagrams for tiny repos (≤60 nodes)"
    )
    small_repo_min_diagrams: int = Field(
        default=1,
        validation_alias=AliasChoices("SMALL_REPO_MIN_DIAGRAMS"),
        description="Minimum diagrams for small repos (60-200 nodes)"
    )
    medium_repo_min_diagrams: int = Field(
        default=2,
        validation_alias=AliasChoices("MEDIUM_REPO_MIN_DIAGRAMS"),
        description="Minimum diagrams for medium repos (200-400 nodes)"
    )
    large_repo_min_diagrams: int = Field(
        default=3,
        validation_alias=AliasChoices("LARGE_REPO_MIN_DIAGRAMS"),
        description="Minimum diagrams for large repos (≥400 nodes)"
    )
    
    # Minimum markdowns by repo size (excluding README)
    tiny_repo_min_markdowns: int = Field(
        default=0,
        validation_alias=AliasChoices("TINY_REPO_MIN_MARKDOWNS"),
        description="Minimum additional markdown files for tiny repos"
    )
    small_repo_min_markdowns: int = Field(
        default=0,
        validation_alias=AliasChoices("SMALL_REPO_MIN_MARKDOWNS"),
        description="Minimum additional markdown files for small repos"
    )
    medium_repo_min_markdowns: int = Field(
        default=1,
        validation_alias=AliasChoices("MEDIUM_REPO_MIN_MARKDOWNS"),
        description="Minimum additional markdown files for medium repos"
    )
    large_repo_min_markdowns: int = Field(
        default=2,
        validation_alias=AliasChoices("LARGE_REPO_MIN_MARKDOWNS"),
        description="Minimum additional markdown files for large repos"
    )
    
    # Minimum code nodes to generate diagrams (config-only repos get README only)
    min_code_nodes_for_diagrams: int = Field(
        default=3,
        validation_alias=AliasChoices("MIN_CODE_NODES_FOR_DIAGRAMS"),
        description="Minimum CLASS/FUNCTION nodes required to generate diagrams"
    )
    
    model_config = SettingsConfigDict(env_prefix="DOC_HEURISTICS_")


class Settings(BaseSettings):
    app_name: str = "Audoclyphia-AI"
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    @field_validator('debug', mode='before')
    @classmethod
    def parse_debug(cls, v):
        """Parse debug field from various input types."""
        if isinstance(v, bool):
            return v
        if isinstance(v, str):
            v_lower = v.lower().strip()
            if v_lower in ('true', '1', 'yes', 'on'):
                return True
            if v_lower in ('false', '0', 'no', 'off'):
                return False
            # If it's a log level string like 'WARN', 'INFO', etc., default to False
            # This handles the case where DEBUG is mistakenly set to a log level
            return False
        return bool(v)

    project_readme_debounce_minutes: int = Field(
        default=10,
        validation_alias=AliasChoices("PROJECT_README_DEBOUNCE_MINUTES"),
        description="Minimum minutes between project-level README generations.",
    )

    graph_recursion_limit: int = Field(
        default=200,
        validation_alias=AliasChoices("GRAPH_RECURSION_LIMIT"),
        description="Max LangGraph steps per graph invocation. CommentAgent needs ~10 steps per node x max nodes per run.",
    )

    max_artifact_plan_size: int = Field(
        default=10,
        validation_alias=AliasChoices("MAX_ARTIFACT_PLAN_SIZE"),
        description="Max number of markdown docs generated per run. README.md is always index 0.",
    )

    artifacts_root: str = Field(
        default="tests/artifacts/orchestrator",
        validation_alias=AliasChoices("ARTIFACTS_ROOT"),
        description="Directory where CLEAR metrics and other artifacts will be saved.",
    )

    rabbitmq: RabbitMQSettings = Field(default_factory=RabbitMQSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    knowledge_graph: KnowledgeGraphSettings = Field(default_factory=KnowledgeGraphSettings)
    langchain: LangchainSettings = Field(default_factory=LangchainSettings)
    relational_db: RelationalDBSettings = Field(default_factory=RelationalDBSettings)
    checkpoint: CheckpointSettings = Field(default_factory=CheckpointSettings)
    memory_store: MemoryStoreSettings = Field(default_factory=MemoryStoreSettings)
    langmem: LangMemSettings = Field(default_factory=LangMemSettings)
    documentation_heuristics: DocumentationHeuristicsSettings = Field(
        default_factory=DocumentationHeuristicsSettings
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()


def _apply_langsmith_env(s: Settings) -> None:
    """Push LangSmith settings into os.environ so the SDK picks them up.

    LangChain/LangSmith SDK reads directly from ``os.environ`` at import
    time, so Pydantic model values must be mirrored there explicitly.
    ``override=False`` means already-set vars (e.g. from a real shell env)
    are never clobbered.
    """
    def _set(key: str, value: str) -> None:
        if key not in os.environ and value:
            os.environ[key] = value

    lc = s.langchain
    # Only set tracing if not explicitly disabled (e.g., by pytest)
    if "LANGCHAIN_TRACING_V2" not in os.environ:
        _set("LANGCHAIN_TRACING_V2", str(lc.tracing_v2).lower())
    if lc.api_key:
        _set("LANGCHAIN_API_KEY", lc.api_key)
    _set("LANGCHAIN_PROJECT", lc.project)

    lm = s.langmem
    if lm.api_key:
        _set("LANGMEM_API_KEY", lm.api_key)
    if lm.api_url:
        _set("LANGMEM_API_URL", lm.api_url)


_apply_langsmith_env(settings)