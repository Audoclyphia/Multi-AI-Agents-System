"""Data-processing utilities for README context assembly.

These are pure (or near-pure) functions that transform raw KG context
chunks into the structured ``RepositoryContext`` used by generation
prompts.  Extracted from ``nodes.py`` for SRP / maintainability.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Dict, List

from .state import ContextChunk, RepositoryContext

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------- #
# Directory-tree builder                                                  #
# ---------------------------------------------------------------------- #

def build_directory_tree(
    file_paths: List[str], max_depth: int = 5, max_files: int = 200
) -> str:
    """Build an ASCII directory tree from a flat list of file paths."""
    if not file_paths:
        return "Not available"

    tree: Dict[str, Any] = {}
    for fp in sorted(file_paths)[:max_files]:
        if not fp:
            continue
        parts = fp.replace("\\", "/").strip("/").split("/")
        node = tree
        for part in parts[:max_depth]:
            node = node.setdefault(part, {})

    lines: List[str] = []

    def _render(subtree: Dict[str, Any], prefix: str = "") -> None:
        entries = sorted(subtree.keys(), key=lambda k: (not bool(subtree[k]), k))
        for i, name in enumerate(entries):
            connector = "├── " if i < len(entries) - 1 else "└── "
            if subtree[name]:
                lines.append(f"{prefix}{connector}{name}/")
                extension = "│   " if i < len(entries) - 1 else "    "
                _render(subtree[name], prefix + extension)
            else:
                lines.append(f"{prefix}{connector}{name}")

    _render(tree)
    return "\n".join(lines) if lines else "Not available"


# ---------------------------------------------------------------------- #
# Context-chunks → RepositoryContext                                      #
# ---------------------------------------------------------------------- #

def context_chunks_to_repository_context(
    context_chunks: List[ContextChunk],
) -> RepositoryContext:
    """Synthesise a ``RepositoryContext`` from raw context chunks.

    Best-effort: scans through context data looking for recognisable
    fields (name, description, languages, files, deps, etc.) and
    assembles them into the ``RepositoryContext`` TypedDict so that
    the generation prompts have a structured view.
    """
    ctx: RepositoryContext = {
        "name": "Unknown",
        "description": None,
        "tech_stack": [],
        "main_languages": [],
        "entry_points": [],
        "files": [],
        "directory_structure": "",
        "dependencies": [],
        "core_components": [],
        "key_features": [],
        "outbound_calls": [],
        "inbound_contracts": [],
        "cross_repo_integrations": [],
        "has_cli": False,
        "has_api": False,
        "has_api_confirmed": False,
        "api_endpoints": [],
        "has_tests": False,
        "license_type": None,
        "package_manager": None,
        "scripts": {},
        "config_files": [],
        "project_types": [],
        "detected_badges": [],
        "cross_repo_topology": {},
    }

    all_files: List[str] = []
    all_deps: List[str] = []
    all_langs: List[str] = []
    all_features: List[str] = []
    core_components: List[Dict[str, Any]] = []
    api_endpoints: List[Dict[str, Any]] = []

    for chunk in context_chunks:
        data = chunk.get("data")
        if data is None:
            continue

        # data might be a JSON string — try to parse it
        if isinstance(data, str):
            try:
                data = json.loads(data)
            except (json.JSONDecodeError, TypeError):
                continue

        # Check for cross_repo_topology (structure: {"outbound": [...], "inbound": [...]})
        if isinstance(data, dict) and ("outbound" in data or "inbound" in data):
            ctx["cross_repo_topology"] = data
            continue

        # Handle list of records
        records = data if isinstance(data, list) else [data]

        for rec in records:
            if not isinstance(rec, dict):
                continue

            # Repository-level metadata
            if rec.get("name") and ctx["name"] == "Unknown":
                ctx["name"] = rec["name"]
            if rec.get("description") and not ctx["description"]:
                ctx["description"] = rec["description"]
            if rec.get("license"):
                ctx["license_type"] = rec["license"]

            # Files
            if rec.get("files"):
                all_files.extend(
                    f for f in rec["files"] if f and f not in all_files
                )
            if rec.get("file_path"):
                fp = rec["file_path"]
                if fp not in all_files:
                    all_files.append(fp)
            if rec.get("path"):
                fp = rec["path"]
                if fp not in all_files:
                    all_files.append(fp)

            # Languages
            if rec.get("languages"):
                for lang in rec["languages"]:
                    if lang and lang not in all_langs:
                        all_langs.append(lang)
            if rec.get("language"):
                lang = rec["language"]
                if lang and lang not in all_langs:
                    all_langs.append(lang)

            # Dependencies
            if rec.get("deps"):
                all_deps.extend(
                    d for d in rec["deps"] if d and d not in all_deps
                )
            if rec.get("dependencies"):
                dep_list = rec["dependencies"]
                if isinstance(dep_list, list):
                    all_deps.extend(
                        d for d in dep_list if d and d not in all_deps
                    )

            # Core components
            if rec.get("references") and rec.get("path"):
                core_components.append({
                    "name": rec.get("name", ""),
                    "path": rec["path"],
                    "references": rec["references"],
                })

            # Entry points
            if rec.get("entry_points"):
                for ep in rec["entry_points"]:
                    if ep and ep not in ctx["entry_points"]:
                        ctx["entry_points"].append(ep)

            # Feature / purpose summaries
            purpose = rec.get("summary_purpose") or rec.get("purpose")
            if purpose and isinstance(purpose, str):
                all_features.append(purpose)
            feature_domain = rec.get("feature_domain") or rec.get(
                "summary_feature_domain"
            )
            if feature_domain and isinstance(feature_domain, str):
                all_features.append(feature_domain)

            # Integration / Cross-repo signals
            outbound = rec.get("outbound_calls") or rec.get("summary_outbound_calls") or []
            if isinstance(outbound, list):
                for call in outbound:
                    if call and call not in ctx["outbound_calls"]:
                        ctx["outbound_calls"].append(call)
                        
            inbound = rec.get("inbound_contracts") or rec.get("summary_inbound_contracts") or []
            if isinstance(inbound, list):
                for contract in inbound:
                    if contract and contract not in ctx["inbound_contracts"]:
                        ctx["inbound_contracts"].append(contract)

            is_cross = rec.get("is_cross_repo_candidate") or rec.get("summary_is_cross_repo_candidate")
            if is_cross == "T":
                repo_context = f"{rec.get('name') or rec.get('file_path') or 'Module'} is cross-repo candidate"
                if repo_context not in ctx["cross_repo_integrations"]:
                    ctx["cross_repo_integrations"].append(repo_context)

            # Cluster metadata often has a "purpose" key
            cluster_name = rec.get("cluster_name")
            if cluster_name and purpose:
                all_features.append(f"{cluster_name}: {purpose}")

            # API / CLI / Test signals (supports both absolute and relative paths)
            fp_lower = (rec.get("file_path") or rec.get("path") or "").lower()
            fp_norm = fp_lower.replace("\\", "/")
            path_parts = [p for p in fp_norm.split("/") if p]

            # Path-based heuristics for project type detection.
            # NOTE: has_api is a HINT only — actual API section inclusion
            # depends on has_api_confirmed (set below when real endpoint
            # data is found via api_endpoints_and_routes query).
            if "api" in path_parts or "routes" in path_parts:
                ctx["has_api"] = True
            if "cli" in path_parts or fp_norm.endswith("/__main__.py"):
                ctx["has_cli"] = True
            if "test" in path_parts or "tests" in path_parts:
                ctx["has_tests"] = True
            
            # Endpoint extraction (from api_endpoints_and_routes query)
            # 'handler_name' is only returned by that query — safe discriminator.
            if rec.get("handler_name") and rec.get("file_path"):
                # Parse metadata_json the same way the rest of the codebase does
                raw_meta = rec.get("metadata_json")
                if isinstance(raw_meta, str) and raw_meta:
                    try:
                        meta = json.loads(raw_meta)
                    except (ValueError, TypeError):
                        meta = {}
                elif isinstance(raw_meta, dict):
                    meta = raw_meta
                else:
                    meta = {}

                endpoint_entry = {
                    "file": rec["file_path"],
                    "handler": rec["handler_name"],
                    "kind": rec.get("kind", "FUNCTION"),
                }
                # Route path and HTTP method live in metadata_json under
                # various keys depending on the framework (FastAPI, Flask, etc.)
                route_path = (
                    meta.get("route_path")
                    or meta.get("path")
                    or meta.get("url")
                )
                http_method = (
                    meta.get("http_method")
                    or meta.get("method")
                    or meta.get("methods")  # Flask uses a list here
                )
                if route_path:
                    endpoint_entry["path"] = route_path
                if http_method:
                    # Normalise: Flask "methods" can be a list like ["GET"]
                    if isinstance(http_method, list):
                        http_method = ", ".join(m.upper() for m in http_method)
                    endpoint_entry["method"] = str(http_method).upper()
                if rec.get("purpose"):
                    endpoint_entry["purpose"] = rec["purpose"]
                if rec.get("code_snippet"):
                    endpoint_entry["snippet"] = rec["code_snippet"]
                api_endpoints.append(endpoint_entry)

    # Deduplicate
    ctx["files"] = list(dict.fromkeys(all_files))
    ctx["main_languages"] = list(dict.fromkeys(all_langs))
    ctx["dependencies"] = list(dict.fromkeys(all_deps))
    ctx["tech_stack"] = list(dict.fromkeys(all_deps))  # alias
    ctx["key_features"] = list(dict.fromkeys(all_features))[:20]
    ctx["core_components"] = core_components[:10]
    ctx["directory_structure"] = build_directory_tree(ctx["files"])
    ctx["api_endpoints"] = api_endpoints[:40]
    if api_endpoints:
        ctx["has_api_confirmed"] = True
        ctx["has_api"] = True # also set the legacy flag for consistency

    # Simple package-manager heuristic
    file_names = [f.rsplit("/", 1)[-1] if "/" in f else f for f in all_files]
    if "requirements.txt" in file_names or "setup.py" in file_names:
        ctx["package_manager"] = "pip"
    elif "pyproject.toml" in file_names:
        ctx["package_manager"] = "poetry"
    elif "package.json" in file_names:
        ctx["package_manager"] = "npm"
    elif "Cargo.toml" in file_names:
        ctx["package_manager"] = "cargo"
    elif "go.mod" in file_names:
        ctx["package_manager"] = "go"
    elif "pom.xml" in file_names:
        ctx["package_manager"] = "maven"
    else:
        ctx["package_manager"] = "unknown"

    # Detect project types
    deps_lower = {d.lower() for d in all_deps}
    if ctx["has_api"]:
        ctx["project_types"].append("api")
    if ctx["has_cli"]:
        ctx["project_types"].append("cli")
    if deps_lower & {"react", "vue", "angular", "next", "svelte"}:
        ctx["project_types"].append("frontend")
    if any(
        kw in f.lower()
        for f in all_files
        for kw in ("dockerfile", "terraform", ".tf", "helm")
    ):
        ctx["project_types"].append("infrastructure")
    if not ctx["project_types"]:
        ctx["project_types"].append("library")

    return ctx


# ---------------------------------------------------------------------- #
# Context digest (compact summary for LLM gap-fill)                       #
# ---------------------------------------------------------------------- #

# Canonical implementation lives in tool_utils; re-export for
# backward-compatible imports.
from ..tool_utils import build_context_digest  # noqa: F401


# ---------------------------------------------------------------------- #
# Project-scope enrichment                                                #
# ---------------------------------------------------------------------- #

async def enrich_with_project_scope(
    context: RepositoryContext,
    repository_id: str,
) -> RepositoryContext:
    """Fetch sibling repos & project metadata and merge into context."""
    try:
        from ....infrastructure.persistence.relational_db.repository_store import RepositoryStore

        def _get_repo():
            return RepositoryStore.get_repository(repository_id)
        
        try:
            repo = await asyncio.wait_for(asyncio.to_thread(_get_repo), timeout=15.0)
        except Exception as exc:
            logger.warning("Failed to fetch repository for %s: %s", repository_id, exc)
            repo = None
        
        if not repo or not repo.get("project_id"):
            logger.warning(
                "project_scope=True but no project found for repo %s", repository_id
            )
            return context

        project_id = repo["project_id"]
        
        def _get_siblings():
            return RepositoryStore.get_project_repositories(project_id)
        
        try:
            siblings = await asyncio.wait_for(asyncio.to_thread(_get_siblings), timeout=15.0)
        except Exception as exc:
            logger.warning("Failed to fetch project repositories: %s", exc)
            siblings = []
        
        # exclude self
        siblings = [s for s in siblings if s.get("id") != repo.get("id")]

        context["project_id"] = project_id
        context["sibling_repositories"] = siblings
        logger.info(
            "Project-scope enrichment: project=%s, siblings=%d",
            project_id,
            len(siblings),
        )
    except Exception:
        logger.exception("Failed to enrich context with project scope")
    return context
