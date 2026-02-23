"""
Base tool utilities.

Replaces the custom ``BaseAgentTool`` / ``ToolRegistry`` / ``@agent_tool``
decorator with LangChain-native patterns:

* Use ``@tool`` from ``langchain_core.tools`` for simple functions.
* Use ``InjectedToolArg`` / ``InjectedState`` / ``InjectedStore`` for
  tools that need runtime context (config, graph state, memory store).

This module re-exports the key symbols so agent code can do::

    from app.agents.base.tools import tool
"""

from __future__ import annotations

# Re-export LangChain's native @tool so agents can simply import from here.
from langchain_core.tools import tool  # noqa: F401


__all__ = ["tool"]
