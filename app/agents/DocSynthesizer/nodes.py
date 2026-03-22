"""
Node functions for DocSynthesizerAgent workflow.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Dict, List, Union

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Send

from .state import AgentLaneState, DiagramPlaceholder, DiagramSpec, DocSynthesizerState

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    """Convert a human label into a filesystem-safe slug."""
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "diagram"

def _should_run_agent(name: str, repo_ctx: Dict[str, Any]) -> bool:
    """Return True if ``name`` should run for this repository.

    Add new rules here when new agents or repo types are introduced.
    """
    if name == "api":
        # Skip API docs for repos that don't expose an API.
        # Default to True when unknown.
        return repo_ctx.get("has_api", True)
    return True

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

Given the repository information below, decide which diagrams would be most
valuable for the documentation.

PRINCIPLES — apply these to every diagram type:

Architecture diagram:
  One diagram covering the whole system is usually sufficient.
  Only add a second if the repo clearly contains separate top-level components
  with distinct deployment boundaries (e.g. a backend service + a frontend app
  + a background worker that are different codebases or processes).

Class diagram:
  One diagram per major module or feature domain when the repo has clearly
  distinct class hierarchies in different areas (e.g. auth classes vs. billing
  classes). Use a single whole-repo diagram for small or uniform codebases.
  The description must name which module or domain to cover.

Sequence diagram:
  One diagram per distinct feature domain or user-facing flow.
  Use the feature domains (clusters) and modules listed below to decide how
  many flows exist. If there are 3 or more clearly distinct domains, create one
  sequence diagram per domain. If the repo has 1-2 domains, one diagram is fine.
  NEVER create a single "whole repository" sequence diagram — always scope each
  one to a specific domain or use-case.
  The description must specify exactly which domain, module, or entry point the
  diagram should trace.

Repository:
- Name: {repo_name}
- Language: {language}
- Description: {description}
- Tech stack: {tech_stack}

Feature domains (clusters from knowledge graph):
{clusters_info}

Module structure:
{modules_info}

Return **only** a JSON array of diagram specs.  Each element has:
  {{ "diagram_type": "<type>", "label": "<short title>", "description": "<scope and what to cover>" }}

Allowed diagram_type values: architecture, sequence, class.

You may return multiple diagrams of the same type whenever distinct domains
or use-cases warrant it.

Respond with the raw JSON array only — no markdown fences, no commentary.
"""


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------

async def analyse_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """Analyse repo and decide which diagrams are needed.

    If the caller already supplied ``diagram_specs`` they are kept
    as-is.  Otherwise the LLM decides. Extracts knowledge graph elements
    to allow intelligent diagram domain-splitting.
    """
    llm = config.get("configurable", {}).get("llm")
    logger.info("DocSynthesizer: analysing requirements")
    existing_specs = state.get("diagram_specs") or []
    if existing_specs:
        logger.info("DocSynthesizer: using %d user-supplied diagram specs", len(existing_specs))
        return {"intermediate_results": [{"step": "requirements_analysis", "source": "user_config"}]}

    # Fetch KG context: repo overview + feature-domain clusters + module hierarchy
    clusters_text = "(not available)"
    modules_text = "(not available)"
    repo_id = state.get("repository_id", "")
    # KG baseline — filled in from the graph when caller omits repository_context
    kg_repo_ctx: Dict[str, Any] = {}
    if repo_id:
        try:
            from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
            from app.infrastructure.knowledge_graph import queries as kg_queries

            # Neo4jKG expects the path without the "repo://" scheme prefix.
            kg = Neo4jKG(repo_id.removeprefix("repo://"))

            # Basic repo metadata (name, languages, external deps)
            overview_rows = await kg.execute_query(
                kg_queries.repository_overview(), {"repo_id": repo_id}
            )
            if overview_rows:
                ov = overview_rows[0]
                languages = [l for l in (ov.get("languages") or []) if l]
                kg_repo_ctx = {
                    "name": ov.get("name") or repo_id.rsplit("/", 1)[-1],
                    "language": languages[0] if languages else "unknown",
                    "tech_stack": list(ov.get("deps") or []),
                }

            cluster_rows = await kg.execute_query(
                kg_queries.cluster_summaries(), {"repo_id": repo_id}
            )
            module_rows = await kg.execute_query(
                kg_queries.module_hierarchy(), {"repo_id": repo_id}
            )

            if cluster_rows:
                clusters_text = "\n".join(
                    f"  - {row.get('feature_domain') or row.get('cluster_name', '?')}: "
                    f"{row.get('purpose') or ''}"
                    for row in cluster_rows
                )

            if module_rows:
                lines = []
                for row in module_rows:
                    mod = row.get("module", "?")
                    subs = row.get("submodules") or []
                    if subs:
                        lines.append(f"  - {mod} (submodules: {', '.join(subs)})")
                    else:
                        lines.append(f"  - {mod}")
                modules_text = "\n".join(lines)

        except Exception as exc:
            logger.warning("DocSynthesizer: failed to fetch KG context for analysis: %s", exc)

    # Merge: KG data is the baseline; caller-supplied context wins on every key.
    repo_ctx = {**kg_repo_ctx, **(state.get("repository_context") or {})}
    prompt = _ANALYSE_DIAGRAMS_PROMPT.format(
        repo_name=repo_ctx.get("full_name", repo_ctx.get("name", "unknown")),
        language=repo_ctx.get("language", "unknown"),
        description=repo_ctx.get("description", "N/A"),
        tech_stack=", ".join(repo_ctx.get("tech_stack", [])) or "N/A",
        clusters_info=clusters_text,
        modules_info=modules_text,
    )
    messages = [
        SystemMessage(content="You are a documentation planning assistant."),
        HumanMessage(content=prompt),
    ]
    response = await llm.ainvoke(messages)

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


async def plan_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """Select which sub-agents will run and build diagram placeholders.

    Agents are filtered based on repo context (e.g. no API agent for
    frontend repos).  Extend ``_should_run_agent`` to add new rules.
    """
    cfg = config.get("configurable", {})
    sub_agents: Dict[str, Any] = cfg.get("sub_agents", {})
    canonical_order: List[str] = cfg.get("canonical_order", [])
    repo_ctx = state.get("repository_context", {})

    # Pick agents in canonical order, skip unregistered or filtered-out ones
    planned: List[str] = []
    for name in canonical_order:
        if name not in sub_agents:
            continue
        if not _should_run_agent(name, repo_ctx):
            continue
        planned.append(name)

    # Append any extra registered agents not in the canonical list
    for name in sub_agents:
        if name not in planned and _should_run_agent(name, repo_ctx):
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


def fan_out_agents(
    state: DocSynthesizerState,
) -> Union[List[Send], str]:
    """Routing function: fork one lane per planned agent via Send.

    Returns a list of Send objects (one per planned agent) so LangGraph
    runs them concurrently and merges their results via state reducers.
    Falls back to ``"bind_diagrams"`` when no agents were planned so the
    remainder of the workflow still runs.
    """
    planned = list(state.get("planned_agents") or [])
    if not planned:
        logger.warning("DocSynthesizer: no agents planned — skipping execution")
        return "bind_diagrams"

    logger.info("DocSynthesizer: fanning out to %d agent(s): %s", len(planned), planned)
    return [
        Send(
            "agent_lane",
            AgentLaneState(
                agent_name=name,
                repository_id=state.get("repository_id", ""),
                task_id=state.get("task_id", ""),
                task_type=state.get("task_type", "initialize"),
                agent_configs=state.get("agent_configs") or {},
                existing_docs=state.get("existing_docs") or {},
                file_changes=state.get("file_changes") or [],
                diagram_specs=state.get("diagram_specs") or [],
            ),
        )
        for name in planned
    ]


async def agent_lane_node(
    state: AgentLaneState, config: RunnableConfig
) -> Dict[str, Any]:
    """Execute a single sub-agent and return a partial state update.

    Results are merged into DocSynthesizerState by the reducers defined
    on ``completed_agents``, ``sub_agent_results``, ``documentation_sections``,
    and ``generated_diagrams``.
    """
    cfg = config.get("configurable", {})
    sub_agents: Dict[str, Any] = cfg.get("sub_agents", {})
    run_single_agent = cfg.get("run_single_agent")

    name: str = state.get("agent_name", "")
    logger.info("DocSynthesizer: agent_lane starting '%s'", name)

    agent = sub_agents.get(name)
    if agent is None:
        logger.warning("DocSynthesizer: agent '%s' not registered, skipping", name)
        return {
            "completed_agents": [name],
            "sub_agent_results": {name: {"status": "failed", "error": "agent not registered"}},
        }

    try:
        raw = await run_single_agent(name, agent, state)
        updates: Dict[str, Any] = {
            "completed_agents": [name],
            "sub_agent_results": {name: {"status": "success", **raw}},
        }
        if raw.get("content"):
            updates["documentation_sections"] = {name: raw["content"]}
        if raw.get("diagrams"):
            updates["generated_diagrams"] = raw["diagrams"]
        return updates
    except Exception as exc:
        logger.error("DocSynthesizer: agent_lane '%s' raised: %s", name, exc, exc_info=exc)
        return {
            "completed_agents": [name],
            "sub_agent_results": {name: {"status": "failed", "error": str(exc)}},
        }


async def bind_diagrams_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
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


async def assemble_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """Combine all sub-agent outputs into the final documentation bundle."""
    canonical_order: List[str] = config.get("configurable", {}).get("canonical_order", [])
    logger.info("DocSynthesizer: assembling final documentation")
    sections = state.get("documentation_sections") or {}
    results = state.get("sub_agent_results") or {}

    ordered_keys = [k for k in canonical_order if k in sections]
    for k in sections:
        if k not in ordered_keys:
            ordered_keys.append(k)

    # Exclude diagrams JSON from final_documentation assembly.
    # Diagrams appear in README via markdown image refs, never as raw JSON.
    # Comments are patch artifacts, not documentation text.
    # API specs are separate standalone documents (e.g. openapi_json), not README text.
    excluded_sections = {"diagrams", "comments", "api"}

    valid_sections = []
    for k in ordered_keys:
        if k in excluded_sections:
            continue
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
    meta["documentation_sections"] = sections
    meta["generated_diagrams"] = state.get("generated_diagrams") or {}
    meta["sub_agent_results"] = results

    return {"final_documentation": final, "metadata": meta}
