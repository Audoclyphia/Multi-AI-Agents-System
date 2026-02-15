from typing import Dict, Any, List
import logging
import json

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, ToolMessage
from langchain_core.language_models import BaseChatModel

from .state import SupervisorState
from .tools import BaseAgentTool


logger = logging.getLogger(__name__)

# add the history for each agent and result
SUPERVISOR_SYSTEM_PROMPT = """You are the Documentation Supervisor Agent.

## Your Role
- You DECIDE which agent tool to call
- You DO NOT generate documentation yourself
- Each agent will query the knowledge graph for the context it needs

## Available Tools
{tool_descriptions}

## Task
Repository: {repository_id}
Task: {task_description}

## Instructions
1. Analyze what documentation is needed
2. Call the appropriate agent tool (doc_synthesizer, changelog_composer)
3. Review results and decide if more tools are needed
4. Call 'finish' when all documentation is complete

Choose wisely which agent to call first based on the task."""


class SupervisorNodes:
    """Supervisor workflow nodes."""
    
    def __init__(self, llm: BaseChatModel, agent_tools: Dict[str, BaseAgentTool]):
        self.llm = llm
        self.agent_tools = agent_tools
        self._llm_with_tools = None
    
    def _get_llm_with_tools(self):
        if self._llm_with_tools is None:
            langchain_tools = [tool.to_langchain_tool() for tool in self.agent_tools.values()]
            self._llm_with_tools = self.llm.bind_tools(langchain_tools)
        return self._llm_with_tools
    
    def _get_tool_descriptions(self) -> str:
        return "\n".join(f"- {name}: {tool.description}" for name, tool in self.agent_tools.items())
    
    async def supervisor_node(self, state: SupervisorState) -> SupervisorState:
        """LLM decides which tool to call next."""
        logger.info(f"SupervisorNode: Iteration {state.get('iteration_count', 0) + 1}")
        
        messages = state.get("messages", [])
        
        # First iteration - add system prompt
        if not messages:
            system_prompt = SUPERVISOR_SYSTEM_PROMPT.format(
                tool_descriptions=self._get_tool_descriptions(),
                repository_id=state.get("repository_id", "unknown"),
                task_description=state.get("task_description", "Generate documentation")
                # care task type 
            )
            messages = [
                SystemMessage(content=system_prompt),
                HumanMessage(content="Analyze the task and call the appropriate agent tool.")
            ]
        
        # Call LLM
        response = await self._get_llm_with_tools().ainvoke(messages)
        new_messages = messages + [response]
        
        # Check for tool calls
        if response.tool_calls:
            tool_call = response.tool_calls[0]
            return {
                **state,
                "messages": new_messages,
                "selected_agent": tool_call["name"],
                "current_agent_call": {
                    "id": tool_call.get("id", f"call_{state.get('iteration_count', 0)}"),
                    "name": tool_call["name"],
                    "arguments": tool_call["args"],
                    "status": "pending"
                },
                "next_action": "call_agent",
                "iteration_count": state.get("iteration_count", 0) + 1
            }
        
        # No tool call - finish
        return {
            **state,
            "messages": new_messages,
            "next_action": "finish",
            "iteration_count": state.get("iteration_count", 0) + 1
        }
    
    async def execute_agent_tool_node(self, state: SupervisorState) -> SupervisorState:
        """Execute the selected agent tool."""
        current_call = state.get("current_agent_call")
        if not current_call:
            return {**state, "error": "No agent tool selected", "next_action": "error"}
        
        tool_name = current_call["name"]
        tool_id = current_call["id"]
        
        logger.info(f"ExecuteAgentToolNode: Executing '{tool_name}'")
        
        tool = self.agent_tools.get(tool_name)
        if not tool:
            return self._handle_result(state, tool_id, tool_name, {"status": "failed", "error": f"Tool '{tool_name}' not found"})
        
        try:
            # Pass repository_id and task_id so agent can query KG
            args = {
                **current_call["arguments"],
                "repository_id": state.get("repository_id"),
                "task_id": state.get("task_id")
            }
            result = await tool.execute(**args)
            return self._handle_result(state, tool_id, tool_name, result)
        except Exception as e:
            logger.error(f"Tool execution failed: {e}")
            return self._handle_result(state, tool_id, tool_name, {"status": "failed", "error": str(e)})
    
    def _handle_result(self, state: SupervisorState, tool_id: str, tool_name: str, result: Dict[str, Any]) -> SupervisorState:
        """Handle tool result."""
        tool_message = ToolMessage(content=json.dumps(result, default=str), tool_call_id=tool_id)
        
        agent_calls = list(state.get("agent_calls", []))
        agent_calls.append({"id": tool_id, "name": tool_name, "result": result, "status": result.get("status")})
        
        agent_results = dict(state.get("agent_results", {}))
        agent_results[tool_name] = result
        
        # Finish tool signals completion
        if tool_name == "finish":
            return {
                **state,
                "messages": list(state.get("messages", [])) + [tool_message],
                "agent_calls": agent_calls,
                "agent_results": agent_results,
                "current_agent_call": None,
                "final_output": result.get("final_output", ""),
                "next_action": "finish"
            }
        
        # Return to supervisor
        return {
            **state,
            "messages": list(state.get("messages", [])) + [tool_message],
            "agent_calls": agent_calls,
            "agent_results": agent_results,
            "current_agent_call": None,
            "next_action": "call_agent"
        }
    
    async def aggregate_results_node(self, state: SupervisorState) -> SupervisorState:
        """Aggregate final results."""
        logger.info("AggregateResultsNode: Finalizing")
        
        agent_results = state.get("agent_results", {})
        
        if "finish" in agent_results:
            final_output = agent_results["finish"].get("final_output", "")
        else:
            # Combine all successful outputs
            outputs = [
                r.get("content", "") for name, r in agent_results.items()
                if name != "finish" and r.get("status") == "success"
            ]
            final_output = "\n\n---\n\n".join(outputs)
        
        return {**state, "final_output": final_output, "next_action": "complete"}
    
    def should_continue(self, state: SupervisorState) -> str:
        """Route to next node."""
        if state.get("iteration_count", 0) >= state.get("max_iterations", 10):
            return "aggregate"
        if state.get("error") or state.get("next_action") == "error":
            return "aggregate"
        if state.get("next_action") == "call_agent" and state.get("selected_agent"):
            return "execute_tool"
        if state.get("next_action") == "finish":
            return "aggregate"
        return "supervisor"