"""README Agent — agentic KG retrieval with dual-channel context grounding.

Implements a hybrid GraphSearch + Youtu-GraphRAG approach:
1. Agentic retrieval     — LLM-driven tool-calling loop (Cypher + semantic)
2. Context verification — gap detection with optional remediation loop
3. Section planning      — Context-aware section selection
4. Context-grounded generation — README from real KG data
5. Grounded validation   — fact-check against source Context
"""

import logging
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
    ALL_AVAILABLE_SECTIONS,
    MarkdownOutputConfig,
)
from .nodes import (
    agentic_retrieval_node,
    verify_context_node,
    plan_sections_node,
    generate_sections_node,
    grounded_validation_node,
    generate_project_readme_node, 
    diff_and_patch_project_readme_node
)
from .tools import create_readme_tools
from .prompts import build_system_prompt

logger = logging.getLogger(__name__)

class ReadmeAgent(BaseAgent[ReadmeAgentState]):
    """Agent for generating README documentation with agentic KG retrieval.

    Uses a LangGraph workflow with an inner tool-calling loop so the LLM
    can adaptively query the Neo4j knowledge graph via relational (Cypher)
    and semantic (vector) channels before generating context-grounded
    documentation.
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
        """Initialise the README Agent.

        Parameters
        ----------
        llm:
            Language model used for retrieval reasoning, generation, and
            validation.
        knowledge_graph:
            Async Neo4j service with ``execute_query(cypher, params)``.
        embed_model:
            Optional embedding model with ``embed_query(text)`` or
            ``encode(text)`` for semantic search.  If *None* the semantic
            search tool falls back to brute-force cosine in Cypher.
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
            agent_type=AgentType.README,
            llm=llm,
            checkpointer=checkpointer,
            store=store,
        )

    # ------------------------------------------------------------------
    # BaseAgent abstract method implementations
    # ------------------------------------------------------------------

    def _initialize_tools(self) -> List[Any]:
        """Create LangChain @tool functions for KG retrieval."""
        self._tools_list = create_readme_tools(
            kg_client=self._knowledge_graph,
            embed_model=self._embed_model,
            vector_index_name=self._vector_index_name,
        )
        return self._tools_list

    def _get_system_prompt(self) -> str:
        """Fallback system prompt used by ``BaseAgent._pre_process``.

        The per-invocation config-aware prompt is built inside
        ``generate_sections_node`` via ``build_system_prompt(config)``.
        """
        return build_system_prompt(self._get_default_config())

    def create_initial_state(self, **kwargs) -> ReadmeAgentState:
        """Build the initial ``ReadmeAgentState`` from ``execute()`` kwargs."""
        config = {**self._get_default_config(), **(kwargs.get("config") or {})}
        config = self._normalize_config(config)

        # Infer mode from inputs when not explicitly set
        existing_readme = kwargs.get("existing_readme") or None
        changed_files = kwargs.get("changed_files") or None
        added_nodes = kwargs.get("added_nodes") or None
        modified_nodes = kwargs.get("modified_nodes") or None
        deleted_nodes = kwargs.get("deleted_nodes") or None
        files = kwargs.get("files") or None

        # Backward compatibility: convert changed_files (plain paths) to
        # modified_nodes / files when the caller only provides changed_files.
        if not modified_nodes and changed_files:
            modified_nodes = [{"file_path": p} for p in changed_files if p]
        if not files and changed_files:
            files = [{"path": p} for p in changed_files if p]
        if config.get("mode", "generate") == "generate" and existing_readme:
            config["mode"] = "update"

        if not files and config.get("mode", "generate") != "generate":
            logger.warning("There are no files provided to the README agent.")
        return {
            "repository_id": kwargs.get("repository_id", ""),
            "task_id": kwargs.get("task_id", ""),
            "user_id": kwargs.get("user_id"),
            "config": config,
            "current_step": "agentic_retrieval",
            # Agentic retrieval state
            "messages": [],
            "retrieved_context": kwargs.get("retrieved_context") or [],
            "retrieval_rounds": 0,
            "context_sufficient": False,
            "repository_context": kwargs.get("repository_context") or {},
            "cross_repo_topology": kwargs.get("cross_repo_topology") or {},
            # Generation state
            "planned_sections": [],
            "readme_content": "",
            "readme_outputs": [],
            # Update mode
            "existing_readme": existing_readme,
            "added_nodes": added_nodes,
            "modified_nodes": modified_nodes,
            "deleted_nodes": deleted_nodes,
            "files": files,
            "markdown_outputs": self._normalize_markdown_outputs(config),
            "markdown_references": kwargs.get("markdown_references") or [],
            "project_context": kwargs.get("project_context"),
            "project_readme": kwargs.get("project_readme"),
            "topology_edge_snapshot": kwargs.get("topology_edge_snapshot"),
            "qa_feedback": kwargs.get("qa_feedback"),
        }

    async def _pre_process(self, state: ReadmeAgentState) -> ReadmeAgentState:
        """Skip the default system-prompt injection.

        The agentic retrieval node builds its own message history with a
        specialised system prompt.  Injecting the generic one here would
        just waste tokens.
        """
        return state

    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:
        """Extract ``readme_content`` as the content for ``AgentResult``."""
        return {
            "content": final_state.get("readme_content", ""),
            "metadata": {
                **final_state.get("metadata", {}),
                "retrieval_rounds": final_state.get("retrieval_rounds", 0),
                "context_chunks": len(
                    final_state.get("retrieved_context", [])
                ),
                "context_chunks_data": final_state.get("retrieved_context", []),
                "planned_sections": final_state.get("planned_sections", []),
                "readme_outputs": final_state.get("readme_outputs", []),
                "project_readme": final_state.get("project_readme", None),
                "topology_edge_snapshot": final_state.get("topology_edge_snapshot", None),
            },
            "intermediate_steps": [],
        }

    def _get_run_config(self, state: Any = None) -> Dict[str, Any]:
        """Pass LLM and tools to nodes via the LangGraph configurable dict."""
        from app.config.settings import get_settings
        if state is None:
            state = {}
        repo_id = state.get("repository_id") if hasattr(state, "get") else getattr(state, "repository_id", "")
        task_id = state.get("task_id") if hasattr(state, "get") else getattr(state, "task_id", "")
        user_id = state.get("user_id") if hasattr(state, "get") else getattr(state, "user_id", "")
        task_type = state.get("config", {}).get("mode", "") if hasattr(state, "get") else ""

        return {
            "run_name": "ReadmeAgent",
            "recursion_limit": get_settings().graph_recursion_limit,
            "tags": ["readme-agent", "doc-synthesizer"],
            "metadata": {
                "repository_id": repo_id or "",
                "task_id": task_id or "",
                "user_id": user_id or "",
                "task_type": task_type or "",
            },
            "configurable": {
                "llm": self.llm,
                "tools": self._tools_list,
                "store": self.store,
            }
        }

    def _build_workflow(self) -> StateGraph:
        """Build the agentic README generation workflow.

        Graph:

            agentic_retrieval ◄──┐
                    │            │
                    ▼            │
            verify_context ──────┘  (back-edge if not sufficient)
                    │
                    ▼
            plan_sections
                    │
                    ▼
            generate_sections
                    │
                    ▼
            grounded_validation
                    │
                    ▼
         (has project_context?)
        ┌───────────┴──────────┐
        │ Yes                  │ No
        ▼                      ▼
  project_readme_branch       END
  (diff patch or generate)
        │
        ▼
       END
        """
        workflow = StateGraph(ReadmeAgentState)

        # --- nodes ---
        workflow.add_node("agentic_retrieval", agentic_retrieval_node)
        workflow.add_node("verify_context", verify_context_node)
        workflow.add_node("plan_sections", plan_sections_node)
        workflow.add_node("generate_sections", generate_sections_node)
        workflow.add_node("grounded_validation", grounded_validation_node)
        
        # For project README support
        workflow.add_node("generate_project_readme", generate_project_readme_node)
        workflow.add_node("diff_and_patch_project_readme", diff_and_patch_project_readme_node)

        # --- edges ---
        workflow.set_entry_point("agentic_retrieval")
        workflow.add_edge("agentic_retrieval", "verify_context")

        # Conditional back-edge: loop to retrieval or proceed
        workflow.add_conditional_edges(
            "verify_context",
            lambda s: (
                "agentic_retrieval"
                if not s.get("context_sufficient", False)
                else "plan_sections"
            ),
            {
                "agentic_retrieval": "agentic_retrieval",
                "plan_sections": "plan_sections",
            },
        )

        workflow.add_edge("plan_sections", "generate_sections")
        workflow.add_edge("generate_sections", "grounded_validation")
        
        # Conditional edge for Project README branching
        def _route_project_readme(state: ReadmeAgentState) -> str:
            if not state.get("project_context"):
                return "END"
            mode = state.get("config", {}).get("mode", "generate")
            if mode == "update" and state.get("topology_edge_snapshot") is not None:
                return "diff_and_patch_project_readme"
            return "generate_project_readme"
            
        workflow.add_conditional_edges(
            "grounded_validation",
            _route_project_readme,
            {
                "generate_project_readme": "generate_project_readme",
                "diff_and_patch_project_readme": "diff_and_patch_project_readme",
                "END": END,
            }
        )
        
        workflow.add_edge("generate_project_readme", END)
        workflow.add_edge("diff_and_patch_project_readme", END)

        return workflow  # uncompiled; BaseAgent.__init__ calls .compile()

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------

    async def generate(
        self,
        repository_id: str,
        task_id: str,
        config: Optional[ReadmeConfig] = None,
        user_id: Optional[str] = None,
        qa_feedback: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Generate README for a repository.

        Parameters
        ----------
        repository_id:
            ID of the repository in the knowledge graph.
        task_id:
            Task tracking ID.
        config:
            README configuration (audience, goal, sections, etc.).

        Returns
        -------
        str
            Generated README content as markdown.
        """
        state = self.create_initial_state(
            repository_id=repository_id,
            task_id=task_id,
            user_id=user_id,
            config=config,
            qa_feedback=qa_feedback,
        )
        result: AgentResult = await self.execute(initial_state=state)
        return result.content

    async def update(
        self,
        repository_id: str,
        task_id: str,
        existing_readme: str,
        modified_nodes: Optional[List[Dict[str, Any]]] = None,
        deleted_nodes: Optional[List[Dict[str, Any]]] = None,
        files: Optional[List[Dict[str, Any]]] = None,
        changed_files: Optional[List[str]] = None,
        config: Optional[ReadmeConfig] = None,
        user_id: Optional[str] = None,
        qa_feedback: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Update an existing README based on new context.

        Instead of generating from scratch, the LLM receives the current
        README and is instructed to preserve unchanged sections while
        updating parts affected by modified/deleted nodes.

        Parameters
        ----------
        repository_id:
            ID of the repository in the knowledge graph.
        task_id:
            Task tracking ID.
        existing_readme:
            Current README content to be updated.
        modified_nodes:
            Optional list of modified node payloads.
        deleted_nodes:
            Optional list of deleted node payloads.
        files:
            Optional list of changed file payload records.
        changed_files:
            Backward-compatibility alias for file path list.
        config:
            README configuration overrides.

        Returns
        -------
        str
            Updated README content as markdown.
        """
        merged_config = {**(config or {}), "mode": "update"}
        state = self.create_initial_state(
            repository_id=repository_id,
            task_id=task_id,
            user_id=user_id,
            config=merged_config,
            existing_readme=existing_readme,
            modified_nodes=modified_nodes,
            deleted_nodes=deleted_nodes,
            files=files,
            changed_files=changed_files,
            qa_feedback=qa_feedback,
        )
        result: AgentResult = await self.execute(initial_state=state)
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
            "mode": "generate",
            "markdown": None,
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
        mode: str = "generate",
        markdown: Optional[List[MarkdownOutputConfig]] = None,
    ) -> ReadmeConfig:
        """Helper to create a README configuration dict."""
        return {
            "audience": audience,
            "goal": goal,
            "verbosity": verbosity,
            "tone": tone,
            "include_badges": include_badges,
            "custom_badges": custom_badges,
            "sections": sections or ALL_AVAILABLE_SECTIONS,
            "project_scope": project_scope,
            "mode": mode,
            "markdown": markdown,
        }

    # ------------------------------------------------------------------
    # Config normalization
    # ------------------------------------------------------------------

    def _normalize_config(self, config: Dict[str, Any]) -> ReadmeConfig:
        normalized = dict(config)
        normalized["audience"] = self._normalize_enum(normalized.get("audience"), Audience, Audience.DEVELOPERS)
        normalized["goal"] = self._normalize_enum(normalized.get("goal"), Goal, Goal.GET_STARTED_FAST)
        normalized["verbosity"] = self._normalize_enum(normalized.get("verbosity"), Verbosity, Verbosity.STANDARD)
        normalized["tone"] = self._normalize_enum(normalized.get("tone"), Tone, Tone.FRIENDLY)
        normalized["include_badges"] = self._normalize_badge_style(normalized.get("include_badges"))
        if normalized.get("sections") is None:
            normalized["sections"] = ALL_AVAILABLE_SECTIONS
        return normalized  # type: ignore[return-value]

    def _normalize_markdown_outputs(self, config: Dict[str, Any]) -> List[MarkdownOutputConfig]:
        outputs = config.get("markdown") or []
        if not isinstance(outputs, list):
            return []

        normalized: List[MarkdownOutputConfig] = []
        for raw in outputs:
            if not isinstance(raw, dict):
                continue
            file_path = raw.get("filePath") or raw.get("file_path")
            if not file_path:
                continue
            sections = raw.get("sections")
            normalized_sections = self._normalize_sections(sections) if sections else None
            include_badges = None
            if "includeBadges" in raw or "include_badges" in raw:
                include_badges = self._normalize_badge_style(
                    raw.get("includeBadges") if "includeBadges" in raw else raw.get("include_badges")
                )
            tone = self._normalize_enum(raw.get("tone"), Tone, None)

            normalized.append({
                "file_path": file_path,
                "title": raw.get("title"),
                "tone": tone,
                "sections": normalized_sections,
                "include_badges": include_badges,
                "include_folder_structure": raw.get("includeFolderStructure")
                if "includeFolderStructure" in raw else raw.get("include_folder_structure"),
                "image_path": raw.get("imagePath") if "imagePath" in raw else raw.get("image_path"),
            })

        return normalized

    def _normalize_enum(self, value: Any, enum_cls: Any, default: Any) -> Any:
        if value is None:
            return default
        if isinstance(value, enum_cls):
            return value
        if isinstance(value, str):
            lowered = value.strip().lower()
            for member in enum_cls:
                if member.value == lowered:
                    return member
            # Friendly synonyms
            if enum_cls is Tone:
                if "friendly" in lowered:
                    return Tone.FRIENDLY
                if "formal" in lowered:
                    return Tone.FORMAL
                if "neutral" in lowered:
                    return Tone.NEUTRAL
            return default
        return default

    def _normalize_badge_style(self, value: Any) -> BadgeStyle:
        if isinstance(value, BadgeStyle):
            return value
        if isinstance(value, bool):
            return BadgeStyle.DETECTED if value else BadgeStyle.NONE
        if isinstance(value, str):
            lowered = value.strip().lower()
            for member in BadgeStyle:
                if member.value == lowered:
                    return member
        return BadgeStyle.DETECTED

    def _normalize_sections(self, sections: Any) -> Optional[List[str]]:
        if not isinstance(sections, list):
            return None
        mapping = {
            "overview": "title_description",
            "title": "title_description",
            "description": "title_description",
            "project_overview": "project_overview",
            "features": "features",
            "requirements": "requirements",
            "installation": "installation",
            "quickstart": "quickstart",
            "usage": "usage",
            "configuration": "configuration",
            "api": "api",
            "cli": "cli_reference",
            "cli_reference": "cli_reference",
            "architecture": "architecture",
            "project_structure": "project_structure",
            "development": "development",
            "testing": "testing",
            "contributing": "contributing",
            "license": "license",
        }
        normalized: List[str] = []
        for item in sections:
            if not isinstance(item, str):
                continue
            key = item.strip().lower().replace(" ", "_")
            key = key.replace("-", "_")
            mapped = mapping.get(key, key)
            if mapped in ALL_AVAILABLE_SECTIONS and mapped not in normalized:
                normalized.append(mapped)
        return normalized or None