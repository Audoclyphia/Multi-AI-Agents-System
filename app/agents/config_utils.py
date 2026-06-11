"""Configuration utilities for extracting and normalizing user configurations.

Extracts agent-specific configs from task_data["agent_configs"] and converts
them to the format expected by each agent.
"""

from typing import Any, Dict, List, Optional


def extract_readme_config(agent_configs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract and normalize README agent configuration.
    
    Args:
        agent_configs: The agent_configs dict from task_data
        
    Returns:
        README config dict or None
    """
    readme_config = agent_configs.get("readme")
    if not readme_config:
        return None
    
    # Normalize to agent's expected format
    normalized = {}
    
    if "audience" in readme_config:
        normalized["audience"] = readme_config["audience"]
    if "goal" in readme_config:
        normalized["goal"] = readme_config["goal"]
    if "verbosity" in readme_config:
        normalized["verbosity"] = readme_config["verbosity"]
    if "tone" in readme_config:
        normalized["tone"] = readme_config["tone"]
    if "include_badges" in readme_config:
        normalized["include_badges"] = readme_config["include_badges"]
    if "sections" in readme_config:
        normalized["sections"] = readme_config["sections"]
    if "custom_markdowns" in readme_config:
        normalized["custom_markdowns"] = readme_config["custom_markdowns"]
    
    return normalized if normalized else None


def extract_uml_config(agent_configs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract and normalize UML agent configuration.
    
    Args:
        agent_configs: The agent_configs dict from task_data
        
    Returns:
        UML config dict with diagrams or None
    """
    # Check if 'uml' key exists in agent_configs
    if "uml" not in agent_configs:
        return None
    
    uml_config = agent_configs.get("uml")
    
    # User can disable diagrams by setting uml to null
    if uml_config is None:
        return {"diagrams": {}}
    
    # Convert list of diagram specs to dict keyed by generated IDs
    if isinstance(uml_config, list):
        diagrams = {}
        for idx, spec in enumerate(uml_config):
            if not isinstance(spec, dict):
                continue
            # Generate key from type and title
            diagram_type = spec.get("type", "diagram")
            title = spec.get("title", f"diagram_{idx}")
            # Create key like: architecture_system_architecture or class_domain_models
            key = f"{diagram_type}_{title}".lower().replace(" ", "_").replace("-", "_")
            
            normalized_spec = {}
            if "type" in spec:
                normalized_spec["type"] = spec["type"]
            if "title" in spec:
                normalized_spec["title"] = spec["title"]
            if "include_in_readme" in spec:
                normalized_spec["include_in_readme"] = spec["include_in_readme"]
            
            diagrams[key] = normalized_spec
        
        return {"diagrams": diagrams}
    
    return None


def extract_comment_config(agent_configs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract and normalize Comment agent configuration.
    
    Args:
        agent_configs: The agent_configs dict from task_data
        
    Returns:
        Comment config dict or None
    """
    comment_config = agent_configs.get("comments")
    if not comment_config:
        return None
    
    normalized = {}
    
    if "comment_style" in comment_config:
        normalized["comment_style"] = comment_config["comment_style"]
    if "verbosity" in comment_config:
        normalized["verbosity"] = comment_config["verbosity"]
    if "comment_public_only" in comment_config:
        normalized["comment_public_only"] = comment_config["comment_public_only"]
    
    return normalized if normalized else None


def extract_api_config(agent_configs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract and normalize API agent configuration.
    
    Args:
        agent_configs: The agent_configs dict from task_data
        
    Returns:
        API config dict or None
    """
    api_config = agent_configs.get("api")
    if not api_config:
        return None
    
    normalized = {}
    
    if "output_format" in api_config:
        normalized["output_format"] = api_config["output_format"]
    
    return normalized if normalized else None


def extract_changelog_config(agent_configs: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """Extract and normalize Changelog agent configuration.
    
    Args:
        agent_configs: The agent_configs dict from task_data
        
    Returns:
        Changelog config dict or None
    """
    changelog_config = agent_configs.get("changelog")
    if not changelog_config:
        return None
    
    normalized = {}
    
    if "format_style" in changelog_config:
        normalized["format_style"] = changelog_config["format_style"]
    if "version" in changelog_config:
        normalized["version"] = changelog_config["version"]
    
    return normalized if normalized else None


def extract_user_prompt(agent_configs: Dict[str, Any]) -> Optional[str]:
    """Extract user prompt from agent configs.
    
    Args:
        agent_configs: The agent_configs dict from task_data
        
    Returns:
        User prompt string or None
    """
    return agent_configs.get("user_prompt")


def merge_documentation_configs(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    """Merge two documentation config dicts with override taking precedence.
    
    Override values replace base values at the same key, but nested fields
    in base are preserved if not present in override. This is a deep merge
    for nested dicts.
    
    Args:
        base: The base configuration dict
        override: The override configuration dict (takes precedence)
        
    Returns:
        Merged configuration dict
    """
    merged = dict(base)
    
    for key, override_value in override.items():
        if key in merged and isinstance(merged[key], dict) and isinstance(override_value, dict):
            # Deep merge for nested dicts
            merged[key] = {**merged[key], **override_value}
        else:
            # Override for non-dict values or new keys
            merged[key] = override_value
    
    return merged
