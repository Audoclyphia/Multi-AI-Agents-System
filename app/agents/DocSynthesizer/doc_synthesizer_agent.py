"""
DocSynthesizer  -  sub-orchestrator that coordinates documentation sub-agents
in parallel.

Workflow (StateGraph):

    analyse -> plan -> execute_all_parallel -> bind_diagrams -> assemble -> END

Key design decisions
--------------------
- Parallel execution - all planned sub-agents run concurrently via
  ``asyncio.gather``.  README and Diagrams execute at the same time.
- Dynamic diagram specs - the set of diagrams is never hardcoded.
  It is determined at runtime by the LLM analysis of the repository
  and/or by user-supplied ``diagram_specs``.  Multiple diagrams of
  the same type (e.g. two sequence diagrams) are fully supported.
- Diagram placeholder binding - because README and Diagrams run in
  parallel, the README agent embeds *placeholder* image references
  (e.g. ``![Auth Flow](docs/sequence_auth_flow.png)``).  After all
  agents finish, the ``bind_diagrams`` node resolves these placeholders
  against the actual paths produced by the Diagrams agent.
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


# -----------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------

def _slugify(text: str) -> str:
    """Convert a human label to a filesystem-safe slug.

    >>> _slugify("Auth Flow")
    'auth_flow'
    >>> _slugify("High-Level Architecture")
    'high_level_architecture'
    """
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "diagram"


def build_placeholders(specs: List[DiagramSpec], docs_dir: str = "docs") -> List[DiagramPlaceholder]:
    """Convert a list of ``DiagramSpec`` into concrete ``DiagramPlaceholder``s.

    Each spec produces a unique key (``{type}_{slugified_label}``), a
    markdown image reference, and an expected file path.  Duplicate keys
    get a numeric suffix.
    """
    seen: Dict[str, int] = {}
    placeholders: List[DiagramPlaceholder] = []

    for spec in specs:
        base_key = f"{spec.get('diagram_type', 'diagram')}_{_slugify(spec.get('label', ''))}"
        # Deduplicate
        count = seen.get(base_key, 0)
        key = base_key if count == 0 else f"{base_key}_{count + 1}"
        seen[base_key] = count + 1

        path = f"{docs_dir}/{key}.png"
        label = spec.get("label", key)
        markdown = f"![{label}]({path})"

        placeholders.append({"key": key, "markdown": markdown, "path": path})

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
or modules warrant separate diagrams (e.g. two sequence diagrams for
different user flows).

Respond with the raw JSON array only  no markdown fences, no commentary.
"""


class DocSynthesizerAgent(BaseAgent[DocSynthesizerState]):
    """
    Sub-orchestrator that coordinates documentation sub-agents
    in parallel.

    Sub-agents are registered by name (readme, diagrams, openapi,
    comments).  Each must expose an async generate(repository_id, task_id,
    **kwargs) method.
    """

    def __init__(
        self,
        llm: BaseChatModel,
        *,
        sub_agents: Optional[Dict[str, Any]] = None,
        checkpointer: Any = None,
        store: Any = None,
    ):
        # sub_agents must be set BEFORE super().__init__() because
        # _build_workflow() (called by base) registers instance-method nodes
        # that close over self.sub_agents.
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
        """No LangChain tools; sub-agents are injected via the sub_agents dict."""
        return []

    def _get_system_prompt(self) -> str:
        return (
            "You are a documentation orchestrator. Coordinate sub-agents to "
            "generate comprehensive documentation for software repositories."
        )

    def create_initial_state(self, **kwargs) -> DocSynthesizerState:
        """Build the initial DocSynthesizerState from execute() kwargs."""
        return {
            "messages": [],
            "agent_type": AgentType.DOC_SYNTHESIZER,
            "repository_id": kwargs.get("repository_id", ""),
            "task_id": kwargs.get("task_id", ""),
            "task_type": "initialize",
            "repository_context": kwargs.get("repository_context") or {},
            "file_changes": [],
            "planned_agents": [],
            "completed_agents": [],
            "sub_agent_results": {},
            "diagram_specs": kwargs.get("diagram_specs") or [],
            "diagram_placeholders": [],
            "generated_diagrams": {},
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
        """Extract final_documentation as the content for AgentResult."""
        return {
            "content": final_state.get("final_documentation", ""),
            "metadata": final_state.get("metadata", {}),
            "intermediate_steps": final_state.get("intermediate_results", []),
        }

    # ------------------------------------------------------------------
    # Graph construction
    # ------------------------------------------------------------------

    def _build_workflow(self) -> StateGraph:
        """Return the uncompiled StateGraph; BaseAgent.__init__ calls .compile()."""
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
    # Node implementations
    # ------------------------------------------------------------------

    async def _analyse_node(self, state: DocSynthesizerState) -> Dict[str, Any]:
        """Analyse the repo and determine which diagrams are needed.

        If the caller already supplied ``diagram_specs`` they are kept
        as-is.  Otherwise the LLM decides.
        """
        logger.info("DocSynthesizer: analysing requirements")
        repo_ctx = state.get("repository_context", {})

        # If user already provided diagram_specs, skip LLM diagram analysis
        existing_specs = state.get("diagram_specs") or []
        if existing_specs:
            logger.info(
                "DocSynthesizer: using %d user-supplied diagram specs",
                len(existing_specs),
            )
            return {
                "intermediate_results": [
                    {"step": "requirements_analysis", "source": "user_config"}
                ],
            }

        # No user config -> ask LLM which diagrams are relevant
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
            logger.warning(
                "DocSynthesizer: failed to parse diagram specs from LLM: %s", exc
            )

        logger.info(
            "DocSynthesizer: LLM suggested %d diagram specs", len(specs)
        )
        return {
            "messages": messages + [response],
            "diagram_specs": specs,
            "intermediate_results": [
                {
                    "step": "requirements_analysis",
                    "source": "llm",
                    "analysis": response.content,
                    "diagram_count": len(specs),
                }
            ],
        }

    async def _plan_node(self, state: DocSynthesizerState) -> Dict[str, Any]:
        """Select sub-agents and build diagram placeholders from specs."""
        logger.info("DocSynthesizer: planning parallel execution")

        # 1. Pick agents
        canonical_order = ["readme", "diagrams", "openapi", "comments"]
        planned = [n for n in canonical_order if n in self.sub_agents]
        for name in self.sub_agents:
            if name not in planned:
                planned.append(name)

        # 2. Build placeholders from diagram_specs
        specs = state.get("diagram_specs") or []
        placeholders: List[DiagramPlaceholder] = []
        if specs and "readme" in planned and "diagrams" in planned:
            placeholders = build_placeholders(specs)

        logger.info(
            "DocSynthesizer: planned agents = %s  |  diagram placeholders = %d",
            planned,
            len(placeholders),
        )
        return {
            "planned_agents": planned,
            "completed_agents": [],
            "diagram_placeholders": placeholders,
        }

    # ---- Parallel execution ----

    async def _execute_all_parallel_node(
        self, state: DocSynthesizerState
    ) -> Dict[str, Any]:
        """Fan-out: launch every planned sub-agent concurrently."""
        planned = list(state.get("planned_agents") or [])
        if not planned:
            return {"error": "No agents planned"}

        logger.info(
            "DocSynthesizer: launching %d agents in parallel: %s",
            len(planned),
            planned,
        )

        coros = []
        agent_names: List[str] = []
        for name in planned:
            agent = self.sub_agents.get(name)
            if agent is None:
                logger.warning(
                    "DocSynthesizer: agent '%s' not registered, skipping", name
                )
                continue
            agent_names.append(name)
            coros.append(self._run_single_agent(name, agent, state))

        raw_results = await asyncio.gather(*coros, return_exceptions=True)

        sub_agent_results: Dict[str, Any] = {}
        documentation_sections: Dict[str, str] = {}
        completed: List[str] = []
        generated_diagrams: Dict[str, str] = {}

        for name, raw in zip(agent_names, raw_results):
            if isinstance(raw, BaseException):
                logger.error("Sub-agent '%s' raised: %s", name, raw)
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
        """Execute one sub-agent and return its result dict."""
        logger.info("DocSynthesizer: starting sub-agent '%s'", name)

        kwargs: Dict[str, Any] = {
            "repository_id": state.get("repository_id", ""),
            "task_id": state.get("task_id", ""),
        }

        # README receives diagram placeholders so it embeds correct image refs
        if name == "readme":
            kwargs["diagram_placeholders"] = state.get("diagram_placeholders", [])

        # Diagrams agent receives the specs so it knows what to generate
        if name == "diagrams":
            kwargs["diagram_specs"] = state.get("diagram_specs", [])
            kwargs["diagram_placeholders"] = state.get("diagram_placeholders", [])

        if state.get("repository_context"):
            kwargs["repository_context"] = state["repository_context"]

        content = await agent.generate(**kwargs)
        result: Dict[str, Any] = {"content": content}

        # Diagrams agent may report actual file paths for binding
        if name == "diagrams" and hasattr(agent, "get_generated_paths"):
            result["diagrams"] = agent.get_generated_paths()

        return result

    # ---- Diagram binding ----

    async def _bind_diagrams_node(
        self, state: DocSynthesizerState
    ) -> Dict[str, Any]:
        """Resolve diagram placeholders in the README with actual paths.

        After parallel execution the Diagrams agent may have produced
        files at paths different from the placeholder conventions.
        This node patches every placeholder path in the README to point
        to the real generated file.

        If no diagrams were generated the placeholders stay as-is (they
        still reference the conventional paths the diagrams will live at
        once committed to the repo).
        """
        sections = dict(state.get("documentation_sections") or {})
        readme = sections.get("readme", "")
        generated = state.get("generated_diagrams") or {}
        placeholders = state.get("diagram_placeholders") or []

        if not readme or not generated or not placeholders:
            return {}

        logger.info(
            "DocSynthesizer: binding %d diagram paths into README",
            len(generated),
        )

        for ph in placeholders:
            actual_path = generated.get(ph["key"])
            if actual_path and actual_path != ph["path"]:
                readme = readme.replace(ph["path"], actual_path)

        sections["readme"] = readme
        return {"documentation_sections": sections}

    # ---- Final assembly ----

    async def _assemble_node(self, state: DocSynthesizerState) -> Dict[str, Any]:
        """Combine all sub-agent outputs into the final documentation bundle."""
        logger.info("DocSynthesizer: assembling final documentation")

        sections = state.get("documentation_sections") or {}
        results = state.get("sub_agent_results") or {}

        canonical = ["readme", "diagrams", "openapi", "comments"]
        ordered_keys = [k for k in canonical if k in sections]
        for k in sections:
            if k not in ordered_keys:
                ordered_keys.append(k)

        parts = [sections[k] for k in ordered_keys if sections.get(k)]
        final = "\n\n".join(parts)

        meta = dict(state.get("metadata") or {})
        meta["agents_succeeded"] = [
            n for n, r in results.items() if r.get("status") == "success"
        ]
        meta["agents_failed"] = [
            n for n, r in results.items() if r.get("status") == "failed"
        ]
        meta["diagram_specs_count"] = len(state.get("diagram_specs") or [])
        meta["diagram_placeholders_count"] = len(
            state.get("diagram_placeholders") or []
        )

        return {"final_documentation": final, "metadata": meta}

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def generate(
        self,
        repository_id: str,
        task_id: str,
        task_description: str = "Generate documentation",
        repository_context: Optional[Dict[str, Any]] = None,
        diagram_specs: Optional[List[DiagramSpec]] = None,
        **kwargs: Any,
    ) -> str:
        """Run the DocSynthesizer and return final documentation string.

        Parameters
        ----------
        diagram_specs:
            Optional list of ``DiagramSpec`` dicts.  When provided the
            LLM diagram-analysis step is skipped and these specs are used
            directly.  Each spec can have ``diagram_type``, ``label``,
            and ``description``.  Example::

                [
                    {"diagram_type": "sequence", "label": "Auth Flow",
                     "description": "Login -> JWT generation -> refresh"},
                    {"diagram_type": "sequence", "label": "Payment Flow",
                     "description": "Cart -> Checkout -> Stripe webhook"},
                    {"diagram_type": "class", "label": "Domain Models"},
                    {"diagram_type": "architecture", "label": "System Overview"},
                ]
        """
        result: AgentResult = await self.execute(
            repository_id=repository_id,
            task_id=task_id,
            repository_context=repository_context,
            diagram_specs=diagram_specs,
        )
        return result.content
