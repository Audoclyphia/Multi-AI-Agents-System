"""Comment Agent — policy-based code comment generator.

Consumes precomputed KG Node data (uri, name, kind, summary,
code_snippet, metadata) and enforces documentation policy via
a rule-based decision engine.  LLM is used ONLY for comment
text generation.

Workflow (matches flowchart):

    retrieve_memories → get_modified_files → process_file →
      query_kg → filter_nodes → process_node →
        build_prompt → generate_comment → reflect →
          apply_patch → (back to process_node) →
        (back to process_file) →
    update_memories → END
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, StateGraph

from app.agents.base.agent import BaseAgent
from .state import (
    CommentAgentState,
    CommentConfig,
    CommentStyle,
    CommentVerbosity,
)
from .nodes import (
    retrieve_memories_node,
    get_modified_files_node,
    process_file_node,
    query_kg_node,
    filter_nodes_node,
    process_node_node,
    build_prompt_node,
    generate_comment_node,
    reflect_node,
    apply_patch_node,
    update_memories_node,
)
from .tools import create_comment_tools

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------
# Routing functions (read ``current_step`` from state)
# -----------------------------------------------------------------------

def _route_after_process_file(state: CommentAgentState) -> str:
    """process_file → query_kg (more files) | update_memories (done)."""
    return state.get("current_step", "update_memories")


def _route_after_process_node(state: CommentAgentState) -> str:
    """process_node → build_prompt (more nodes) | process_file (file done)."""
    return state.get("current_step", "process_file")


def _route_after_reflect(state: CommentAgentState) -> str:
    """reflect → apply_patch (pass) | build_prompt (retry) | process_node (skip)."""
    return state.get("current_step", "apply_patch")


# -----------------------------------------------------------------------
# Agent class
# -----------------------------------------------------------------------

class CommentAgent(BaseAgent):
    """
    Agent for generating code comments using a LangGraph workflow.

    Uses precomputed KG Node metadata (kind, summary, is_public,
    complexity_cyclomatic, is_modified, …) for rule-based filtering,
    then generates comment text via LLM for qualifying nodes only.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        knowledge_graph: Optional[Any] = None,
        store: Optional[Any] = None,
    ):
        """
        Args:
            llm:             Language model for comment text generation.
            knowledge_graph: KG client (e.g. Neo4jService) for querying nodes.
            store:           LangMem-compatible store for memory persistence.
        """
        self.knowledge_graph = knowledge_graph
        self.comment_tools = create_comment_tools(knowledge_graph)
        
        # Initialize base agent with tools list
        super().__init__(llm=llm, tools=list(self.comment_tools.values()), store=store)

    # ------------------------------------------------------------------
    # Abstract method implementations
    # ------------------------------------------------------------------

    def _get_state_class(self) -> type:
        """Return the state class for this agent."""
        return CommentAgentState

    def _get_node_definitions(self) -> Dict[str, Any]:
        """Return node name to function mappings."""
        return {
            "retrieve_memories": retrieve_memories_node,
            "get_modified_files": get_modified_files_node,
            "process_file": process_file_node,
            "query_kg": query_kg_node,
            "filter_nodes": filter_nodes_node,
            "process_node": process_node_node,
            "build_prompt": build_prompt_node,
            "generate_comment": generate_comment_node,
            "reflect": reflect_node,
            "apply_patch": apply_patch_node,
            "update_memories": update_memories_node,
        }

    def _get_entry_point(self) -> str:
        """Return the entry point node name."""
        return "retrieve_memories"

    def _configure_edges(self, workflow: StateGraph) -> None:
        """Configure edges for the comment generation workflow."""
        # ── Linear edges ──
        workflow.add_edge("retrieve_memories", "get_modified_files")
        workflow.add_edge("get_modified_files", "process_file")

        # ── File loop ──
        workflow.add_conditional_edges(
            "process_file",
            _route_after_process_file,
            {
                "query_kg": "query_kg",
                "update_memories": "update_memories",
            },
        )

        workflow.add_edge("query_kg", "filter_nodes")
        workflow.add_edge("filter_nodes", "process_node")

        # ── Node loop ──
        workflow.add_conditional_edges(
            "process_node",
            _route_after_process_node,
            {
                "build_prompt": "build_prompt",
                "process_file": "process_file",
            },
        )

        workflow.add_edge("build_prompt", "generate_comment")
        workflow.add_edge("generate_comment", "reflect")

        # ── Reflect gate ──
        workflow.add_conditional_edges(
            "reflect",
            _route_after_reflect,
            {
                "apply_patch": "apply_patch",
                "build_prompt": "build_prompt",   # retry
                "process_node": "process_node",    # skip (max retries)
            },
        )

        workflow.add_edge("apply_patch", "process_node")

        # ── Terminal ──
        workflow.add_edge("update_memories", END)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(
        self,
        repository_id: str,
        task_id: str,
        config: Optional[CommentConfig] = None,
    ) -> Dict[str, Any]:
        """
        Generate comments for modified files in a repository.

        Args:
            repository_id: Repository identifier in the KG.
            task_id:        Task tracking ID.
            config:         Comment generation config (style, verbosity, …).

        Returns:
            Dict with ``file_results``, ``all_patches``,
            ``files_processed``, ``total_comments``.
        """
        if config is None:
            config = self._get_default_config()

        initial_state: CommentAgentState = {
            "repository_id": repository_id,
            "task_id": task_id,
            "config": config,
            "memories": [],
            "modified_files": [],
            "current_file_index": 0,
            "current_file_path": None,
            "current_file_content": None,
            "current_nodes": [],
            "filtered_nodes": [],
            "current_node_index": 0,
            "current_node": None,
            "current_prompt": None,
            "generated_comment": None,
            "current_retry_count": 0,
            "file_results": [],
            "all_patches": [],
            "current_step": "retrieve_memories",
            "error": None,
        }

        result = await self.graph.ainvoke(
            initial_state,
            config={
                "configurable": {
                    "llm": self.llm,
                    "store": self.store,
                    **self.comment_tools,
                }
            },
        )

        return {
            "file_results": result.get("file_results", []),
            "all_patches": result.get("all_patches", []),
            "files_processed": len(result.get("file_results", [])),
            "total_comments": len(result.get("all_patches", [])),
        }

    # ------------------------------------------------------------------
    # Defaults & helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_default_config() -> CommentConfig:
        """Sensible defaults."""
        return CommentConfig(
            comment_style=CommentStyle.AUTO,
            verbosity=CommentVerbosity.STANDARD,
            complexity_threshold=7,
            comment_public_only=False,
            max_retries=2,
            language="python",
        )

    @staticmethod
    def create_config(
        comment_style: CommentStyle = CommentStyle.AUTO,
        verbosity: CommentVerbosity = CommentVerbosity.STANDARD,
        complexity_threshold: int = 7,
        comment_public_only: bool = False,
        max_retries: int = 2,
        language: str = "python",
    ) -> CommentConfig:
        """Helper to create a typed comment configuration."""
        return CommentConfig(
            comment_style=comment_style,
            verbosity=verbosity,
            complexity_threshold=complexity_threshold,
            comment_public_only=comment_public_only,
            max_retries=max_retries,
            language=language,
        )