# from typing import Dict, Any, List, Optional, Literal
# import logging

# from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
# from langgraph.graph import StateGraph, END

# from ..base.agent import BaseAgent, AgentResult
# from ..base.state import GraphState
# from ...domain.enums.agent_type import AgentType
# from ...infrastructure.llm.provider import LLMProvider
# from app.config.settings import Settings


# logger = logging.getLogger(__name__)


# # Define routing options
# AGENT_ROUTING = Literal[
#     "doc_synthesizer",
#     "code_analyzer", 
#     "api_documenter",
#     "changelog_generator",
#     "quality_checker",
#     "FINISH"
# ]


# class SupervisorAgent(BaseAgent):
#     """
#     Supervisor agent that orchestrates other documentation agents.
    
#     Responsibilities:
#     - Analyze next documentation task
#     - Route tasks to appropriate specialized agents
#     - Coordinate multi-agent workflows
#     - Aggregate and validate results
#     """
    
#     def __init__(
#         self, 
#         available_agents: Optional[Dict[AgentType, BaseAgent]] = None
#     ):
#         self.available_agents = available_agents or {}
#         super().__init__(
#             agent_type=AgentType.SUPERVISOR
#         )
        
    
#     def register_agent(self, agent_type: AgentType, agent: BaseAgent) -> None:
#         """Register a sub-agent with the supervisor."""
#         self.available_agents[agent_type] = agent
#         logger.info(f"Registered agent: {agent_type.value}")
    
#     def _initialize_tools(self) -> List[Any]:
#         """Supervisor doesn't use tools directly - it delegates to sub-agents."""
#         return []
    
#     def _get_system_prompt(self) -> str:
#         """Get supervisor system prompt."""
#         available_agent_descriptions = self._get_agent_descriptions()
        
#         return f"""You are the Documentation Supervisor Agent for AutoDoc-AI.

# Your role is to orchestrate documentation generation by:
# 1. Analyzing the repository structure and changes
# 2. Deciding which specialized agents should handle different parts
# 3. Coordinating the workflow between agents
# 4. Ensuring comprehensive and consistent documentation

# Available Agents:
# {available_agent_descriptions}

# Guidelines:
# - Always start with the code_analyzer for new repositories
# - Use doc_synthesizer for README and main documentation
# - Use api_documenter for API endpoints and interfaces
# - Use changelog_generator for version updates
# - End with quality_checker for final validation

# When routing, consider:
# - File types changed (code, config, docs)
# - Scope of changes (single file vs. multiple modules)
# - Documentation type needed (README, API docs, changelogs)

# Respond with the next agent to invoke or FINISH if complete."""
    
#     def _get_agent_descriptions(self) -> str:
#         """Get descriptions of available agents."""
#         descriptions = []
#         agent_info = {
#             AgentType.CODE_ANALYZER: "Analyzes code structure, dependencies, and patterns",
#             AgentType.DOC_SYNTHESIZER: "Generates README and main documentation files",
#             AgentType.API_DOCUMENTER: "Documents API endpoints, functions, and interfaces",
#             AgentType.CHANGELOG_GENERATOR: "Generates changelogs from git history and changes",
#             AgentType.QUALITY_CHECKER: "Validates documentation quality and completeness",
#         }
        
#         for agent_type in self.available_agents.keys():
#             desc = agent_info.get(agent_type, "No description available")
#             descriptions.append(f"- {agent_type.value}: {desc}")
        
#         return "\n".join(descriptions) if descriptions else "No agents registered"
    
#     def _build_workflow(self) -> StateGraph:
#         """Build the supervisor workflow graph."""
#         workflow = StateGraph(GraphState)
        
#         # Add nodes
#         workflow.add_node("analyze_task", self._analyze_task_node)
#         workflow.add_node("route_to_agent", self._route_to_agent_node)
#         workflow.add_node("execute_sub_agent", self._execute_sub_agent_node)
#         workflow.add_node("aggregate_results", self._aggregate_results_node)
        
#         # Set entry point
#         workflow.set_entry_point("analyze_task")
        
#         # Add edges
#         workflow.add_edge("analyze_task", "route_to_agent")
#         workflow.add_conditional_edges(
#             "route_to_agent",
#             self._should_continue,
#             {
#                 "continue": "execute_sub_agent",
#                 "finish": "aggregate_results"
#             }
#         )
#         workflow.add_edge("execute_sub_agent", "route_to_agent")
#         workflow.add_edge("aggregate_results", END)
        
#         return workflow
    
#     async def _analyze_task_node(self, state: GraphState) -> GraphState:
#         """Analyze the incoming task and prepare routing strategy."""
#         logger.info("Supervisor: Analyzing task")
        
#         task = state.get('current_task')
#         repository_context = state.get('repository_context', {})
#         file_changes = state.get('file_changes', [])
        
#         # Build analysis prompt
#         analysis_prompt = self._build_analysis_prompt(task, repository_context, file_changes)
        
#         # Get LLM analysis
#         messages = state.get('messages', []) + [HumanMessage(content=analysis_prompt)]
#         response = await self.llm_provider.acomplete(messages)
        
#         # Update state with analysis
#         state['messages'] = messages + [AIMessage(content=response.content)]
#         state['intermediate_results'].append({
#             'step': 'task_analysis',
#             'analysis': response.content,
#             'file_change_count': len(file_changes)
#         })
#         state['metadata']['analysis_complete'] = True
        
#         return state
    
#     def _build_analysis_prompt(
#         self, 
#         task: Any, 
#         repository_context: Dict[str, Any],
#         file_changes: List[Any]
#     ) -> str:
#         """Build the task analysis prompt."""
#         repo_info = repository_context.get('repository', {})
        
#         change_summary = []
#         for change in file_changes[:10]:  # Limit to first 10
#             change_summary.append(f"- {change.filename}: {change.status}")
        
#         return f"""Analyze this documentation task:

# Repository: {repo_info.get('full_name', 'Unknown')}
# Description: {repo_info.get('description', 'No description')}
# Primary Language: {repo_info.get('language', 'Unknown')}

# File Changes ({len(file_changes)} files):
# {chr(10).join(change_summary) if change_summary else 'No file changes'}

# Task Type: {task.metadata.task_type.value if task else 'general'}

# Determine:
# 1. What type of documentation is needed?
# 2. Which agents should be involved and in what order?
# 3. What context should be passed to each agent?

# Provide your analysis and recommended agent sequence."""
    
#     async def _route_to_agent_node(self, state: GraphState) -> GraphState:
#         """Determine which agent should handle the next step."""
#         logger.info("Supervisor: Routing to next agent")
        
#         # Build routing prompt
#         completed_agents = [
#             r.get('agent') for r in state.get('intermediate_results', [])
#             if r.get('step') == 'agent_execution'
#         ]
        
#         routing_prompt = f"""Based on the analysis and completed work, determine the next agent.

# Completed agents: {completed_agents if completed_agents else 'None'}
# Available agents: {[a.value for a in self.available_agents.keys()]}

# If all necessary documentation is complete, respond with FINISH.
# Otherwise, respond with the next agent name (e.g., doc_synthesizer)."""

#         messages = state.get('messages', []) + [HumanMessage(content=routing_prompt)]
#         response = await self.llm_provider.acomplete(messages)
        
#         # Parse response to determine next agent
#         next_agent = self._parse_routing_response(response.content)
        
#         state['messages'] = messages + [AIMessage(content=response.content)]
#         state['next_agent'] = next_agent
#         state['metadata']['last_routing_decision'] = next_agent.value if next_agent else 'FINISH'
        
#         return state
    
#     def _parse_routing_response(self, response: str) -> Optional[AgentType]:
#         """Parse the LLM response to determine next agent."""
#         response_lower = response.lower()
        
#         if 'finish' in response_lower:
#             return None
        
#         # Check for agent mentions
#         for agent_type in self.available_agents.keys():
#             if agent_type.value in response_lower:
#                 return agent_type
        
#         # Default to doc_synthesizer if unclear
#         if AgentType.DOC_SYNTHESIZER in self.available_agents:
#             return AgentType.DOC_SYNTHESIZER
        
#         return None
    
#     def _should_continue(self, state: GraphState) -> str:
#         """Determine if workflow should continue or finish."""
#         next_agent = state.get('next_agent')
        
#         if next_agent is None:
#             return "finish"
        
#         if next_agent not in self.available_agents:
#             logger.warning(f"Agent {next_agent} not available, finishing")
#             return "finish"
        
#         return "continue"
    
#     async def _execute_sub_agent_node(self, state: GraphState) -> GraphState:
#         """Execute the selected sub-agent."""
#         next_agent = state.get('next_agent')
        
#         if not next_agent or next_agent not in self.available_agents:
#             state['error'] = f"Agent {next_agent} not available"
#             return state
        
#         logger.info(f"Supervisor: Executing sub-agent {next_agent.value}")
        
#         agent = self.available_agents[next_agent]
        
#         try:
#             # Execute sub-agent
#             result = await agent.execute(
#                 task=state.get('current_task'),
#                 repository_context=state.get('repository_context'),
#                 file_changes=state.get('file_changes'),
#                 metadata=state.get('metadata')
#             )
            
#             # Record result
#             state['intermediate_results'].append({
#                 'step': 'agent_execution',
#                 'agent': next_agent.value,
#                 'status': result.status,
#                 'content': result.content[:500] if result.content else '',  # Truncate for state
#                 'error': result.error_message
#             })
            
#             # If this is the doc_synthesizer, save its output as potential final result
#             if next_agent == AgentType.DOC_SYNTHESIZER and result.is_successful():
#                 state['final_result'] = result.content
            
#         except Exception as e:
#             logger.error(f"Sub-agent {next_agent.value} failed: {e}")
#             state['intermediate_results'].append({
#                 'step': 'agent_execution',
#                 'agent': next_agent.value,
#                 'status': 'failed',
#                 'error': str(e)
#             })
        
#         return state
    
#     async def _aggregate_results_node(self, state: GraphState) -> GraphState:
#         """Aggregate results from all sub-agents."""
#         logger.info("Supervisor: Aggregating results")
        
#         results = state.get('intermediate_results', [])
#         agent_results = [r for r in results if r.get('step') == 'agent_execution']
        
#         # Summarize execution
#         summary = {
#             'total_agents_executed': len(agent_results),
#             'successful': len([r for r in agent_results if r.get('status') == 'success']),
#             'failed': len([r for r in agent_results if r.get('status') == 'failed']),
#             'agents_used': [r.get('agent') for r in agent_results]
#         }
        
#         state['metadata']['execution_summary'] = summary
        
#         # If no final result yet, compile one
#         if not state.get('final_result'):
#             successful_results = [
#                 r.get('content', '') for r in agent_results 
#                 if r.get('status') == 'success' and r.get('content')
#             ]
#             state['final_result'] = '\n\n---\n\n'.join(successful_results)
        
#         return state
    
#     async def execute_full_pipeline(
#         self, 
#         task: Any,
#         repository_context: Dict[str, Any],
#         file_changes: List[Any],
#         **kwargs
#     ) -> AgentResult:
#         """
#         Execute the full documentation pipeline.
#         Convenience method that sets up and runs the complete workflow.
#         """
#         return await self.execute(
#             task=task,
#             repository_context=repository_context,
#             file_changes=file_changes,
#             **kwargs
#         )



from typing import Dict, Any, List, Optional
import logging

from langgraph.graph import StateGraph, END

from ..base.agent import BaseAgent, AgentResult
from .state import SupervisorState, create_initial_supervisor_state
from .nodes import SupervisorNodes
from .tools import BaseAgentTool, DocSynthesizerTool, ChangelogComposerTool, FinishTool, SupervisorToolFactory
from ...domain.enums.agent_type import AgentType
from ...infrastructure.llm.provider import LLMProvider
from ...infrastructure.persistence.knowledge_graph.neo4j_service import Neo4jService


logger = logging.getLogger(__name__)


class SupervisorAgent(BaseAgent):
    """
    Supervisor Agent - Supervisor-as-Tools pattern.
    
    - Supervisor LLM decides which agent tool to call
    - Each agent queries the knowledge graph for context it needs
    - Control returns to supervisor after each tool call
    - Does NOT duplicate KG data in state
    
    Workflow:
        [START] → supervisor → execute_tool ─┐
                      ▲                      │
                      └──────────────────────┘
                      │ (finish)
                      └────────→ aggregate → [END]
    """
    
    def __init__(
        self,
        llm_provider: LLMProvider,
        knowledge_graph: Optional[Neo4jService] = None,
        doc_synthesizer_agent: Optional[BaseAgent] = None,
        changelog_composer_agent: Optional[BaseAgent] = None,
        max_iterations: int = 10
    ):
        self.max_iterations = max_iterations
        self.knowledge_graph = knowledge_graph
        self._agent_tools: Dict[str, BaseAgentTool] = {}
        self._doc_synthesizer_agent = doc_synthesizer_agent
        self._changelog_composer_agent = changelog_composer_agent
        
        super().__init__(
            agent_type=AgentType.SUPERVISOR,
            llm_provider=llm_provider,
            max_retries=3
        )
        
        self._register_tools()
        self._nodes = SupervisorNodes(
            llm=self.llm_provider.get_chat_model(),
            agent_tools=self._agent_tools
        )
        self.workflow = self._build_workflow()
        self._compiled_graph = None
    
    def _register_tools(self) -> None:
        """Register agent tools."""
        if self._doc_synthesizer_agent:
            tool = DocSynthesizerTool(self._doc_synthesizer_agent, self.knowledge_graph)
            self._agent_tools[tool.name] = tool
        
        if self._changelog_composer_agent:
            tool = ChangelogComposerTool(self._changelog_composer_agent, self.knowledge_graph)
            self._agent_tools[tool.name] = tool
        
        finish = FinishTool()
        self._agent_tools[finish.name] = finish
    
    def register_agent_as_tool(self, tool: BaseAgentTool) -> None:
        """Dynamically register an agent tool."""
        self._agent_tools[tool.name] = tool
        self._nodes = SupervisorNodes(self.llm_provider.get_chat_model(), self._agent_tools)
        self.workflow = self._build_workflow()
        self._compiled_graph = None
    
    def _initialize_tools(self) -> List[Any]:
        return []
    
    def _get_system_prompt(self) -> str:
        return "Supervisor agent - delegates to agent tools"
    
    def _build_workflow(self) -> StateGraph:
        """Build supervisor workflow."""
        workflow = StateGraph(SupervisorState)
        
        workflow.add_node("supervisor", self._nodes.supervisor_node)
        workflow.add_node("execute_tool", self._nodes.execute_agent_tool_node)
        workflow.add_node("aggregate", self._nodes.aggregate_results_node)
        
        workflow.set_entry_point("supervisor")
        
        workflow.add_conditional_edges(
            "supervisor",
            self._nodes.should_continue,
            {"execute_tool": "execute_tool", "aggregate": "aggregate", "supervisor": "supervisor"}
        )
        
        workflow.add_conditional_edges(
            "execute_tool",
            self._nodes.should_continue,
            {"supervisor": "supervisor", "aggregate": "aggregate", "execute_tool": "execute_tool"}
        )
        
        workflow.add_edge("aggregate", END)
        
        return workflow
    
    def create_initial_state(self, **kwargs) -> SupervisorState:
        return create_initial_supervisor_state(
            task_id=kwargs.get("task_id", ""),
            repository_id=kwargs.get("repository_id", ""),
            task_description=kwargs.get("task_description", "Generate documentation"),
            max_iterations=self.max_iterations
        )
    
    async def execute(self, **kwargs) -> AgentResult:
        """Execute supervisor workflow."""
        for attempt in range(self.max_retries):
            try:
                initial_state = self.create_initial_state(**kwargs)
                
                if self._compiled_graph is None:
                    self._compiled_graph = self.workflow.compile()
                
                final_state = await self._compiled_graph.ainvoke(dict(initial_state))
                
                if final_state.get("error"):
                    raise RuntimeError(final_state["error"])
                
                return AgentResult(
                    content=final_state.get("final_output", ""),
                    metadata={
                        "agent_calls": final_state.get("agent_calls", []),
                        "iterations": final_state.get("iteration_count", 0)
                    },
                    status="success",
                    intermediate_steps=[
                        {"agent": c["name"], "status": c["status"]}
                        for c in final_state.get("agent_calls", [])
                    ]
                )
            except Exception as e:
                logger.warning(f"Attempt {attempt + 1} failed: {e}")
                if attempt == self.max_retries - 1:
                    return AgentResult(content="", status="failed", error_message=str(e))
    
    async def run(self, task_id: str, repository_id: str, task_description: str = "Generate documentation") -> AgentResult:
        """Convenience method to run the supervisor."""
        return await self.execute(
            task_id=task_id,
            repository_id=repository_id,
            task_description=task_description
        )
    
    def get_available_agents(self) -> List[str]:
        return [n for n in self._agent_tools.keys() if n != "finish"]