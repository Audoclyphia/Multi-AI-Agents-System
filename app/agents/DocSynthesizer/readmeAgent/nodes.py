"""Node functions for README generation workflow."""

import logging
from typing import Dict, Any, List
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig

from .state import ReadmeAgentState, RepositoryContext, ReadmeSection
from .prompts import (
    build_system_prompt,
    build_full_readme_prompt,
    build_validation_prompt,
    CONTEXT_ANALYSIS_PROMPT
)
from .tools import ProjectDetectorTool, BadgeDetectorTool

logger = logging.getLogger(__name__)


async def _enrich_with_project_scope(
    context: RepositoryContext,
    repository_id: str,
) -> RepositoryContext:
    """If project_scope is requested, fetch sibling repos & project metadata
    from the relational DB and merge them into *context*.

    Fails gracefully: on any error the context is returned unchanged.
    """
    try:
        from ....infrastructure.persistence.relational_db.database_service import (
            get_project_for_repository,
            get_sibling_repositories,
        )

        project = await get_project_for_repository(repository_id)
        if project:
            context["project_name"] = project.get("name")
            context["project_description"] = project.get("description")

            siblings = await get_sibling_repositories(
                repository_id, include_self=False
            )
            context["sibling_repositories"] = siblings or []
            logger.info(
                "Project-scope enrichment: project=%s, siblings=%d",
                context["project_name"],
                len(context["sibling_repositories"]),
            )
        else:
            logger.warning(
                "project_scope=True but no project found for repo %s",
                repository_id,
            )
    except Exception:
        logger.exception("Failed to enrich context with project scope")

    return context


async def gather_context_node(
    state: ReadmeAgentState,
    config: RunnableConfig
) -> Dict[str, Any]:
    """
    Query knowledge graph for repository context.
    
    Uses ProjectDetectorTool to gather full context including:
    - Repository structure
    - Languages and dependencies
    - CLI/API/Test detection
    - Package manager detection
    
    When ``project_scope`` is True in the README config the node also
    queries the relational DB for sibling repositories and project
    metadata so the generated README can cover the whole project.
    """
    project_detector: ProjectDetectorTool = config.get("configurable", {}).get("project_detector")
    badge_detector: BadgeDetectorTool = config.get("configurable", {}).get("badge_detector")
    repository_id = state["repository_id"]
    
    if project_detector is None:
        # Fallback to empty context if no tools provided
        context: RepositoryContext = {
            "name": "Unknown",
            "description": "No description available",
            "tech_stack": [],
            "main_languages": [],
            "entry_points": [],
            "files": [],
            "dependencies": [],
            "key_features": [],
            "has_cli": False,
            "has_api": False,
            "has_tests": False,
            "license_type": "Unknown",
            "package_manager": "Unknown",
            "scripts": {},
            "config_files": [],
            "project_types": ["library"],
            "detected_badges": [],
        }
    else:
        # Use tool to gather context from KG
        context = await project_detector.gather_full_context(repository_id)
        
        # Detect badges if badge detector available
        if badge_detector:
            badge_result = badge_detector.detect_badges(context, state.get("config", {}))
            context["detected_badges"] = badge_result.get("badges", [])
            if badge_result.get("guidance"):
                context["badge_guidance"] = badge_result["guidance"]

    # ---- Project-scope enrichment ----
    readme_config = state.get("config", {})
    if readme_config.get("project_scope", False):
        context = await _enrich_with_project_scope(context, repository_id)
    
    return {
        "repository_context": context,
        "current_step": "analyze"
    }


async def analyze_repository_node(
    state: ReadmeAgentState,
    config: RunnableConfig
) -> Dict[str, Any]:
    """
    Analyze repository to identify key documentation points.
    
    Uses LLM to analyze the context and extract additional insights
    for better README generation.
    """
    llm = config.get("configurable", {}).get("llm")
    context = state["repository_context"]
    
    if llm is None:
        # Skip analysis if no LLM
        return {
            "repository_context": context,
            "current_step": "plan_sections"
        }
    
    # Build repository data string from context
    files_str = ", ".join((context.get("files") or [])[:20])
    
    repository_data = f"""
- Name: {context.get('name') or 'Unknown'}
- Description: {context.get('description') or 'N/A'}
- Languages: {', '.join(context.get('main_languages', []))}
- Tech Stack: {', '.join(context.get('tech_stack', []))}
- Dependencies: {', '.join(context.get('dependencies', [])[:20])}
- Has CLI: {context.get('has_cli', False)}
- Has API: {context.get('has_api', False)}
- Has Tests: {context.get('has_tests', False)}
- Project Types: {', '.join(context.get('project_types', ['library']))}
- Package Manager: {context.get('package_manager') or 'Unknown'}
- Files: {files_str}
"""
    
    messages = [
        SystemMessage(content="You are a technical analyst. Analyze repositories to identify key features and documentation needs."),
        HumanMessage(content=CONTEXT_ANALYSIS_PROMPT.format(repository_data=repository_data))
    ]
    
    try:
        response = await llm.ainvoke(messages)
        
        # Extract features from analysis
        analysis = response.content
        features = []
        if "features" in analysis.lower():
            lines = analysis.split("\n")
            for line in lines:
                line = line.strip()
                if line.startswith("-") or line.startswith("•"):
                    features.append(line.lstrip("-•").strip())
        
        enhanced_context = {**context}
        if features:
            enhanced_context["key_features"] = features[:10]
        
        return {
            "repository_context": enhanced_context,
            "current_step": "plan_sections"
        }
    except Exception:
        return {
            "repository_context": context,
            "current_step": "plan_sections"
        }


async def plan_sections_node(
    state: ReadmeAgentState,
    config: RunnableConfig
) -> Dict[str, Any]:
    """
    Plan which sections to include based on config and context.
    
    Filters sections based on:
    - User configuration (sections list)
    - Repository context (has_cli, has_api, has_tests)
    """
    from .state import ALL_AVAILABLE_SECTIONS
    
    readme_config = state["config"]
    context = state.get("repository_context", {})
    
    configured_sections = readme_config.get("sections") or ALL_AVAILABLE_SECTIONS
    planned_sections = list(configured_sections)
    
    # Filter based on repository context
    if not context.get("has_cli", False) and "cli_reference" in planned_sections:
        planned_sections.remove("cli_reference")
    
    if not context.get("has_api", False) and "api" in planned_sections:
        planned_sections.remove("api")
    
    if not context.get("has_tests", False) and "testing" in planned_sections:
        planned_sections.remove("testing")

    # project_overview only makes sense when project_scope is enabled
    if not readme_config.get("project_scope", False) and "project_overview" in planned_sections:
        planned_sections.remove("project_overview")
    
    # Validate sections exist
    valid_sections = [s for s in planned_sections if s in ALL_AVAILABLE_SECTIONS]
    
    return {
        "planned_sections": valid_sections,
        "current_step": "generate_sections"
    }


async def generate_sections_node(
    state: ReadmeAgentState,
    config: RunnableConfig
) -> Dict[str, Any]:
    """
    Generate the full README in a single LLM call.

    All planned section instructions are bundled into one prompt so the
    model produces a cohesive document with natural cross-references
    between sections.  This replaces the previous loop of N separate
    calls (one per section) and the subsequent assemble step.
    """
    llm = config.get("configurable", {}).get("llm")
    readme_config = state["config"]
    context = state.get("repository_context", {})
    planned_sections = state.get("planned_sections", [])

    if llm is None:
        # Fallback: build a stub README when no LLM is available
        parts = [
            f"## {s.replace('_', ' ').title()}\n\nContent for {s}."
            for s in planned_sections
        ]
        return {
            "readme_content": "\n\n".join(parts),
            "current_step": "validate",
        }

    system_prompt = build_system_prompt(readme_config)
    user_prompt = build_full_readme_prompt(planned_sections, readme_config, context)

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=user_prompt),
    ]

    try:
        response = await llm.ainvoke(messages)
        readme_content = response.content.strip()
    except Exception as e:
        # Degrade gracefully — return a skeleton so validate can still run
        parts = [
            f"## {s.replace('_', ' ').title()}\n\nError generating README: {e}"
            for s in planned_sections
        ]
        readme_content = "\n\n".join(parts)

    return {
        "readme_content": readme_content,
        "current_step": "validate",
    }


async def validate_readme_node(
    state: ReadmeAgentState,
    config: RunnableConfig
) -> Dict[str, Any]:
    """
    Validate and refine the README.
    
    Uses LLM to review and improve the assembled README
    based on the configuration requirements.
    """
    llm = config.get("configurable", {}).get("llm")
    readme = state.get("readme_content", "")
    readme_config = state["config"]
    
    if llm is None or not readme:
        return {
            "readme_content": readme,
            "current_step": "complete"
        }
    
    validation_prompt = build_validation_prompt(readme_config)
    
    messages = [
        SystemMessage(content=validation_prompt),
        HumanMessage(content=f"Review and improve this README:\n\n{readme}")
    ]
    
    try:
        response = await llm.ainvoke(messages)
        validated_readme = response.content.strip()
    except Exception:
        validated_readme = readme
    
    return {
        "readme_content": validated_readme,
        "current_step": "complete"
    }