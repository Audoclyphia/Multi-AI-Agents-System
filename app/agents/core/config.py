from typing import Optional
from pydantic_settings import BaseSettings
from dotenv import load_dotenv
import os

# Load environment variables from .env file
load_dotenv()

class Settings(BaseSettings):
    # LangSmith Configuration
    LANGCHAIN_TRACING_V2: bool = os.getenv("LANGCHAIN_TRACING_V2", True)
    LANGCHAIN_API_KEY: Optional[str] = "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"
    LANGCHAIN_PROJECT: str = os.getenv("LANGCHAIN_PROJECT", "AutoDoc-AI") 
    RABBITMQ_URL: str = os.getenv("RABBITMQ_URL", "amqp://guest:guest@localhost:5672/")
    
    hf_token: str
    database_url: Optional[str] = None 
    NEO4J_URI: str
    NEO4J_USERNAME: str
    NEO4J_PASSWORD: str
    NEO4J_DATABASE: str
    AURA_INSTANCEID: str
    AURA_INSTANCENAME: str
    
    class Config:
        env_file = ".env"
