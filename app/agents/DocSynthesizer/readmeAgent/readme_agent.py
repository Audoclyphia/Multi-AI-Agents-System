from typing import Dict, Any, List, Optional
from langgraph.graph import StateGraph, END

from ....agents.base.agent import BaseAgent
from ....agents.base.nodes import WorkflowNodeBuilder
from ....infrastructure.llm.provider import LLMProvider
from ....infrastructure.messaging.protobuf.mapper import ProtobufMapper
from ....domain.enums.agent_type import AgentType
from .state import ReadmeAgentState, ReadmeGraphState
from .nodes import (
    TaskAnalysisNode,
    KnowledgeGraphQueryNode,
    ChangeAnalysisNode,
    OutlineGenerationNode,
    ReadmeWritingNode,
    ValidationNode,
    FinalizeNode,
    TaskTypeRoutingNode,
    ValidationRoutingNode
)
from .tools import (
    ProtobufTaskAnalyzerTool,
    KnowledgeGraphQueryTool,
    FileStructureAnalyzerTool,
    ReadmeValidatorTool,
    ChangeImpactAnalyzerTool
)


class ReadmeAgent(BaseAgent):
    """Agent specialized in generating comprehensive README documentation."""
    
    def __init__(
        self, 
        llm_provider: LLMProvider, 
        knowledge_graph_service=None
    ):
        self.knowledge_graph = knowledge_graph_service
        self.protobuf_mapper = ProtobufMapper()
        self.node_builder = WorkflowNodeBuilder()
        
        super().__init__(
            agent_type=AgentType.README,
            llm_provider=llm_provider
        )
        
        self._initialize_nodes()
    
    def _initialize_nodes(self) -> None:
        """Initialize all workflow nodes."""
        tools = self._initialize_tools()
        
        self.node_builder.register_node(
            TaskAnalysisNode("analyze_task", self.llm_provider, tools)
        )
        self.node_builder.register_node(
            KnowledgeGraphQueryNode("query_knowledge_graph", self.llm_provider, tools)
        )
        self.node_builder.register_node(
            ChangeAnalysisNode("analyze_changes", self.llm_provider, tools)
        )
        self.node_builder.register_node(
            OutlineGenerationNode("generate_outline", self.llm_provider, tools)
        )
        self.node_builder.register_node(
            ReadmeWritingNode("write_readme", self.llm_provider, tools)
        )
        self.node_builder.register_node(
            ValidationNode("validate_output", self.llm_provider, tools)
        )
        self.node_builder.register_node(
            FinalizeNode("finalize", self.llm_provider, tools)
        )
        
        self.node_builder.register_conditional_node(
            TaskTypeRoutingNode("route_by_task_type")
        )
        self.node_builder.register_conditional_node(
            ValidationRoutingNode("route_by_validation")
        )
    
    def _initialize_tools(self) -> List[Any]:
        """Initialize README-specific tools."""
        tools = []
        
        task_tool = ProtobufTaskAnalyzerTool()
        tools.append(task_tool.to_langchain_tool())
        
        if self.knowledge_graph:
            kg_tool = KnowledgeGraphQueryTool(self.knowledge_graph)
            tools.append(kg_tool.to_langchain_tool())
        
        structure_tool = FileStructureAnalyzerTool()
        tools.append(structure_tool.to_langchain_tool())
        
        change_tool = ChangeImpactAnalyzerTool()
        tools.append(change_tool.to_langchain_tool())
        
        validator_tool = ReadmeValidatorTool()
        tools.append(validator_tool.to_langchain_tool())
        
        return tools
    
    def _get_system_prompt(self) -> str:
        """Get README agent system prompt."""
        from . import prompts
        return prompts.SYSTEM_PROMPT
    
    def _build_workflow(self) -> StateGraph:
        """Build LangGraph workflow for README generation."""
        workflow = StateGraph(ReadmeGraphState)
        
        for node_name, node in self.node_builder.nodes.items():
            workflow.add_node(
                node_name, 
                self.node_builder.create_node_handler(node)
            )
        
        workflow.set_entry_point("analyze_task")
        
        workflow.add_conditional_edges(
            "analyze_task",
            self._get_task_type_router(),
            {
                "initialize": "query_knowledge_graph",
                "update": "analyze_changes",
                "regenerate": "query_knowledge_graph"
            }
        )
        
        workflow.add_edge("query_knowledge_graph", "generate_outline")
        workflow.add_edge("analyze_changes", "generate_outline")
        workflow.add_edge("generate_outline", "write_readme")
        workflow.add_edge("write_readme", "validate_output")
        
        workflow.add_conditional_edges(
            "validate_output",
            self._get_validation_router(),
            {
                "rewrite": "write_readme",
                "finalize": "finalize"
            }
        )
        
        workflow.add_edge("finalize", END)
        
        return workflow
    
    def _get_task_type_router(self):
        """Get task type routing function."""
        routing_node = self.node_builder.get_conditional_node("route_by_task_type")
        return lambda state: routing_node.evaluate(state)
    
    def _get_validation_router(self):
        """Get validation routing function."""
        routing_node = self.node_builder.get_conditional_node("route_by_validation")
        return lambda state: routing_node.evaluate(state)
    
    def create_initial_state(self, **kwargs) -> ReadmeGraphState:
        """Create initial state for README generation."""
        return ReadmeGraphState(
            messages=[],
            agent_type=AgentType.README,
            current_task=kwargs.get('task'),
            task_type=kwargs.get('task_type', 'initialize'),
            repository_context=kwargs.get('repository_context', {}),
            file_changes=kwargs.get('file_changes', []),
            kg_context={},
            change_analysis=None,
            outline=None,
            generated_sections={},
            current_section=None,
            readme_content='',
            final_result=None,
            validation_score=0.0,
            validation_issues=[],
            retry_count=0,
            max_retries=2,
            intermediate_results=[],
            error=None,
            metadata=kwargs.get('metadata', {})
        )