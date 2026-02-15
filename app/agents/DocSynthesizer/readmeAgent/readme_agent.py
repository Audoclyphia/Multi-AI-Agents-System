"""README Agent - Generates README documentation using LangGraph workflow."""

from typing import Optional, Any, Dict
from langgraph.graph import StateGraph, END
from langchain_core.language_models import BaseChatModel

from .state import (
    ReadmeAgentState,
    ReadmeConfig,
    Audience,
    Goal,
    Verbosity,
    Tone,
    BadgeStyle,
    ALL_AVAILABLE_SECTIONS
)
from .nodes import (
    gather_context_node,
    analyze_repository_node,
    plan_sections_node,
    generate_sections_node,
    assemble_readme_node,
    validate_readme_node
)
from .tools import create_readme_tools


class ReadmeAgent:
    """
    Agent for generating README documentation with configurable output.
    
    Uses a LangGraph workflow to:
    1. Gather context from knowledge graph
    2. Analyze repository structure
    3. Plan sections based on config
    4. Generate each section individually
    5. Assemble into final README
    6. Validate and refine output
    """
    
    def __init__(
        self,
        llm: BaseChatModel,
        knowledge_graph: Optional[Any] = None
    ):
        """
        Initialize the README Agent.
        
        Args:
            llm: Language model for generation
            knowledge_graph: Knowledge graph client for context retrieval
        """
        self.llm = llm
        self.tools = create_readme_tools(knowledge_graph)
        self.graph = self._build_graph()
    
    def _build_graph(self) -> StateGraph:
        """Build the README generation workflow graph."""
        
        workflow = StateGraph(ReadmeAgentState)
        
        # Add nodes
        workflow.add_node("gather_context", gather_context_node)
        workflow.add_node("analyze", analyze_repository_node)
        workflow.add_node("plan_sections", plan_sections_node)
        workflow.add_node("generate_sections", generate_sections_node)
        workflow.add_node("assemble", assemble_readme_node)
        workflow.add_node("validate", validate_readme_node)
        
        # Define edges - linear flow
        workflow.set_entry_point("gather_context")
        workflow.add_edge("gather_context", "analyze")
        workflow.add_edge("analyze", "plan_sections")
        workflow.add_edge("plan_sections", "generate_sections")
        workflow.add_edge("generate_sections", "assemble")
        workflow.add_edge("assemble", "validate")
        workflow.add_edge("validate", END)
        
        return workflow.compile()
    
    async def generate(
        self,
        repository_id: str,
        task_id: str,
        config: Optional[ReadmeConfig] = None
    ) -> str:
        """
        Generate README for a repository.
        
        Args:
            repository_id: ID of the repository in knowledge graph
            task_id: Task tracking ID
            config: README configuration (audience, goal, sections, etc.)
            
        Returns:
            Generated README content as markdown string
        """
        if config is None:
            config = self._get_default_config()
        
        initial_state: ReadmeAgentState = {
            "repository_id": repository_id,
            "task_id": task_id,
            "config": config,
            "current_step": "gather_context",
            "planned_sections": [],
            "sections": [],
            "readme_content": "",
            "retry_count": 0
        }
        
        result = await self.graph.ainvoke(
            initial_state,
            config={
                "configurable": {
                    "llm": self.llm,
                    "kg_tool": self.tools["kg_tool"],
                    "project_detector": self.tools["project_detector"],
                    "badge_detector": self.tools["badge_detector"]
                }
            }
        )
        
        return result.get("readme_content", "")
    
    def _get_default_config(self) -> ReadmeConfig:
        """Get default README configuration."""
        return {
            "audience": Audience.DEVELOPERS,
            "goal": Goal.GET_STARTED_FAST,
            "verbosity": Verbosity.STANDARD,
            "tone": Tone.FRIENDLY,
            "include_badges": BadgeStyle.DETECTED,
            "custom_badges": None,
            "sections": ALL_AVAILABLE_SECTIONS
        }
    
    @staticmethod
    def create_config(
        audience: Audience = Audience.DEVELOPERS,
        goal: Goal = Goal.GET_STARTED_FAST,
        verbosity: Verbosity = Verbosity.STANDARD,
        tone: Tone = Tone.FRIENDLY,
        include_badges: BadgeStyle = BadgeStyle.DETECTED,
        custom_badges: Optional[list] = None,
        sections: Optional[list] = None
    ) -> ReadmeConfig:
        """
        Helper to create a README configuration.
        
        Args:
            audience: Target audience for the README
            goal: Primary goal of the documentation
            verbosity: Level of detail (minimal/standard/detailed)
            tone: Writing tone (neutral/friendly/formal)
            include_badges: Badge style (none/detected/custom)
            custom_badges: List of custom badge markdown strings
            sections: List of sections to include (in order)
            
        Returns:
            ReadmeConfig dictionary
        """
        return {
            "audience": audience,
            "goal": goal,
            "verbosity": verbosity,
            "tone": tone,
            "include_badges": include_badges,
            "custom_badges": custom_badges,
            "sections": sections or ALL_AVAILABLE_SECTIONS
        }