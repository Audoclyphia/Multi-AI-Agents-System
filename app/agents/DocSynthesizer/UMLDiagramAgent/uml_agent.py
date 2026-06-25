"""UML Diagram Agent — shared retrieval + parallel lane fan-out.

Architecture:
1. shared_bulk_retrieval — deterministic (0 LLM calls): repository overview,
    cluster summaries, and changed-file detail in update mode.
2. fan_out_node          — routing function; issues one Send() per diagram spec.
3. diagram_lane          — compiled per-diagram subgraph (runs N times in
   parallel, one per spec):
       type_retrieval → gap_fill → generate → validate → sanitize
           → render_check ──(fix)──> render_fix ──┐
                         └──(correct)──> collect_result → END
"""

from __future__ import annotations

from typing import Optional, Any, Dict, List
import logging

from langgraph.graph import StateGraph, END
from langchain_core.language_models import BaseChatModel

from ....domain.enums.agent_type import AgentType
from ...base.agent import BaseAgent, AgentResult
from .state import (
    UMLDiagramAgentState,
    DiagramsConfig,
    DiagramSpec,
    DiagramType,
)
from .nodes import shared_bulk_retrieval_node, triage_node, fan_out_node
from .generators.lane_graph import diagram_lane_node
from .tools import create_diagram_tools
from .prompts import build_system_prompt

logger = logging.getLogger(__name__)

class UMLDiagramAgent(BaseAgent[UMLDiagramAgentState]):
    """Agent for generating UML diagrams with agentic KG retrieval.

    Uses a LangGraph workflow with Option C (hybrid) architecture:
    a single shared bulk-retrieval node feeds into a fan-out node that
    generates each requested diagram in parallel.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        knowledge_graph: Optional[Any] = None,
        embed_model: Optional[Any] = None,
        vector_index_name: str = "kg_node_embeddings",
        checkpointer: Optional[Any] = None,
        store: Optional[Any] = None,
    ):
        """Initialise the UML Diagram Agent.

        Parameters
        ----------
        llm:
            Language model used for gap-fill, generation, and validation.
        knowledge_graph:
            Async Neo4j service with ``execute_query(cypher, params)``.
        embed_model:
            Optional embedding model for semantic search.
        vector_index_name:
            Name of the Neo4j vector index on ``KGNode.text_embedding``.
        checkpointer:
            LangGraph checkpointer for state persistence.
        store:
            LangGraph BaseStore for long-term memory.
        """
        self._knowledge_graph = knowledge_graph
        self._embed_model = embed_model
        self._vector_index_name = vector_index_name
        super().__init__(
            agent_type=AgentType.DIAGRAMS,
            llm=llm,
            checkpointer=checkpointer,
            store=store,
        )

    # ------------------------------------------------------------------
    # BaseAgent abstract method implementations
    # ------------------------------------------------------------------

    def _initialize_tools(self) -> List[Any]:
        """Create LangChain @tool functions for KG retrieval."""
        self._tools_list = create_diagram_tools(
            kg_client=self._knowledge_graph,
            embed_model=self._embed_model,
            vector_index_name=self._vector_index_name,
        )
        return self._tools_list

    def _get_system_prompt(self, spec: Optional[DiagramSpec]= None) -> str:
        """Fallback system prompt used by ``BaseAgent._pre_process``.

        The per-diagram system prompt is built inside each generator via
        ``build_system_prompt(spec)``.
        """
        return build_system_prompt(spec if spec else self._get_default_spec())

    def create_initial_state(self, **kwargs) -> UMLDiagramAgentState:
        """Build the initial ``UMLDiagramAgentState`` from ``execute()`` kwargs."""
        config: DiagramsConfig = kwargs.get("config") or {"diagrams": {}}

        # Determine update mode
        existing_content = kwargs.get("existing_diagram_content") or {}
        modified_nodes = kwargs.get("modified_nodes") or None
        deleted_nodes = kwargs.get("deleted_nodes") or None
        files = kwargs.get("files") or None
        changed_files = kwargs.get("changed_files") or None
        changed_node_uris = kwargs.get("changed_node_uris") or None

        if not modified_nodes and changed_node_uris:
            modified_nodes = [{"uri": uri} for uri in changed_node_uris if uri]
        
        # Backward compatibility: convert changed_files (paths) to files (dicts)
        if not files and changed_files:
            files = [{"path": path} for path in changed_files if path]

        update_mode = bool(existing_content)
        
        if update_mode and not modified_nodes and not deleted_nodes:
            logger.warning("UMLAgent: update_mode is True but no changed files or nodes provided.")

        return {
            "repository_id": kwargs.get("repository_id", ""),
            "task_id": kwargs.get("task_id", ""),
            # "project_id": kwargs.get("project_id", ""),
            "user_id": kwargs.get("user_id"),
            "messages": kwargs.get("messages") or [],
            "config": config,
            "retrieved_context": kwargs.get("retrieved_context") or [],
            "retrieval_rounds": 0,
            "repository_context": kwargs.get("repository_context") or {},
            "cross_repo_topology": kwargs.get("cross_repo_topology") or {},
            "current_step": "shared_retrieval",
            "diagram_content": {},
            "diagram_files": {},
            "update_mode": update_mode,
            "existing_diagram_content": existing_content,
            "added_nodes": kwargs.get("added_nodes") or [],
            "modified_nodes": modified_nodes,
            "deleted_nodes": deleted_nodes,
            "files": files,
            "changed_files": changed_files,
            "changed_node_uris": changed_node_uris,
            "kg_changeset": None,

            "diagrams_to_skip": None,
            "context_sufficient": False,
            "retry_count": 0,
            "error": None,
            "qa_feedback": kwargs.get("qa_feedback"),
        }


    async def _pre_process(self, state: UMLDiagramAgentState) -> UMLDiagramAgentState:
        """Skip default system-prompt injection.

        The fan-out generators build their own per-diagram prompts.
        """
        return state

    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:
        """Extract ``diagram_content`` as the content for ``AgentResult``."""
        import json

        diagram_content = final_state.get("diagram_content", {})

        # Expose per-diagram specs so callers (e.g. Kroki renderer in main.py)
        # can determine the correct syntax (mermaid vs plantuml) for each key.
        diagram_specs: Dict[str, Any] = {}
        config_diagrams = (final_state.get("config") or {}).get("diagrams") or {}
        for key, spec in config_diagrams.items():
            if isinstance(spec, dict):
                diagram_specs[key] = {
                    "syntax": spec.get("syntax", "mermaid"),
                    "type": spec.get("type", ""),
                    "title": spec.get("title", ""),
                }

        return {
            "content": json.dumps(diagram_content, indent=2),
            "metadata": {
                "retrieval_rounds": final_state.get("retrieval_rounds", 0),
                "context_chunks": len(final_state.get("retrieved_context", [])),
                "context_chunks_data": final_state.get("retrieved_context", []),
                "diagrams_generated": list(diagram_content.keys()),
                "diagram_files": final_state.get("diagram_files", {}),
                "update_mode": final_state.get("update_mode", False),
                "diagram_specs": diagram_specs,
            },
            "intermediate_steps": final_state.get("messages", []),
        }


    def _get_run_config(self, state: Any = None) -> Dict[str, Any]:
        """Build LangGraph run config.

        Top-level keys (``run_name``, ``tags``, ``metadata``) are read by
        LangSmith and appear directly in the trace UI.
        ``configurable`` carries runtime objects to node functions.
        """
        from app.config.settings import get_settings

        if state is None:
            state = {}
        repo_id = state.get("repository_id") if hasattr(state, "get") else getattr(state, "repository_id", "")
        task_id = state.get("task_id") if hasattr(state, "get") else getattr(state, "task_id", "")
        user_id = state.get("user_id") if hasattr(state, "get") else getattr(state, "user_id", "")
        task_type = state.get("task_type") if hasattr(state, "get") else getattr(state, "task_type", "")

        cfg: Dict[str, Any] = {
            # ── LangSmith trace metadata ───────────────────────────
            "run_name": "UMLDiagramAgent",
            "recursion_limit": get_settings().graph_recursion_limit,
            "tags": ["uml-agent", "langgraph", "doc-synthesizer"],
            "metadata": {
                "agent": "UMLDiagramAgent",
                "workflow": "shared_bulk_retrieval → fan_out → diagram_lane(xN)",
                "repository_id": repo_id or "",
                "task_id": task_id or "",
                "user_id": user_id or "",
                "task_type": task_type or "",
            },
            # ── Node-level runtime objects ─────────────────────────
            "configurable": {
                "llm": self.llm,
                "tools": self._tools_list,
                "store": self.store,
                # prompt_builder is resolved per-lane inside each node via
                # get_prompt_builder(spec) — reads spec.syntax to pick the
                # right builder (MermaidGenerator / PlantUMLGenerator).
                # NOT set here so that per-diagram syntax selection works.
            },
        }
        if hasattr(self, "_tracer") and self._tracer is not None:
            cfg["configurable"]["tracer"] = self._tracer
        return cfg

    def _build_workflow(self) -> StateGraph:
        """Build the UML diagram generation workflow.

        Graph:
            shared_bulk_retrieval
                → fan_out_node (Send x N)
                    → diagram_lane (compiled lane subgraph, runs once per spec)
                        → END

        Each diagram lane runs the full 8-node pipeline in parallel:
            type_retrieval → gap_fill → generate → validate → sanitize
                → render_check ──(fix)──> render_fix ──┐
                              └──(correct)──> collect_result → END
        """
        workflow = StateGraph(UMLDiagramAgentState)

        workflow.add_node("shared_bulk_retrieval", shared_bulk_retrieval_node)
        workflow.add_node("triage", triage_node)
        workflow.add_node("diagram_lane", diagram_lane_node)

        workflow.set_entry_point("shared_bulk_retrieval")
        workflow.add_edge("shared_bulk_retrieval", "triage")
        workflow.add_conditional_edges(
            "triage",
            fan_out_node,
            ["diagram_lane"],
        )
        workflow.add_edge("diagram_lane", END)

        return workflow  # uncompiled; BaseAgent.__init__ calls .compile()

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    def set_tracer(self, tracer) -> None:
        """Attach a ``PipelineTracer`` for full observability.

        The tracer is forwarded to all node functions via the LangGraph
        ``configurable`` dict.  Set to ``None`` to disable tracing.
        """
        self._tracer = tracer

    async def generate(
        self,
        repository_id: str,
        task_id: str,
        config: Optional[DiagramsConfig] = None,
        user_id: Optional[str] = None,
        retrieved_context: Optional[List[Dict[str, Any]]] = None,
        repository_context: Optional[Dict[str, Any]] = None,
        qa_feedback: Optional[Dict[str, Any]] = None,
    ) -> AgentResult:
        """Generate UML diagrams for a repository.

        Parameters
        ----------
        repository_id:
            ID of the repository in the knowledge graph.
        task_id:
            Task tracking ID.
        config:
            Diagram configuration with a ``diagrams`` dict mapping
            diagram keys to ``DiagramSpec`` instances.

        Returns
        -------
        AgentResult
            Result with ``content`` being a JSON-serialised dict of
            diagram_key → Mermaid code.
        """
        state = self.create_initial_state(
            repository_id=repository_id,
            task_id=task_id,
            # project_id=project_id,
            user_id=user_id,
            config=config or {"diagrams": {}},
            retrieved_context=retrieved_context,
            repository_context=repository_context,
            qa_feedback=qa_feedback,
        )
        return await self.execute(initial_state=state)

    async def update(
        self,
        repository_id: str,
        task_id: str,
        existing_diagram_content: Dict[str, str],
        added_nodes: Optional[List[Dict[str, Any]]] = None,
        modified_nodes: Optional[List[Dict[str, Any]]] = None,
        deleted_nodes: Optional[List[Dict[str, Any]]] = None,
        files: Optional[List[Dict[str, Any]]] = None,
        changed_files: Optional[List[str]] = None,
        changed_node_uris: Optional[List[str]] = None,

        config: Optional[DiagramsConfig] = None,
        user_id: Optional[str] = None,
        retrieved_context: Optional[List[Dict[str, Any]]] = None,
        repository_context: Optional[Dict[str, Any]] = None,
        qa_feedback: Optional[Dict[str, Any]] = None,
    ) -> AgentResult:
        """Update existing UML diagrams based on new context.

        Parameters
        ----------
        repository_id:
            ID of the repository in the knowledge graph.
        task_id:
            Task tracking ID.
        existing_diagram_content:
            Mapping of diagram key → current Mermaid source code.
        modified_nodes:
            Optional list of modified node payloads.
        deleted_nodes:
            Optional list of deleted node payloads.
        files:
            Optional list of changed file payload records.
        changed_files:
            Backward-compatibility alias for file path list.
        changed_node_uris:
            Backward-compatibility alias for URI list.
        config:
            Diagram configuration overrides.

        Returns
        -------
        AgentResult
            Result with updated diagram content.
        """
        state = self.create_initial_state(
            repository_id=repository_id,
            task_id=task_id,
            # project_id=project_id,
            user_id=user_id,
            config=config or {"diagrams": {}},
            existing_diagram_content=existing_diagram_content,
            added_nodes=added_nodes,
            modified_nodes=modified_nodes,
            deleted_nodes=deleted_nodes,
            files=files,
            changed_files=changed_files,
            changed_node_uris=changed_node_uris,

            retrieved_context=retrieved_context,
            repository_context=repository_context,
            qa_feedback=qa_feedback,
        )
        return await self.execute(initial_state=state)

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _get_default_spec() -> DiagramSpec:
        """Return a minimal default spec for the fallback system prompt."""
        return {
            "type": DiagramType.ARCHITECTURE,
            "title": "Architecture Diagram",
            "description": "",
            "scope": "whole repository",
        }

    @staticmethod
    def create_config(
        diagrams: Optional[Dict[str, DiagramSpec]] = None,
    ) -> DiagramsConfig:
        """Helper to create a ``DiagramsConfig`` dict.

        Parameters
        ----------
        diagrams:
            Mapping of diagram key (slug) to ``DiagramSpec``.
            Defaults to a single architecture overview diagram.
        """
        if diagrams is None:
            diagrams = {
                "architecture_overview": {
                    "type": DiagramType.ARCHITECTURE,
                    "title": "Architecture Overview",
                    "description": "High-level architecture of the repository",
                    "include_in_readme": True,
                    "include_legend": True,
                    "scope": "whole repository",
                },
            }
        return {"diagrams": diagrams}