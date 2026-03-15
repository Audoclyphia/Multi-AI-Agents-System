"""
Manual smoke test for the UML Agent with a real LLM + KG.

For the full pytest suite (unit + integration), see tests/uml_agent/.
"""
import asyncio
import os
import sys
from typing import Any, Dict, List, Optional
from dotenv import load_dotenv
import pytest
# ---------------------------------------------------------------------------
# Ensure the project root is on sys.path so `app.*` imports resolve.
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.state import (
    UMLDiagramAgentState,
    DiagramSpec,
    DiagramType,
    DiagramsConfig,
)
# from app.agents.DocSynthesizer.UMLDiagramAgent.generators.architecture import 

from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.infrastructure.llm.provider import get_chat_model

load_dotenv()

def main():
    # model is from opentrouter
    model = get_chat_model(
        provider="openrouter",
        model= os.getenv("OPENROUTER_MODEL")
    )


    agent = UMLDiagramAgent(
        llm=model,
        knowledge_graph=Neo4jKG(),
    )

