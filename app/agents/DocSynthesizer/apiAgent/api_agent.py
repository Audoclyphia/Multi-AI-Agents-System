"""API Documentation Agent - Single Endpoint Documentation.

Workflow:
1. PROCESS DELETES → Handle DELETE/MODIFY (delete old) operations
2. QUERY KG → Get endpoint + summary (all that's available)
3. LLM PROCESSING → Infer method, params, body, responses, examples
4. REFLECTOR → Validate LLM output against KG data
5. FORMAT OUTPUT → Update and return YAML via workflow state
"""

from typing import Optional, Any, Dict, List
import time
from langgraph.graph import StateGraph, END
from langchain_core.language_models import BaseChatModel

from .state import ApiAgentState, OutputFormat, AgentOutput, EndpointOperation
from .nodes import (
    process_deletes_node,
    query_knowledge_graph_node,
    llm_processing_node,
    reflector_node,
    output_node,
)
from .tools import create_api_agent_tools
from app.agents.base.agent import BaseAgent
from ....domain.enums.agent_type import AgentType

class ApiDocumentationAgent(BaseAgent[ApiAgentState]):
    """
    Agent for generating API documentation for a single endpoint.

    Supports three operation types:
    - ADD: Generate and add new endpoint documentation
    - MODIFY: Delete old endpoint, generate and add new one
    - DELETE: Remove endpoint from in-memory YAML state
    """    
    def __init__(
        self,
        llm: BaseChatModel,
        max_retries: int = 3,
        checkpointer=None,
        store=None,
        knowledge_graph: Optional[Any] = None,
        yaml_file_path: str = "api_documentation.yaml",
    ):
        """
        Initialize the API Documentation Agent.
        
        Args:
            llm: Language model for documentation generation
            knowledge_graph: Knowledge graph client (optional)
            yaml_file_path: Deprecated compatibility arg (state-only mode ignores file persistence)
        """
        self.knowledge_graph = knowledge_graph
        self.yaml_file_path = yaml_file_path
        self._tool_registry: Dict[str, Any] = {}
        super().__init__(
            agent_type=AgentType.API_DOCUMENTER,
            llm=llm,
            max_retries=max_retries,
            checkpointer=checkpointer,
            store=store,
        )
        # Backward-compat for callers that accessed .graph directly.
        self.graph = self._compiled_graph

    # ------------------------------------------------------------------
    # BaseAgent abstract method implementations
    # ------------------------------------------------------------------

    def _initialize_tools(self) -> List[Any]:
        # Extract repository_id from knowledge_graph if available for validation
        kg_repo_id = getattr(self.knowledge_graph, 'repo_id', None) if self.knowledge_graph else None
        self._tool_registry = create_api_agent_tools(
            self.knowledge_graph,
            self.llm,
            self.yaml_file_path,
            repository_id=kg_repo_id,
        )
        return list(self._tool_registry.values())

    def _build_workflow(self) -> StateGraph:
        """Build the 5-step workflow graph with regeneration loop."""
        
        workflow = StateGraph(ApiAgentState)
        
        # Add nodes
        workflow.add_node("process_deletes", process_deletes_node)
        workflow.add_node("query_kg", query_knowledge_graph_node)
        workflow.add_node("llm_processing", llm_processing_node)
        workflow.add_node("reflector", reflector_node)
        workflow.add_node("output", output_node)
        
        # Set entry point
        workflow.set_entry_point("process_deletes")
        
        # Linear flow up to reflector
        workflow.add_edge("process_deletes", "query_kg")
        workflow.add_edge("query_kg", "llm_processing")
        workflow.add_edge("llm_processing", "reflector")
        
        # Conditional edge from reflector: regenerate or output
        def should_regenerate(state: ApiAgentState) -> str:
            """Route to llm_processing if regeneration needed, else output."""
            endpoints_to_regen = state.get("endpoints_to_regenerate", [])
            if endpoints_to_regen:
                return "llm_processing"
            return "output"
        
        workflow.add_conditional_edges(
            "reflector",
            should_regenerate,
            {
                "llm_processing": "llm_processing",
                "output": "output"
            }
        )
        
        workflow.add_edge("output", END)
        
        return workflow

    def _get_system_prompt(self) -> str:
        # Nodes manage their own prompts; no global system prompt required.
        return ""

    async def _pre_process(self, state: ApiAgentState) -> ApiAgentState:
        """Skip base system-prompt injection; ApiAgentState has no messages."""
        return state

    def _get_run_config(self, state: Any = None) -> dict:
        if state is None:
            state = {}
        repo_id = state.get("repository_id") if hasattr(state, "get") else getattr(state, "repository_id", "")
        task_id = state.get("task_id") if hasattr(state, "get") else getattr(state, "task_id", "")
        user_id = state.get("user_id") if hasattr(state, "get") else getattr(state, "user_id", "")

        return {
            "run_name": "ApiDocumentationAgent",
            "tags": ["api-agent", "doc-synthesizer"],
            "metadata": {
                "repository_id": repo_id or "",
                "task_id": task_id or "",
                "user_id": user_id or "",
            },
            "configurable": {
                "kg_tool": self._tool_registry.get("kg_tool"),
                "doc_generator": self._tool_registry.get("doc_generator"),
                "formatter": self._tool_registry.get("formatter"),
                "yaml_tool": self._tool_registry.get("yaml_tool"),
            }
        }

    def create_initial_state(self, **kwargs) -> ApiAgentState:
        endpoint = kwargs.get("endpoint", "")
        repository = kwargs.get("repository", "")
        output_format = kwargs.get("output_format", "openapi_yaml")
        endpoint_operations = kwargs.get("endpoint_operations") or []
        max_regenerations = kwargs.get("max_regenerations", 2)
        existing_api_document = kwargs.get("existing_api_document", "") or ""

        return {
            "endpoint_path": endpoint,
            "repository_id": repository,
            "user_id": kwargs.get("user_id"),
            "cross_repo_topology": kwargs.get("cross_repo_topology") or {},
            "existing_api_document": existing_api_document,
            "api_yaml_spec": {},
            "endpoint_operations": endpoint_operations,
            "endpoint_data": [],
            "kg_query_success": False,
            "generated_docs": [],
            "llm_success": False,
            "reflection_result": {},
            "reflection_passed": False,
            "endpoints_to_regenerate": [],
            "regeneration_count": 0,
            "max_regenerations": max_regenerations,
            "output_format": OutputFormat.OPENAPI_YAML,
            "formatted_output": "",
            "agent_output": {},
            "operations_completed": [],
            "current_step": "process_deletes",
            "errors": [],
            "start_time": time.time(),
            "qa_feedback": kwargs.get("qa_feedback"),
        }
    
    async def document_endpoint(
        self,
        endpoint: str,
        repository: str,
        output_format: str = "openapi_yaml",
        endpoint_operations: List[EndpointOperation] = None,
        max_regenerations: int = 2,
        user_id: Optional[str] = None,
        existing_api_document: str = "",
        qa_feedback: Optional[Dict[str, Any]] = None,
    ) -> AgentOutput:
        """
        Generate documentation for a single endpoint.
        
        Args:
            endpoint: The endpoint path (e.g., "/auth/login")
            repository: Repository identifier (e.g., "my-org/api-service")
            output_format: Output format (YAML only in current implementation)
            endpoint_operations: List of operations to perform (ADD, MODIFY, DELETE)
            max_regenerations: Max number of regeneration attempts (default: 2)
            
        Returns:
            AgentOutput with documentation and status
        """
        initial_state = self.create_initial_state(
            endpoint=endpoint,
            repository=repository,
            user_id=user_id,
            output_format=output_format,
            endpoint_operations=endpoint_operations,
            max_regenerations=max_regenerations,
            existing_api_document=existing_api_document,
            qa_feedback=qa_feedback,
        )

        run_config = self._get_run_config(initial_state)
        run_config.setdefault("configurable", {}).update(
            {
                "existing_api_document": existing_api_document or "",
            }
        )

        final_state = await self._compiled_graph.ainvoke(initial_state, run_config)
        
        return final_state.get("agent_output", {})
    
    async def handle_orchestrator_request(
        self,
        request: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        Handle a request from the Orchestrator.
        
        Expected request format:
        {
            "endpoint": "/auth/login",
            "repository": "my-org/api-service",
            "output_format": "openapi_json",  # optional
            "endpoint_operations": [          # optional
                {
                    "operation": "add",
                    "endpoint": "/new/endpoint",
                    "method": "POST"
                },
                {
                    "operation": "modify",
                    "old_endpoint": "/old/url",
                    "new_endpoint": "/new/url",
                    "method": "GET"
                },
                {
                    "operation": "delete",
                    "endpoint": "/removed/endpoint",
                    "method": "DELETE"
                }
            ]
        }
        """
        endpoint = request.get("endpoint", "")
        repository = request.get("repository", "")
        user_id = request.get("user_id")
        output_format = request.get("output_format", "openapi_yaml")
        if str(output_format).lower() not in {"openapi_yaml", "yaml", "yml"}:
            output_format = "openapi_yaml"
        endpoint_operations = request.get("endpoint_operations", [])
        existing_api_document = request.get("existing_api_document", "")
        qa_feedback = request.get("qa_feedback")
        
        result = await self.document_endpoint(
            endpoint=endpoint,
            repository=repository,
            user_id=user_id,
            output_format=output_format,
            endpoint_operations=endpoint_operations,
            existing_api_document=existing_api_document,
            qa_feedback=qa_feedback,
        )
        
        if isinstance(result, dict):
            return result
        
        return {
            "agent": result.get("agent", "api_agent"),
            "endpoint": result.get("endpoint", endpoint),
            "documentation": result.get("documentation", {}),
            "status": result.get("status", "error"),
            "processing_time_ms": result.get("processing_time_ms", 0),
            "error_message": result.get("error_message"),
            "operations_completed": result.get("operations_completed"),
        }
