"""Audoclyphia AI  -  FastAPI application entry-point."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import Any, Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config.settings import get_settings
from app.config.logging import setup_logging

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------

setup_logging()
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Global singletons initialised at startup
# ---------------------------------------------------------------------------

settings = get_settings()

# Optional LangSmith tracing
if settings.langchain.api_key:
    os.environ.setdefault("LANGCHAIN_TRACING_V2", str(settings.langchain.tracing_v2))
    os.environ.setdefault("LANGCHAIN_API_KEY", settings.langchain.api_key)
    os.environ.setdefault("LANGCHAIN_PROJECT", settings.langchain.project)


# ---------------------------------------------------------------------------
# Agent stack factory
# ---------------------------------------------------------------------------

def build_agent_stack(
    llm: Any,
    checkpointer: Any,
    store: Any,
    knowledge_graph: Optional[Any] = None,
) -> Any:
    """Build and wire the full agent stack.

    Returns
    -------
    OrchestratorAgent
        Orchestrator with DocSynthesizer and ChangelogComposer registered.

    Notes
    -----
    ``knowledge_graph`` is optional at startup.
    For production, pass a ``Neo4jKG(repo_id=...)`` instance created per
    incoming task so agents have full KG access.  Without it they fall back
    to LLM-only generation.
    """
    from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
    from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
    from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
    from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
    from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
    from app.agents.orchestrator import OrchestratorAgent
    from app.domain.enums.agent_type import AgentType

    # Keep changelog import separate to handle optional folder-name spacing
    import importlib
    changelog_module = importlib.import_module("app.agents.changelog composer.changelog_agent")
    ChangelogComposerAgent = changelog_module.ChangelogComposerAgent

    # --- DocSynthesizer sub-agents ---
    readme_agent = ReadmeAgent(
        llm=llm,
        knowledge_graph=knowledge_graph,
        checkpointer=checkpointer,
        store=store,
    )
    diagrams_agent = UMLDiagramAgent(
        llm=llm,
        knowledge_graph=knowledge_graph,
        checkpointer=checkpointer,
        store=store,
    )
    api_agent = ApiDocumentationAgent(
        llm=llm,
        knowledge_graph=knowledge_graph,
        checkpointer=checkpointer,
        store=store
    )
    comment_agent = CommentAgent(
        llm=llm,
        knowledge_graph=knowledge_graph,
        checkpointer=checkpointer,
        store=store
    )

    # --- DocSynthesizer (sub-orchestrator) ---
    doc_synthesizer = DocSynthesizerAgent(
        llm=llm,
        sub_agents={
            "readme":   readme_agent,
            "diagrams": diagrams_agent,
            "api":      api_agent,
            "comments": comment_agent,
        },
        checkpointer=checkpointer,
        store=store,
    )

    # --- ChangelogComposer ---
    changelog_agent = ChangelogComposerAgent(
        llm=llm,
        knowledge_graph=knowledge_graph,
        checkpointer=checkpointer,
        store=store,
    )

    # --- Top-level Orchestrator ---
    orchestrator = OrchestratorAgent(
        llm=llm,
        doc_synthesizer=doc_synthesizer,
        changelog_agent=changelog_agent,
        checkpointer=checkpointer,
        store=store,
    )

    logger.info(
        "Agent stack ready: orchestrator → [doc_synthesizer, changelog_agent]"
    )
    return orchestrator


# ---------------------------------------------------------------------------
# Lifespan  (startup / shutdown)
# ---------------------------------------------------------------------------

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup / shutdown hooks."""
    logger.info("Starting Audoclyphia AI ...")

    # 1. Persistence layer -------------------------------------------------
    from app.infrastructure.persistence.checkpoint import get_checkpointer
    from app.infrastructure.persistence.memory_store import get_store

    checkpointer = await get_checkpointer()
    store = await get_store()

    # 2. LLM ---------------------------------------------------------------
    from app.infrastructure.llm.provider import get_chat_model

    llm = get_chat_model()

    # 3. Agent stack -------------------------------------------------------
    # knowledge_graph=None at startup — a per-task Neo4jKG(repo_id=...) should
    # be injected when processing real tasks (see build_agent_stack docstring).
    orchestrator = build_agent_stack(
        llm=llm,
        checkpointer=checkpointer,
        store=store,
        knowledge_graph=None,
    )

    # Store on app state for use by routes / workers
    app.state.orchestrator = orchestrator   # type: ignore[attr-defined]
    app.state.llm = llm                     # type: ignore[attr-defined]
    app.state.checkpointer = checkpointer   # type: ignore[attr-defined]
    app.state.store = store                 # type: ignore[attr-defined]

    logger.info("Audoclyphia AI ready")
    yield

    # Shutdown
    logger.info("Shutting down Audoclyphia AI ...")


# ---------------------------------------------------------------------------
# FastAPI app
# ---------------------------------------------------------------------------

app = FastAPI(
    title="Audoclyphia AI API",
    version="2.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@app.get("/")
async def root():
    return {"message": "Audoclyphia AI API is running"}


@app.get("/health")
async def health():
    return {"status": "ok"}
