"""API Documentation Agent - Single Endpoint Documentation.

Workflow:
1. PROCESS DELETES → Handle DELETE/MODIFY (delete old) operations
2. QUERY KG → Get endpoint + summary (all that's available)
3. LLM PROCESSING → Infer method, params, body, responses, examples
4. REFLECTOR → Validate LLM output against KG data
5. FORMAT OUTPUT → Convert to JSON/YAML/Markdown and save to YAML file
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


class ApiDocumentationAgent:
    """
    Agent for generating API documentation for a single endpoint.

    Supports three operation types:
    - ADD: Generate and add new endpoint documentation
    - MODIFY: Delete old endpoint, generate and add new one
    - DELETE: Remove endpoint from YAML file
    """    
    def __init__(
        self,
        llm: BaseChatModel,
        knowledge_graph: Optional[Any] = None,
        yaml_file_path: str = "api_documentation.yaml",
    ):
        """
        Initialize the API Documentation Agent.
        
        Args:
            llm: Language model for documentation generation
            knowledge_graph: Knowledge graph client (optional)
            yaml_file_path: Path to the YAML documentation file
        """
        self.llm = llm
        self.knowledge_graph = knowledge_graph
        self.tools = create_api_agent_tools(knowledge_graph, llm, yaml_file_path)
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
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
        
        return workflow.compile()
    
    async def document_endpoint(
        self,
        endpoint: str,
        repository: str,
        output_format: str = "openapi_json",
        endpoint_operations: List[EndpointOperation] = None,
        max_regenerations: int = 2,
    ) -> AgentOutput:
        """
        Generate documentation for a single endpoint.
        
        Args:
            endpoint: The endpoint path (e.g., "/auth/login")
            repository: Repository identifier (e.g., "my-org/api-service")
            output_format: Output format (openapi_json, openapi_yaml, markdown)
            endpoint_operations: List of operations to perform (ADD, MODIFY, DELETE)
            max_regenerations: Max number of regeneration attempts (default: 2)
            
        Returns:
            AgentOutput with documentation and status
        """
        initial_state: ApiAgentState = {
            "endpoint_path": endpoint,
            "repository_id": repository,
            "endpoint_operations": endpoint_operations or [],
            "endpoint_data": [],
            "kg_query_success": False,
            "generated_docs": [],
            "llm_success": False,
            "reflection_result": {},
            "reflection_passed": False,
            "endpoints_to_regenerate": [],
            "regeneration_count": 0,
            "max_regenerations": max_regenerations,
            "output_format": OutputFormat(output_format) if output_format else OutputFormat.OPENAPI_JSON,
            "formatted_output": "",
            "agent_output": {},
            "operations_completed": [],
            "current_step": "process_deletes",
            "errors": [],
            "start_time": time.time(),
        }
        
        run_config = {
            "configurable": {
                "kg_tool": self.tools.get("kg_tool"),
                "doc_generator": self.tools.get("doc_generator"),
                "formatter": self.tools.get("formatter"),
                "yaml_tool": self.tools.get("yaml_tool"),
            }
        }
        
        final_state = await self.graph.ainvoke(initial_state, run_config)
        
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
        output_format = request.get("output_format", "openapi_json")
        endpoint_operations = request.get("endpoint_operations", [])
        
        result = await self.document_endpoint(
            endpoint=endpoint,
            repository=repository,
            output_format=output_format,
            endpoint_operations=endpoint_operations,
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
