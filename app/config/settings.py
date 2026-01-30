import os
from pydantic_settings import BaseSettings
from pydantic import Field
from typing import Optional
from functools import lru_cache

from app.infrastructure.knowledge_graph.provider import KnowledgeGraphProvider
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG


class RabbitMQSettings(BaseSettings):
    url: str = Field(default="amqp://localhost", alias="RABBITMQ_URL")
    task_queue: str = Field(default="ai_doc_tasks")
    result_queue: str = Field(default="ai_doc_results")
    prefetch_count: int = Field(default=1)

    class Config:
        env_prefix = "RABBITMQ_"


class LLMSettings(BaseSettings):
    provider: str = Field(default="openai")
    model_name: str = Field(default="gpt-4", alias="LLM_MODEL")
    temperature: float = Field(default=0.7)
    max_tokens: int = Field(default=4096)
    api_key: Optional[str] = Field(default=None)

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
    
    hf_token: Optional[str] = Field(default=None)
    database_url: Optional[str] = Field(default=None)
    neo4j_uri: Optional[str] = Field(default=None)
    neo4j_username: Optional[str] = Field(default=None)
    neo4j_password: Optional[str] = Field(default=None)
    neo4j_database: Optional[str] = Field(default=None)
    aura_instanceid: Optional[str] = Field(default=None)
    aura_instancename: Optional[str] = Field(default=None)
    provider: KnowledgeGraphProvider = Field(default=Neo4jKG)

    class Config:
        env_prefix = "KNOWLEDGEGRAPH_"


class Settings(BaseSettings):
    app_name: str = "AutoDoc-AI"
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")

    rabbitmq: RabbitMQSettings = Field(default_factory=RabbitMQSettings)
    llm: LLMSettings = Field(default_factory=LLMSettings)
    knowledge_graph: KnowledgeGraphSettings = Field(default_factory=KnowledgeGraphSettings)
    langchain: LangchainSettings = Field(default_factory=LangchainSettings)

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        extra = "ignore"


@lru_cache()
def get_settings() -> Settings:
    return Settings()


settings = get_settings()