"""README Agent - Generates README documentation using LangGraph workflow."""

from typing import Optional, Any, Dict, List
from langgraph.graph import StateGraph, END
from langchain_core.language_models import BaseChatModel

from ....domain.enums.agent_type import AgentType
from ...base.agent import BaseAgent, AgentResult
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
    validate_readme_node
)
from .tools import create_readme_tools
from .prompts import build_system_prompt

class ReadmeAgent(BaseAgent[ReadmeAgentState]):
    """
    Agent for generating README documentation with configurable output.
    
    Uses a LangGraph workflow to:
    1. Gather context from knowledge graph
    2. Analyze repository structure
    3. Plan sections based on config
    4. Generate the full README in a single LLM call
    5. Validate and refine output
    """
    
    def __init__(
        self,
        llm: BaseChatModel,
        knowledge_graph: Optional[Any] = None,
        checkpointer: Optional[Any] = None,
        store: Optional[Any] = None,
    ):
        """
        Initialize the README Agent.

        Args:
            llm: Language model for generation
            knowledge_graph: Knowledge graph client for context retrieval
            checkpointer: LangGraph checkpointer for state persistence
            store: LangGraph BaseStore for long-term memory
        """
        self._knowledge_graph = knowledge_graph
        super().__init__(
            agent_type=AgentType.README,
            llm=llm,
            checkpointer=checkpointer,
            store=store,
        )
    
    # ------------------------------------------------------------------
    # BaseAgent abstract method implementations
    # ------------------------------------------------------------------

    def _initialize_tools(self) -> List[Any]:
        """Create readme tools and cache the dict for _get_run_config."""
        self._tools_dict = create_readme_tools(self._knowledge_graph)
        return list(self._tools_dict.values())

    def _get_system_prompt(self) -> str:
        # Used by BaseAgent._pre_process as a fallback; the per-invocation
        # config-aware prompt is built inside generate_sections_node via
        # build_system_prompt(readme_config). Here we use the default config
        # so the base class always has a meaningful, structured prompt.
        return build_system_prompt(self._get_default_config())

    def create_initial_state(self, **kwargs) -> ReadmeAgentState:
        """Build the initial ReadmeAgentState from execute() kwargs."""
        config = {**self._get_default_config(), **(kwargs.get("config") or {})}
        return {
            "repository_id": kwargs.get("repository_id", ""),
            "task_id": kwargs.get("task_id", ""),
            "config": config,
            "current_step": "gather_context",
            "planned_sections": [],
            "sections": [],
            "readme_content": "",
            "retry_count": 0,
        }

    async def _pre_process(self, state: ReadmeAgentState) -> ReadmeAgentState:
        """Skip base system-prompt injection; ReadmeAgentState has no messages field.
        Tools are passed via the LangGraph configurable dict in _get_run_config."""
        return state

    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:
        """Extract readme_content as the content for AgentResult."""
        return {
            "content": final_state.get("readme_content", ""),
            "metadata": final_state.get("metadata", {}),
            "intermediate_steps": [],
        }

    def _get_run_config(self) -> Dict[str, Any]:
        """Pass LLM and tools to nodes via the LangGraph configurable dict."""
        return {
            "configurable": {
                "llm": self.llm,
                "kg_tool": self._tools_dict.get("kg_tool"),
                "project_detector": self._tools_dict.get("project_detector"),
                "badge_detector": self._tools_dict.get("badge_detector"),
            }
        }

    def _build_workflow(self) -> StateGraph:
        """Build the README generation workflow graph."""

        workflow = StateGraph(ReadmeAgentState)

        # Add nodes
        workflow.add_node("gather_context", gather_context_node)
        workflow.add_node("analyze", analyze_repository_node)
        workflow.add_node("plan_sections", plan_sections_node)
        workflow.add_node("generate_sections", generate_sections_node)
        workflow.add_node("validate", validate_readme_node)

        # Define edges - linear flow
        workflow.set_entry_point("gather_context")
        workflow.add_edge("gather_context", "analyze")
        workflow.add_edge("analyze", "plan_sections")
        workflow.add_edge("plan_sections", "generate_sections")
        workflow.add_edge("generate_sections", "validate")
        workflow.add_edge("validate", END)

        return workflow  # uncompiled; BaseAgent.__init__ calls .compile()
  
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
        result: AgentResult = await self.execute(
            repository_id=repository_id,
            task_id=task_id,
            config=config,
        )
        return result.content
    
    def _get_default_config(self) -> ReadmeConfig:
        """Get default README configuration."""
        return {
            "audience": Audience.DEVELOPERS,
            "goal": Goal.GET_STARTED_FAST,
            "verbosity": Verbosity.STANDARD,
            "tone": Tone.FRIENDLY,
            "include_badges": BadgeStyle.DETECTED,
            "custom_badges": None,
            "sections": ALL_AVAILABLE_SECTIONS,
            "project_scope": False,
        }
    
    @staticmethod
    def create_config(
        audience: Audience = Audience.DEVELOPERS,
        goal: Goal = Goal.GET_STARTED_FAST,
        verbosity: Verbosity = Verbosity.STANDARD,
        tone: Tone = Tone.FRIENDLY,
        include_badges: BadgeStyle = BadgeStyle.DETECTED,
        custom_badges: Optional[list] = None,
        sections: Optional[list] = None,
        project_scope: bool = False,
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
            project_scope: If True the README covers the whole project
                           including sibling repositories
            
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
            "sections": sections or ALL_AVAILABLE_SECTIONS,
            "project_scope": project_scope,
        }