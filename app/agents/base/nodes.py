"""
Base node utilities.

Instead of an elaborate class hierarchy, we provide thin helper functions
that any async node function can call.  This keeps the per-agent node code
as plain ``async def node(state, config)`` functions  the pattern expected
by LangGraph.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Dict, List

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage

logger = logging.getLogger(__name__)


async def call_llm(
    llm: BaseChatModel,
    messages: List[BaseMessage],
    **kwargs: Any,
) -> str:
    """Invoke the LLM and return the text content.

    Handles both sync-only and fully-async models transparently.
    """
    response = await llm.ainvoke(messages, **kwargs)
    return response.content if hasattr(response, "content") else str(response)


def append_intermediate(
    state: Dict[str, Any],
    step_name: str,
    data: Dict[str, Any],
) -> None:
    """Append a timestamped entry to ``state["intermediate_results"]``."""
    results = list(state.get("intermediate_results") or [])
    results.append(
        {
            "step": step_name,
            **data,
            "_timestamp": datetime.now(timezone.utc).isoformat(),
        }
    )
    state["intermediate_results"] = results
