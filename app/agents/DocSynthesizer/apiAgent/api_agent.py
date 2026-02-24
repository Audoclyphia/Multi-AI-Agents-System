"""API Documentation Agent - Single Endpoint Documentation.

Workflow:
1. QUERY KG → Get endpoint + summary (all that's available)
2. LLM PROCESSING → Infer method, params, body, responses, examples
3. FORMAT OUTPUT → Convert to JSON/YAML/Markdown
"""

from typing import Optional, Any, Dict
import time
from langgraph.graph import StateGraph, END
from langchain_core.language_models import BaseChatModel

from .state import ApiAgentState, OutputFormat, AgentOutput
from .nodes import (
    query_knowledge_graph_node,
    llm_processing_node,
    output_node,
)
from .tools import create_api_agent_tools


class ApiDocumentationAgent:
    """
    Agent for generating API documentation for a single endpoint.

    """    
    def __init__(
        self,
        llm: BaseChatModel,
        knowledge_graph: Optional[Any] = None,
    ):
        """
        Initialize the API Documentation Agent.
        
        Args:
            llm: Language model for documentation generation
            knowledge_graph: Knowledge graph client (optional)
        """
        self.llm = llm
        self.knowledge_graph = knowledge_graph
        self.tools = create_api_agent_tools(knowledge_graph, llm)
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the 3-step workflow graph."""
        
        workflow = StateGraph(ApiAgentState)
        
        # Add nodes
        workflow.add_node("query_kg", query_knowledge_graph_node)
        workflow.add_node("llm_processing", llm_processing_node)
        workflow.add_node("output", output_node)
        
        # Set entry point
        workflow.set_entry_point("query_kg")
        
        # Linear flow
        workflow.add_edge("query_kg", "llm_processing")
        workflow.add_edge("llm_processing", "output")
        workflow.add_edge("output", END)
        
        return workflow.compile()
    
    async def document_endpoint(
        self,
        endpoint: str,
        repository: str,
        output_format: str = "openapi_json"
    ) -> AgentOutput:
        """
        Generate documentation for a single endpoint.
        
        Args:
            endpoint: The endpoint path (e.g., "/auth/login")
            repository: Repository identifier (e.g., "my-org/api-service")
            output_format: Output format (openapi_json, openapi_yaml, markdown)
            
        Returns:
            AgentOutput with documentation and status
        """
        initial_state: ApiAgentState = {
            "endpoint_path": endpoint,
            "repository_id": repository,
            "endpoint_data": [],
            "kg_query_success": False,
            "generated_docs": [],
            "llm_success": False,
            "output_format": OutputFormat(output_format) if output_format else OutputFormat.OPENAPI_JSON,
            "formatted_output": "",
            "agent_output": {},
            "current_step": "query_kg",
            "errors": [],
            "start_time": time.time(),
        }
        
        run_config = {
            "configurable": {
                "kg_tool": self.tools.get("kg_tool"),
                "doc_generator": self.tools.get("doc_generator"),
                "formatter": self.tools.get("formatter"),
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
            "output_format": "openapi_json"  # optional
        }
        """
        endpoint = request.get("endpoint", "")
        repository = request.get("repository", "")
        output_format = request.get("output_format", "openapi_json")
        
        result = await self.document_endpoint(
            endpoint=endpoint,
            repository=repository,
            output_format=output_format,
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
        }
