"""
Heuristic helper functions for documentation generation based on KG node counts.
"""

from app.config.settings import get_settings


def classify_repo_size(total_nodes: int) -> str:
    """Classify repository size based on total node count.
    
    Uses normalized thresholds: ≤60 (tiny), 60-100 (small), 100-270 (medium), ≥270 (large)
    
    Args:
        total_nodes: Total number of KG nodes in the repository
        
    Returns:
        Size classification: "tiny", "small", "medium", or "large"
    """
    settings = get_settings().documentation_heuristics
    
    if total_nodes <= settings.tiny_repo_max_nodes:
        return "tiny"
    elif total_nodes <= settings.small_repo_max_nodes:
        return "small"
    elif total_nodes <= settings.medium_repo_max_nodes:
        return "medium"
    else:
        return "large"


def get_max_diagrams_for_repo(total_nodes: int, code_nodes: int) -> int:
    """Get maximum number of diagrams allowed for a repository.
    
    README is always generated separately and not counted in this limit.
    Config-only repos (no code nodes) get 0 diagrams.
    Tiny repos with code get at least 1 class diagram.
    
    Args:
        total_nodes: Total number of KG nodes in the repository
        code_nodes: Number of CLASS/FUNCTION/INTERFACE nodes
        
    Returns:
        Maximum number of diagrams allowed
    """
    settings = get_settings().documentation_heuristics
    
    # Edge case: not enough code nodes for any diagrams
    if code_nodes < settings.min_code_nodes_for_diagrams:
        return 0
    
    size = classify_repo_size(total_nodes)
    
    caps = {
        "tiny": settings.tiny_repo_max_diagrams,
        "small": settings.small_repo_max_diagrams,
        "medium": settings.medium_repo_max_diagrams,
        "large": settings.large_repo_max_diagrams,
    }
    
    return caps.get(size, settings.small_repo_max_diagrams)


def get_max_markdowns_for_repo(total_nodes: int) -> int:
    """Get maximum number of additional markdown files allowed for a repository.
    
    README is always generated separately and not counted in this limit.
    
    Args:
        total_nodes: Total number of KG nodes in the repository
        
    Returns:
        Maximum number of additional markdown files allowed
    """
    settings = get_settings().documentation_heuristics
    size = classify_repo_size(total_nodes)
    
    caps = {
        "tiny": settings.tiny_repo_max_markdowns,
        "small": settings.small_repo_max_markdowns,
        "medium": settings.medium_repo_max_markdowns,
        "large": settings.large_repo_max_markdowns,
    }
    
    return caps.get(size, settings.small_repo_max_markdowns)


def should_generate_docs(total_nodes: int, code_nodes: int) -> bool:
    """Determine if any documentation should be generated.
    
    Returns False only for truly empty repos (0 nodes).
    Config-only repos (0 code nodes) still get README.
    
    Args:
        total_nodes: Total number of KG nodes in the repository
        code_nodes: Number of CLASS/FUNCTION/INTERFACE nodes
        
    Returns:
        True if documentation should be generated, False otherwise
    """
    # Empty repo: no nodes at all
    if total_nodes == 0:
        return False
    
    return True


def get_min_diagrams_for_repo(total_nodes: int, code_nodes: int) -> int:
    """Get minimum number of diagrams required for a repository.
    
    Returns 0 if not enough code nodes for diagrams.
    Minimums are flexible - LLM decides diagram types based on repo structure.
    
    Args:
        total_nodes: Total number of KG nodes in the repository
        code_nodes: Number of CLASS/FUNCTION/INTERFACE nodes
        
    Returns:
        Minimum number of diagrams required
    """
    settings = get_settings().documentation_heuristics
    
    # Edge case: not enough code nodes for any diagrams
    if code_nodes < settings.min_code_nodes_for_diagrams:
        return 0
    
    size = classify_repo_size(total_nodes)
    
    mins = {
        "tiny": settings.tiny_repo_min_diagrams,
        "small": settings.small_repo_min_diagrams,
        "medium": settings.medium_repo_min_diagrams,
        "large": settings.large_repo_min_diagrams,
    }
    
    return mins.get(size, 1)


def get_min_markdowns_for_repo(total_nodes: int) -> int:
    """Get minimum number of additional markdown files required for a repository.
    
    README is always generated separately and not counted in this limit.
    
    Args:
        total_nodes: Total number of KG nodes in the repository
        
    Returns:
        Minimum number of additional markdown files required
    """
    settings = get_settings().documentation_heuristics
    size = classify_repo_size(total_nodes)
    
    mins = {
        "tiny": settings.tiny_repo_min_markdowns,
        "small": settings.small_repo_min_markdowns,
        "medium": settings.medium_repo_min_markdowns,
        "large": settings.large_repo_min_markdowns,
    }
    
    return mins.get(size, 0)
