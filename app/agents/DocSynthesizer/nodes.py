"""
Node functions for DocSynthesizerAgent workflow.
"""

from __future__ import annotations

import json
import logging
import os
import re
import asyncio
from typing import Any, Dict, List, Union, Optional

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.types import Send

from .context_utils import (
    extract_rows as _extract_rows,
    find_context_chunk as _find_context_chunk,
    merge_entry_point_details as _merge_entry_point_details,
)
from .state import AgentLaneState, DiagramPlaceholder, DiagramSpec, DocSynthesizerState
from .kg_optimization_utils import extract_node_metadata, has_sufficient_file_metadata
from app.agents.DocSynthesizer import memory_manager
from .graph_tools import fetch_cross_repo_topology
from app.agents.DocSynthesizer import langmem_manager
from .user_prompt_handler import process_user_prompt

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    """Convert text to a URL-safe slug."""
    import re
    slug = text.lower().strip()
    slug = re.sub(r"[^\w\s-]", "", slug)
    slug = re.sub(r"[-\s]+", "_", slug)
    return slug or "diagram"


def translate_diagram_specs_to_uml_config(specs: List[DiagramSpec]) -> Dict[str, Any]:
    """Convert DocSynthesizer DiagramSpec list to UMLDiagramAgent DiagramsConfig.

    DocSynthesizer DiagramSpec uses ``diagram_type / label / description``.
    UMLDiagramAgent DiagramsConfig is ``{"diagrams": {key: spec}}`` where
    each spec uses ``type / title / description / scope / ...``.

    Key generation mirrors ``build_placeholders`` so diagram binding works:
    the same slug that appears in the README placeholder resolves to the
    same key in the generated ``diagram_files`` mapping.
    
    This is a standalone function so it can be called from both plan_node
    and _invoke_diagrams without needing a class instance.
    """
    diagrams: Dict[str, Any] = {}
    seen: Dict[str, int] = {}

    for spec in specs:
        dtype = (spec.get("diagram_type") or "architecture").lower()
        label = spec.get("label") or "Diagram"
        description = spec.get("description") or ""

        # Match build_placeholders key logic exactly
        base_key = f"{dtype}_{_slugify(label)}"
        count = seen.get(base_key, 0)
        key = base_key if count == 0 else f"{base_key}_{count + 1}"
        seen[base_key] = count + 1

        # For sequence diagrams the description IS the scope (the domain/flow).
        # For class/arch, use it as scope too; fall back to "whole repository".
        scope = description if description else "whole repository"

        diagrams[key] = {
            "type": dtype,        # DiagramType(str, Enum) accepts plain strings
            "title": label,
            "description": description,
            "scope": scope,
            "include_in_readme": dtype == "architecture",
            "include_legend": True,
        }

    return {"diagrams": diagrams}


def _slugify(text: str) -> str:
    """Convert a human label into a filesystem-safe slug."""
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return slug or "diagram"

def _should_run_agent(name: str, repo_ctx: Dict[str, Any], state: Optional[DocSynthesizerState] = None) -> bool:
    """Return True if ``name`` should run for this repository.

    Add new rules here when new agents or repo types are introduced.
    """
    if name == "comments":
        # Comments are a change-tracking feature: only run on update tasks
        # where there are actual changed nodes to comment on.
        state = state or {}
        task_type = state.get("task_type", "initialize")
        if task_type != "update":
            return False
        # Even on update, only run if there are changed nodes
        added = state.get("added_nodes") or []
        modified = state.get("modified_nodes") or []
        return bool(added or modified)
    if name == "api":
        # If has_api is explicitly False, always skip
        if repo_ctx.get("has_api") is False:
            return False

        # If it is an update task and we have state, check for ENDPOINT node changes
        if state is not None and state.get("task_type") == "update":
            added = state.get("added_nodes") or []
            modified = state.get("modified_nodes") or []
            deleted = state.get("deleted_nodes") or []
            for node in added:
                if isinstance(node, dict) and any("ENDPOINT" in str(k) or "ENDPOINT" in str(v) for k, v in node.items()):
                    return True
                elif "ENDPOINT" in str(node):
                    return True
            for node in modified + deleted:
                if isinstance(node, dict) and node.get("kind") == "ENDPOINT":
                    return True
            return False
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

        path = f"{docs_dir}/{key}.mmd"
        label = spec.get("label", key)
        placeholders.append({"key": key, "markdown": f"![{label}]({path})", "path": path})

    return placeholders


def build_markdown_references(markdown_outputs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Build markdown references from markdown_outputs config.

    Each reference includes file path, title, and a brief description
    to help the LLM understand what content will be in each file.
    The description comes from the LLM's rationale field if available.
    """
    references = []
    for output in markdown_outputs:
        if not isinstance(output, dict):
            continue
        file_path = output.get("path") or output.get("file_path", "")
        if not file_path or not file_path.strip():
            continue
        title = output.get("title", "")
        # Use description from LLM's rationale if available, otherwise use title
        description = output.get("description") or title or f"Documentation file: {file_path}"
        sections = output.get("sections", [])
        references.append({
            "file_path": file_path,
            "title": title,
            "description": description,
            "sections": sections
        })
    return references


def _build_repository_context_from_overview(
    existing: Dict[str, Any],
    overview: Dict[str, Any],
    repo_id: str,
) -> Dict[str, Any]:
    ctx = dict(existing or {})
    languages = [lang for lang in (overview.get("languages") or []) if lang]
    deps = [dep for dep in (overview.get("deps") or []) if dep]

    if overview.get("name") and not ctx.get("name"):
        ctx["name"] = overview.get("name")
    if repo_id and not ctx.get("name"):
        ctx["name"] = repo_id.rsplit("/", 1)[-1]

    if languages and not ctx.get("language"):
        ctx["language"] = languages[0]
    if languages and not ctx.get("main_languages"):
        ctx["main_languages"] = languages

    if deps and not ctx.get("tech_stack"):
        ctx["tech_stack"] = deps

    if overview.get("entry_points") and not ctx.get("entry_points"):
        ctx["entry_points"] = list(overview.get("entry_points") or [])

    if overview.get("files") and not ctx.get("files"):
        ctx["files"] = list(overview.get("files") or [])

    return ctx


async def ingest_user_feedback(state: DocSynthesizerState, store: Any) -> None:
    """
    Parse pr_feedback and user_feedback from the state, and write them to either
    user_preferences or repository-level memories via memory_manager.
    """
    repository_id = state.get("repository_id")
    user_id = state.get("user_id")
    if not repository_id:
        return

    # Ingest user_feedback (usually style/formatting/tonal preferences) -> user_preferences
    user_feedbacks = state.get("user_feedback") or []
    user_pref_entries = []
    repo_negative_entries = {}  # mapping from agent_name -> list of entries

    for item in user_feedbacks:
        if not item:
            continue
        # Standardise to dict or parse from dict
        if isinstance(item, str):
            # Parse simple string preference
            user_pref_entries.append({
                "type": "preference",
                "category": "style",
                "value": item,
            })
        elif isinstance(item, dict):
            val = item.get("value") or item.get("feedback") or item.get("comment") or item.get("text")
            if not val:
                continue
            cat = item.get("category") or "style"
            user_pref_entries.append({
                "type": "preference",
                "category": cat,
                "value": val,
            })

    # Ingest pr_feedback (usually PR review comments identifying issues/failures) -> repository-level memories as negative examples
    pr_feedbacks = state.get("pr_feedback") or []
    for item in pr_feedbacks:
        if not item:
            continue
        text = ""
        agent_target = "readme"  # default target
        
        if isinstance(item, str):
            text = item
            # Try to guess the agent from keywords in the feedback
            text_lower = text.lower()
            if "comment" in text_lower or "docstring" in text_lower:
                agent_target = "comment"
            elif "uml" in text_lower or "diagram" in text_lower or "plantuml" in text_lower or "mermaid" in text_lower:
                agent_target = "uml"
            elif "api" in text_lower or "endpoint" in text_lower or "swagger" in text_lower or "openapi" in text_lower:
                agent_target = "api"
            elif "changelog" in text_lower or "change log" in text_lower:
                agent_target = "changelog"
        elif isinstance(item, dict):
            text = item.get("feedback") or item.get("comment") or item.get("text") or ""
            target = item.get("agent") or item.get("agent_name")
            if target:
                agent_target = target.lower().replace("_agent", "").replace("comments", "comment")
            else:
                # Guess from text
                text_lower = text.lower()
                if "comment" in text_lower or "docstring" in text_lower:
                    agent_target = "comment"
                elif "uml" in text_lower or "diagram" in text_lower or "plantuml" in text_lower or "mermaid" in text_lower:
                    agent_target = "uml"
                elif "api" in text_lower or "endpoint" in text_lower or "swagger" in text_lower or "openapi" in text_lower:
                    agent_target = "api"
                elif "changelog" in text_lower or "change log" in text_lower:
                    agent_target = "changelog"

        if not text:
            continue

        # Form a negative entry according to the agent's schema
        entry = {}
        if agent_target == "comment":
            entry = {
                "type": "failure_pattern",
                "kind": "FUNCTION",
                "language": "python",
                "failure_reason": text,
                "bad_comment": "",
                "purpose": "PR review feedback correction",
            }
        elif agent_target == "uml":
            entry = {
                "type": "render_fix",
                "diagram_type": "architecture",
                "error": text,
                "fix_applied": "Manual correction based on PR review",
            }
        elif agent_target == "api":
            entry = {
                "type": "reflection_fix",
                "endpoint_pattern": "general",
                "issue_type": "PR feedback",
                "fix_applied": text,
            }
        elif agent_target == "changelog":
            entry = {
                "type": "false_positive",
                "commit_pattern": "general",
                "reason_not_worth_logging": text,
            }
        else:  # readme
            entry = {
                "type": "bad_section",
                "section": "general",
                "failure_reason": text,
                "bad_content_preview": "",
            }

        repo_negative_entries.setdefault(agent_target, []).append(entry)

    # Write to user preferences if we have user_id
    if user_pref_entries and user_id:
        try:
            await memory_manager.write_memories_hierarchical(
                store=store,
                agent_name="general",
                repository_id=repository_id,
                entries=user_pref_entries,
                scope="user",
                user_id=user_id,
            )
            logger.info("ingest_user_feedback: stored %d user preference entries", len(user_pref_entries))
        except Exception as e:
            logger.warning("ingest_user_feedback user_prefs error: %s", e)

    # Write to repository-level negative memory entries
    for agent, entries in repo_negative_entries.items():
        try:
            await memory_manager.write_memories_hierarchical(
                store=store,
                agent_name=agent,
                repository_id=repository_id,
                entries=entries,
                scope="repo",
            )
            logger.info("ingest_user_feedback: stored %d repository level negative memories for agent %s", len(entries), agent)
        except Exception as e:
            logger.warning("ingest_user_feedback repo memories error for %s: %s", agent, e)


async def log_qa_failure_memory(
    agent_name: str,
    feedback: Dict[str, Any],
    state: DocSynthesizerState,
    store: Any,
) -> None:
    """
    Log QA validation failure critique pattern to repository-level and global scopes.
    """
    repository_id = state.get("repository_id")
    if not repository_id:
        return

    # Extract all issues / critiques to form a failure reason string
    issues = feedback.get("issues") or []
    if isinstance(issues, str):
        issues = [issues]
    
    critique = feedback.get("critique") or feedback.get("message") or ""
    
    reasons = []
    if critique:
        reasons.append(str(critique))
    for iss in issues:
        if str(iss) not in reasons:
            reasons.append(str(iss))
            
    failure_text = "; ".join(reasons) if reasons else "QA validation failed"

    # Map the failed agent to its corresponding memory schema and entry type
    entry = {}
    name_mapping = {
        "readme": "readme",
        "api": "api",
        "diagrams": "uml",
        "comments": "comment",
        "comment": "comment",
        "comment_agent": "comment",
    }
    name = name_mapping.get(agent_name, "readme")
    if name == "comment":
        entry = {
            "type": "failure_pattern",
            "kind": "FUNCTION",
            "language": "python",
            "failure_reason": failure_text,
            "bad_comment": "",
            "purpose": "QA verifier failure correction",
        }
    elif name == "uml":
        entry = {
            "type": "render_fix",
            "diagram_type": "architecture",
            "error": failure_text,
            "fix_applied": "QA correction",
        }
    elif name == "api":
        entry = {
            "type": "reflection_fix",
            "endpoint_pattern": "general",
            "issue_type": "QA failure",
            "fix_applied": failure_text,
        }
    # elif name == "changelog":  # Invoked from the Orchestrator (not here)
    #     entry = {
    #         "type": "false_positive",
    #         "commit_pattern": "general",
    #         "reason_not_worth_logging": failure_text,
    #     }
    else:  # readme
        entry = {
            "type": "bad_section",
            "section": "general",
            "failure_reason": failure_text,
            "bad_content_preview": "",
        }

    # Write to repository scope
    try:
        await memory_manager.write_memories_hierarchical(
            store=store,
            agent_name=name,
            repository_id=repository_id,
            entries=[entry],
            scope="repo",
        )
        logger.info("log_qa_failure_memory: saved repo memory failure entry for agent %s", name)
    except Exception as e:
        logger.warning("log_qa_failure_memory repo scope error: %s", e)

    # Write to global scope if it passes signal gates
    try:
        await memory_manager.write_memories_hierarchical(
            store=store,
            agent_name=name,
            repository_id=repository_id,
            entries=[entry],
            scope="global",
        )
        logger.info("log_qa_failure_memory: saved global memory failure entry for agent %s", name)
    except Exception as e:
        logger.warning("log_qa_failure_memory global scope error: %s", e)

    # Also record as episodic memory via LangMem for future consolidation into ProceduralRules
    project_id = state.get("project_id") or repository_id
    try:
        await langmem_manager.record_episodic_memory(
            store=store,
            project_id=project_id,
            repo_id=repository_id,
            content=f"[QA failure] Agent: {name}. Reason: {failure_text}",
            metadata={
                "agent": name,
                "source": "qa_verifier",
                "purpose": "QA verifier failure correction",
            },
        )
        logger.info("log_qa_failure_memory: episodic memory recorded for agent %s", name)
    except Exception as e:
        logger.warning("log_qa_failure_memory episodic record error: %s", e)



async def shared_retrieval_node(
    state: DocSynthesizerState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Fetch foundational KG context once and share it across all sub-agents."""
    repo_id = state.get("repository_id", "")
    if not repo_id:
        return {}

    cfg = config.get("configurable", {})
    store = cfg.get("store")
    if store is not None:
        await ingest_user_feedback(state, store)

    context_chunks: List[Dict[str, Any]] = list(state.get("retrieved_context") or [])
    repository_context: Dict[str, Any] = dict(state.get("repository_context") or {})
    batch_results: Dict[str, Any] = {}

    def _has_usable_context_chunk(*, source: str, query: str) -> bool:
        chunk = _find_context_chunk(context_chunks, source=source, query=query)
        if chunk is None:
            return False

        raw_data = chunk.get("data")
        if not isinstance(raw_data, str) or not raw_data.strip():
            return False

        try:
            parsed_data = json.loads(raw_data)
        except (TypeError, ValueError, json.JSONDecodeError):
            return False

        if isinstance(parsed_data, dict) and parsed_data.get("error"):
            return False

        return True

    need_overview = not _has_usable_context_chunk(
        source="get_repository_overview", query="get_repository_overview(repo_id)"
    )
    need_clusters = not _has_usable_context_chunk(
        source="get_cluster_summaries", query="get_cluster_summaries(repo_id)"
    )
    need_modules = not _has_usable_context_chunk(
        source="relational", query="batch:module_hierarchy"
    )
    need_dependencies = not _has_usable_context_chunk(
        source="repository_dependencies", query="repository_dependencies(repo_id)"
    )

    added_nodes = state.get("added_nodes") or []
    modified_nodes = state.get("modified_nodes") or []
    
    added_uris = set()
    for n in added_nodes:
        if isinstance(n, dict):
            if n.get("uri"):
                added_uris.add(n["uri"])
        elif hasattr(n, "uri") and n.uri:
            added_uris.add(n.uri)
        else:
            added_uris.add(n)

    modified_uris = set()
    for n in modified_nodes:
        if isinstance(n, dict):
            if n.get("uri"):
                modified_uris.add(n["uri"])
        elif hasattr(n, "uri") and n.uri:
            modified_uris.add(n.uri)
        else:
            modified_uris.add(n)

    uris_to_fetch = list(added_uris | modified_uris)
    is_update = state.get("task_type") == "update"
    need_changed_nodes = bool(uris_to_fetch) and is_update

    if not any([need_overview, need_clusters, need_modules, need_dependencies, need_changed_nodes]):
        return {}

    try:
        from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
        from app.infrastructure.knowledge_graph import queries as kg_queries

        # Wrap Neo4jKG initialization in asyncio.to_thread with timeout
        def _init_kg():
            return Neo4jKG(repo_id)
        
        try:
            kg = await asyncio.wait_for(asyncio.to_thread(_init_kg), timeout=15.0)
        except Exception as exc:
            logger.warning("DocSynthesizer: Failed to initialize Neo4j KG for %s: %s", repo_id, exc)
            return {}

        # 1. Define independent retrieval tasks
        retrieval_tasks = {}
        if need_overview:
            retrieval_tasks["overview"] = kg.execute_query(kg_queries.repository_overview(), {"repo_id": repo_id})
            retrieval_tasks["core"] = kg.execute_query(kg_queries.core_components(), {"repo_id": repo_id})
            retrieval_tasks["entry"] = kg.execute_query(kg_queries.entry_points(), {"repo_id": repo_id})
            retrieval_tasks["details"] = kg.execute_query(kg_queries.entry_points_and_snippets(), {"repo_id": repo_id})
            # Fetch node counts for heuristic-based documentation sizing
            retrieval_tasks["node_counts"] = kg.execute_query(kg_queries.repository_node_counts(), {"repo_id": repo_id})

        if need_clusters:
            retrieval_tasks["clusters"] = kg.execute_query(kg_queries.cluster_summaries(), {"repo_id": repo_id})

        if need_modules:
            retrieval_tasks["modules"] = kg.execute_query(kg_queries.module_hierarchy(), {"repo_id": repo_id})

        if need_dependencies:
            retrieval_tasks["dependencies"] = kg.execute_query(kg_queries.repository_dependencies(), {"repo_id": repo_id})

        if need_changed_nodes:
            retrieval_tasks["changed_nodes"] = kg.get_nodes_details(uris_to_fetch)

        # 2. Execute all tasks concurrently
        task_keys = []
        task_values = []
        batch_results.clear()
        
        for key, task in retrieval_tasks.items():
            if asyncio.iscoroutine(task) or asyncio.isfuture(task):
                task_keys.append(key)
                task_values.append(task)
            else:
                batch_results[key] = task
                
        if task_values:
            results_list = await asyncio.gather(*task_values, return_exceptions=True)
            for key, res in zip(task_keys, results_list):
                if isinstance(res, Exception):
                    logger.warning("DocSynthesizer: query '%s' failed during batch retrieval: %s", key, res)
                    batch_results[key] = None
                else:
                    batch_results[key] = res

        # 3. Process overview results
        if need_overview:
            overview_rows = batch_results.get("overview")
            if overview_rows:
                overview = dict(overview_rows[0])
                core_rows = batch_results.get("core") or []
                entry_rows = batch_results.get("entry") or []
                detail_rows = batch_results.get("details") or []

                entry_points = entry_rows[0].get("entry_points", []) if entry_rows else []
                merged_paths, merged_details = _merge_entry_point_details(entry_points, detail_rows)

                overview["core_components"] = core_rows
                overview["entry_points"] = merged_paths
                overview["entry_point_details"] = merged_details
                overview["files_omitted_count"] = max(
                    0,
                    int(overview.get("file_count") or 0) - len(overview.get("files") or []),
                )

                # Process node counts for heuristic-based documentation sizing
                node_counts_rows = batch_results.get("node_counts")
                node_counts_by_kind = {}
                total_nodes = 0
                code_nodes = 0  # CLASS + FUNCTION + INTERFACE
                
                if node_counts_rows:
                    # Get total from first row (all rows have same total_count)
                    total_nodes = node_counts_rows[0].get("total_count", 0)
                    for row in node_counts_rows:
                        kind = row.get("kind")
                        count = row.get("count", 0)
                        if kind:
                            node_counts_by_kind[kind] = count
                            if kind in ["CLASS", "FUNCTION", "INTERFACE"]:
                                code_nodes += count
                
                # Add node counts to overview and repository context
                overview["node_counts"] = node_counts_by_kind
                overview["total_nodes"] = total_nodes
                overview["code_nodes"] = code_nodes

                repository_context = _build_repository_context_from_overview(
                    repository_context,
                    overview,
                    repo_id,
                )
                
                # Explicitly propagate node counts to repository_context
                repository_context["node_counts"] = node_counts_by_kind
                repository_context["total_nodes"] = total_nodes
                repository_context["code_nodes"] = code_nodes

                context_chunks.append(
                    {
                        "name": "repository overview",
                        "source": "get_repository_overview",
                        "query": "get_repository_overview(repo_id)",
                        "data": json.dumps(overview, default=str),
                        "relevant_sections": ["title_description", "architecture", "project_structure"],
                    }
                )

        # 4. Process cluster results (with fallback)
        if need_clusters:
            cluster_rows = batch_results.get("clusters")
            if not cluster_rows:
                # Fallback remains sequential as it is an exceptional path
                cluster_rows = await kg.execute_query(
                    kg_queries.cluster_summaries_fallback(), {"repo_id": repo_id}
                )
            if cluster_rows:
                features = [
                    row.get("feature_domain") or row.get("purpose")
                    for row in cluster_rows
                    if isinstance(row, dict) and (row.get("feature_domain") or row.get("purpose"))
                ]
                if features and not repository_context.get("key_features"):
                    repository_context["key_features"] = features[:25]
                context_chunks.append(
                    {
                        "name": "repository clusters summaries",
                        "source": "get_cluster_summaries",
                        "query": "get_cluster_summaries(repo_id)",
                        "data": json.dumps(cluster_rows, default=str),
                        "relevant_sections": ["features", "architecture"],
                    }
                )

        # 5. Process module results
        if need_modules:
            module_rows = batch_results.get("modules")
            if module_rows:
                context_chunks.append(
                    {
                        "name": "module_hierarchy",
                        "source": "relational",
                        "query": "batch:module_hierarchy",
                        "data": json.dumps(module_rows, default=str),
                        "relevant_sections": ["architecture", "project_structure"],
                    }
                )

        if need_dependencies:
            dep_rows = batch_results.get("dependencies")
            if dep_rows:
                context_chunks.append(
                    {
                        "name": "repository dependencies files",
                        "source": "repository_dependencies",
                        "query": "repository_dependencies(repo_id)",
                        "data": json.dumps(dep_rows, default=str),
                        "relevant_sections": ["dependencies", "setup", "installation", "project_structure"],
                    }
                )

        added_nodes_data: List[Dict[str, Any]] = []
        after_modification_nodes: List[Dict[str, Any]] = []
        
        # 6. Process changed nodes
        if need_changed_nodes:
            changed_rows = batch_results.get("changed_nodes")
            if changed_rows:
                added_rows = []
                modified_rows = []
                for uri, r in changed_rows.items():
                    if uri in added_uris:
                        added_rows.append(r)
                    if uri in modified_uris:
                        modified_rows.append(r)

                if added_rows:
                    context_chunks.append(
                        {
                            "name": "added nodes",
                            "source": "relational",
                            "query": "batch:added_nodes",
                            "data": json.dumps(added_rows, default=str),
                            "relevant_sections": ["changed_code", "implementation"],
                        }
                    )
                    
                    added_nodes_data = added_rows
                if modified_rows:
                    context_chunks.append(
                        {
                            "name": "modified nodes",
                            "source": "relational",
                            "query": "batch:modified_nodes",
                            "data": json.dumps(modified_rows, default=str),
                            "relevant_sections": ["changed_code", "implementation"],
                        }
                    )
                    
                    after_modification_nodes = modified_rows
    except Exception as exc:
        logger.warning("DocSynthesizer: shared retrieval failed: %s", exc)

    try:
        from app.agents.DocSynthesizer.graph_tools import create_common_kg_tools
        kg_client = locals().get("kg")
        if kg_client:
            tools = create_common_kg_tools(kg_client=kg_client)
        else:
            tools = config.get("configurable", {}).get("tools", [])
            
        tool_map = {getattr(t, "name", ""): t for t in tools}
        topology = await fetch_cross_repo_topology(tool_map, repo_id)
    except Exception as exc:
        logger.warning("DocSynthesizer: fetch_cross_repo_topology failed: %s", exc)
        topology = {"outbound": [], "inbound": []}

    return {
        "repository_context": repository_context,
        "cross_repo_topology": topology,
        "retrieved_context": context_chunks,
        "retrieval_tasks": batch_results,
        "added_nodes_data": added_nodes_data,
        "after_modification_nodes": after_modification_nodes,
    }


async def process_user_prompt_node(
    state: DocSynthesizerState,
    config: RunnableConfig,
) -> Dict[str, Any]:
    """Process and classify user prompt with safety guardrails.
    
    This node:
    1. Extracts user_prompt from agent_configs
    2. Sanitizes it to prevent injection attacks
    3. Classifies it semantically by agent using LLM
    4. Stores scoped prompts in agent_configs for each sub-agent
    5. Logs any security warnings
    """
    agent_configs = dict(state.get("agent_configs") or {})
    raw_user_prompt = agent_configs.get("user_prompt", "")
    
    if not raw_user_prompt or not raw_user_prompt.strip():
        logger.info("No user prompt provided, skipping processing")
        return {}
    
    # Get LLM from config
    cfg = config.get("configurable", {})
    llm = cfg.get("llm")
    
    if not llm:
        logger.warning("No LLM available for user prompt classification, using keyword fallback")
    
    # Process with full guardrails
    try:
        scoped_prompts, warnings = await process_user_prompt(raw_user_prompt, llm)
        
        # Log warnings
        if warnings:
            logger.warning("User prompt processing warnings: %s", warnings)
            for warning in warnings:
                logger.warning("  - %s", warning)
        
        # Update agent_configs with scoped prompts
        # Remove the top-level user_prompt and add scoped versions
        if "user_prompt" in agent_configs:
            del agent_configs["user_prompt"]
        
        # Add scoped prompts to each agent's config
        for agent_name, scoped_prompt in scoped_prompts.items():
            if scoped_prompt.strip():  # Only add if non-empty
                # Map agent names to config keys
                config_key_map = {
                    "readme": "readme",
                    "uml": "diagrams",
                    "api": "api",
                    "comments": "comments",
                }
                config_key = config_key_map.get(agent_name, agent_name)
                
                if config_key not in agent_configs:
                    agent_configs[config_key] = {}
                
                agent_configs[config_key]["user_prompt"] = scoped_prompt
                logger.info(
                    "Assigned user prompt to %s agent (%d chars)",
                    agent_name,
                    len(scoped_prompt),
                )
        
        return {"agent_configs": agent_configs}
        
    except Exception as e:
        logger.error("Error processing user prompt: %s", e, exc_info=True)
        # On error, remove user_prompt entirely to prevent issues downstream
        if "user_prompt" in agent_configs:
            del agent_configs["user_prompt"]
        return {"agent_configs": agent_configs}


# ---------------------------------------------------------------------------
# Node functions
# ---------------------------------------------------------------------------
from .prompts import build_analyse_requirements_prompt, build_system_analyse_node_prompt

async def analyse_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """Analyse repo and decide which diagrams and markdown files are needed.

    Retrieves existing configured Diagrams specs from the database, utilizes
    added/modified/deleted nodes and files for context, and asks the LLM to plan.
    It then persists any newly planned artifacts back to the repository config.
    """
    llm = config.get("configurable", {}).get("llm")
    logger.info("DocSynthesizer: analysing requirements")
    repo_id = state.get("repository_id", "")
    
    # Retrieve from the database any existing configured Diagrams and Artifacts
    db_config = state.get("agent_configs")

    # Extract existing UMLs
    existing_diagrams_from_db = db_config.get("uml", [])
    if not isinstance(existing_diagrams_from_db, list):
        existing_diagrams_from_db = []
    
    existing_specs = existing_diagrams_from_db
    existing_specs_str = json.dumps(existing_specs, indent=2) if existing_specs else "None"

    # Extract existing Markdowns (from artifact_plan or readme config)
    existing_artifact_plan = db_config.get("artifact_plan", [])
    if not isinstance(existing_artifact_plan, list):
        existing_artifact_plan = []
        
    readme_cfg_db = db_config.get("readme", {})
    existing_markdown_from_readme = readme_cfg_db.get("custom_markdowns", [])
    
    existing_markdown_files_list = []
    for art in existing_artifact_plan:
        if isinstance(art, dict) and "file_path" in art:
            existing_markdown_files_list.append(art["file_path"])
        elif isinstance(art, str):
            existing_markdown_files_list.append(art)
            
    if isinstance(existing_markdown_from_readme, list):
        for md in existing_markdown_from_readme:
            if isinstance(md, dict) and "path" in md:
                existing_markdown_files_list.append(md["path"])
            elif isinstance(md, dict) and "file_path" in md:
                existing_markdown_files_list.append(md["file_path"])
                
    existing_markdown_files_list = list(set(existing_markdown_files_list))
    existing_markdown_files_str = json.dumps(existing_markdown_files_list, indent=2) if existing_markdown_files_list else "None"

    # Fetch KG context: repo overview + feature-domain clusters + module hierarchy
    clusters_text = "(not available)"
    modules_text = "(not available)"
    shared_chunks = list(state.get("retrieved_context") or [])

    overview_chunk = _find_context_chunk(
        shared_chunks,
        source="get_repository_overview",
        query="get_repository_overview(repo_id)",
    )
    cluster_chunk = _find_context_chunk(
        shared_chunks,
        source="get_cluster_summaries",
        query="get_cluster_summaries(repo_id)",
    )
    module_chunk = _find_context_chunk(
        shared_chunks,
        source="relational",
        query="batch:module_hierarchy",
    )

    overview_rows = _extract_rows(overview_chunk.get("data")) if overview_chunk else []
    cluster_rows = _extract_rows(cluster_chunk.get("data")) if cluster_chunk else []
    module_rows = _extract_rows(module_chunk.get("data")) if module_chunk else []

    # Build KG context from shared retrieval results (no fallback queries needed)
    kg_repo_ctx: Dict[str, Any] = {}
    if overview_rows:
        ov = overview_rows[0]
        languages = [lang for lang in (ov.get("languages") or []) if lang]
        kg_repo_ctx = {
            "name": ov.get("name") or repo_id.rsplit("/", 1)[-1],
            "language": languages[0] if languages else "unknown",
            "tech_stack": list(ov.get("deps") or []),
        }

    if cluster_rows:
        clusters_text = "\n".join(
            f"  - {row.get('feature_domain') or row.get('cluster_name', '?')}: "
            f"{row.get('purpose') or ''}"
            for row in cluster_rows
            if isinstance(row, dict)
        )

    if module_rows:
        lines = []
        for row in module_rows:
            if not isinstance(row, dict):
                continue
            mod = row.get("module", "?")
            subs = row.get("submodules") or []
            if subs:
                lines.append(f"  - {mod} (submodules: {', '.join(subs)})")
            else:
                lines.append(f"  - {mod}")
        if lines:
            modules_text = "\n".join(lines)

    # Format commit changes info
    def _format_nodes(nodes_list):
        """Format node objects (modified/deleted nodes with metadata)."""
        if not nodes_list:
            return "  (None)"
        lines = []
        for n in nodes_list[:50]:
            if isinstance(n, dict):
                name = n.get('name', 'Unknown')
                fpath = n.get('file_path', 'Unknown')
                kind = n.get('kind', 'UNKNOWN')
                summary = n.get('summary')
                purpose = summary.get('purpose', '') if isinstance(summary, dict) else ''
            else:
                name = getattr(n, 'name', 'Unknown')
                fpath = getattr(n, 'file_path', 'Unknown')
                kind = getattr(n, 'kind', 'UNKNOWN')
                summary = getattr(n, 'summary', None)
                purpose = getattr(summary, 'purpose', '') if summary else ''
                
            # If kind is an Enum, extract its string value
            kind_str = getattr(kind, "value", str(kind))
            
            line = f"  - [{kind_str}] {name} ({fpath})"
            if purpose:
                line += f"\n      Purpose: {purpose}"
            lines.append(line)
        return "\n".join(lines)
    
    def _format_added_nodes(nodes_list, fetched_data_chunks):
        """Format added nodes (which are URIs) by looking up fetched data."""
        if not nodes_list:
            return "  (None)"
        
        # Build a map of URI -> node data from fetched context chunks
        uri_to_node = {}
        for chunk in fetched_data_chunks:
            if chunk.get("source") == "relational" and chunk.get("query") == "batch:added_nodes":
                try:
                    data = chunk.get("data")
                    if isinstance(data, str):
                        data = json.loads(data)
                    if isinstance(data, list):
                        for node in data:
                            if isinstance(node, dict) and node.get("uri"):
                                uri_to_node[node["uri"]] = node
                except (json.JSONDecodeError, TypeError):
                    pass
        
        lines = []
        for item in nodes_list[:50]:
            # added_nodes can be URIs (strings) or dict objects
            if isinstance(item, str):
                uri = item
                node_data = uri_to_node.get(uri)
                if node_data:
                    name = node_data.get('name', 'Unknown')
                    fpath = node_data.get('file_path', 'Unknown')
                    kind = node_data.get('kind', 'UNKNOWN')
                    summary = node_data.get('summary')
                    purpose = summary.get('purpose', '') if isinstance(summary, dict) else ''
                    kind_str = getattr(kind, "value", str(kind)) if hasattr(kind, "value") else str(kind)
                    line = f"  - [{kind_str}] {name} ({fpath})"
                    if purpose:
                        line += f"\n      Purpose: {purpose}"
                    lines.append(line)
                else:
                    # Fallback: just show the URI
                    lines.append(f"  - {uri}")
            elif isinstance(item, dict):
                # If it's already a dict (from tests), format it directly
                name = item.get('name', 'Unknown')
                fpath = item.get('file_path', 'Unknown')
                kind = item.get('kind', 'UNKNOWN')
                summary = item.get('summary')
                purpose = summary.get('purpose', '') if isinstance(summary, dict) else ''
                kind_str = getattr(kind, "value", str(kind)) if hasattr(kind, "value") else str(kind)
                line = f"  - [{kind_str}] {name} ({fpath})"
                if purpose:
                    line += f"\n      Purpose: {purpose}"
                lines.append(line)
            else:
                # Unknown format
                lines.append(f"  - {str(item)}")
        
        return "\n".join(lines) if lines else "  (None)"

    def _format_files(files_list):
        if not files_list:
            return "  (None)"
        lines = []
        for f in files_list[:50]:
            if isinstance(f, dict):
                path = f.get('path', f.get('filename', 'Unknown'))
            else:
                path = getattr(f, 'path', getattr(f, 'filename', 'Unknown'))
            lines.append(f"  - {path}")
        return "\n".join(lines)

    # Use fetched node data for added_nodes formatting
    added_nodes_info = _format_added_nodes(state.get("added_nodes") or [], shared_chunks)
    modified_nodes_info = _format_nodes(state.get("modified_nodes") or [])
    deleted_nodes_info = _format_nodes(state.get("deleted_nodes") or [])
    files_info = _format_files(state.get("files") or [])
    task_type = state.get("task_type", "initialize")

    # Merge: KG data is the baseline; caller-supplied context wins on every key.
    repo_ctx = {**kg_repo_ctx, **(state.get("repository_context") or {})}
    
    # Get node counts from repository context (fetched by shared_retrieval_node)
    total_nodes = repo_ctx.get("total_nodes", 0)
    code_nodes = repo_ctx.get("code_nodes", 0)
    
    # Check if we should generate docs at all using heuristics
    from app.agents.common.heuristics import should_generate_docs
    if not should_generate_docs(total_nodes, code_nodes):
        logger.info("DocSynthesizer: Repository has no nodes, skipping documentation generation")
        return {
            "messages": [],
            "diagram_specs": [],
            "agent_configs": {},
            "intermediate_results": [{"step": "requirements_analysis", "skipped": True, "reason": "empty_repo"}],
        }
    
    # Get deterministic caps based on repo size
    from app.agents.common.heuristics import (
        get_max_diagrams_for_repo, 
        get_max_markdowns_for_repo,
        get_min_diagrams_for_repo,
        get_min_markdowns_for_repo
    )
    max_diagrams = get_max_diagrams_for_repo(total_nodes, code_nodes)
    max_markdowns = get_max_markdowns_for_repo(total_nodes)
    min_diagrams = get_min_diagrams_for_repo(total_nodes, code_nodes)
    min_markdowns = get_min_markdowns_for_repo(total_nodes)
    
    # Config-only repo: README only, no diagrams or extra markdowns
    if code_nodes == 0:
        logger.info("DocSynthesizer: Repository has no code nodes, generating README only")
        return {
            "messages": [],
            "diagram_specs": [],
            "agent_configs": {"readme": {"custom_markdowns": [{"path": "README.md"}]}},
            "intermediate_results": [{"step": "requirements_analysis", "skipped": True, "reason": "config_only_repo"}],
        }
    
    # Build prompt with node count context (informative, not binding)
    prompt = build_analyse_requirements_prompt(
        repo_name=repo_ctx.get("full_name", repo_ctx.get("name", "unknown")),
        language=repo_ctx.get("language", "unknown"),
        description=repo_ctx.get("description", "N/A"),
        tech_stack=", ".join(repo_ctx.get("tech_stack", [])) or "N/A",
        clusters_info=clusters_text,
        modules_info=modules_text,
        task_type=task_type,
        added_nodes_info=added_nodes_info,
        modified_nodes_info=modified_nodes_info,
        deleted_nodes_info=deleted_nodes_info,
        files_info=files_info,
        existing_diagram_specs=existing_specs_str,
        existing_markdown_files=existing_markdown_files_str,
        node_count_info=f"Total KG nodes: {total_nodes}, Code nodes (CLASS/FUNCTION): {code_nodes}",
        max_diagrams_hint=f"Repository size suggests {max_diagrams} diagram(s) maximum",
        min_diagrams_hint=f"Repository size requires at least {min_diagrams} diagram(s). Choose types that best fit the project structure." if min_diagrams > 0 else "",
        max_markdowns_hint=f"Repository size suggests {max_markdowns} additional markdown file(s) maximum",
        min_markdowns_hint=f"Repository size requires at least {min_markdowns} additional markdown file(s)." if min_markdowns > 0 else "",
    )
    messages = [
        SystemMessage(content=build_system_analyse_node_prompt()),
        HumanMessage(content=prompt),
    ]
    response = await llm.ainvoke(messages)

    # Parse LLM JSON response
    specs: List[DiagramSpec] = []
    markdown_files: List[Dict[str, Any]] = []
    try:
        raw = response.content.strip()
        # Strip optional markdown fences
        if raw.startswith("```"):
            raw = re.sub(r"^```\w*\n?", "", raw)
            raw = re.sub(r"\n?```$", "", raw)
        parsed = json.loads(raw)
        
        if isinstance(parsed, dict):
            specs_raw = parsed.get("diagram_specs", [])
            if isinstance(specs_raw, list):
                specs = [
                    DiagramSpec(
                        diagram_type=item.get("diagram_type", "architecture"),
                        label=item.get("label", "Diagram"),
                        description=item.get("description", ""),
                    )
                    for item in specs_raw
                    if isinstance(item, dict)
                ]
            
            markdown_files = parsed.get("markdown_files", [])
            if not isinstance(markdown_files, list):
                markdown_files = []
    except (json.JSONDecodeError, TypeError) as exc:
        logger.warning("DocSynthesizer: failed to parse requirements from LLM: %s", exc)

    logger.info("DocSynthesizer: LLM suggested %d diagram specs and %d markdown files", len(specs), len(markdown_files))
    
    # Apply deterministic caps to LLM output (enforce limits)
    if len(specs) > max_diagrams:
        logger.info(
            "DocSynthesizer: LLM suggested %d diagrams, capping at %d based on repo size (%d nodes)",
            len(specs), max_diagrams, total_nodes
        )
        specs = specs[:max_diagrams]
    
    if len(markdown_files) > max_markdowns:
        logger.info(
            "DocSynthesizer: LLM suggested %d markdown files, capping at %d based on repo size (%d nodes)",
            len(markdown_files), max_markdowns, total_nodes
        )
        markdown_files = markdown_files[:max_markdowns]
    
    # Update agent configs to include markdown files if any
    agent_configs = dict(state.get("agent_configs") or {})
    
    if specs:
        # Avoid duplicating exactly same labels
        existing_labels = {s.get("label", "").lower() for s in existing_diagrams_from_db if isinstance(s, dict)}
        for s in specs:
            s_dict = dict(s)
            if s_dict.get("label", "").lower() not in existing_labels:
                existing_diagrams_from_db.append(s_dict)
        db_config["uml"] = existing_diagrams_from_db

    # Always propagate the existing markdown configs from DB into agent_configs so
    # that on subsequent runs (where the LLM correctly reports no *new* files are
    # needed) the ReadmeAgent still receives the full custom_markdowns list and
    # generates all planned files (e.g. ARCHITECTURE.md, CONTRIBUTING.md).
    # New LLM-suggested files are merged ONLY when existing list is empty.
    readme_cfg = dict(agent_configs.get("readme") or {})
    existing_markdowns = list(readme_cfg.get("custom_markdowns") or [])
    if not isinstance(existing_markdowns, list):
        existing_markdowns = []

    # Seed with entries already stored in DB (artifact_plan / readme.custom_markdowns)
    # Use path as dedup key to avoid growing the list on every run.
    existing_markdowns_paths = {
        m.get("path", "").lower()
        for m in existing_markdowns
        if isinstance(m, dict)
    }
    for fp in existing_markdown_files_list:
        if fp and fp.lower() not in existing_markdowns_paths:
            existing_markdowns.append({"path": fp})
            existing_markdowns_paths.add(fp.lower())

    # CRITICAL FIX: Only add new LLM-suggested markdown files when the existing list is empty
    # This prevents polluting the custom_markdowns list on every run when user has already configured files
    if markdown_files and not existing_markdown_files_list:
        logger.info("DocSynthesizer: Adding %d new markdown files since custom_markdowns was empty", len(markdown_files))
        # Merge new LLM-suggested markdown files on top
        for mf in markdown_files:
            new_file_path = mf.get("file_path", "docs/extra.md")
            if new_file_path.lower() not in existing_markdowns_paths:
                # Use sections provided by LLM if present, otherwise fallback to heuristics
                sections = mf.get("sections")
                if not sections or not isinstance(sections, list):
                    file_path_lower = new_file_path.lower()
                    if "architecture" in file_path_lower:
                        sections = ["title_description", "architecture", "project_structure"]
                    elif "contributing" in file_path_lower:
                        sections = ["title_description", "development", "testing", "contributing"]
                    elif "security" in file_path_lower:
                        sections = ["title_description", "architecture"]
                    elif "changelog" in file_path_lower:
                        sections = []  # Changelog has its own format, skip standard sections
                    else:
                        sections = ["title_description", "project_overview", "development"]  # Default
                
                existing_markdowns.append({
                    "path": new_file_path,
                    "title": mf.get("title", "Extra Docs"),
                    "description": mf.get("rationale", ""),  # Capture LLM's rationale as description
                    "sections": sections
                })
                existing_markdowns_paths.add(new_file_path.lower())
                # Also add to DB config artifact plan
                if new_file_path not in [a.get("file_path") for a in existing_artifact_plan if isinstance(a, dict)]:
                    existing_artifact_plan.append({"file_path": new_file_path, "type": mf.get("doc_type", "other")})

        db_config["artifact_plan"] = existing_artifact_plan
        db_config["readme"] = db_config.get("readme", {})
        db_config["readme"]["custom_markdowns"] = existing_markdowns
    elif markdown_files and existing_markdown_files_list:
        logger.warning(
            "DocSynthesizer: Ignoring %d LLM-suggested markdown files because custom_markdowns already has %d files. "
            "LLM should have returned empty array when existing files are present.",
            len(markdown_files),
            len(existing_markdown_files_list)
        )


    if existing_markdowns:
        readme_cfg["custom_markdowns"] = existing_markdowns
        agent_configs["readme"] = readme_cfg

    # Persist updated configuration back to the DB
    if specs or markdown_files:
        def _upsert_config():
            from app.infrastructure.persistence.relational_db.repository_store import RepositoryStore
            return RepositoryStore.upsert_repository_config(repo_id, db_config)
        
        try:
            await asyncio.wait_for(asyncio.to_thread(_upsert_config), timeout=15.0)
            logger.info("DocSynthesizer: Successfully persisted updated configuration to DB")
        except Exception as exc:
            logger.warning("DocSynthesizer: Failed to persist updated configuration to DB: %s", exc)

    return {
        "messages": messages + [response],
        "diagram_specs": existing_diagrams_from_db,
        "agent_configs": agent_configs,
        "intermediate_results": [
            {
                "step": "requirements_analysis",
                "source": "llm",
                "diagram_count": len(specs),
                "markdown_count": len(markdown_files),
            }
        ],
    }


async def plan_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """Select which sub-agents will run and build diagram placeholders.

    Agents are filtered based on repo context (e.g. no API agent for
    frontend repos).  Extend ``_should_run_agent`` to add new rules.
    
    If targeted_sub_agents is provided (from PR review feedback), only those
    specific sub-agents will run instead of all agents.
    """
    cfg = config.get("configurable", {})
    sub_agents: Dict[str, Any] = cfg.get("sub_agents", {})
    canonical_order: List[str] = cfg.get("canonical_order", [])
    repo_ctx = state.get("repository_context", {})
    
    # Check if we have precise sub-agent targeting from feedback
    targeted_sub_agents = state.get("targeted_sub_agents", [])
    affected_files = state.get("affected_files", [])
    
    logger.info(
        "DocSynthesizer: plan_node - targeted_sub_agents=%s, affected_files=%s",
        targeted_sub_agents,
        affected_files
    )
    
    if targeted_sub_agents:
        logger.info(
            "DocSynthesizer: Using feedback targeting - only running sub-agents: %s (affected files: %s)",
            targeted_sub_agents,
            affected_files
        )
        # Filter to only the targeted sub-agents that are registered and should run
        planned: List[str] = []
        for name in targeted_sub_agents:
            if name not in sub_agents:
                logger.warning("DocSynthesizer: Targeted sub-agent '%s' not registered, skipping", name)
                continue
            if not _should_run_agent(name, repo_ctx, state):
                logger.warning("DocSynthesizer: Targeted sub-agent '%s' filtered out by _should_run_agent, skipping", name)
                continue
            planned.append(name)
        logger.info("DocSynthesizer: Feedback targeting filtered planned agents: %s", planned)
    else:
        logger.info("DocSynthesizer: Using normal planning (no feedback targeting)")
        # Normal planning: pick agents in canonical order, skip unregistered or filtered-out ones
        planned: List[str] = []
        for name in canonical_order:
            if name not in sub_agents:
                continue
            if not _should_run_agent(name, repo_ctx, state):
                continue
            planned.append(name)

        # Append any extra registered agents not in the canonical list
        for name in sub_agents:
            if name not in planned and _should_run_agent(name, repo_ctx, state):
                planned.append(name)

    # Build diagram placeholders and inject into readme config
    specs = state.get("diagram_specs") or []
    placeholders: List[DiagramPlaceholder] = []
    agent_configs = dict(state.get("agent_configs") or {})

    # Filter custom_markdowns based on affected_files when targeting specific files
    if targeted_sub_agents and affected_files and "readme" in planned:
        readme_cfg = dict(agent_configs.get("readme") or {})
        custom_markdowns = readme_cfg.get("custom_markdowns", [])
        if custom_markdowns:
            # Only keep custom_markdowns whose path matches an affected file
            filtered_markdowns = [
                cm for cm in custom_markdowns
                if any(
                    affected_file.lower() in cm.get("path", "").lower()
                    for affected_file in affected_files
                )
            ]
            if len(filtered_markdowns) != len(custom_markdowns):
                logger.info(
                    "DocSynthesizer: Filtered custom_markdowns from %d to %d based on affected_files: %s",
                    len(custom_markdowns),
                    len(filtered_markdowns),
                    affected_files
                )
                readme_cfg["custom_markdowns"] = filtered_markdowns
                agent_configs["readme"] = readme_cfg

    if specs and "readme" in planned and "diagrams" in planned:
        placeholders = build_placeholders(specs)
        # README reads diagram_placeholders from its config so it can
        # embed the correct image references while generating in parallel.
        readme_cfg = dict(agent_configs.get("readme") or {})
        readme_cfg["diagram_placeholders"] = placeholders
        agent_configs["readme"] = readme_cfg
    
    # CRITICAL FIX: Convert diagram_specs to agent_configs["diagrams"] format
    # so that _invoke_diagrams finds the config and actually generates diagrams.
    # Without this, even though specs are in DB and state, the diagrams agent
    # receives empty config and generates nothing.
    # 
    # Check both: (1) "diagrams" not in agent_configs, OR
    #             (2) "diagrams" in agent_configs but the inner "diagrams" dict is empty
    #             (3) "diagrams" in agent_configs but specs are corrupted (empty dicts)
    existing_diagram_config = agent_configs.get("diagrams", {})
    existing_diagrams = existing_diagram_config.get("diagrams", {}) if isinstance(existing_diagram_config, dict) else {}
    
    # Filter out corrupted specs (empty dicts) from existing_diagrams
    valid_existing_diagrams = {
        k: v for k, v in existing_diagrams.items()
        if isinstance(v, dict) and v.get("type")  # Only keep specs that have a 'type' field
    }
    
    if valid_existing_diagrams != existing_diagrams:
        logger.warning(
            "DocSynthesizer: Filtered out %d corrupted diagram specs (empty dicts) from DB",
            len(existing_diagrams) - len(valid_existing_diagrams)
        )
        if valid_existing_diagrams:
            existing_diagram_config["diagrams"] = valid_existing_diagrams
            agent_configs["diagrams"] = existing_diagram_config
        else:
            # All specs were corrupted, remove the config entirely
            agent_configs["diagrams"] = {}
            existing_diagrams = {}
    
    if specs and "diagrams" in planned and not existing_diagrams:
        # Use the standalone translation function (not a method, so no self needed)
        translated_config = translate_diagram_specs_to_uml_config(specs)
        agent_configs["diagrams"] = translated_config
        logger.info(
            "DocSynthesizer: plan_node converted %d diagram_specs to agent_configs['diagrams']: %s",
            len(specs),
            list(translated_config.get("diagrams", {}).keys())
        )

    # Build markdown references and inject into readme config
    readme_cfg_for_refs = agent_configs.get("readme") or {}
    markdown_outputs = (
        readme_cfg_for_refs.get("custom_markdowns")
        or readme_cfg_for_refs.get("markdown")
        or []
    )
    markdown_refs: List[Dict[str, Any]] = []
    if markdown_outputs and "readme" in planned:
        markdown_refs = build_markdown_references(markdown_outputs)
        readme_cfg = dict(agent_configs.get("readme") or {})
        readme_cfg["markdown_references"] = markdown_refs
        agent_configs["readme"] = readme_cfg
        logger.info("DocSynthesizer: built %d markdown_references for README", len(markdown_refs))
    elif not markdown_outputs:
        logger.info("DocSynthesizer: no markdown_outputs to build references from")
    elif "readme" not in planned:
        logger.info("DocSynthesizer: readme not in planned agents, skipping markdown_references")

    logger.info(
        "DocSynthesizer: planned=%s | diagram_placeholders=%d | markdown_references=%d | task_type=%s",
        planned, len(placeholders), len(markdown_refs), state.get("task_type", "initialize"),
    )
    return {
        "planned_agents": planned,
        "completed_agents": [],
        "diagram_placeholders": placeholders,
        "markdown_references": markdown_refs,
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
                user_id=state.get("user_id"),
                task_type=state.get("task_type", "initialize"),
                repository_context=state.get("repository_context") or {},
                cross_repo_topology=state.get("cross_repo_topology") or {},
                retrieved_context=state.get("retrieved_context") or [],
                agent_configs=state.get("agent_configs") or {},
                existing_docs=state.get("existing_docs") or {},
                added_nodes=state.get("added_nodes") or [],
                added_nodes_data=state.get("added_nodes_data") or [],
                modified_nodes=state.get("modified_nodes") or [],
                after_modification_nodes=state.get("after_modification_nodes") or [],
                deleted_nodes=state.get("deleted_nodes") or [],
                files=state.get("files") or [],
                diagram_specs=state.get("diagram_specs") or [],
                retrieval_tasks=state.get("retrieval_tasks") or {},
                diagram_placeholders=state.get("diagram_placeholders") or [],
                markdown_references=state.get("markdown_references") or [],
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
    agent_specific_config = state.get("agent_configs", {}).get(name, {})
    logger.info("DocSynthesizer: agent_lane starting '%s' with config: %s", name, agent_specific_config)

    agent = sub_agents.get(name)
    if agent is None:
        logger.warning("DocSynthesizer: agent '%s' not registered, skipping", name)
        return {
            "completed_agents": [name],
            "sub_agent_results": {name: {"status": "failed", "error": "agent not registered"}},
        }

    try:
        raw = await run_single_agent(name, agent, state)
        # Standardize error handling to fix BUG-10
        if raw.get("error_message") and not raw.get("error"):
            raw["error"] = raw["error_message"]
        elif raw.get("error") and not raw.get("error_message"):
            raw["error_message"] = raw["error"]

        updates: Dict[str, Any] = {
            "completed_agents": [name],
            "sub_agent_results": {name: {"status": raw.get("status", "success"), **raw}},
        }
        if raw.get("content"):
            if name == "diagrams":
                import json
                try:
                    updates["generated_diagrams"] = json.loads(raw["content"])
                except json.JSONDecodeError:
                    logger.warning("DocSynthesizer: failed to parse diagrams JSON content")
            else:
                updates["documentation_sections"] = {name: raw["content"]}
        if raw.get("diagrams"):  # In case any other agent directly returns diagrams
            updates["generated_diagrams"] = raw["diagrams"]
        return updates
    except Exception as exc:
        logger.error("DocSynthesizer: agent_lane '%s' raised: %s", name, exc, exc_info=exc)
        return {
            "completed_agents": [name],
            "sub_agent_results": {name: {"status": "failed", "error": str(exc), "error_message": str(exc)}},
        }


async def bind_diagrams_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """Replace README diagram placeholders with inline Mermaid fenced code blocks.

    Each placeholder ``![label](docs/key.mmd)`` is replaced by a rendered
    Mermaid block so the diagram is visible directly in the markdown file::

        ```mermaid
        <mermaid source>
        ```

    Matching is done by the deterministic ``.mmd`` file path, NOT the alt-text
    label, so the replacement works even when the LLM rewrites the image label.

    If the Mermaid source is not available for a given key (e.g. the diagram
    agent failed), the original path-swap fallback is used so the image link
    still points to the correct file.
    
    This replacement is applied to the main README as well as any auxiliary
    markdown files generated by the readme agent (``readme_outputs``).
    """
    sections = dict(state.get("documentation_sections") or {})
    readme = sections.get("readme", "")
    generated = state.get("generated_diagrams") or {}
    placeholders = state.get("diagram_placeholders") or []
    
    readme_results = state.get("sub_agent_results", {}).get("readme", {})
    readme_outputs = readme_results.get("readme_outputs") or []
    
    # Also check metadata inside sub_agent_results["readme"] if present
    if not readme_outputs and "metadata" in readme_results:
        readme_outputs = readme_results["metadata"].get("readme_outputs") or []

    if not placeholders or (not readme and not readme_outputs):
        return {}

    # Extract the actual Mermaid source code produced by the UML agent.
    # sub_agent_results["diagrams"]["content"] is a JSON string of {key: mermaid_code}.
    diagram_mermaid_map: Dict[str, str] = {}
    diagrams_result = (state.get("sub_agent_results") or {}).get("diagrams", {})
    raw_content = diagrams_result.get("content", "")
    if raw_content:
        try:
            parsed = json.loads(raw_content)
            if isinstance(parsed, dict):
                diagram_mermaid_map = {k: v for k, v in parsed.items() if isinstance(v, str) and v.strip()}
        except (json.JSONDecodeError, TypeError):
            pass

    logger.info(
        "DocSynthesizer: binding %d diagram placeholder(s) into markdown files "
        "(%d with inline Mermaid source available)",
        len(placeholders),
        sum(1 for ph in placeholders if ph["key"] in diagram_mermaid_map),
    )

    # Filter placeholders to only include diagrams that were actually generated
    # (some may have been pruned by the UML agent due to repo size or other constraints)
    actual_diagram_keys = set(diagram_mermaid_map.keys()) | set(generated.keys())
    filtered_placeholders = [ph for ph in placeholders if ph["key"] in actual_diagram_keys]
    if len(filtered_placeholders) < len(placeholders):
        logger.info(
            "DocSynthesizer: filtered %d placeholder(s) for pruned diagrams: %s",
            len(placeholders) - len(filtered_placeholders),
            [ph["key"] for ph in placeholders if ph["key"] not in actual_diagram_keys]
        )
        placeholders = filtered_placeholders

    def _replace_diagrams_in_text(text: str, markdown_file_path: Optional[str] = None) -> str:
        """Replace diagram placeholders in markdown text and update existing mermaid blocks.
        
        Args:
            text: The markdown content to process
            markdown_file_path: Optional path to the markdown file (e.g., "shapes/Shapes.md").
                               Used to calculate what path variants the LLM might have used.
        
        The LLM always receives placeholder paths from the repo root (e.g., "docs/diagram.mmd").
        However, when the LLM generates markdown for files in subdirectories, it may:
        1. Use the absolute path as given: ![Label](docs/diagram.mmd)
        2. Not realize it needs a relative path for the file location
        
        This function handles both cases by trying multiple path variants.
        
        Additionally, in update mode, this function replaces existing mermaid blocks
        with new code when diagrams are regenerated. It matches by diagram key in comments.
        """
        if not text:
            return text
        result_text = text
        
        # First, replace existing mermaid blocks with updated code (for diagram updates)
        for key, mermaid_src in diagram_mermaid_map.items():
            if mermaid_src.strip():
                # Pattern to match mermaid blocks with diagram key comment
                # Format: <!-- diagram_key: architecture_spdlog_system_architecture -->
                mermaid_block_pattern = re.compile(
                    r'<!--\s*diagram_key:\s*' + re.escape(key) + r'\s*-->\s*```mermaid\n.*?\n```',
                    re.DOTALL
                )
                if mermaid_block_pattern.search(result_text):
                    # Replace with new mermaid code
                    mermaid_src = re.sub(r"^---\n.*?\n---\n", "", mermaid_src, flags=re.DOTALL).strip()
                    new_block = f"<!-- diagram_key: {key} -->\n```mermaid\n{mermaid_src}\n```"
                    result_text = mermaid_block_pattern.sub(new_block, result_text)
                    logger.info("bind_diagrams: updated existing mermaid block for diagram key: %s", key)
        
        # Then, replace placeholder image references with mermaid code (for new diagrams and initial generation)
        for ph in placeholders:
            key = ph["key"]
            placeholder_path = ph["path"]  # e.g., "docs/class_shape.mmd"
            
            # Build list of possible paths the LLM might have used
            paths_to_try = [placeholder_path]  # Start with the absolute path
            
            if markdown_file_path:
                # The LLM likely used the absolute path, but we need to check if
                # it appears in a file where it won't work (subdirectory).
                # If the file is in a subdirectory, the LLM's absolute path reference
                # needs to be corrected to a relative path.
                markdown_dir = os.path.dirname(markdown_file_path)
                if markdown_dir:
                    # Calculate what the CORRECT relative path should be
                    try:
                        correct_rel_path = os.path.relpath(placeholder_path, markdown_dir).replace("\\", "/")
                        paths_to_try.append(correct_rel_path)
                    except (ValueError, TypeError):
                        pass
            
            # Try to find and replace any of the path variants
            for path_variant in paths_to_try:
                escaped_path = re.escape(path_variant)
                img_pattern = re.compile(r"!\[[^\]]*\]\(" + escaped_path + r"\)")
                
                if img_pattern.search(result_text):
                    mermaid_src = diagram_mermaid_map.get(key, "").strip()
                    if mermaid_src:
                        # Replace with inline Mermaid (for new diagrams)
                        mermaid_src = re.sub(r"^---\n.*?\n---\n", "", mermaid_src, flags=re.DOTALL).strip()
                        inline_block = f"<!-- diagram_key: {key} -->\n```mermaid\n{mermaid_src}\n```"
                        result_text = img_pattern.sub(inline_block, result_text)
                        logger.info("bind_diagrams: added new mermaid block for diagram key: %s (replaced placeholder)", key)
                    elif generated:
                        # Update the path to the generated diagram location
                        actual_path = generated.get(key)
                        if actual_path and actual_path != placeholder_path:
                            # If we matched a relative path, update to actual relative path
                            if markdown_file_path and path_variant != placeholder_path:
                                markdown_dir = os.path.dirname(markdown_file_path)
                                try:
                                    actual_rel_path = os.path.relpath(actual_path, markdown_dir).replace("\\", "/")
                                    result_text = img_pattern.sub(
                                        lambda m: m.group(0).replace(path_variant, actual_rel_path),
                                        result_text
                                    )
                                except (ValueError, TypeError):
                                    result_text = img_pattern.sub(
                                        lambda m: m.group(0).replace(path_variant, actual_path),
                                        result_text
                                    )
                            else:
                                result_text = img_pattern.sub(
                                    lambda m: m.group(0).replace(path_variant, actual_path),
                                    result_text
                                )
                    break  # Found this placeholder, move to next
                    
        return result_text

    original_readme = readme
    readme = _replace_diagrams_in_text(readme)
    
    modified_outputs = []
    outputs_changed = False
    for output in readme_outputs:
        content = output.get("content", "")
        file_path = output.get("file_path", "")
        # Pass the file_path so we know which file we're processing
        new_content = _replace_diagrams_in_text(content, file_path)
        
        # Additional fix: If the file is in a subdirectory and still has absolute paths
        # to diagrams (that weren't matched above), correct them to relative paths
        if file_path and os.path.dirname(file_path) and new_content == content:
            # Content wasn't changed by diagram binding, but might still have wrong paths
            # Check if there are any diagram references that need fixing
            markdown_dir = os.path.dirname(file_path)
            for ph in placeholders:
                placeholder_path = ph["path"]
                # Check if the absolute path exists in the content
                escaped_abs = re.escape(placeholder_path)
                abs_pattern = re.compile(r"!\[([^\]]*)\]\(" + escaped_abs + r"\)")
                if abs_pattern.search(new_content):
                    # Found absolute path in subdirectory file - fix it to relative
                    try:
                        correct_rel_path = os.path.relpath(placeholder_path, markdown_dir).replace("\\", "/")
                        new_content = abs_pattern.sub(
                            lambda m: f"![{m.group(1)}]({correct_rel_path})",
                            new_content
                        )
                        logger.info(
                            "bind_diagrams: corrected absolute path %s -> %s in %s",
                            placeholder_path, correct_rel_path, file_path
                        )
                    except (ValueError, TypeError) as e:
                        logger.warning(
                            "bind_diagrams: failed to correct path %s in %s: %s",
                            placeholder_path, file_path, e
                        )
        
        if new_content != content:
            outputs_changed = True
        
        modified_output = dict(output)
        modified_output["content"] = new_content
        modified_outputs.append(modified_output)

    updates = {}
    if readme != original_readme:
        sections["readme"] = readme
        updates["documentation_sections"] = sections
        
    if outputs_changed:
        # Update the readme_outputs inside sub_agent_results
        readme_update = dict(readme_results)
        readme_update["readme_outputs"] = modified_outputs
        
        # If it was originally in metadata, update it there too
        if "metadata" in readme_update and readme_update["metadata"].get("readme_outputs"):
            meta_update = dict(readme_update["metadata"])
            meta_update["readme_outputs"] = modified_outputs
            readme_update["metadata"] = meta_update
            
        updates["sub_agent_results"] = {"readme": readme_update}

    return updates


async def assemble_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """Combine all sub-agent outputs into the final documentation bundle.
    
    API documentation is kept SEPARATE from the main readme documentation
    so it can be saved to its own file (e.g., API_Documentation.md).
    """
    canonical_order: List[str] = config.get("configurable", {}).get("canonical_order", [])
    logger.info("DocSynthesizer: assembling final documentation")
    sections = state.get("documentation_sections") or {}
    results = state.get("sub_agent_results") or {}

    ordered_keys = [k for k in canonical_order if k in sections]
    for k in sections:
        if k not in ordered_keys:
            ordered_keys.append(k)

    # Extract API documentation separately so it goes into its own file.
    # Exclude non-document artifacts from final_documentation assembly.
    # Diagrams appear in README via markdown image refs, never as raw JSON.
    # Comments are patch artifacts, not documentation text.
    excluded_sections = {"diagrams", "comments"}
    api_content = ""
    api_val = sections.get("api")
    if api_val and isinstance(api_val, str):
        api_content = api_val.strip()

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

    llm = config.get("configurable", {}).get("llm")
    skip_synthesis = config.get("configurable", {}).get("skip_synthesis", False)

    if llm and not skip_synthesis and len(valid_sections) > 1:
        total_chars = sum(len(s) for s in valid_sections)
        if total_chars > 24000:
            logger.warning("DocSynthesizer: Skipping cross-section synthesis due to length (%d > 24000)", total_chars)
        else:
            logger.info("DocSynthesizer: running LLM cross-section synthesis")
            try:
                from .prompts import build_synthesis_review_prompt
                from langchain_core.messages import HumanMessage
                prompt_text = build_synthesis_review_prompt(final, [k for k in ordered_keys if k not in excluded_sections])
                response = await llm.ainvoke([HumanMessage(content=prompt_text)])
                if response.content:
                    final = str(response.content).strip()
                    logger.info("DocSynthesizer: synthesis complete")
            except Exception as e:
                logger.warning("Synthesis LLM failed, falling back to concatenation: %s", e)

    meta = dict(state.get("metadata") or {})
    meta["agents_succeeded"] = [n for n, r in results.items() if r.get("status") == "success"]
    meta["agents_failed"] = [n for n, r in results.items() if r.get("status") == "failed"]
    meta["diagram_specs_count"] = len(state.get("diagram_specs") or [])
    meta["documentation_sections"] = sections
    meta["generated_diagrams"] = state.get("generated_diagrams") or {}
    meta["sub_agent_results"] = results
    # Include API content in metadata so callers receive it through BaseAgent.execute
    meta["api_documentation"] = api_content
    # Include QA results so main.py can set M4/M5 milestones
    meta["qa_results"] = state.get("qa_results", {})

    return {"final_documentation": final, "metadata": meta}


# ---------------------------------------------------------------------------
# QA verify node
# ---------------------------------------------------------------------------

async def qa_verify_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """
    Run QA verification on each completed sub-agent's output.

    If any agent fails QA and we haven't retried yet, set ``planned_agents``
    to the failed ones so ``retry_dispatch`` can re-run them.
    """
    cfg = config.get("configurable", {})
    verifier = cfg.get("qa_verifier")
    store = cfg.get("store")
    logger.info("DocSynthesizer qa_verify_node: verifier=%s", bool(verifier))
    if verifier is None:
        logger.info("DocSynthesizer: no qa_verifier registered, skipping QA")
        return {}

    qa_results = dict(state.get("qa_results") or {})
    qa_attempts = state.get("qa_attempts", 0)
    MAX_QA_ATTEMPTS = 1
    completed = state.get("completed_agents") or []
    sections = state.get("documentation_sections") or {}
    sub_results = state.get("sub_agent_results") or {}
    repo_id = state.get("repository_id", "")
    shared_retrieved_context = state.get("retrieved_context") or []

    failed_agents: List[str] = []
    agent_feedback: Dict[str, Any] = dict(state.get("agent_feedback") or {})

    for name in completed:
        if name in qa_results:
            # Already verified (e.g. on a previous pass through this node)
            if not qa_results[name].get("verification_passed", True):
                if qa_attempts < MAX_QA_ATTEMPTS:
                    failed_agents.append(name)
            continue

        content = sections.get(name) or sub_results.get(name, {}).get("content", "")
        if not content:
            continue

        if name == "uml" and content:
            try:
                if isinstance(content, str):
                    import json
                    diagrams = json.loads(content)
                else:
                    diagrams = content
                if isinstance(diagrams, dict):
                    content = "\n\n".join(f"## {key}\n\n{val}" for key, val in diagrams.items() if val) # POTENTIAL BUG (ALL IN THE SAME STRING)
            except Exception as e:
                logger.warning("DocSynthesizer: Failed to parse UML diagram_content JSON in QA node: %s", e)

        # Isolate context per-agent to prevent cross-contamination checks
        agent_retrieved_context = sub_results.get(name, {}).get("retrieved_context")
        active_context = agent_retrieved_context if agent_retrieved_context is not None else shared_retrieved_context
        
        agent_node_uris: List[str] = []
        for chunk in active_context:
            if not isinstance(chunk, dict):
                continue
            data = chunk.get("data")
            if isinstance(data, list):
                for item in data:
                    if isinstance(item, dict) and item.get("uri"):
                        agent_node_uris.append(str(item["uri"]))
            elif isinstance(data, dict) and data.get("uri"):
                agent_node_uris.append(str(data["uri"]))
        
        agent_node_uris = list(set(agent_node_uris))

        # Determine doc_type from agent name
        doc_type_mapping = {
            "readme": "readme",
            "api": "api",
            "diagrams": "uml",
            "comments": "comments" # I think the comments should be deleted here
                                   # (already has its validation)
        }
        doc_type = doc_type_mapping.get(name, "readme")

        try:
            logger.info("DocSynthesizer: Calling verifier.execute() for agent='%s', doc_type='%s', content_len=%d", name, doc_type, len(str(content)))
            result = await verifier.execute(
                document_content=str(content),
                doc_type=doc_type,
                repository_id=repo_id,
                task_id=state.get("task_id", ""),
                user_id=state.get("user_id", ""),
                generated_node_uris=agent_node_uris,
                modified_nodes=state.get("modified_nodes") or [],
                added_nodes=state.get("added_nodes") or [],
                deleted_nodes=state.get("deleted_nodes") or [],
            )
            logger.info("DocSynthesizer: verifier.execute() returned for agent='%s', has_metadata=%s", name, hasattr(result, "metadata"))
            qa_meta = result.metadata if hasattr(result, "metadata") else {}
            qa_results[name] = qa_meta
            passed = qa_meta.get("verification_passed", True)
            score = qa_meta.get("overall_score", 1.0)
            
            # Log detailed QA results for debugging
            feedback = qa_meta.get("feedback", {})
            tier_scores = feedback.get("tier_scores", {})
            issues = feedback.get("issues", [])
            
            logger.info(
                "DocSynthesizer: QA for '%s' passed=%s score=%.2f tier_scores=%s issues=%d",
                name, passed, score, tier_scores, len(issues)
            )
            if issues:
                logger.info("DocSynthesizer: QA issues for '%s': %s", name, issues[:5])  # Log first 5 issues
            
            if not passed:
                failed_agents.append(name)
                feedback = qa_meta.get("feedback", {})
                agent_feedback[name] = feedback if isinstance(feedback, dict) else {"message": str(feedback)}
                if store is not None:
                    await log_qa_failure_memory(name, agent_feedback[name], state, store)
        except Exception as exc:
            logger.error(
                "DocSynthesizer: QA verification raised for '%s' — treating as inconclusive: %s",
                name, exc, exc_info=True,
            )
            qa_results[name] = {
                "verification_passed": True,   # don't block the pipeline on infra errors
                "overall_score": 0.0,          # but don't award a perfect score
                "error": str(exc),
                "inconclusive": True,          # callers can distinguish from a real pass
            }

    # Decide whether to retry
    if failed_agents and qa_attempts < MAX_QA_ATTEMPTS:
        logger.info("DocSynthesizer: QA failed for %s — scheduling retry (attempt %d)", failed_agents, qa_attempts + 1)
        return {
            "qa_results": qa_results,
            "qa_attempts": qa_attempts + 1,
            "planned_agents": failed_agents,
            "agent_feedback": agent_feedback,
        }

    logger.info("DocSynthesizer: QA complete — no retry needed")

    # ── LangMem: record success patterns as episodic memories ──────────
    # Record for agents that PASSED so we accumulate what works too.
    if store is not None:
        project_id = state.get("project_id") or repo_id
        for name, qa_meta in qa_results.items():
            if qa_meta.get("verification_passed", True) and not qa_meta.get("inconclusive"):
                score = qa_meta.get("overall_score", 1.0)
                try:
                    await langmem_manager.record_episodic_memory(
                        store=store,
                        project_id=project_id,
                        repo_id=repo_id,
                        content=f"[QA success] Agent: {name}. Score: {score:.2f}",
                        metadata={"agent": name, "source": "qa_verifier", "score": score, "event": "success"},
                    )
                except Exception as _e:
                    logger.warning("DocSynthesizer: failed to record success episodic memory for '%s': %s", name, _e)

    # Trigger LangMem consolidation: distill episodic QA failures into ProceduralRules.
    # Runs only when QA is fully done (no more retries).
    # Consolidates for any agent that had episodic activity (failures OR successes recorded).
    if store is not None and qa_results:
        project_id = state.get("project_id") or repo_id
        agents_to_consolidate = set(agent_feedback.keys()) | set(qa_results.keys())
        for agent_name in agents_to_consolidate:
            try:
                consolidated = await langmem_manager.trigger_memory_consolidation(
                    store=store,
                    project_id=project_id,
                    repo_id=repo_id,
                    agent_name=agent_name,
                )
                if consolidated:
                    logger.info("DocSynthesizer: LangMem consolidation complete for agent '%s'", agent_name)
            except Exception as exc:
                logger.warning("DocSynthesizer: LangMem consolidation failed for '%s': %s", agent_name, exc)

    return {
        "qa_results": qa_results,
        "planned_agents": [],
        "agent_feedback": agent_feedback,
    }


# ---------------------------------------------------------------------------
# Retry dispatch node
# ---------------------------------------------------------------------------

async def retry_dispatch_node(state: DocSynthesizerState, config: RunnableConfig) -> Dict[str, Any]:
    """
    Re-run failed sub-agents directly (not via Send) and merge results.

    This node receives ``DocSynthesizerState`` so it can call
    ``run_single_agent`` with the full state slice.
    """
    cfg = config.get("configurable", {})
    sub_agents: Dict[str, Any] = cfg.get("sub_agents", {})
    run_single_agent = cfg.get("run_single_agent")
    planned = list(state.get("planned_agents") or [])

    if not planned or not run_single_agent:
        logger.warning("DocSynthesizer: retry_dispatch called with no planned agents or runner")
        return {"planned_agents": []}

    logger.info("DocSynthesizer: retry_dispatch running %d agent(s): %s", len(planned), planned)

    qa_results = dict(state.get("qa_results") or {})

    updates: Dict[str, Any] = {
        "planned_agents": [],
        "qa_results": qa_results,
    }
    for name in planned:
        agent = sub_agents.get(name)
        if agent is None:
            logger.warning("DocSynthesizer: retry agent '%s' not registered, skipping", name)
            updates.setdefault("sub_agent_results", {})[name] = {"status": "failed", "error": "agent not registered"}
            continue
            
        # --- PREPARE UPDATE STATE FOR RETRY ---
        # Clone the state and preserve original task_type for retries
        import copy
        retry_state = copy.deepcopy(state)
        
        # Extract the draft content they just generated
        draft_content = state.get("documentation_sections", {}).get(name)
        if not draft_content:
            draft_content = state.get("sub_agent_results", {}).get(name, {}).get("content", "")
            
        existing_docs = dict(state.get("existing_docs") or {})
        
        def _build_readme_docs(readme_output):
            docs = {}
            docs["README.md"] = readme_output.get("content", "")
            for aux in readme_output.get("readme_outputs", []):
                file_path = aux.get("file_path")
                if file_path:
                    docs[file_path] = aux.get("content", "")
            return docs
        
        if name == "diagrams":
            # For UML, it expects a JSON string mapping diagram_key -> mermaid_code
            diagrams_content = state.get("sub_agent_results", {}).get("diagrams", {}).get("content", "{}")
            existing_docs["diagrams"] = diagrams_content
        elif name == "api":
            # The API Agent looks for API docs under the "api" key (or any key containing "api")
            existing_docs["api"] = draft_content
        elif name == "readme":
            existing_docs["readme"] = _build_readme_docs(state.get("sub_agent_results", {}).get("readme", {}))
        else:
            existing_docs[name] = draft_content
            
        retry_state["existing_docs"] = existing_docs
        # --------------------------------------

        try:
            raw = await run_single_agent(name, agent, retry_state)
            updates.setdefault("sub_agent_results", {})[name] = {"status": "success", **raw}
            if raw.get("content"):
                updates.setdefault("documentation_sections", {})[name] = raw["content"]
            if raw.get("diagrams"):
                updates.setdefault("generated_diagrams", {}).update(raw["diagrams"])
        except Exception as exc:
            logger.error("DocSynthesizer: retry_dispatch '%s' raised: %s", name, exc, exc_info=exc)
            updates.setdefault("sub_agent_results", {})[name] = {"status": "failed", "error": str(exc)}

    return updates


# ---------------------------------------------------------------------------
# Conditional routing after QA verify
# ---------------------------------------------------------------------------

def route_after_qa(state: DocSynthesizerState) -> str:
    """Route to retry_dispatch if there are planned agents, else assemble."""
    planned = state.get("planned_agents") or []
    if planned:
        return "retry"
    return "assemble"
