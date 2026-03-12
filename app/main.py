"""Audoclyphia AI  -  FastAPI application entry-point."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager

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

    # 3. Agents  (kept as app.state for later use by routers / services) ----
    from app.agents.orchestrator import OrchestratorAgent

    orchestrator = OrchestratorAgent(
        llm=llm,
        checkpointer=checkpointer,
        store=store,
    )
    app.state.orchestrator = orchestrator  # type: ignore[attr-defined]
    app.state.llm = llm  # type: ignore[attr-defined]
    app.state.checkpointer = checkpointer  # type: ignore[attr-defined]
    app.state.store = store  # type: ignore[attr-defined]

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
