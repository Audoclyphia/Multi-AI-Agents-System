"""Agentic tools for README generation — shared KG toolchain + badges.

Public API
----------
``create_readme_tools(kg_client, embed_model)``
    Factory that returns ``List[BaseTool]`` ready for ``bind_tools``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.agents.DocSynthesizer.graph_tools import KGContext, build_common_kg_tools


from langchain_core.tools import tool
from app.infrastructure.knowledge_graph import queries as kg_queries
from app.agents.DocSynthesizer.tool_utils import truncate_rows

def create_readme_tools(
    kg_client: Optional[Any] = None,
    embed_model: Optional[Any] = None,
    vector_index_name: str = "kg_node_embeddings",
) -> List:
    """Create LangChain tools for README agentic retrieval."""

    ctx = KGContext(kg_client, embed_model, vector_index_name)
    tools = build_common_kg_tools(ctx)

    @tool
    async def get_function_logic(
        node_uri: str,
    ) -> str:
        """Fetch all enclosed FUNCTION implementations for a given FILE or CLASS URI.
        
        Since FILE and CLASS nodes only contain structural outlines (signatures and attributes),
        use this tool when you need to see the actual execution logic (e.g., inside methods to write
        "Usage" or "Getting Started" tutorials).
        
        Args:
            node_uri: The URI of the FILE or CLASS node.
        """
        q = kg_queries.get_function_implementations()
        
        rows = await ctx.execute(q, {"uri": node_uri})
        return truncate_rows(rows, text_limit=None)

    @tool
    async def fetch_cross_repo_topology(repo_id: str) -> Dict[str, Any]:
        """Fetch outbound and inbound cross-repo edges for a given repository."""
        outbound_query = kg_queries.get_cross_repo_outbound_edges()
        inbound_query = kg_queries.get_cross_repo_inbound_edges()

        outbound_rows = await ctx.execute(outbound_query, {"repo_id": repo_id})
        inbound_rows = await ctx.execute(inbound_query, {"repo_id": repo_id})

        if not outbound_rows and not inbound_rows:
            return {}

        topology = {"cross_repo_topology": {}}
        if outbound_rows:
            topology["cross_repo_topology"]["outbound"] = [
                {
                    "target_repo": row.get("target_repo_id"),
                    "target_name": row.get("target_name"),
                    "call_type": row.get("call_type"),
                    "from": row.get("from_file")
                }
                for row in outbound_rows
            ]
        if inbound_rows:
            topology["cross_repo_topology"]["inbound"] = [
                {
                    "source_repo": row.get("source_repo_id"),
                    "source_name": row.get("source_name"),
                    "call_type": row.get("call_type"),
                    "to": row.get("to_file")
                }
                for row in inbound_rows
            ]
        return topology

    return tools + [get_function_logic, fetch_cross_repo_topology]


# ============================================================================
# Badge Detector (pure function — not an LLM tool)
# ============================================================================

_BADGE_DOCS_URL = "https://shields.io/badges/read-the-docs"


def detect_badges(
    context: Dict[str, Any],
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return ``{"badges": [...], "guidance": "..."}``.

    Detects shields.io badges that can be determined *deterministically* from
    repository metadata (license, CI presence, package registry, test status).

    Technology-specific badges (language versions, frameworks, etc.) are left
    to the LLM via the guidance string — it already has ``tech_stack``,
    ``main_languages``, and ``dependencies`` in its context and can make
    better choices than a hardcoded list.
    """
    badges: List[str] = []
    guidance = (
        "Badge syntax via shields.io; see {}. "
        "Keep colors/logos aligned with project tech. "
        "Add technology-specific badges for languages, frameworks, and tools "
        "found in the repository context (tech_stack, main_languages, dependencies) "
        "using https://img.shields.io/badge/<label>-<message>-<color>.svg?logo=<name>. "
        "Use '_' for spaces and '--' for literal hyphens in label/message text."
    ).format(_BADGE_DOCS_URL)

    cfg_include = None
    custom_badges: List[str] = []
    if config:
        cfg_include = config.get("include_badges")
        custom_badges = config.get("custom_badges") or []

    if cfg_include == "none":
        return {"badges": [], "guidance": guidance}

    if cfg_include == "custom":
        badges.extend(custom_badges)
        return {"badges": badges, "guidance": guidance}

    # --- DETECTED: deterministic badges only ---

    repo_name = context.get("name", "")
    license_type = context.get("license_type")
    all_files_lower = [f.lower() for f in context.get("files", [])]
    languages = [lang.lower() for lang in context.get("main_languages", [])]

    # License
    if license_type:
        safe_license = str(license_type).replace(" ", "_").replace("-", "--")
        badges.append(
            f"![License](https://img.shields.io/badge/license-{safe_license}-blue.svg)"
        )

    # CI/CD — GitHub Actions
    if any(".github/workflows" in f for f in all_files_lower):
        badges.append(
            "![CI](https://img.shields.io/badge/build-passing-brightgreen.svg?logo=github-actions)"
        )

    # PyPI — only if Python + package config present
    has_pypi_config = any(
        f.endswith(("pyproject.toml", "setup.py", "setup.cfg"))
        for f in all_files_lower
    )
    if any("python" in lang for lang in languages) and has_pypi_config and repo_name:
        badges.append(
            f"![PyPI](https://img.shields.io/pypi/v/{repo_name}.svg?logo=pypi&logoColor=white)"
        )

    # npm — only if JS/TS + package.json present
    has_package_json = any(f.endswith("package.json") for f in all_files_lower)
    if any(x in languages for x in ("javascript", "typescript")) and has_package_json and repo_name:
        badges.append(
            f"![npm](https://img.shields.io/npm/v/{repo_name}.svg?logo=npm)"
        )

    # Tests
    if context.get("has_tests"):
        badges.append(
            "![Tests](https://img.shields.io/badge/tests-passing-brightgreen.svg)"
        )
        has_coverage_config = any(
            kw in f for f in all_files_lower
            for kw in (".coveragerc", "codecov.yml", ".codecov", "coverage.xml")
        )
        if has_coverage_config:
            badges.append(
                "![Coverage](https://img.shields.io/badge/coverage-checked-informational.svg?logo=codecov)"
            )

    return {"badges": badges, "guidance": guidance}
