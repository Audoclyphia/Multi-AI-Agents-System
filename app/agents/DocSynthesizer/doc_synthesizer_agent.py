from typing import Dict, Any, List, Optional
import logging

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage
from langgraph.graph import StateGraph, END

from ..base.agent import BaseAgent, AgentResult
from ..base.state import GraphState
from .state import DocSynthesizerGraphState, SubAgentResult
from ...domain.enums.agent_type import AgentType
from ...domain.enums.task_type import TaskType
from ...infrastructure.llm.provider import LLMProvider
from ...infrastructure.persistence.vectorstore.chroma_store import ChromaVectorStore
from ...infrastructure.persistence.knowledge_graph.neo4j_service import Neo4jService


logger = logging.getLogger(__name__)


class DocSynthesizerAgent(BaseAgent):
    """
    Documentation Synthesizer Orchestrator Agent.
    
    Coordinates sub-agents:
    - ReadmeAgent: Generates README documentation
    - DiagramsAgent: Generates architecture diagrams (future)
    - OpenAPIAgent: Generates OpenAPI specs (future)
    - CommentsAgent: Generates code comments (future)
    
    Responsibilities:
    - Analyze documentation requirements
    - Route to appropriate sub-agents
    - Coordinate parallel/sequential execution
    - Aggregate and assemble final documentation
    """
    
    def __init__(
        self,
        llm_provider: LLMProvider,
        vector_store: Optional[ChromaVectorStore] = None,
        knowledge_graph: Optional[Neo4jService] = None
    ):
        self.vector_store = vector_store
        self.knowledge_graph = knowledge_graph
        self.sub_agents: Dict[AgentType, BaseAgent] = {}
        
        super().__init__(
            agent_type=AgentType.DOC_SYNTHESIZER,
            llm_provider=llm_provider
        )
    
    def register_sub_agent(self, agent_type: AgentType, agent: BaseAgent) -> None:
        """Register a sub-agent with the orchestrator."""
        if agent_type not in AgentType.doc_synthesizer_sub_agents():
            logger.warning(f"{agent_type} is not a recognized DocSynthesizer sub-agent")
        self.sub_agents[agent_type] = agent
        logger.info(f"DocSynthesizer: Registered sub-agent {agent_type.value}")
    
    def _initialize_tools(self) -> List[Any]:
        """DocSynthesizer orchestrates sub-agents, doesn't use tools directly."""
        return []
    
    def _get_system_prompt(self) -> str:
        """Get orchestrator system prompt."""
        registered_agents = [a.value for a in self.sub_agents.keys()]
        
        return f"""You are the Documentation Synthesizer Orchestrator for AutoDoc-AI.

Your role is to coordinate documentation generation by managing specialized sub-agents:

Registered Sub-Agents: {registered_agents}

Sub-Agent Capabilities:
- readme: Generates comprehensive README.md documentation
- diagrams: Generates architecture and flow diagrams (Mermaid/PlantUML)
- openapi: Generates OpenAPI/Swagger specifications
- comments: Generates inline code documentation and docstrings

Coordination Strategy:
1. Analyze the documentation task requirements
2. Determine which sub-agents are needed
3. Execute sub-agents in optimal order (some can run in parallel)
4. Aggregate results into cohesive documentation
5. Validate consistency across all generated documentation

For most repositories, the typical flow is:
1. README agent (always needed for main documentation)
2. Diagrams agent (if architecture documentation requested)
3. OpenAPI agent (if API endpoints exist)
4. Comments agent (if code documentation requested)

Output comprehensive, well-integrated documentation."""
    
    def _build_workflow(self) -> StateGraph:
        """Build the orchestrator workflow."""
        workflow = StateGraph(DocSynthesizerGraphState)
        
        # Add nodes
        workflow.add_node("analyze_requirements", self._analyze_requirements_node)
        workflow.add_node("plan_execution", self._plan_execution_node)
        workflow.add_node("execute_sub_agent", self._execute_sub_agent_node)
        workflow.add_node("check_completion", self._check_completion_node)
        workflow.add_node("assemble_documentation", self._assemble_documentation_node)
        workflow.add_node("validate_output", self._validate_output_node)
        
        # Set entry point
        workflow.set_entry_point("analyze_requirements")
        
        # Define edges
        workflow.add_edge("analyze_requirements", "plan_execution")
        workflow.add_edge("plan_execution", "execute_sub_agent")
        workflow.add_edge("execute_sub_agent", "check_completion")
        
        # Conditional: continue with more agents or assemble
        workflow.add_conditional_edges(
            "check_completion",
            self._should_continue_execution,
            {
                "continue": "execute_sub_agent",
                "assemble": "assemble_documentation"
            }
        )
        
        workflow.add_edge("assemble_documentation", "validate_output")
        workflow.add_edge("validate_output", END)
        
        return workflow
    
    def create_initial_state(self, **kwargs) -> DocSynthesizerGraphState:
        """Create initial orchestrator state."""
        return DocSynthesizerGraphState(
            messages=[],
            agent_type=AgentType.DOC_SYNTHESIZER,
            current_task=kwargs.get('task'),
            task_type=kwargs.get('task_type', TaskType.UNKNOWN),
            repository_context=kwargs.get('repository_context', {}),
            file_changes=kwargs.get('file_changes', []),
            pending_agents=[],
            completed_agents=[],
            current_sub_agent=None,
            sub_agent_results=[],
            documentation_sections={},
            final_documentation=None,
            intermediate_results=[],
            error=None,
            metadata=kwargs.get('metadata', {})
        )
    
    async def _analyze_requirements_node(
        self, 
        state: DocSynthesizerGraphState
    ) -> DocSynthesizerGraphState:
        """Analyze documentation requirements from task and context."""
        logger.info("DocSynthesizer: Analyzing requirements")
        
        repo_context = state.get('repository_context', {})
        file_changes = state.get('file_changes', [])
        task = state.get('current_task')
        
        # Build analysis prompt
        analysis_prompt = f"""Analyze the documentation requirements:

Repository: {repo_context.get('repository', {}).get('full_name', 'Unknown')}
Description: {repo_context.get('repository', {}).get('description', 'No description')}
Language: {repo_context.get('repository', {}).get('language', 'Unknown')}
File Changes: {len(file_changes)} files modified

Task Type: {state.get('task_type', 'unknown')}

Available sub-agents: {[a.value for a in self.sub_agents.keys()]}

Determine:
1. What documentation types are needed?
2. Which sub-agents should be invoked?
3. What order should they execute (consider dependencies)?
4. Any special considerations based on the repository type?"""

        messages = [
            SystemMessage(content=self._get_system_prompt()),
            HumanMessage(content=analysis_prompt)
        ]
        
        response = await self.llm_provider.acomplete(messages)
        
        state['messages'] = messages + [AIMessage(content=response.content)]
        state['intermediate_results'].append({
            'step': 'requirements_analysis',
            'analysis': response.content
        })
        
        return state
    
    async def _plan_execution_node(
        self, 
        state: DocSynthesizerGraphState
    ) -> DocSynthesizerGraphState:
        """Plan which sub-agents to execute and in what order."""
        logger.info("DocSynthesizer: Planning execution")
        
        # Default execution order (can be customized based on LLM analysis)
        execution_order = [
            AgentType.README,      # Always generate README first
            AgentType.DIAGRAMS,    # Then diagrams
            AgentType.OPENAPI,     # Then API specs
            AgentType.COMMENTS,    # Finally code comments
        ]
        
        # Filter to only registered agents
        pending = [
            agent_type for agent_type in execution_order 
            if agent_type in self.sub_agents
        ]
        
        # For now, always include README if available
        if AgentType.README in self.sub_agents and AgentType.README not in pending:
            pending.insert(0, AgentType.README)
        
        state['pending_agents'] = pending
        state['metadata']['planned_agents'] = [a.value for a in pending]
        
        logger.info(f"DocSynthesizer: Planned execution order: {[a.value for a in pending]}")
        
        return state
    
    async def _execute_sub_agent_node(
        self, 
        state: DocSynthesizerGraphState
    ) -> DocSynthesizerGraphState:
        """Execute the next pending sub-agent."""
        pending = state.get('pending_agents', [])
        
        if not pending:
            logger.warning("DocSynthesizer: No pending agents to execute")
            return state
        
        current_agent_type = pending[0]
        state['current_sub_agent'] = current_agent_type
        
        if current_agent_type not in self.sub_agents:
            logger.error(f"DocSynthesizer: Agent {current_agent_type} not registered")
            state['pending_agents'] = pending[1:]  # Skip this agent
            return state
        
        logger.info(f"DocSynthesizer: Executing sub-agent {current_agent_type.value}")
        
        agent = self.sub_agents[current_agent_type]
        
        try:
            # Execute sub-agent
            result = await agent.execute(
                task=state.get('current_task'),
                repository_context=state.get('repository_context'),
                file_changes=state.get('file_changes'),
                metadata=state.get('metadata')
            )
            
            # Create sub-agent result
            sub_result = {
                'agent_type': current_agent_type.value,
                'status': result.status,
                'content': result.content,
                'error': result.error_message,
                'metadata': result.metadata
            }
            
            # Update state
            state['sub_agent_results'] = state.get('sub_agent_results', []) + [sub_result]
            
            # Store content in appropriate section
            if result.is_successful() and result.content:
                sections = state.get('documentation_sections', {})
                sections[current_agent_type.value] = result.content
                state['documentation_sections'] = sections
            
            # Move agent from pending to completed
            state['pending_agents'] = pending[1:]
            completed = state.get('completed_agents', [])
            state['completed_agents'] = completed + [current_agent_type]
            
            logger.info(f"DocSynthesizer: Sub-agent {current_agent_type.value} completed with status: {result.status}")
            
        except Exception as e:
            logger.error(f"DocSynthesizer: Sub-agent {current_agent_type.value} failed: {e}")
            
            sub_result = {
                'agent_type': current_agent_type.value,
                'status': 'failed',
                'content': '',
                'error': str(e),
                'metadata': {}
            }
            state['sub_agent_results'] = state.get('sub_agent_results', []) + [sub_result]
            state['pending_agents'] = pending[1:]
        
        return state
    
    def _should_continue_execution(self, state: DocSynthesizerGraphState) -> str:
        """Determine if more sub-agents need to be executed."""
        pending = state.get('pending_agents', [])
        
        if pending:
            return "continue"
        return "assemble"
    
    async def _check_completion_node(
        self, 
        state: DocSynthesizerGraphState
    ) -> DocSynthesizerGraphState:
        """Check completion status and log progress."""
        completed = state.get('completed_agents', [])
        pending = state.get('pending_agents', [])
        
        logger.info(
            f"DocSynthesizer: Progress - Completed: {[a.value for a in completed]}, "
            f"Pending: {[a.value for a in pending]}"
        )
        
        state['intermediate_results'].append({
            'step': 'completion_check',
            'completed_count': len(completed),
            'pending_count': len(pending)
        })
        
        return state
    
    async def _assemble_documentation_node(
        self, 
        state: DocSynthesizerGraphState
    ) -> DocSynthesizerGraphState:
        """Assemble final documentation from all sub-agent outputs."""
        logger.info("DocSynthesizer: Assembling documentation")
        
        sections = state.get('documentation_sections', {})
        results = state.get('sub_agent_results', [])
        
        # Prioritize README content as the main output
        final_doc_parts = []
        
        # README is the primary documentation
        if 'readme' in sections:
            final_doc_parts.append(sections['readme'])
        
        # Add other sections with headers
        for section_name, content in sections.items():
            if section_name != 'readme' and content:
                # These would typically be separate files, but we track them
                pass
        
        # Assemble final documentation
        if final_doc_parts:
            state['final_documentation'] = '\n\n'.join(final_doc_parts)
        else:
            # Fallback: combine any available content
            all_content = [
                r.get('content', '') for r in results 
                if r.get('status') == 'success' and r.get('content')
            ]
            state['final_documentation'] = '\n\n---\n\n'.join(all_content) if all_content else ''
        
        state['intermediate_results'].append({
            'step': 'documentation_assembly',
            'sections_assembled': list(sections.keys()),
            'total_length': len(state.get('final_documentation', ''))
        })
        
        return state
    
    async def _validate_output_node(
        self, 
        state: DocSynthesizerGraphState
    ) -> DocSynthesizerGraphState:
        """Validate the final assembled documentation."""
        logger.info("DocSynthesizer: Validating output")
        
        final_doc = state.get('final_documentation', '')
        
        validation_results = {
            'has_content': bool(final_doc),
            'length': len(final_doc),
            'has_title': final_doc.startswith('#') if final_doc else False,
            'sections_count': final_doc.count('\n## ') + final_doc.count('\n# '),
        }
        
        # Check for common issues
        issues = []
        if not validation_results['has_content']:
            issues.append("No documentation content generated")
        if validation_results['length'] < 100:
            issues.append("Documentation seems too short")
        if not validation_results['has_title']:
            issues.append("Documentation missing title")
        
        validation_results['issues'] = issues
        validation_results['is_valid'] = len(issues) == 0
        
        state['metadata']['validation'] = validation_results
        state['intermediate_results'].append({
            'step': 'output_validation',
            **validation_results
        })
        
        if issues:
            logger.warning(f"DocSynthesizer: Validation issues: {issues}")
        
        return state
    
    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:
        """Post-process orchestrator results."""
        return {
            'content': final_state.get('final_documentation', ''),
            'metadata': {
                **final_state.get('metadata', {}),
                'completed_agents': [
                    a.value if hasattr(a, 'value') else a 
                    for a in final_state.get('completed_agents', [])
                ],
                'sections': list(final_state.get('documentation_sections', {}).keys())
            },
            'intermediate_steps': final_state.get('intermediate_results', [])
        }