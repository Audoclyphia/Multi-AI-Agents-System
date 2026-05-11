"""Compiled per-diagram lane subgraph.

The lane runs the full 8-node pipeline for a single diagram spec and
exposes a ``diagram_lane_node`` async function that the parent
UMLDiagramAgentState graph uses as a node (invoked once per diagram via
Send() fan-out).

Pipeline:
    type_retrieval → gap_fill → generate → validate → sanitize
        → render_check ──(fix)──> render_fix ──┐
                      └──(correct)──> collect_result → END
                                        ↑ max _MAX_RENDER_FIX_RETRIES loops

The ``diagram_lane_node`` wrapper translates the lane's final
``result_key / result_content`` pair into the parent-compatible
``{"diagram_content": {diagram_key: mermaid_str}}`` dict so that the
``_merge_diagram_results`` reducer can accumulate all lane results into
``UMLDiagramAgentState.diagram_content``.
"""
from __future__ import annotations

import logging
from typing import Any, Dict

from langgraph.graph import StateGraph, END
from langchain_core.runnables import RunnableConfig

from ..state import SpecificDiagramState
from .nodes import (
    type_retrieval_node,
    gap_fill_node,
    generate_node,
    validate_node,
    sanitize_node,
    render_check_node,
    should_fix_render,
    render_fix_node,
    collect_result_node,
)

logger = logging.getLogger(__name__)


def _build_lane_subgraph() -> Any:
    """Build and compile the per-diagram lane subgraph."""
    sg = StateGraph(SpecificDiagramState)

    sg.add_node("type_retrieval", type_retrieval_node)
    sg.add_node("gap_fill", gap_fill_node)
    sg.add_node("generate", generate_node)
    sg.add_node("validate", validate_node)
    sg.add_node("sanitize", sanitize_node)
    sg.add_node("render_check", render_check_node)
    sg.add_node("render_fix", render_fix_node)
    sg.add_node("collect_result", collect_result_node)

    sg.set_entry_point("type_retrieval")
    sg.add_edge("type_retrieval", "gap_fill")

    def _should_generate(state: SpecificDiagramState) -> str:
        if state.get("context_insufficient"):
            return "insufficient"
        return "generate"

    sg.add_conditional_edges(
        "gap_fill",
        _should_generate,
        {"insufficient": "collect_result", "generate": "generate"},
    )
    sg.add_edge("generate", "validate")
    sg.add_edge("validate", "sanitize")
    sg.add_edge("sanitize", "render_check")
    sg.add_conditional_edges(
        "render_check",
        should_fix_render,
        {"fix": "render_fix", "correct": "collect_result"},
    )
    sg.add_edge("render_fix", "render_check")   # back-edge: retry loop
    sg.add_edge("collect_result", END)

    return sg.compile()


# Module-level compiled lane — built once at import time, reused per invocation.
_LANE_GRAPH = _build_lane_subgraph()


async def diagram_lane_node(
    state: SpecificDiagramState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Parent-graph node: run the full per-diagram pipeline for one spec.

    Invoked once per diagram via Send() fan-out.  Wraps the compiled lane
    subgraph and transforms its terminal ``result_key / result_content``
    into ``{"diagram_content": {diagram_key: mermaid_str}}`` so the
    parent graph's ``_merge_diagram_results`` reducer can accumulate all
    lanes into ``UMLDiagramAgentState.diagram_content``.
    """
    result: Dict[str, Any] = await _LANE_GRAPH.ainvoke(state, config)

    result_key: str = result.get("result_key") or result.get("diagram_key", "")
    result_content: str = result.get("result_content") or ""
    result_error: str = result.get("result_error") or ""

    if not result_key:
        logger.error("diagram_lane_node: lane produced no result_key — output discarded")
        return {}

    if not result_content:
        logger.warning(
            "diagram_lane_node: lane '%s' produced no content — error: %s",
            result_key, result_error or "unknown",
        )
        return {}

    logger.info("diagram_lane_node: lane '%s' done (%d chars)", result_key, len(result_content))

    return {"diagram_content": {result_key: result_content}}
