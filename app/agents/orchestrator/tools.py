"""
orchestrator tools -- sub-agents wrapped as ``@tool`` functions.

Each tool receives ``repository_id`` and ``task_id`` so the downstream
agent can query the knowledge graph independently.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from langchain_core.tools import tool

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Tool factories
# ---------------------------------------------------------------------------
# Because the actual agent instances are only known at wiring time, we build
# the tools via factory functions that close over the agent reference.


def make_doc_synthesizer_tool(agent: Any):
    """Create a ``@tool`` that delegates to the DocSynthesizer agent."""

    @tool
    async def doc_synthesizer(
        task_description: str,
        doc_types: List[str] = ["readme"],
        focus_areas: Optional[List[str]] = None,
        repository_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate documentation (README, API docs, architecture).

        The agent queries the knowledge graph for code structure and context.
        Use when you need to create or update documentation.
        """
        logger.info("doc_synthesizer tool: executing for repo=%s", repository_id)
        try:
            result = await agent.generate(
                repository_id=repository_id or "",
                task_id=task_id or "",
            )
            return {"status": "success", "content": result}
        except Exception as exc:
            logger.error("doc_synthesizer tool failed: %s", exc)
            return {"status": "failed", "content": "", "error": str(exc)}

    return doc_synthesizer


def make_changelog_tool(agent: Any):
    """Create a ``@tool`` for changelog generation."""

    @tool
    async def changelog_composer(
        version: Optional[str] = None,
        format_style: str = "keepachangelog",
        repository_id: Optional[str] = None,
        task_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Generate or update a CHANGELOG from file changes.

        Queries the knowledge graph for changed files and their impact.
        Use when you need to document changes in a changelog.
        """
        logger.info("changelog_composer tool: executing for repo=%s", repository_id)
        try:
            result = await agent.execute(
                version=version,
                format_style=format_style,
                repository_id=repository_id,
                task_id=task_id,
            )
            return {
                "status": result.status,
                "content": result.content,
                "error": result.error_message,
            }
        except Exception as exc:
            logger.error("changelog_composer tool failed: %s", exc)
            return {"status": "failed", "content": "", "error": str(exc)}

    return changelog_composer


@tool
def finish(summary: str, final_output: str) -> Dict[str, Any]:
    """Signal that documentation generation is complete.

    Call when all required documentation has been generated.
    """
    logger.info("finish tool: workflow complete")
    return {"status": "complete", "summary": summary, "final_output": final_output}


def create_orchestrator_tools(
    *,
    doc_synthesizer_agent: Any = None,
    changelog_agent: Any = None,
) -> list:
    """Build the list of tools the orchestrator LLM can call."""
    tools: list = []

    if doc_synthesizer_agent is not None:
        tools.append(make_doc_synthesizer_tool(doc_synthesizer_agent))

    if changelog_agent is not None:
        tools.append(make_changelog_tool(changelog_agent))

    tools.append(finish)
    return tools
