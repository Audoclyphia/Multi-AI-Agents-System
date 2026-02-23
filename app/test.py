"""Smoke test  -  verify imports work after refactor."""

from app.config.settings import get_settings
from app.infrastructure.llm.provider import get_chat_model
from app.agents.orchestrator import OrchestratorAgent
from app.agents.DocSynthesizer import DocSynthesizerAgent
from app.agents.DocSynthesizer.readmeAgent import ReadmeAgent

print("All imports OK")
print(f"Settings app_name: {get_settings().app_name}")
