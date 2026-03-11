"""
Orchestrator workflow nodes.

Pure async functions that operate on ``OrchestratorState``.
"""

from __future__ import annotations

import json
import logging
from typing import Any, Dict, List

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import (
    AIMessage,
    HumanMessage,
    SystemMessage,
    ToolMessage,
)

from .state import OrchestratorState

logger = logging.getLogger(__name__)

# -----------------------------------------------------------------------
# System prompt
# -----------------------------------------------------------------------

ORCHESTRATOR_SYSTEM_PROMPT = """You are the Documentation Orchestrator Agent.

## Your Role
- You DECIDE which agent tool to call.
- You DO NOT generate documentation yourself.
- Each agent will query the knowledge graph for the context it needs.

## Available Tools
{tool_descriptions}

## Task
Repository: {repository_id}
Task: {task_description}

## Instructions
1. Analyse what documentation is needed.
2. Call the appropriate agent tool (doc_synthesizer, changelog_composer).
3. Review results and decide if more tools are needed.
4. Call 'finish' when all documentation is complete.

Choose wisely which agent to call first based on the task."""


# -----------------------------------------------------------------------
# Node functions
# -----------------------------------------------------------------------

async def orchestrator_node(
    state: OrchestratorState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """LLM decides which tool to call next."""
    llm_with_tools: BaseChatModel = config["configurable"]["llm_with_tools"]
    tools = config["configurable"]["tools"]

    iteration = state.get("iteration_count", 0) + 1
    logger.info("orchestrator_node: iteration %d", iteration)

    messages = list(state.get("messages") or [])

    # First iteration -> inject system + human kick-off
    if not messages:
        tool_descriptions = "\n".join(
            f"- {t.name}: {t.description}" for t in tools
        )
        system = ORCHESTRATOR_SYSTEM_PROMPT.format(
            tool_descriptions=tool_descriptions,
            repository_id=state.get("repository_id", "unknown"),
            task_description=state.get("task_description", "Generate documentation"),
        )
        messages = [
            SystemMessage(content=system),
            HumanMessage(content="Analyse the task and call the appropriate agent tool."),
        ]

    response: AIMessage = await llm_with_tools.ainvoke(messages)
    new_messages = messages + [response]

    if response.tool_calls:
        tc = response.tool_calls[0]
        return {
            "messages": new_messages,
            "selected_agent": tc["name"],
            "current_agent_call": {
                "id": tc.get("id", f"call_{iteration}"),
                "name": tc["name"],
                "arguments": tc["args"],
                "status": "pending",
            },
            "next_action": "call_agent",
            "iteration_count": iteration,
        }

    # No tool call -> finish
    return {
        "messages": new_messages,
        "next_action": "finish",
        "iteration_count": iteration,
    }


async def _execute_tool(tool_fn, args: Dict[str, Any]) -> Dict[str, Any]:
    """Execute tool and normalize result."""
    result = await tool_fn.ainvoke(args)
    return result if isinstance(result, dict) else {"status": "success", "content": result}


async def execute_agent_tool_node(
    state: OrchestratorState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Execute the tool selected by the orchestrator LLM."""
    current_call = state.get("current_agent_call")
    if not current_call:
        return {"error": "No agent tool selected", "next_action": "error"}

    tool_name = current_call["name"]
    tool_id = current_call["id"]
    logger.info("execute_agent_tool_node: running '%s'", tool_name)

    tool_map = {t.name: t for t in config["configurable"]["tools"]}
    tool_fn = tool_map.get(tool_name)
    
    if tool_fn is None:
        result = {"status": "failed", "error": f"Tool '{tool_name}' not found"}
    else:
        try:
            args = {**current_call["arguments"], "repository_id": state.get("repository_id"), "task_id": state.get("task_id")}
            result = await _execute_tool(tool_fn, args)
        except Exception as exc:
            logger.error("Tool execution failed: %s", exc)
            result = {"status": "failed", "error": str(exc)}

    agent_calls = list(state.get("agent_calls") or [])
    agent_calls.append({"id": tool_id, "name": tool_name, "result": result})

    agent_results = dict(state.get("agent_results") or {})
    agent_results[tool_name] = result

    next_action = "finish" if tool_name == "finish" else "call_agent"
    response = {
        "messages": [ToolMessage(content=json.dumps(result, default=str), tool_call_id=tool_id)],
        "agent_calls": agent_calls,
        "agent_results": agent_results,
        "current_agent_call": None,
        "next_action": next_action,
    }
    
    if tool_name == "finish":
        response["final_output"] = result.get("final_output", "")
    
    return response


def _extract_final_output(agent_results: Dict[str, Any]) -> str:
    """Extract final output from agent results."""
    if "finish" in agent_results:
        return agent_results["finish"].get("final_output", "")
    
    outputs = [r.get("content", "") for name, r in agent_results.items() if name != "finish" and r.get("status") == "success"]
    return "\n\n---\n\n".join(outputs)


async def aggregate_results_node(
    state: OrchestratorState,
    config: Dict[str, Any],
) -> Dict[str, Any]:
    """Aggregate final results from all agent calls."""
    logger.info("aggregate_results_node: finalising")
    return {"final_output": _extract_final_output(state.get("agent_results") or {}), "next_action": "complete"}


# -----------------------------------------------------------------------
# Routing function
# -----------------------------------------------------------------------

def should_continue(state: OrchestratorState) -> str:
    """Conditional edge: route to next node."""
    if state.get("iteration_count", 0) >= state.get("max_iterations", 10):
        return "aggregate"
    if state.get("error") or state.get("next_action") == "error":
        return "aggregate"
    if state.get("next_action") == "call_agent" and state.get("selected_agent"):
        return "execute_tool"
    if state.get("next_action") == "finish":
        return "aggregate"
    return "orchestrator"
