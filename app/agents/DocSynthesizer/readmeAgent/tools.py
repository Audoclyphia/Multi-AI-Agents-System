"""Agentic tools for README generation — shared KG toolchain + badges.

Public API
----------
``create_readme_tools(kg_client, embed_model)``
    Factory that returns ``List[BaseTool]`` ready for ``bind_tools``.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from app.agents.DocSynthesizer.graph_tools import KGContext, build_common_kg_tools


def create_readme_tools(
    kg_client: Optional[Any] = None,
    embed_model: Optional[Any] = None,
    vector_index_name: str = "kg_node_embeddings",
) -> List:
    """Create LangChain tools for README agentic retrieval."""

    ctx = KGContext(kg_client, embed_model, vector_index_name)
    return build_common_kg_tools(ctx)


# ============================================================================
# Badge Detector (pure function — not an LLM tool)
# ============================================================================

_BADGE_DOCS_URL = "https://shields.io/badges/read-the-docs"


def detect_badges(
    context: Dict[str, Any],
    config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return ``{"badges": [...], "guidance": "..."}``.

    Detects and generates shields.io badge markdown from repository context.
    """
    badges: List[str] = []
    guidance = (
        "Badge syntax via shields.io; see {}. "
        "Keep colors/logos aligned with project tech."
    ).format(_BADGE_DOCS_URL)

    cfg_include = None
    custom_badges: List[str] = []
    if config:
        cfg_include = config.get("include_badges")
        custom_badges = config.get("custom_badges") or []

    if cfg_include == "custom" and custom_badges:
        badges.extend(custom_badges)
        return {"badges": badges, "guidance": guidance}

    license_type = context.get("license_type")
    if license_type:
        badges.append(
            f"![License](https://img.shields.io/badge/license-{license_type}-blue)"
        )

    languages = [lang.lower() for lang in context.get("main_languages", [])]
    tech_stack = [t.lower() for t in context.get("tech_stack", [])]

    if any("python" in lang for lang in languages):
        badges.append(
            "![Python](https://img.shields.io/badge/Python-3.8%2B-blue?logo=python)"
        )
    if any(x in languages for x in ("javascript", "typescript")):
        badges.append(
            "![Node](https://img.shields.io/badge/Node-18%2B-green?logo=node.js)"
        )
    if any("react" in t for t in tech_stack):
        badges.append(
            "![React](https://img.shields.io/badge/React-latest-61DAFB?logo=react)"
        )
    if any("fastapi" in t for t in tech_stack):
        badges.append(
            "![FastAPI](https://img.shields.io/badge/FastAPI-ready-009688?logo=fastapi)"
        )
    if any("docker" in t for t in tech_stack):
        badges.append(
            "![Docker](https://img.shields.io/badge/Docker-enabled-2496ED?logo=docker)"
        )
    if context.get("has_tests"):
        badges.append(
            "![Tests](https://img.shields.io/badge/tests-available-brightgreen)"
        )

    if cfg_include == "custom" and custom_badges:
        badges.extend(custom_badges)

    return {"badges": badges, "guidance": guidance}
