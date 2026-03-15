"""Comment Agent — policy-based code comment generator.

Consumes a list of KG Node URIs, resolves their full data from the
Knowledge Graph, and enforces documentation policy via a rule-based
decision engine.  LLM is used ONLY for comment text generation and
batch diff generation.

The repository_id is used once at initialization to validate the
repository and optionally auto-detect the language. After that,
the agent works exclusively with the provided input_node_uris.

Workflow (with cluster batching):

    initialize_repository → retrieve_memories → resolve_nodes_from_uris →
    collect_all_nodes → prepare_cluster_batches → generate_batch_comments (loop) →
    process_file (per file) → process_node → build_prompt → generate_comment →
    reflect → store_edit → ... → generate_batch_diff → apply_batch_diff → next file →
    handle_retries → update_memories → END
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, StateGraph
from app.agents.base.agent import BaseAgent
from app.domain.enums.agent_type import AgentType

from app.infrastructure.knowledge_graph.provider import KnowledgeGraphProvider

from .state import (
    CommentAgentState,
    CommentConfig,
    CommentStyle,
    CommentVerbosity,
)
from .nodes import (
    retrieve_memories_node,
    resolve_nodes_from_uris_node,
    collect_all_nodes_node,
    prepare_cluster_batches_node,
    generate_batch_comments_node,
    process_file_node,
    process_node_node,
    build_prompt_node,
    generate_comment_node,
    reflect_node,
    store_edit_node,
    generate_batch_diff_node,
    apply_batch_diff_node,
    handle_retries_node,
    update_memories_node,
)
from .tools import create_comment_tools

logger = logging.getLogger(__name__)


# -----------------------------------------------------------------------
# Routing functions
# -----------------------------------------------------------------------

def _route_after_resolve_uris(state: CommentAgentState) -> str:
    """resolve_nodes_from_uris → collect_all_nodes | handle_retries (no URIs)."""
    step = state.get("current_step", "handle_retries")
    if step == "handle_retries":
        return "handle_retries"
    return "collect_all_nodes"


def _route_after_collect_nodes(state: CommentAgentState) -> str:
    """collect_all_nodes → prepare_cluster_batches | handle_retries (nothing to do)."""
    step = state.get("current_step", "handle_retries")
    if step == "handle_retries":
        return "handle_retries"
    return "prepare_cluster_batches"


def _route_after_generate_batch_comments(state: CommentAgentState) -> str:
    """Loop until all batches done, then go to process_file."""
    if state.get("current_batch_index", 0) >= len(state.get("cluster_batches", [])):
        return "process_file"
    return "generate_batch_comments"


def _route_after_process_file(state: CommentAgentState) -> str:
    """process_file → process_node (has nodes) | generate_batch_diff (no nodes but edits) | handle_retries (done)."""
    step = state.get("current_step", "handle_retries")
    if step == "process_node":
        return "process_node"
    if step == "generate_batch_diff":
        return "generate_batch_diff"
    return "handle_retries"


def _route_after_process_node(state: CommentAgentState) -> str:
    """process_node → build_prompt (more nodes) | generate_batch_diff (file done with edits) | process_file (file done no edits)."""
    step = state.get("current_step", "process_file")
    if step == "build_prompt":
        return "build_prompt"
    if step == "generate_batch_diff":
        return "generate_batch_diff"
    return "process_file"


def _route_after_reflect(state: CommentAgentState) -> str:
    """reflect → store_edit (pass) | build_prompt (retry) | process_node (skip)."""
    return state.get("current_step", "store_edit")


# -----------------------------------------------------------------------
# Agent class
# -----------------------------------------------------------------------

class CommentAgent(BaseAgent):
    """Policy-based code comment generator agent.

    Accepts a list of node URIs, resolves them from the Knowledge Graph,
    filters through a rule-based decision engine, generates comments via
    LLM, quality-checks them, and produces diffs to insert comments into
    source files.
    """

    def __init__(
        self,
        agent_type: AgentType,
        llm: BaseChatModel,
        knowledge_graph: KnowledgeGraphProvider,
        store: Optional[Any] = None,
    ):
        self.knowledge_graph = knowledge_graph
        self.comment_tools = create_comment_tools(knowledge_graph)
        super().__init__(
            agent_type=agent_type,
            llm=llm,
            store=store,
        )

    def _initialize_tools(self) -> List[Any]:
        return list(self.comment_tools.values())

    def _get_state_class(self) -> type:
        return CommentAgentState

    def _build_workflow(self) -> StateGraph:
        workflow = StateGraph(CommentAgentState)

        for name, node_fn in self._get_node_definitions().items():
            workflow.add_node(name, node_fn)

        workflow.set_entry_point(self._get_entry_point())

        workflow.add_edge("retrieve_memories", "resolve_nodes_from_uris")
        workflow.add_conditional_edges(
            "resolve_nodes_from_uris",
            _route_after_resolve_uris,
            {"collect_all_nodes": "collect_all_nodes", "handle_retries": "handle_retries"},
        )
        workflow.add_conditional_edges(
            "collect_all_nodes",
            _route_after_collect_nodes,
            {"prepare_cluster_batches": "prepare_cluster_batches", "handle_retries": "handle_retries"},
        )
        workflow.add_edge("prepare_cluster_batches", "generate_batch_comments")
        workflow.add_conditional_edges(
            "generate_batch_comments",
            _route_after_generate_batch_comments,
            {"generate_batch_comments": "generate_batch_comments", "process_file": "process_file"},
        )
        workflow.add_conditional_edges(
            "process_file",
            _route_after_process_file,
            {"process_node": "process_node", "generate_batch_diff": "generate_batch_diff", "handle_retries": "handle_retries"},
        )
        workflow.add_conditional_edges(
            "process_node",
            _route_after_process_node,
            {"build_prompt": "build_prompt", "generate_batch_diff": "generate_batch_diff", "process_file": "process_file"},
        )
        workflow.add_edge("build_prompt", "generate_comment")
        workflow.add_edge("generate_comment", "reflect")
        workflow.add_conditional_edges(
            "reflect",
            _route_after_reflect,
            {"store_edit": "store_edit", "build_prompt": "build_prompt", "process_node": "process_node"},
        )
        workflow.add_edge("store_edit", "process_node")
        workflow.add_edge("generate_batch_diff", "apply_batch_diff")
        workflow.add_edge("apply_batch_diff", "process_file")
        workflow.add_edge("handle_retries", "update_memories")
        workflow.add_edge("update_memories", END)

        return workflow

    def _get_system_prompt(self) -> str:
        return ""

    def _get_node_definitions(self) -> Dict[str, Any]:
        return {
            "retrieve_memories": retrieve_memories_node,
            "resolve_nodes_from_uris": resolve_nodes_from_uris_node,
            "collect_all_nodes": collect_all_nodes_node,
            "prepare_cluster_batches": prepare_cluster_batches_node,
            "generate_batch_comments": generate_batch_comments_node,
            "process_file": process_file_node,
            "process_node": process_node_node,
            "build_prompt": build_prompt_node,
            "generate_comment": generate_comment_node,
            "reflect": reflect_node,
            "store_edit": store_edit_node,
            "generate_batch_diff": generate_batch_diff_node,
            "apply_batch_diff": apply_batch_diff_node,
            "handle_retries": handle_retries_node,
            "update_memories": update_memories_node,
        }

    def _get_entry_point(self) -> str:
        return "retrieve_memories"

    def _configure_edges(self, workflow: StateGraph) -> None:
        # --- Linear chain: memories → resolve URIs ---
        workflow.add_edge("retrieve_memories", "resolve_nodes_from_uris")

        # --- Resolve URIs → collect or skip ---
        workflow.add_conditional_edges(
            "resolve_nodes_from_uris",
            _route_after_resolve_uris,
            {
                "collect_all_nodes": "collect_all_nodes",
                "handle_retries": "handle_retries",
            },
        )

        # --- Collect nodes → prepare batches or skip ---
        workflow.add_conditional_edges(
            "collect_all_nodes",
            _route_after_collect_nodes,
            {
                "prepare_cluster_batches": "prepare_cluster_batches",
                "handle_retries": "handle_retries",
            },
        )

        # --- Prepare batches → generate batch comments ---
        workflow.add_edge("prepare_cluster_batches", "generate_batch_comments")

        # --- Batch comment generation loop ---
        workflow.add_conditional_edges(
            "generate_batch_comments",
            _route_after_generate_batch_comments,
            {
                "generate_batch_comments": "generate_batch_comments",
                "process_file": "process_file",
            },
        )

        # --- File loop ---
        workflow.add_conditional_edges(
            "process_file",
            _route_after_process_file,
            {
                "process_node": "process_node",
                "generate_batch_diff": "generate_batch_diff",
                "handle_retries": "handle_retries",
            },
        )

        # --- Node loop ---
        workflow.add_conditional_edges(
            "process_node",
            _route_after_process_node,
            {
                "build_prompt": "build_prompt",
                "generate_batch_diff": "generate_batch_diff",
                "process_file": "process_file",
            },
        )

        # --- Comment generation pipeline ---
        workflow.add_edge("build_prompt", "generate_comment")
        workflow.add_edge("generate_comment", "reflect")

        # --- Reflect gate ---
        workflow.add_conditional_edges(
            "reflect",
            _route_after_reflect,
            {
                "store_edit": "store_edit",
                "build_prompt": "build_prompt",
                "process_node": "process_node",
            },
        )

        # --- Store edit → back to process_node ---
        workflow.add_edge("store_edit", "process_node")

        # --- Batch diff generation and application ---
        workflow.add_edge("generate_batch_diff", "apply_batch_diff")
        workflow.add_edge("apply_batch_diff", "process_file")

        # --- Finalization ---
        workflow.add_edge("handle_retries", "update_memories")
        workflow.add_edge("update_memories", END)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(
        self,
        task_id: str,
        input_node_uris: List[str],
        config: Optional[CommentConfig] = None,
    ) -> Dict[str, Any]:
        """Generate comments for the specified node URIs.

        Args:
            repository_id: Used once to initialize repository context in the KG.
            task_id: Unique identifier for this generation task.
            input_node_uris: List of KG node URIs to generate comments for.
            config: Optional comment configuration. Uses defaults if not provided.

        Returns:
            Dict with file_results, all_patches, files_processed, total_comments.
        """
        if config is None:
            config = self._get_default_config()

        # Inject runtime tools into config so nodes can access them via state["config"]
        config["llm"] = self.llm
        config["store"] = self.store
        config["kg_tool"] = create_comment_tools(kg_client=self.knowledge_graph)
        for key, value in self.comment_tools.items():
            config[key] = value
        # nodes.py reads config["embedding_checker"] but create_comment_tools
        # registers it as "relevance_checker" — bridge the gap here.
        if "relevance_checker" in config and "embedding_checker" not in config:
            config["embedding_checker"] = config["relevance_checker"]

        if not input_node_uris:
            logger.warning("CommentAgent.generate called with no URIs — returning empty result")
            return {
                "file_results": [],
                "all_patches": [],
                "files_processed": 0,
                "total_comments": 0,
            }

        initial_state: CommentAgentState = {
            "repository_id": self.knowledge_graph.repo_id,
            "task_id": task_id,
            "input_node_uris": input_node_uris,
            "config": config,
            "memories": [],
            "modified_files": [],
            "current_file_index": 0,
            "all_filtered_nodes": [],
            "cluster_batches": [],
            "current_batch_index": 0,
            "batch_comments": {},
            "nodes_to_retry": [],
            "current_file_path": None,
            "current_file_content": None,
            "current_file_nodes": [],
            "current_node_index": 0,
            "current_node": None,
            "current_prompt": None,
            "generated_comment": None,
            "current_retry_count": 0,
            "last_failure_reason": None,
            "current_style": None,
            "formatted_comment": None,
            "pending_edits": [],
            "generated_diff": None,
            "file_results": [],
            "all_patches": [],
            "current_step": "retrieve_memories",
            "error": None,
        }

        logger.info(
            "CommentAgent: starting generation — task=%s, uris=%d",
            task_id, len(input_node_uris),
        )

        result = await self._compiled_graph.ainvoke(
            initial_state,
            config={
                "metadata": {
                    "agent": "CommentAgent",
                    "task_id": task_id,
                    "num_uris": len(input_node_uris),
                },
                "tags": ["comment-agent", task_id],
                "run_name": f"CommentAgent-{task_id}",
            },
        )

        files_processed = len(result.get("file_results", []))
        total_comments = len(result.get("all_patches", []))

        logger.info(
            "CommentAgent: generation complete — files=%d, comments=%d",
            files_processed, total_comments,
        )

        return {
            "file_results": result.get("file_results", []),
            "all_patches": result.get("all_patches", []),
            "files_processed": files_processed,
            "total_comments": total_comments,
        }

    # ------------------------------------------------------------------
    # Defaults & helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_default_config() -> CommentConfig:
        return CommentConfig(
            comment_style=CommentStyle.AUTO,
            verbosity=CommentVerbosity.STANDARD,
            complexity_threshold=7,
            comment_public_only=False,
            max_retries=2,
            language="python",
            check_grammar=False,
            relevance_threshold=0.4,
            batch_size=20,
        )

    @staticmethod
    def create_config(
        comment_style: CommentStyle = CommentStyle.AUTO,
        verbosity: CommentVerbosity = CommentVerbosity.STANDARD,
        kg_tool: KnowledgeGraphProvider = None,
        complexity_threshold: int = 2,
        comment_public_only: bool = False,
        max_retries: int = 2,
        language: str = "python",
        check_grammar: bool = False,
        relevance_threshold: float = 0.4,
        batch_size: int = 20,
    ) -> CommentConfig:
        """Create a CommentConfig with the given parameters."""
        return CommentConfig(
            comment_style=comment_style,
            verbosity=verbosity,
            complexity_threshold=complexity_threshold,
            comment_public_only=comment_public_only,
            max_retries=max_retries,
            language=language,
            check_grammar=check_grammar,
            relevance_threshold=relevance_threshold,
            batch_size=batch_size,
        )