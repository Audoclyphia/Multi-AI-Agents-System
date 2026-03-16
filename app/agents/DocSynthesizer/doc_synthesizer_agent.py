"""
DocSynthesizer  -  sub-orchestrator that coordinates documentation sub-agents
in parallel.

Workflow (StateGraph):

    analyse -> plan -> execute_all_parallel -> bind_diagrams -> assemble -> END

Future QAVerifier slot (not yet implemented):

    ... -> bind_diagrams -> qa_verify -> assemble (if approved)
                                     -> execute_all_parallel (re-run agents with feedback)

Key design decisions
--------------------
- Parallel execution — all planned sub-agents run concurrently via
  ``asyncio.gather``.
- Repo-type filtering — the API agent is skipped when ``repository_context``
  signals ``has_api=False`` (e.g. a frontend repo); extra rules can be added
  to ``_should_run_agent``.
- Task-type awareness — the orchestrator distinguishes ``initialize``,
  ``update``, and ``regenerate`` (future) tasks and calls the right method on
  each sub-agent.
- Per-agent invokers — each agent has its own ``_invoke_<name>`` method that
  knows the agent's specific interface.  Adding a new agent = write one method
  + add one line to ``_INVOKER_REGISTRY``.
- Dynamic diagram specs — the set of diagrams is never hardcoded; it is
  determined at runtime by the LLM or by user-supplied ``diagram_specs``.
- Diagram placeholder binding — README and Diagrams run in parallel.  The
  README embeds placeholder image refs; ``bind_diagrams`` resolves them to
  actual generated paths afterward.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from typing import Any, Dict, List, Optional

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import END, StateGraph

from .state import DiagramPlaceholder, DiagramSpec, DocSynthesizerState
from ...domain.enums.agent_type import AgentType
from ..base.agent import BaseAgent, AgentResult

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    """Convert a human label into a filesystem-safe slug.

    >>> _slugify("Auth Flow")
    'auth_flow'
    """
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "diagram"


def build_placeholders(specs: List[DiagramSpec], docs_dir: str = "docs") -> List[DiagramPlaceholder]:
    """Derive concrete ``DiagramPlaceholder`` entries from a list of specs.

    Each spec gets a unique slug key, a markdown image reference, and an
    expected file path.  Duplicate keys receive a numeric suffix.
    """
    seen: Dict[str, int] = {}
    placeholders: List[DiagramPlaceholder] = []

    for spec in specs:
        base_key = f"{spec.get('diagram_type', 'diagram')}_{_slugify(spec.get('label', ''))}"
        count = seen.get(base_key, 0)
        key = base_key if count == 0 else f"{base_key}_{count + 1}"
        seen[base_key] = count + 1

        path = f"{docs_dir}/{key}.png"
        label = spec.get("label", key)
        placeholders.append({"key": key, "markdown": f"![{label}]({path})", "path": path})

    return placeholders


_ANALYSE_DIAGRAMS_PROMPT = """\
You are a documentation planning assistant.

Given the repository information below, decide which UML / architectural
diagrams would be most valuable for the documentation.

Repository:
- Name: {repo_name}
- Language: {language}
- Description: {description}
- Tech stack: {tech_stack}

Return **only** a JSON array of diagram specs.  Each element has:
  {{ "diagram_type": "<type>", "label": "<short title>", "description": "<one-line hint>" }}

Allowed diagram_type values: architecture, sequence, class, er, flowchart, component.

You may return multiple diagrams of the same type if distinct flows
or modules warrant separate diagrams.

Respond with the raw JSON array only — no markdown fences, no commentary.
"""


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
        super().__init__(
            agent_type=AgentType.DOC_SYNTHESIZER,
            llm=llm,
            checkpointer=checkpointer,
            store=store,
        )

    def register_sub_agent(self, name: str, agent: Any) -> None:
        """Register a sub-agent (e.g. ``'readme'``, ``'diagrams'``)."""
        self.sub_agents[name] = agent
        logger.info("DocSynthesizer: registered sub-agent '%s'", name)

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
        return {
            "messages": [],
            "agent_type": AgentType.DOC_SYNTHESIZER,
            "repository_id": kwargs.get("repository_id", ""),
            "task_id": kwargs.get("task_id", ""),
            "task_type": kwargs.get("task_type", "initialize"),
            "repository_context": kwargs.get("repository_context") or {},
            "file_changes": kwargs.get("file_changes") or [],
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
            # Output
            "documentation_sections": {},
            "final_documentation": None,
            "intermediate_results": [],
            "error": None,
            "metadata": {},
        }

    async def _pre_process(self, state: DocSynthesizerState) -> DocSynthesizerState:
        """Skip base system-prompt injection; nodes manage their own messages."""
        return state

    async def _post_process(self, final_state: Dict[str, Any]) -> Dict[str, Any]:
        return {
            "content": final_state.get("final_documentation", ""),
            "metadata": final_state.get("metadata", {}),
            "intermediate_steps": final_state.get("intermediate_results", []),
        }

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_workflow(self) -> StateGraph:
        wf = StateGraph(DocSynthesizerState)

        wf.add_node("analyse", self._analyse_node)
        wf.add_node("plan", self._plan_node)
        wf.add_node("execute_all_parallel", self._execute_all_parallel_node)
        wf.add_node("bind_diagrams", self._bind_diagrams_node)
        wf.add_node("assemble", self._assemble_node)

        wf.set_entry_point("analyse")
        wf.add_edge("analyse", "plan")
        wf.add_edge("plan", "execute_all_parallel")
        wf.add_edge("execute_all_parallel", "bind_diagrams")
        wf.add_edge("bind_diagrams", "assemble")
        wf.add_edge("assemble", END)

        return wf

    # ------------------------------------------------------------------
    # Nodes
    # ------------------------------------------------------------------

    async def _analyse_node(self, state: DocSynthesizerState) -> Dict[str, Any]:
        """Analyse repo and decide which diagrams are needed.

        If the caller already supplied ``diagram_specs`` they are kept
        as-is.  Otherwise the LLM decides.
        """
        logger.info("DocSynthesizer: analysing requirements")

        existing_specs = state.get("diagram_specs") or []
        if existing_specs:
            logger.info("DocSynthesizer: using %d user-supplied diagram specs", len(existing_specs))
            return {"intermediate_results": [{"step": "requirements_analysis", "source": "user_config"}]}

        repo_ctx = state.get("repository_context", {})
        prompt = _ANALYSE_DIAGRAMS_PROMPT.format(
            repo_name=repo_ctx.get("full_name", repo_ctx.get("name", "unknown")),
            language=repo_ctx.get("language", "unknown"),
            description=repo_ctx.get("description", "N/A"),
            tech_stack=", ".join(repo_ctx.get("tech_stack", [])) or "N/A",
        )
        messages = [
            SystemMessage(content="You are a documentation planning assistant."),
            HumanMessage(content=prompt),
        ]
        response = await self.llm.ainvoke(messages)

        # Parse LLM JSON response
        specs: List[DiagramSpec] = []
        try:
            raw = response.content.strip()
            # Strip optional markdown fences
            if raw.startswith("```"):
                raw = re.sub(r"^```\w*\n?", "", raw)
                raw = re.sub(r"\n?```$", "", raw)
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                specs = [
                    DiagramSpec(
                        diagram_type=item.get("diagram_type", "architecture"),
                        label=item.get("label", "Diagram"),
                        description=item.get("description", ""),
                    )
                    for item in parsed
                    if isinstance(item, dict)
                ]
        except (json.JSONDecodeError, TypeError) as exc:
            logger.warning("DocSynthesizer: failed to parse diagram specs from LLM: %s", exc)

        logger.info("DocSynthesizer: LLM suggested %d diagram specs", len(specs))
        return {
            "messages": messages + [response],
            "diagram_specs": specs,
            "intermediate_results": [
                {
                    "step": "requirements_analysis",
                    "source": "llm",
                    "diagram_count": len(specs),
                }
            ],
        }

    async def _plan_node(self, state: DocSynthesizerState) -> Dict[str, Any]:
        """Select which sub-agents will run and build diagram placeholders.

        Agents are filtered based on repo context (e.g. no API agent for
        frontend repos).  Extend ``_should_run_agent`` to add new rules.
        """
        repo_ctx = state.get("repository_context", {})

        # Pick agents in canonical order, skip unregistered or filtered-out ones
        planned: List[str] = []
        for name in self._CANONICAL_ORDER:
            if name not in self.sub_agents:
                continue
            if not self._should_run_agent(name, repo_ctx):
                continue
            planned.append(name)

        # Append any extra registered agents not in the canonical list
        for name in self.sub_agents:
            if name not in planned and self._should_run_agent(name, repo_ctx):
                planned.append(name)

        # Build diagram placeholders and inject into readme config
        specs = state.get("diagram_specs") or []
        placeholders: List[DiagramPlaceholder] = []
        agent_configs = dict(state.get("agent_configs") or {})

        if specs and "readme" in planned and "diagrams" in planned:
            placeholders = build_placeholders(specs)
            # README reads diagram_placeholders from its config so it can
            # embed the correct image references while generating in parallel.
            readme_cfg = dict(agent_configs.get("readme") or {})
            readme_cfg["diagram_placeholders"] = placeholders
            agent_configs["readme"] = readme_cfg

        logger.info(
            "DocSynthesizer: planned=%s | diagram_placeholders=%d | task_type=%s",
            planned, len(placeholders), state.get("task_type", "initialize"),
        )
        return {
            "planned_agents": planned,
            "completed_agents": [],
            "diagram_placeholders": placeholders,
            "agent_configs": agent_configs,
        }

    def _should_run_agent(self, name: str, repo_ctx: Dict[str, Any]) -> bool:
        """Return True if ``name`` should run given the repository context.

        Add new rules here when new agents or repo types are introduced.
        """
        if name == "api":
            # Skip API docs for repos that don't expose an API (e.g. frontend,
            # CLI-only, plain library).  Default to True when unknown.
            return repo_ctx.get("has_api", True)
        return True

    # ---- Parallel execution ----

    async def _execute_all_parallel_node(self, state: DocSynthesizerState) -> Dict[str, Any]:
        """Fan-out: launch every planned sub-agent concurrently."""
        planned = list(state.get("planned_agents") or [])
        if not planned:
            return {"error": "No agents planned"}

        logger.info("DocSynthesizer: launching %d agents in parallel: %s", len(planned), planned)

        agent_names: List[str] = []
        coros = []
        for name in planned:
            agent = self.sub_agents.get(name)
            if agent is None:
                logger.warning("DocSynthesizer: agent '%s' not registered, skipping", name)
                continue
            agent_names.append(name)
            coros.append(self._run_single_agent(name, agent, state))

        raw_results = await asyncio.gather(*coros, return_exceptions=True)

        sub_agent_results: Dict[str, Any] = {}
        documentation_sections: Dict[str, str] = {}
        generated_diagrams: Dict[str, str] = {}
        completed: List[str] = []

        for name, raw in zip(agent_names, raw_results):
            if isinstance(raw, BaseException):
                logger.error("Sub-agent '%s' raised: %s", name, raw, exc_info=raw)
                sub_agent_results[name] = {"status": "failed", "error": str(raw)}
            else:
                sub_agent_results[name] = {"status": "success", **raw}
                if raw.get("content"):
                    documentation_sections[name] = raw["content"]
                if raw.get("diagrams"):
                    generated_diagrams.update(raw["diagrams"])
            completed.append(name)

        return {
            "completed_agents": completed,
            "sub_agent_results": sub_agent_results,
            "documentation_sections": documentation_sections,
            "generated_diagrams": generated_diagrams,
        }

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

    async def _invoke_readme(self, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
        """Invoke the README agent."""
        repo_id = state["repository_id"]
        task_id = state["task_id"]
        config = (state.get("agent_configs") or {}).get("readme")
        task_type = state.get("task_type", "initialize")

        if task_type == "update":
            existing = (state.get("existing_docs") or {}).get("readme", "")
            changed = [f.get("path", "") for f in (state.get("file_changes") or []) if f.get("path")]
            content = await agent.update(repo_id, task_id, existing, changed or None, config)
        else:
            # "initialize" or "regenerate" (README doesn't support feedback yet)
            content = await agent.generate(repo_id, task_id, config)

        return {"content": content}

    async def _invoke_diagrams(self, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
        """Invoke the UML Diagrams agent."""
        repo_id = state["repository_id"]
        task_id = state["task_id"]
        config = (state.get("agent_configs") or {}).get("diagrams")
        task_type = state.get("task_type", "initialize")

        if task_type == "update":
            raw_existing = (state.get("existing_docs") or {}).get("diagrams") or {}
            # existing_docs["diagrams"] may be a JSON string if it came from storage
            if isinstance(raw_existing, str):
                try:
                    raw_existing = json.loads(raw_existing)
                except (json.JSONDecodeError, TypeError):
                    raw_existing = {}
            changed = [f.get("path", "") for f in (state.get("file_changes") or []) if f.get("path")]
            result = await agent.update(repo_id, task_id, raw_existing, changed or None, config=config)
        else:
            result = await agent.generate(repo_id, task_id, config)

        # UMLDiagramAgent returns AgentResult; extract content and diagram paths
        content = result.content if hasattr(result, "content") else json.dumps(result)
        diagrams: Dict[str, str] = {}
        metadata = result.metadata if hasattr(result, "metadata") else {}
        for key in metadata.get("diagrams_generated", []):
            diagrams[key] = f"docs/{key}.png"

        return {"content": content, "diagrams": diagrams}

    async def _invoke_api(self, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
        """Invoke the API Documentation agent via handle_orchestrator_request."""
        agent_cfg = (state.get("agent_configs") or {}).get("api") or {}
        request = {
            "endpoint": agent_cfg.get("endpoint", ""),
            "repository": state["repository_id"],
            "output_format": agent_cfg.get("output_format", "openapi_json"),
            "endpoint_operations": agent_cfg.get("endpoint_operations") or [],
        }
        result = await agent.handle_orchestrator_request(request)
        
        # Normalize to a content string
        if isinstance(result, dict):
            doc_data = result.get("documentation") or result
            if isinstance(doc_data, str):
                content = doc_data
            else:
                format_type = str(request.get("output_format", "openapi_json")).lower()
                if "json" in format_type:
                    content = f"```json\n{json.dumps(doc_data, indent=2)}\n```"
                elif "yaml" in format_type or "yml" in format_type:
                    import yaml
                    content = f"```yaml\n{yaml.dump(doc_data, sort_keys=False)}\n```"
                else:
                    content = json.dumps(doc_data, indent=2)
        else:
            content = str(result)
            
        return {"content": content}

    async def _invoke_comments(self, agent: Any, state: DocSynthesizerState) -> Dict[str, Any]:
        """Invoke the Comment agent.

        Requires ``agent_configs["comments"]["input_node_uris"]`` — the
        list of KG node URIs to comment.  Without it the agent is skipped.
        """
        task_id = state["task_id"]
        comments_cfg = (state.get("agent_configs") or {}).get("comments") or {}
        node_uris: List[str] = comments_cfg.get("input_node_uris") or []

        if not node_uris:
            logger.warning(
                "DocSynthesizer: Comment agent skipped — "
                "no input_node_uris in agent_configs['comments']"
            )
            return {"content": ""}

        result = await agent.generate(
            task_id=task_id,
            input_node_uris=node_uris,
            config=comments_cfg.get("config"),
        )
        # result = {"file_results": [...], "all_patches": [...], "files_processed": N, "total_comments": N}
        summary = (
            f"Added {result.get('total_comments', 0)} comments "
            f"across {result.get('files_processed', 0)} files."
        )
        return {"content": summary, "patches": result.get("all_patches", [])}

    async def _invoke_generic(
        self, name: str, agent: Any, state: DocSynthesizerState
    ) -> Dict[str, Any]:
        """Fallback for agents not in the registry: try generate(repo_id, task_id)."""
        logger.warning(
            "DocSynthesizer: using generic invoker for unknown agent '%s'", name
        )
        content = await agent.generate(
            repository_id=state["repository_id"],
            task_id=state["task_id"],
        )
        return {"content": content if isinstance(content, str) else str(content)}

    # ---- Diagram binding ----

    async def _bind_diagrams_node(self, state: DocSynthesizerState) -> Dict[str, Any]:
        """Patch README placeholder paths with the actual generated diagram paths."""
        sections = dict(state.get("documentation_sections") or {})
        readme = sections.get("readme", "")
        generated = state.get("generated_diagrams") or {}
        placeholders = state.get("diagram_placeholders") or []

        if not readme or not generated or not placeholders:
            return {}

        logger.info("DocSynthesizer: binding %d diagram paths into README", len(generated))
        original_readme = readme
        for ph in placeholders:
            actual_path = generated.get(ph["key"])
            if actual_path and actual_path != ph["path"]:
                readme = readme.replace(ph["path"], actual_path)

        if readme == original_readme:
            return {}  # Nothing changed — no state update needed

        sections["readme"] = readme
        return {"documentation_sections": sections}

    # ---- Assembly ----

    async def _assemble_node(self, state: DocSynthesizerState) -> Dict[str, Any]:
        """Combine all sub-agent outputs into the final documentation bundle."""
        logger.info("DocSynthesizer: assembling final documentation")
        sections = state.get("documentation_sections") or {}
        results = state.get("sub_agent_results") or {}

        ordered_keys = [k for k in self._CANONICAL_ORDER if k in sections]
        for k in sections:
            if k not in ordered_keys:
                ordered_keys.append(k)

        valid_sections = []
        for k in ordered_keys:
            val = sections.get(k)
            if val and isinstance(val, str):
                trimmed = val.strip()
                if trimmed and trimmed not in ("{}", "[]", "null", "None"):
                    valid_sections.append(trimmed)

        final = "\n\n".join(valid_sections)

        meta = dict(state.get("metadata") or {})
        meta["agents_succeeded"] = [n for n, r in results.items() if r.get("status") == "success"]
        meta["agents_failed"] = [n for n, r in results.items() if r.get("status") == "failed"]
        meta["diagram_specs_count"] = len(state.get("diagram_specs") or [])

        return {"final_documentation": final, "metadata": meta}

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
        """
        result: AgentResult = await self.execute(
            repository_id=repository_id,
            task_id=task_id,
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
        file_changes: Optional[List[Dict[str, Any]]] = None,
        repository_context: Optional[Dict[str, Any]] = None,
        diagram_specs: Optional[List[DiagramSpec]] = None,
        agent_configs: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Update existing documentation after repo changes.

        Parameters
        ----------
        existing_docs:
            Previously generated content per agent, e.g.
            ``{"readme": "# My Repo\\n...", "diagrams": "{...}"}``.
            Agents that support update mode receive this and patch only
            the affected sections.
        file_changes:
            List of changed files, each a dict with at least ``"path"``.
        """
        result: AgentResult = await self.execute(
            repository_id=repository_id,
            task_id=task_id,
            task_type="update",
            repository_context=repository_context,
            diagram_specs=diagram_specs,
            agent_configs=agent_configs,
            existing_docs=existing_docs,
            file_changes=file_changes,
        )
        return result.content
