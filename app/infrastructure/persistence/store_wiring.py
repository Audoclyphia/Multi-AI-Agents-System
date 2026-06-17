"""Propagate the shared memory store to orchestrator sub-agents.

The orchestrator owns a single store instance (dict, InMemoryStore, or
SupabaseMemoryStore). Every agent that reads/writes LangMem must receive
that same reference via ``agent.store`` or ``configurable["store"]``.
"""

from __future__ import annotations

import logging
from typing import Any

logger = logging.getLogger(__name__)


def wire_store_to_agent(agent: Any, store: Any) -> None:
    """Assign *store* to *agent* and any nested sub-agents it owns."""
    if agent is None:
        return

    wire_store = getattr(agent, "wire_store", None)
    if callable(wire_store):
        wire_store(store)
        return

    if hasattr(agent, "store"):
        agent.store = store

    sub_agents = getattr(agent, "sub_agents", None)
    if isinstance(sub_agents, dict):
        for sub in sub_agents.values():
            wire_store_to_agent(sub, store)

    qa_verifier = getattr(agent, "_qa_verifier", None)
    if qa_verifier is not None:
        wire_store_to_agent(qa_verifier, store)


def wire_orchestrator_agents(orchestrator: Any) -> None:
    """Wire the orchestrator's shared store into all registered sub-agents."""
    store = getattr(orchestrator, "_store", None)
    if store is None:
        logger.warning("wire_orchestrator_agents: orchestrator store is None")
        return

    wire_store_to_agent(getattr(orchestrator, "_doc_synthesizer", None), store)
    wire_store_to_agent(getattr(orchestrator, "_changelog_agent", None), store)
    wire_store_to_agent(getattr(orchestrator, "_qa_verifier", None), store)
