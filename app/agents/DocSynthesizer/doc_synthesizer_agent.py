"""
DocSynthesizer  -  sub-orchestrator that coordinates documentation sub-agents
in parallel.

Workflow (StateGraph):

    process_user_prompt -> shared_retrieval -> analyse -> plan -> {agent_lane, bind_diagrams} -> {qa_verify, assemble} -> END

- ``process_user_prompt`` — handles user-provided prompts and configuration.
- ``shared_retrieval`` — retrieves context from knowledge graph.
- ``analyse``          — analyzes repository and task requirements.
- ``plan``             — plans which sub-agents to run.
- ``agent_lane``       — executes sub-agents (README, UML, API, Comments) in parallel.
- ``bind_diagrams``    — binds diagram placeholders to generated files.
- ``qa_verify``        — validates generated documentation with QA Verifier.
- ``retry_dispatch``   — dispatches retry attempts for failed QA verification.
- ``assemble``         — assembles final documentation output.

Key design decisions
--------------------
- Parallel execution — all planned sub-agents run concurrently via LangGraph
  ``Send``.  Each ``agent_lane`` node handles one sub-agent and merges its
  output back into the main state through annotated reducers.
- Repo-type filtering — the API agent is skipped when ``repository_context``
  signals ``has_api=False`` (e.g. a frontend repo); extra rules can be added
  to ``_should_run_agent``.
- Task-type awareness — the orchestrator distinguishes ``initialize``,
  ``update``, and ``regenerate`` tasks and calls the right method on
  each sub-agent.
- Per-agent invokers — each agent has its own ``_invoke_<name>`` method that
  knows the agent's specific interface.  Adding a new agent = write one method
  + add one line to ``_INVOKER_REGISTRY``.
- Dynamic diagram specs — the set of diagrams is never hardcoded; it is
  determined at runtime by the LLM or by user-supplied ``diagram_specs``.
- Diagram placeholder binding — README and Diagrams run in parallel.  The
  README embeds placeholder image refs; ``bind_diagrams`` resolves them to
  actual generated paths afterward.
- QA verification loop — generated documentation passes through QA Verifier
  with automatic retry on failure.
"""

from __future__ import annotations

import asyncio
import inspect
import json
import logging
from typing import Any, Dict, List, Optional

from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, StateGraph

from .state import DiagramSpec, DocSynthesizerState
from ...domain.enums.agent_type import AgentType
from ..base.agent import BaseAgent, AgentResult
from .nodes import (
    shared_retrieval_node, analyse_node, plan_node, fan_out_agents, agent_lane_node,
    bind_diagrams_node, assemble_node, _slugify,
    qa_verify_node, retry_dispatch_node, route_after_qa, process_user_prompt_node
)
from ...infrastructure.persistence.relational_db.document_store import DocumentStore
import hashlib
import os
from datetime import datetime, timezone, timedelta

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# DocSynthesizerAgent
# ---------------------------------------------------------------------------

class DocSynthesizerAgent(BaseAgent[DocSynthesizerState]):
    """
    Sub-orchestrator that coordinates documentation sub-agents in parallel.

    Sub-agents are registered by name (``"readme"``, ``"diagrams"``,
    ``"api"``, ``"comments"``).  Each name must match an entry in
    ``_INVOKER_REGISTRY`` or the generic fallback is used.

    To add a new sub-agent:
    1. Write ``async def _invoke_<name>(self, agent, state) -> Dict[str, Any]``.
    2. Add ``"<name>": "_invoke_<name>"`` to ``_INVOKER_REGISTRY``.
    3. Optionally add filtering logic in ``_should_run_agent``.
    """

    # Maps registered agent name → name of the invoker bound method.
    _INVOKER_REGISTRY: Dict[str, str] = {
        "readme":   "_invoke_readme",
        "diagrams": "_invoke_diagrams",
        "api":      "_invoke_api",
        "comments": "_invoke_comments",
    }

    # Canonical execution order (determines which agents run and in what order
    # they appear in the final assembly).
    _CANONICAL_ORDER: List[str] = ["readme", "diagrams", "api", "comments"]

    def __init__(
        self,
        llm: BaseChatModel,
        *,
        sub_agents: Optional[Dict[str, Any]] = None,
        checkpointer: Any = None,
        store: Any = None,
    ):
        # sub_agents must be set BEFORE super().__init__() because
        # _build_workflow() (called by base) closes over self.sub_agents.
        self.sub_agents: Dict[str, Any] = sub_agents or {}
        self._qa_verifier: Optional[Any] = None
        super().__init__(
            agent_type=AgentType.DOC_SYNTHESIZER,
            llm=llm,
            checkpointer=checkpointer,
            store=store,
        )

    def wire_store(self, store: Any) -> None:
        """Assign the shared memory store to this agent and all sub-agents."""
        from app.infrastructure.persistence.store_wiring import wire_store_to_agent

        self.store = store
        for sub in self.sub_agents.values():
            wire_store_to_agent(sub, store)
        wire_store_to_agent(self._qa_verifier, store)

    def register_sub_agent(self, name: str, agent: Any) -> None:
        """Register a sub-agent (e.g. ``'readme'``, ``'diagrams'``)."""
        from app.infrastructure.persistence.store_wiring import wire_store_to_agent

        self.sub_agents[name] = agent
        if self.store is not None:
            wire_store_to_agent(agent, self.store)
        logger.info("DocSynthesizer: registered sub-agent '%s'", name)

    def register_qa_verifier(self, agent: Any) -> None:
        """Register the QA verifier agent for per-sub-agent validation."""
        from app.infrastructure.persistence.store_wiring import wire_store_to_agent

        self._qa_verifier = agent
        if self.store is not None:
            wire_store_to_agent(agent, self.store)
        logger.info("DocSynthesizer: registered qa_verifier")

    # ------------------------------------------------------------------
    # BaseAgent abstract method implementations
    # ------------------------------------------------------------------

    def _initialize_tools(self) -> List[Any]:
        return []

    def _get_system_prompt(self) -> str:
        return (
            "You are a documentation orchestrator. Coordinate sub-agents to "
            "generate comprehensive documentation for software repositories."
        )

    def create_initial_state(self, **kwargs) -> DocSynthesizerState:
        added_nodes = kwargs.get("added_nodes")
        modified_nodes = kwargs.get("modified_nodes")
        deleted_nodes = kwargs.get("deleted_nodes")
        files = list(kwargs.get("files") or [])

        return {
            "messages": [],
            "agent_type": AgentType.DOC_SYNTHESIZER,
            "repository_id": kwargs.get("repository_id", ""),
            "project_id": kwargs.get("project_id", ""),
            "task_id": kwargs.get("task_id", ""),
            "user_id": kwargs.get("user_id"),  # Optional user for personalized memory
            "task_type": kwargs.get("task_type", "initialize"),
            "repository_context": kwargs.get("repository_context") or {},
            "retrieved_context": kwargs.get("retrieved_context") or [],
            "added_nodes": added_nodes,
            "added_nodes_data": [],
            "modified_nodes": modified_nodes,
            "after_modification_nodes": [],
            "deleted_nodes": deleted_nodes,
            "files": files,
            # Populated by _plan_node
            "planned_agents": [],
            "completed_agents": [],
            "sub_agent_results": {},
            # Caller-supplied overrides
            "agent_configs": kwargs.get("agent_configs") or {},
            "existing_docs": kwargs.get("existing_docs") or {},
            "agent_feedback": kwargs.get("agent_feedback") or {},
            # Diagram config (user-supplied or LLM-determined)
            "diagram_specs": kwargs.get("diagram_specs") or [],
            "diagram_placeholders": [],
            "generated_diagrams": {},
            # Feedback targeting for precise sub-agent selection
            "targeted_sub_agents": kwargs.get("targeted_sub_agents") or [],
            "affected_files": kwargs.get("affected_files") or [],
            # Output
            "documentation_sections": {},
            "final_documentation": None,
            "intermediate_results": [],
            "error": None,
            "metadata": {},
            # QA verifier bookkeeping
            "qa_attempts": 0,
            "qa_results": {},
        }

    async def _pre_process(self, state: DocSynthesizerState) -> DocSynthesizerState:
        """Skip base system-prompt injection; nodes manage their own messages."""
        return state

    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:
        metadata = dict(final_state.get("metadata", {}))
        # Preserve api_documentation if assemble_node put it into metadata or top-level
        api_from_state = final_state.get("api_documentation")
        if not api_from_state:
            api_from_state = metadata.get("api_documentation")
        if api_from_state:
            metadata["api_documentation"] = api_from_state
        readme_meta = final_state.get("sub_agent_results", {}).get("readme", {}).get("metadata", {})
        project_readme = readme_meta.get("project_readme")
        topology_edge_snapshot = readme_meta.get("topology_edge_snapshot")

        if project_readme:
            metadata["project_readme"] = project_readme
            metadata["topology_edge_snapshot"] = topology_edge_snapshot

        # Extract readme_outputs from sub_agent_results
        readme_outputs = final_state.get("sub_agent_results", {}).get("readme", {}).get("readme_outputs")
        if not readme_outputs:
            readme_outputs = readme_meta.get("readme_outputs")
        if readme_outputs:
            metadata["readme_outputs"] = readme_outputs

        return {
            "content": final_state.get("final_documentation", ""),
            "metadata": metadata,
            "intermediate_steps": final_state.get("intermediate_results", []),
        }

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _get_run_config(self, state: Any = None) -> dict:
        """Pass the minimal set of objects each node needs via LangGraph's configurable dict.

        Nodes extract only what they use:
          - analyse_node   → llm
          - plan_node      → sub_agents, canonical_order
          - agent_lane_node → sub_agents, run_single_agent
          - assemble_node  → canonical_order
          - qa_verify_node → qa_verifier
          - retry_dispatch_node → sub_agents, run_single_agent
        """
        from app.config.settings import get_settings
        if state is None:
            state = {}
        repo_id = state.get("repository_id") if hasattr(state, "get") else getattr(state, "repository_id", "")
        task_id = state.get("task_id") if hasattr(state, "get") else getattr(state, "task_id", "")
        user_id = state.get("user_id") if hasattr(state, "get") else getattr(state, "user_id", "")
        task_type = state.get("task_type") if hasattr(state, "get") else getattr(state, "task_type", "")

        return {
            "run_name": "DocSynthesizerAgent",
            "recursion_limit": get_settings().graph_recursion_limit,
            "tags": ["doc-synthesizer", "sub-orchestrator"],
            "metadata": {
                "repository_id": repo_id or "",
                "task_id": task_id or "",
                "user_id": user_id or "",
                "task_type": task_type or "",
            },
            "configurable": {
                "llm": self.llm,
                "sub_agents": self.sub_agents,
                "canonical_order": self._CANONICAL_ORDER,
                "run_single_agent": self._run_single_agent,
                "store": self.store,
                "qa_verifier": self._qa_verifier,
            }
        }

    def _build_workflow(self) -> StateGraph:
        wf = StateGraph(DocSynthesizerState)

        wf.add_node("process_user_prompt", process_user_prompt_node)
        wf.add_node("shared_retrieval", shared_retrieval_node)
        wf.add_node("analyse", analyse_node)
        wf.add_node("plan", plan_node)
        wf.add_node("agent_lane", agent_lane_node)
        wf.add_node("bind_diagrams", bind_diagrams_node)
        wf.add_node("qa_verify", qa_verify_node)
        wf.add_node("retry_dispatch", retry_dispatch_node)
        wf.add_node("assemble", assemble_node)

        wf.set_entry_point("process_user_prompt")
        wf.add_edge("process_user_prompt", "shared_retrieval")
        wf.add_edge("shared_retrieval", "analyse")
        wf.add_edge("analyse", "plan")
        wf.add_conditional_edges("plan", fan_out_agents, ["agent_lane", "bind_diagrams"])
        wf.add_edge("agent_lane", "bind_diagrams")

        def route_after_bind(state: DocSynthesizerState) -> str:
            if state.get("qa_attempts", 0) > 0:
                return "assemble"
            return "qa_verify"
        
        wf.add_conditional_edges("bind_diagrams", route_after_bind, {
            "qa_verify": "qa_verify",
            "assemble": "assemble",
        })

        wf.add_conditional_edges("qa_verify", route_after_qa, {
            "retry": "retry_dispatch",
            "assemble": "assemble",
        })
        wf.add_edge("retry_dispatch", "bind_diagrams")
        wf.add_edge("assemble", END)

        return wf

    # ---- Parallel execution (helper for nodes) ----

    async def _run_single_agent(
        self,
        name: str,
        agent: Any,
        state: DocSynthesizerState,
    ) -> Dict[str, Any]:
        """Dispatch to the right invoker for this agent."""
        logger.info("DocSynthesizer: starting sub-agent '%s'", name)
        method_name = self._INVOKER_REGISTRY.get(name)
        if method_name:
            return await getattr(self, method_name)(agent, state)
        return await self._invoke_generic(name, agent, state)

    # ---- Per-agent invokers ----
    # Each method is responsible for:
    #   1. Choosing generate() vs update() based on task_type.
    #   2. Building the agent-specific kwargs from state.
    #   3. Normalizing the return value to {"content": str, ...}.

    def _translate_specs_to_uml_config(
        self, specs: List[DiagramSpec]
    ) -> Dict[str, Any]:
        """Convert DocSynthesizer DiagramSpec list to UMLDiagramAgent DiagramsConfig.

        DocSynthesizer DiagramSpec uses ``diagram_type / label / description``.
        UMLDiagramAgent DiagramsConfig is ``{"diagrams": {key: spec}}`` where
        each spec uses ``type / title / description / scope / ...``.

        Key generation mirrors ``build_placeholders`` so diagram binding works:
        the same slug that appears in the README placeholder resolves to the
        same key in the generated ``diagram_files`` mapping.
        """
        # Use the standalone function from nodes.py for consistency
        from .nodes import translate_diagram_specs_to_uml_config
        return translate_diagram_specs_to_uml_config(specs)

    @staticmethod
    def _supports_preloaded_context_kwargs(callable_obj: Any) -> bool:
        """Return True when callable supports retrieved/repository preloaded kwargs."""
        target = callable_obj
        seen: set[int] = set()

        # Unwrap common proxy callables (including unittest.mock wrappers)
        # without importing test-only modules into runtime code.
        while callable(target):
            target_id = id(target)
            if target_id in seen:
                break
            seen.add(target_id)

            side_effect = getattr(target, "side_effect", None)
            if callable(side_effect):
                target = side_effect
                continue

            wrapped = getattr(target, "_mock_wraps", None)
            if callable(wrapped):
                target = wrapped
                continue

            break

        try:
            params = inspect.signature(target).parameters.values()
        except (TypeError, ValueError):
            # Plain mock/proxy callables can fail signature introspection but
            # still accept arbitrary kwargs.
            if callable(target) and (
                hasattr(target, "mock_calls")
                or hasattr(target, "assert_called_with")
                or hasattr(target, "_mock_children")
            ):
                return True
            return False

        has_var_kwargs = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params)
        if has_var_kwargs:
            return True

        names = {p.name for p in params}
        return "retrieved_context" in names and "repository_context" in names
    
    def _build_api_config(self, state: DocSynthesizerState) -> Dict[str, Any]:
        api_cfg = state.get("agent_configs", {}).get("api", {})
        output_format = api_cfg.get("output_format", "yaml")
        endpoint_operations = []
        
        added_uris = []
        added_nodes = state.get("added_nodes") or []
        for n in added_nodes:
            if isinstance(n, dict):
                if n.get("kind") == "ENDPOINT":
                    added_uris.append(n.get("uri"))
            elif hasattr(n, "kind") and getattr(n, "kind") == "ENDPOINT":
                added_uris.append(getattr(n, "uri", ""))
            elif isinstance(n, str) and "ENDPOINT" in n:
                added_uris.append(n)
        
        nodes = state.get("retrieval_tasks", {}).get("changed_nodes", {})
                
        
        
        for uri, node in nodes.items():
            if node.kind == "ENDPOINT":
                metadata = node.metadata or {}
                url = metadata.get("url", "")
                method = metadata.get("http_method", "")
                
                if uri in added_uris:
                    endpoint_operations.append({
                        "operation": "add",
                        "endpoint": url,
                        "method": method,
                        "summary": node.summary.purpose if node.summary else "",
                        "code_snippets": node.code_snippet or "",
                        "uri": uri
                    })
                else:
                    for modified_node in state.get("modified_nodes", []):
                        if modified_node.get("uri") == uri:
                            # Use metadata from the original node for the old endpoint
                            old_metadata = modified_node.get("metadata", {})
                            old_endpoint = old_metadata.get("url", "")
                            old_method = old_metadata.get("http_method", "")
                    
                            endpoint_operations.append({
                                "operation": "modify",
                                "old_endpoint": old_endpoint,
                                "new_endpoint": url,
                                "method": method, # Use new method
                                "summary": node.summary.purpose if node.summary else "",
                                "code_snippets": node.code_snippet or "",
                                "uri": uri
                            })
        
        deleted_nodes = state.get("deleted_nodes") or []
        for node in deleted_nodes:
            kind = node.get("kind") if isinstance(node, dict) else getattr(node, "kind", None)
            if kind == "ENDPOINT":
                metadata = node.get("metadata", {}) if isinstance(node, dict) else getattr(node, "metadata", {})
                url = metadata.get("url", "")
                method = metadata.get("http_method", "")
                node_uri = node.get("uri") if isinstance(node, dict) else getattr(node, "uri", None)
                
                endpoint_operations.append({
                    "operation": "delete",
                    "endpoint": url,
                    "method": method,
                    "uri": node_uri
                })
        
        return {
            "endpoint": "",
            "output_format": output_format,
            "endpoint_operations": endpoint_operations
        }

    async def _invoke_readme(self, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
        """Invoke the README agent."""
        repo_id = state["repository_id"]
        task_id = state["task_id"]
        user_id = state.get("user_id")
        config = (state.get("agent_configs") or {}).get("readme")
        task_type = state.get("task_type", "initialize")
        preloaded_context = list(state.get("retrieved_context") or [])
        preloaded_repo_ctx = dict(state.get("repository_context") or {})
        added_nodes = state.get("added_nodes_data")
        modified_nodes = state.get("modified_nodes")
        after_modification_nodes = state.get("after_modification_nodes")
        deleted_nodes = state.get("deleted_nodes")
        files = list(state.get("files") or [])
        qa_feedback = state.get("agent_feedback", {}).get("readme")
        

        cls = agent.__class__
        is_native_readme_agent = (
            cls.__name__ == "ReadmeAgent"
            and "readme_agent" in getattr(cls, "__module__", "")
        )

        if is_native_readme_agent:
            existing = (state.get("existing_docs") or {}).get("readme", {})

            init_kwargs: Dict[str, Any] = {
                "repository_id": repo_id,
                "task_id": task_id,
                "config": dict(config or {}),
                "retrieved_context": preloaded_context,
                "repository_context": preloaded_repo_ctx,
                "added_nodes": added_nodes,
                "modified_nodes": modified_nodes,
                "deleted_nodes": deleted_nodes,
                "after_modification_nodes": after_modification_nodes,
                "files": files,
            }
            if user_id is not None:
                init_kwargs["user_id"] = user_id

            if qa_feedback:
                init_kwargs["qa_feedback"] = qa_feedback
            
            # Pass markdown_references from state to readme agent
            markdown_references = state.get("markdown_references") or []
            if markdown_references:
                init_kwargs["markdown_references"] = markdown_references
                logger.info("DocSynthesizer: passing %d markdown_references to readme agent", len(markdown_references))

            # Pass project_context and existing project readme if any.
            # is_main is set by the orchestrator from the DB repositories.is_main column.
            # Only the main repo generates the cross-project README.
            project_id = preloaded_repo_ctx.get("project_id")
            should_generate_project_readme = bool(preloaded_repo_ctx.get("is_main", False))

            if task_type == "update":
                init_kwargs["existing_markdowns"] = existing
                init_kwargs["config"] = {**(init_kwargs["config"] or {}), "mode": "update"}
            
            if should_generate_project_readme and project_id:
                # Build a lightweight summary of the current (host) repo so the
                # project README prompt can mention it alongside its siblings.
                current_repository = {
                    "id": preloaded_repo_ctx.get("id", repo_id),
                    "full_name": repo_id,
                    "name": preloaded_repo_ctx.get("name") or repo_id.split("/")[-1],
                    "description": preloaded_repo_ctx.get("description") or "",
                    "is_main": True,
                    "main_languages": preloaded_repo_ctx.get("main_languages") or [],
                    "tech_stack": preloaded_repo_ctx.get("tech_stack") or [],
                }
                project_context = {
                    "project_id": project_id,
                    "project_name": preloaded_repo_ctx.get("project_name") or "",
                    "project_description": preloaded_repo_ctx.get("project_description") or "",
                    "topology": state.get("cross_repo_topology", {}),
                    "current_repository": current_repository,
                    "sibling_repositories": preloaded_repo_ctx.get("sibling_repositories", [])
                }
                
                sibling_repositories = preloaded_repo_ctx.get("sibling_repositories", [])
                if sibling_repositories:
                    indexed_repo_ids = set()
                    from app.infrastructure.knowledge_graph.queries import repository_overview
                    kg_client = agent._knowledge_graph
        
                    for repo in sibling_repositories:
                        sibling_id = repo.get("full_name") or repo.get("id")
                        rows = await kg_client.execute_query(repository_overview(), {"repo_id": sibling_id})
                        if rows:
                            indexed_repo_ids.add(repo.get("id"))
        
                    project_context["is_partial"] = len(indexed_repo_ids) < len(sibling_repositories)

                if task_type == "update":
                    project_context["topology_diff"] = True
                
                init_kwargs["project_context"] = project_context
                
                # Also pass the existing project readme for the update diffing logic.
                # preloaded_repo_ctx already carries project_readme / topology_edge_snapshot
                # forwarded by the orchestrator from the last persisted project document.
                if task_type == "update":
                    existing_project_readme = preloaded_repo_ctx.get("project_readme")
                    existing_topology_snapshot = preloaded_repo_ctx.get("topology_edge_snapshot")
                    if existing_project_readme:
                        init_kwargs["project_readme"] = existing_project_readme
                    if existing_topology_snapshot:
                        init_kwargs["topology_edge_snapshot"] = existing_topology_snapshot

            initial_state = agent.create_initial_state(**init_kwargs)
            result = await agent.execute(initial_state=initial_state)

            content = result.content if hasattr(result, "content") else str(result)
            metadata = result.metadata if hasattr(result, "metadata") else {}
            metadata = metadata if isinstance(metadata, dict) else {}

            payload: Dict[str, Any] = {
                "content": content,
                "metadata": metadata,
            }
            readme_outputs = metadata.get("readme_outputs")
            if isinstance(readme_outputs, list):
                payload["readme_outputs"] = readme_outputs
            if "retrieved_context" in metadata:
                payload["retrieved_context"] = metadata["retrieved_context"]
            return payload

        if task_type == "update":
            existing = (state.get("existing_docs") or {}).get("readme", "")            
            # Extract changed files for backward compatibility in mock agents
            file_changes = state.get("file_changes") or []
            changed_file_paths = [
                fc.get("filename") or fc.get("path") 
                for fc in file_changes 
                if fc.get("filename") or fc.get("path")
            ]
            
            if user_id is not None:
                content = await agent.update(
                    repo_id,
                    task_id,
                    existing,
                    changed_file_paths,
                    config,
                    user_id=user_id,
                    qa_feedback=qa_feedback,
                )
            else:
                content = await agent.update(
                    repo_id,
                    task_id,
                    existing,
                    changed_file_paths,
                    config,
                    qa_feedback=qa_feedback,
                )
        else:
            # "initialize" or "regenerate" (README doesn't support feedback yet)
            if user_id is not None:
                content = await agent.generate(
                    repo_id,
                    task_id,
                    config,
                    user_id=user_id,
                    qa_feedback=qa_feedback,
                )
            else:
                content = await agent.generate(
                    repo_id,
                    task_id,
                    config,
                    qa_feedback=qa_feedback,
                )

        return {"content": content}

    async def _invoke_diagrams(self, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
        """Invoke the UML Diagrams agent.

        Config resolution order (first wins):
        1. Caller-supplied ``agent_configs["diagrams"]`` explicit override.
        2. Translated from ``diagram_specs`` decided by ``_analyse_node``.
        3. None — the UML agent uses its own built-in default.
        """
        repo_id = state["repository_id"]
        task_id = state["task_id"]
        user_id = state.get("user_id")
        task_type = state.get("task_type", "initialize")
        added_nodes = state.get("added_nodes")
        modified_nodes = state.get("modified_nodes")
        deleted_nodes = state.get("deleted_nodes")
        files = list(state.get("files") or [])
        
        preloaded_kwargs: Dict[str, Any] = {}
        if state.get("retrieved_context"):
            preloaded_kwargs["retrieved_context"] = list(state.get("retrieved_context") or [])
        if state.get("repository_context"):
            preloaded_kwargs["repository_context"] = dict(state.get("repository_context") or {})

        qa_feedback = state.get("agent_feedback", {}).get("diagrams")
        if qa_feedback:
            preloaded_kwargs["qa_feedback"] = qa_feedback

        caller_config = (state.get("agent_configs") or {}).get("diagrams")
        if caller_config:
            config = caller_config
            logger.info(
                "DocSynthesizer: _invoke_diagrams using caller_config with %d diagrams: %s",
                len(caller_config.get("diagrams", {})),
                list(caller_config.get("diagrams", {}).keys())
            )
        else:
            specs = state.get("diagram_specs") or []
            # Always translate specs to config, even if empty list
            # Empty list produces {"diagrams": {}} which correctly signals "no diagrams"
            # whereas None would trigger the agent's default single-diagram fallback
            config = self._translate_specs_to_uml_config(specs)
            logger.info(
                "DocSynthesizer: _invoke_diagrams translated %d diagram_specs to config with %d diagrams: %s",
                len(specs),
                len(config.get("diagrams", {})),
                list(config.get("diagrams", {}).keys())
            )

        if task_type == "update":
            raw_existing = (state.get("existing_docs") or {}).get("diagrams") or {}
            # existing_docs["diagrams"] may be a JSON string if it came from storage
            if isinstance(raw_existing, str):
                try:
                    raw_existing = json.loads(raw_existing)
                except (json.JSONDecodeError, TypeError):
                    raw_existing = {}
            extra = (
                preloaded_kwargs
                if preloaded_kwargs and self._supports_preloaded_context_kwargs(agent.update)
                else {}
            )
            if user_id is not None:
                try:
                    result = await agent.update(
                        repo_id,
                        task_id,
                        raw_existing,
                        added_nodes=added_nodes,
                        modified_nodes=modified_nodes,
                        deleted_nodes=deleted_nodes,
                        files=files,
                        config=config,
                        user_id=user_id,
                        **extra,
                    )
                except TypeError:
                    result = await agent.update(
                        repo_id,
                        task_id,
                        raw_existing,
                        config=config,
                        user_id=user_id,
                        **extra,
                    )
            else:
                try:
                    result = await agent.update(
                        repo_id,
                        task_id,
                        raw_existing,
                        modified_nodes=modified_nodes,
                        deleted_nodes=deleted_nodes,
                        files=files,
                        config=config,
                        **extra,
                    )
                except TypeError:
                    result = await agent.update(
                        repo_id,
                        task_id,
                        raw_existing,
                        config=config,
                        **extra,
                    )
        else:
            extra = (
                preloaded_kwargs
                if preloaded_kwargs and self._supports_preloaded_context_kwargs(agent.generate)
                else {}
            )
            if user_id is not None:
                result = await agent.generate(
                    repo_id,
                    task_id,
                    config,
                    user_id=user_id,
                    **extra,
                )
            else:
                result = await agent.generate(
                    repo_id,
                    task_id,
                    config,
                    **extra,
                )

        # UMLDiagramAgent returns AgentResult; extract content and diagram paths
        content = result.content if hasattr(result, "content") else json.dumps(result)
        diagrams: Dict[str, str] = {}
        metadata = result.metadata if hasattr(result, "metadata") else {}
        for key in metadata.get("diagrams_generated", []):
            diagrams[key] = f"docs/{key}.mmd"

        payload = {"content": content, "diagrams": diagrams}
        if "retrieved_context" in metadata:
            payload["retrieved_context"] = metadata["retrieved_context"]
        return payload

    async def _invoke_api(self, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
        """Invoke the API Documentation agent via handle_orchestrator_request.
        
        The API agent handles all logic internally:
        - If existing_api_document is provided, it updates incrementally
        - Otherwise, it generates fresh documentation
        """
        agent_cfg = self._build_api_config(state)
        
        qa_feedback = state.get("agent_feedback", {}).get("api")
        
        # Build request with essential parameters
        request = {
            "endpoint": agent_cfg.get("endpoint", ""),
            "repository": state["repository_id"],
            "user_id": state.get("user_id"),
            "output_format": agent_cfg.get("output_format", "openapi_json"),
            "endpoint_operations": agent_cfg.get("endpoint_operations") or [],
            "qa_feedback": qa_feedback,
        }
        
        # Extract existing API document from existing_docs passed from orchestrator
        existing_docs = state.get("existing_docs") or {}
        existing_api_doc = ""
        
        # Look for API document under various possible keys (filename-based from orchestrator)
        for key, value in existing_docs.items():
            if isinstance(value, str) and value.strip():
                # Check if this looks like an API doc file (by filename or content hints)
                key_lower = key.lower()
                if any(marker in key_lower for marker in ("api", "openapi", "swagger")):
                    existing_api_doc = value
                    break
        
        # If we found an existing API document, pass it to the agent
        if existing_api_doc:
            request["existing_api_document"] = existing_api_doc
        
        result = await agent.handle_orchestrator_request(request)
        
        # Normalize to a content string
        if isinstance(result, dict):
            doc_data = result.get("documentation") or result
            if isinstance(doc_data, dict) and "yaml" in doc_data:
                content = doc_data["yaml"]
            elif isinstance(doc_data, dict) and "json" in doc_data:
                content = doc_data["json"]
            elif isinstance(doc_data, str):
                content = doc_data
            else:
                format_type = str(request.get("output_format", "openapi_json")).lower()
                if "json" in format_type:
                    content = json.dumps(doc_data, indent=2)
                elif "yaml" in format_type or "yml" in format_type:
                    import yaml
                    content = yaml.dump(doc_data, sort_keys=False)
                else:
                    content = json.dumps(doc_data, indent=2)
        else:
            content = str(result)
            
        payload = {"content": content}
        if isinstance(result, dict) and "retrieved_context" in result:
            payload["retrieved_context"] = result["retrieved_context"]
        return payload

    async def _invoke_comments(self, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
        """Invoke the Comment agent.

        Requires ``agent_configs["comments"]["input_node_uris"]`` — the
        list of KG node URIs to comment.  Without it the agent is skipped.

        On UPDATE tasks, if input_node_uris is not provided, derive URIs
        from added/modified node payload and fallback to a file-based KG query.
        """
        task_id = state["task_id"]
        task_type = state.get("task_type", "initialize")
        comments_cfg = (state.get("agent_configs") or {}).get("comments") or {}
        configured_node_uris = comments_cfg.get("input_node_uris")
        node_uris: List[str] = []
        if isinstance(configured_node_uris, list):
            node_uris = [str(uri) for uri in configured_node_uris if uri]

        # On UPDATE or REGENERATE, derive node URIs from added/modified nodes if not explicitly provided.
        # On INITIALIZE, comments only run when node URIs are explicitly configured.
        if not node_uris and task_type in ("update", "regenerate"):
            added_nodes = list(state.get("added_nodes") or [])
            modified_nodes = list(state.get("modified_nodes") or [])

            # First, try to extract URIs directly from the node metadata (already available in state)
            for node in added_nodes:
                if isinstance(node, dict) and node.get("uri"):
                    node_uris.append(node["uri"])
                elif isinstance(node, str):
                    node_uris.append(node)
            for node in modified_nodes:
                if isinstance(node, dict) and node.get("uri"):
                    node_uris.append(node["uri"])
                elif isinstance(node, str):
                    node_uris.append(node)

            # Second, if still empty on UPDATE or REGENERATE tasks, query KG using file changes
            if not node_uris:
                file_changes = state.get("file_changes") or []
                changed_files = [
                    fc.get("filename") or fc.get("path") 
                    for fc in file_changes 
                    if fc.get("filename") or fc.get("path")
                ]
                
                # Fallback to affected_files if changed_files is empty
                if not changed_files:
                    changed_files = state.get("affected_files") or []
                    
                if changed_files:
                    try:
                        from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
                        repo_id = state.get("repository_id", "")
                        
                        def _init_kg():
                            return Neo4jKG(repo_id)
                        
                        kg = await asyncio.wait_for(asyncio.to_thread(_init_kg), timeout=15.0)
                        
                        query = """
                        MATCH (n:KGNode)
                        WHERE n.file_path IN $changed_files
                          AND n.kind IN ['FUNCTION', 'CLASS', 'METHOD', 'INTERFACE', 'MODULE']
                        RETURN n.uri AS uri
                        """
                        rows = await asyncio.wait_for(
                            kg.execute_query(query, {"changed_files": changed_files}),
                            timeout=15.0
                        )
                        if rows:
                            node_uris = [row.get("uri") for row in rows if row.get("uri")]
                    except Exception as exc:
                        logger.warning("DocSynthesizer: failed to derive node URIs from file changes: %s", exc)
            

        if not node_uris:
            logger.warning(
                "DocSynthesizer: Comment agent skipped — "
                "no Added/modified nodes to derive from"
            )
            return {"content": ""}

        qa_feedback = state.get("agent_feedback", {}).get("comments")
        user_id = state.get("user_id")
        user_preferences = None
        if user_id and self.store:
            from app.agents.DocSynthesizer import memory_manager
            user_preferences = await memory_manager.read_user_preferences(self.store, user_id)

        result = await agent.generate(
            task_id=task_id,
            input_node_uris=node_uris,
            config=comments_cfg,
            input_files=state.get("files") or [],
            qa_feedback=qa_feedback,
            user_id=user_id,
            user_preferences=user_preferences,
            project_id=state.get("repository_context", {}).get("project_id", "")
        )
        # result = {"file_results": [...], "all_patches": [...], "files_processed": N, "total_comments": N}
        summary = (
            f"Added {result.get('total_comments', 0)} comments "
            f"across {result.get('files_processed', 0)} files."
        )
        payload = {
            "content": summary, 
            "patches": result.get("all_patches", []),
            "file_results": result.get("file_results", [])
        }
        if isinstance(result, dict) and "retrieved_context" in result:
            payload["retrieved_context"] = result["retrieved_context"]
        return payload

    async def _invoke_generic(
        self, name: str, agent: Any, state: DocSynthesizerState
    ) -> Dict[str, Any]:
        """Fallback for agents not in the registry: try generate(repo_id, task_id)."""
        logger.warning(
            "DocSynthesizer: using generic invoker for unknown agent '%s'", name
        )
        result = await agent.generate(
            repository_id=state["repository_id"],
            task_id=state["task_id"],
        )
        content = getattr(result, "content", None) or str(result)
        payload = {"content": content}
        metadata = getattr(result, "metadata", {})
        if isinstance(metadata, dict) and "retrieved_context" in metadata:
            payload["retrieved_context"] = metadata["retrieved_context"]
        return payload



    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(
        self,
        repository_id: str,
        task_id: str,
        repository_context: Optional[Dict[str, Any]] = None,
        diagram_specs: Optional[List[DiagramSpec]] = None,
        agent_configs: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
        **kwargs: Any,
    ) -> str:
        """Generate documentation from scratch.

        Parameters
        ----------
        repository_id:
            Repository identifier in the knowledge graph.
        task_id:
            Task tracking ID.
        repository_context:
            Dict describing the repo (``has_api``, ``tech_stack``, etc.).
            Used for agent filtering and diagram planning.
        diagram_specs:
            Optional explicit list of diagrams to generate.  When omitted
            the LLM decides which diagrams are useful.
        agent_configs:
            Per-agent kwargs overrides.  Keys are agent names; values are
            dicts forwarded to the respective invoker::

                {
                    "readme":   {"audience": "DEVELOPERS"},
                    "api":      {"endpoint_operations": [...], "output_format": "openapi_yaml"},
                    "comments": {"input_node_uris": ["uri:file:src/main.py", ...]},
                }
        user_id:
            Optional user identifier for personalized memory retrieval.
        """
        result: AgentResult = await self.execute(
            repository_id=repository_id,
            task_id=task_id,
            user_id=user_id,
            task_type="initialize",
            repository_context=repository_context,
            diagram_specs=diagram_specs,
            agent_configs=agent_configs,
        )
        return result.content

    async def update(
        self,
        repository_id: str,
        task_id: str,
        existing_docs: Dict[str, str],
        modified_nodes: Optional[List[Dict[str, Any]]] = None,
        deleted_nodes: Optional[List[Dict[str, Any]]] = None,
        files: Optional[List[Dict[str, Any]]] = None,
        file_changes: Optional[List[Dict[str, Any]]] = None,
        repository_context: Optional[Dict[str, Any]] = None,
        diagram_specs: Optional[List[DiagramSpec]] = None,
        agent_configs: Optional[Dict[str, Any]] = None,
        user_id: Optional[str] = None,
    ) -> str:
        """Update existing documentation after repo changes.

        Parameters
        ----------
        existing_docs:
            Previously generated content per agent, e.g.
            ``{"readme": "# My Repo\\n...", "diagrams": "{...}"}``.
            Agents that support update mode receive this and patch only
            the affected sections.
        modified_nodes:
            List of modified KG nodes from the indexing pipeline.
        deleted_nodes:
            List of deleted KG nodes from the indexing pipeline.
        files:
            List of file payload records from the indexing pipeline.
        file_changes:
            Backward-compatibility alias; converted into node/file payloads when
            modified/deleted/files are not provided.
        user_id:
            Optional user identifier for personalized memory retrieval.
        """
        result: AgentResult = await self.execute(
            repository_id=repository_id,
            task_id=task_id,
            user_id=user_id,
            task_type="update",
            repository_context=repository_context,
            diagram_specs=diagram_specs,
            agent_configs=agent_configs,
            existing_docs=existing_docs,
            modified_nodes=modified_nodes,
            deleted_nodes=deleted_nodes,
            files=files,
            file_changes=file_changes,
        )
        return result.content
