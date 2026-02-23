"""Node functions for README generation workflow."""

from typing import Dict, Any, List
from langchain_core.messages import HumanMessage, SystemMessage

from .state import ReadmeAgentState, RepositoryContext, ReadmeSection
from .prompts import (
    build_system_prompt,
    build_section_generation_prompt,
    build_validation_prompt,
    CONTEXT_ANALYSIS_PROMPT
)
from .tools import ProjectDetectorTool, BadgeDetectorTool


async def gather_context_node(
    state: ReadmeAgentState,
    config: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Query knowledge graph for repository context.
    
    Uses ProjectDetectorTool to gather full context including:
    - Repository structure
    - Languages and dependencies
    - CLI/API/Test detection
    - Package manager detection
    """
    project_detector: ProjectDetectorTool = config.get("configurable", {}).get("project_detector")
    badge_detector: BadgeDetectorTool = config.get("configurable", {}).get("badge_detector")
    repository_id = state["repository_id"]
    
    if project_detector is None:
        # Fallback to mock context if no tools provided
        context: RepositoryContext = {
            "name": "sample-project",
            "description": "A sample project",
            "tech_stack": ["fastapi", "pydantic"],
            "main_languages": ["Python"],
            "entry_points": ["main.py"],
            "files": ["src/main.py", "src/utils.py"],
            "dependencies": ["fastapi", "pydantic"],
            "key_features": [],
            "has_cli": False,
            "has_api": True,
            "has_tests": True,
            "license_type": "MIT",
            "package_manager": "pip",
            "scripts": {},
            "config_files": [],
            "project_types": ["api"],  # plural to match RepositoryContext
            "detected_badges": [],
        }
    else:
        # Use tool to gather context from KG
        context = await project_detector.gather_full_context(repository_id)
        
        # Detect badges if badge detector available
        if badge_detector:
            context["detected_badges"] = badge_detector.detect_badges(context)
    
    return {
        "repository_context": context,
        "current_step": "analyze"
    }


async def analyze_repository_node(
    state: ReadmeAgentState,
    config: Dict[str, Any]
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
    files_str = ", ".join(context.get("files", [])[:20])
    
    repository_data = f"""
- Name: {context.get('name', 'Unknown')}
- Description: {context.get('description', 'N/A')}
- Languages: {', '.join(context.get('main_languages', []))}
- Tech Stack: {', '.join(context.get('tech_stack', []))}
- Dependencies: {', '.join(context.get('dependencies', [])[:20])}
- Has CLI: {context.get('has_cli', False)}
- Has API: {context.get('has_api', False)}
- Has Tests: {context.get('has_tests', False)}
- Project Types: {', '.join(context.get('project_types', ['library']))}
- Package Manager: {context.get('package_manager', 'Unknown')}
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
    config: Dict[str, Any]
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
    
    configured_sections = readme_config.get("sections", ALL_AVAILABLE_SECTIONS)
    planned_sections = list(configured_sections)
    
    # Filter based on repository context
    if not context.get("has_cli", False) and "cli_reference" in planned_sections:
        planned_sections.remove("cli_reference")
    
    if not context.get("has_api", False) and "api" in planned_sections:
        planned_sections.remove("api")
    
    if not context.get("has_tests", False) and "testing" in planned_sections:
        planned_sections.remove("testing")
    
    # Validate sections exist
    valid_sections = [s for s in planned_sections if s in ALL_AVAILABLE_SECTIONS]
    
    return {
        "planned_sections": valid_sections,
        "current_step": "generate_sections"
    }


async def generate_sections_node(
    state: ReadmeAgentState,
    config: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Generate individual README sections.
    
    Iterates through planned sections and generates each one
    using the configured prompts and LLM.
    """
    llm = config.get("configurable", {}).get("llm")
    readme_config = state["config"]
    context = state.get("repository_context", {})
    planned_sections = state.get("planned_sections", [])
    
    if llm is None:
        # Return mock sections if no LLM
        sections = [
            {
                "name": section_name,
                "content": f"## {section_name.replace('_', ' ').title()}\n\nContent for {section_name}.",
                "order": order,
                "included": True
            }
            for order, section_name in enumerate(planned_sections, start=1)
        ]
        return {
            "sections": sections,
            "current_step": "assemble"
        }
    
    system_prompt = build_system_prompt(readme_config)
    sections: List[ReadmeSection] = []
    
    for order, section_name in enumerate(planned_sections, start=1):
        section_prompt = build_section_generation_prompt(
            section_name,
            readme_config,
            context
        )
        
        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=section_prompt)
        ]
        
        try:
            response = await llm.ainvoke(messages)
            content = response.content.strip()
        except Exception as e:
            content = f"## {section_name.replace('_', ' ').title()}\n\nError generating section: {str(e)}"
        
        sections.append({
            "name": section_name,
            "content": content,
            "order": order,
            "included": True
        })
    
    return {
        "sections": sections,
        "current_step": "assemble"
    }


async def assemble_readme_node(
    state: ReadmeAgentState,
    config: Dict[str, Any]
) -> Dict[str, Any]:
    """
    Assemble sections into final README.
    
    Combines all generated sections in order with proper spacing.
    """
    sections = state.get("sections", [])
    
    sorted_sections = sorted(sections, key=lambda s: s["order"])
    
    readme_parts = []
    for section in sorted_sections:
        if section.get("included", True) and section.get("content", "").strip():
            readme_parts.append(section["content"].strip())
    
    readme_content = "\n\n".join(readme_parts)
    
    return {
        "readme_content": readme_content,
        "current_step": "validate"
    }


async def validate_readme_node(
    state: ReadmeAgentState,
    config: Dict[str, Any]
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