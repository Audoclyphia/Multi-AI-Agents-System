"""Changelog Composer Agent - Generate changelog from last commit.

Workflow:
1. FETCH COMMIT → Extract last commit from GitHub webhook payload
2. QUERY KG → Get context for changed files using URIs
3. EVALUATE WORTH → Determine if commit is changelog-worthy
4. CATEGORIZE → Assign category (Added, Fixed, etc.)
5. GENERATE DESCRIPTION → Create user-friendly description
6. CHECK DUPLICATES → Verify entry isn't already in changelog
7. OUTPUT → Format and generate final changelog
"""

from typing import Optional, Any, Dict, List
import time
from langgraph.graph import StateGraph, END
from langchain_core.language_models import BaseChatModel

from .state import ChangelogAgentState, FormatStyle, AgentOutput
from .nodes import (
    fetch_commit_node,
    query_kg_node,
    evaluate_worth_node,
    categorize_commit_node,
    generate_description_node,
    check_duplicates_node,
    output_node,
    should_continue_after_fetch,
    should_continue_after_evaluate,
)
from .tools import create_changelog_agent_tools
from app.agents.base.agent import BaseAgent
from app.domain.enums.agent_type import AgentType


class ChangelogComposerAgent(BaseAgent[ChangelogAgentState]):
    """
    Agent for generating changelog entries from GitHub commits.
    
    Uses Knowledge Graph for context and LLM for intelligent
    categorization and description generation.
    """
    
    def __init__(
        self,
        llm: BaseChatModel,
        knowledge_graph: Optional[Any] = None,
        checkpointer: Optional[Any] = None,
        store: Optional[Any] = None,
    ):
        """
        Initialize the Changelog Composer Agent.
        
        Args:
            llm: Language model for categorization and description
            knowledge_graph: Knowledge graph client for file context
        """
        self.knowledge_graph = knowledge_graph
        self._tool_registry: Dict[str, Any] = {}
        super().__init__(agent_type=AgentType.CHANGELOG_GENERATOR, llm=llm, checkpointer=checkpointer, store=store)
        # Backward-compat for callers that accessed .graph directly.
        self.graph = self._compiled_graph

    # ------------------------------------------------------------------
    # BaseAgent abstract method implementations
    # ------------------------------------------------------------------

    def _initialize_tools(self) -> List[Any]:
        self._tool_registry = create_changelog_agent_tools(self.knowledge_graph, self.llm)
        return [tool for tool in self._tool_registry.values() if tool is not None]

    def _build_workflow(self) -> StateGraph:
        """Build the 7-step workflow graph."""
        
        workflow = StateGraph(ChangelogAgentState)
        
        # Add all nodes
        workflow.add_node("fetch_commit", fetch_commit_node)
        workflow.add_node("query_kg", query_kg_node)
        workflow.add_node("evaluate_worth", evaluate_worth_node)
        workflow.add_node("categorize", categorize_commit_node)
        workflow.add_node("generate_description", generate_description_node)
        workflow.add_node("check_duplicates", check_duplicates_node)
        workflow.add_node("output", output_node)
        
        # Set entry point
        workflow.set_entry_point("fetch_commit")
        
        # Add conditional edges
        workflow.add_conditional_edges(
            "fetch_commit",
            should_continue_after_fetch,
            {
                "query_kg": "query_kg",
                "output": "output",
            }
        )
        
        workflow.add_edge("query_kg", "evaluate_worth")
        
        workflow.add_conditional_edges(
            "evaluate_worth",
            should_continue_after_evaluate,
            {
                "categorize": "categorize",
                "output": "output",
            }
        )
        
        workflow.add_edge("categorize", "generate_description")
        workflow.add_edge("generate_description", "check_duplicates")
        workflow.add_edge("check_duplicates", "output")
        workflow.add_edge("output", END)
        
        return workflow

    def _get_system_prompt(self) -> str:
        # Nodes manage their own prompts; no global system prompt required.
        return ""

    async def _pre_process(self, state: ChangelogAgentState) -> ChangelogAgentState:
        """Skip base system-prompt injection; ChangelogAgentState has no messages."""
        return state

    def _get_run_config(self, state: Any = None) -> dict:
        if state is None:
            state = {}
        repo_id = state.get("repository_id") if hasattr(state, "get") else getattr(state, "repository_id", "")
        task_id = state.get("task_id") if hasattr(state, "get") else getattr(state, "task_id", "")
        user_id = state.get("user_id") if hasattr(state, "get") else getattr(state, "user_id", "")

        return {
            "run_name": "ChangelogComposerAgent",
            "tags": ["changelog-agent", "orchestrator"],
            "metadata": {
                "repository_id": repo_id or "",
                "task_id": task_id or "",
                "user_id": user_id or "",
            },
            "configurable": {
                "commit_fetcher": self._tool_registry.get("commit_fetcher"),
                "kg_query": self._tool_registry.get("kg_query"),
                "evaluator": self._tool_registry.get("evaluator"),
                "categorizer": self._tool_registry.get("categorizer"),
                "description_generator": self._tool_registry.get("description_generator"),
                "duplicate_checker": self._tool_registry.get("duplicate_checker"),
                "formatter": self._tool_registry.get("formatter"),
                "store": self.store,
            }
        }

    def create_initial_state(self, **kwargs) -> ChangelogAgentState:
        format_style = kwargs.get("format_style", "keepachangelog")
        try:
            style = FormatStyle(format_style)
        except ValueError:
            style = FormatStyle.KEEPACHANGELOG

        return {
            "repository_id": kwargs.get("repository_id") or "",
            "task_id": kwargs.get("task_id") or "",
            "user_id": kwargs.get("user_id"),
            "version": kwargs.get("version"),
            "format_style": style,
            "qa_feedback": kwargs.get("qa_feedback"),
            "commit": None,
            "file_changes": [],
            "commit_fetched": False,
            "kg_context": {},
            "kg_query_success": False,
            "evaluated_commit": None,
            "categorized_commit": None,
            "described_commit": None,
            "existing_changelog": kwargs.get("existing_changelog", ""),
            "final_commit": None,
            "changelog_entries": [],
            "updated_changelog": "",
            "agent_output": {},
            "current_step": "fetch_commit",
            "errors": [],
            "start_time": time.time(),
        }

    def _build_graph(self) -> StateGraph:
        """Backward-compatible wrapper for legacy callers/tests."""
        return self._build_workflow()
    
    async def execute(
        self,
        task_data: Dict[str, Any] = None,
        version: Optional[str] = None,
        format_style: str = "keepachangelog",
        existing_changelog: str = "",
        repository_id: Optional[str] = None,
        task_id: Optional[str] = None,
        user_id: Optional[str] = None,
        qa_feedback: Optional[str] = None,
    ) -> AgentOutput:
        """
        Generate changelog entries from task data.
        
        Args:
            task_data: Protobuf task payload with commits and file changes
            version: Target version string (e.g., "1.2.0")
            format_style: Changelog format (keepachangelog, conventional, simple)
            existing_changelog: Current changelog.md content for duplicate checking
            repository_id: Repository identifier
            task_id: Task identifier
            
        Returns:
            AgentOutput with changelog content and status
        """
        task_data = task_data or {}

        initial_state = self.create_initial_state(
            repository_id=repository_id,
            task_id=task_id,
            user_id=user_id,
            version=version,
            format_style=format_style,
            existing_changelog=existing_changelog,
            qa_feedback=qa_feedback,
        )

        run_config = self._get_run_config(initial_state)
        run_config.setdefault("configurable", {}).update(
            {
                "task_data": task_data,
            }
        )

        # Run the workflow
        final_state = await self._compiled_graph.ainvoke(initial_state, config=run_config)
        
        return final_state.get("agent_output", AgentOutput(
            agent="changelog_composer",
            status="error",
            error_message="Workflow did not complete",
        ))
    
    async def generate_from_commit(
        self,
        commit: dict = None,
        commits: list = None,
        file_changes: list = None,
        version: Optional[str] = None,
        format_style: str = "keepachangelog",
        existing_changelog: str = "",
        repository_id: str = "",
    ) -> AgentOutput:
        """
        Generate changelog directly from commit data (alternative entry point).
        
        Useful when commit is already parsed from GitHub API or other sources.
        Only processes a single commit (the last one if list provided).
        
        Args:
            commit: Single commit dict with sha, message, author, timestamp
            commits: List of commits (last one will be used)
            file_changes: List of file change dicts
            version: Target version string
            format_style: Changelog format style
            existing_changelog: Current changelog content
            repository_id: Repository identifier
            
        Returns:
            AgentOutput with changelog content and status
        """
        # Build task_data structure expected by fetch_commit_node
        # If single commit provided, wrap in list; if list provided, use as is
        commit_list = [commit] if commit else (commits or [])
        task_data = {
            "update_task": {
                "commits": commit_list,
                "changed_files": file_changes or [],
            }
        }
        
        return await self.execute(
            task_data=task_data,
            version=version,
            format_style=format_style,
            existing_changelog=existing_changelog,
            repository_id=repository_id,
        )
