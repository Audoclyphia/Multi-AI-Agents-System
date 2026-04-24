"""Shared utilities for KG query optimization across all agents.

These utilities help agents leverage existing KG node metadata to avoid
redundant knowledge graph queries.
"""

from typing import List, Dict, Set, Any


def extract_node_metadata(nodes: List[Any]) -> Dict[str, Set]:
    """Extract available metadata from KG nodes (supports dicts and Pydantic models).

    Returns:
        Dict containing sets of available metadata fields
    """
    metadata = {
        "languages": set(),
        "feature_domains": set(),
        "file_paths": set(),
        "kinds": set(),
        "purposes": set()
    }

    for node in nodes:
        if isinstance(node, dict):
            file_path = node.get("file_path")
            language = node.get("language")
            kind = node.get("kind")
            summary = node.get("summary")
            purpose = (summary.get("purpose") if isinstance(summary, dict) else None) or node.get("summary_purpose")
            feature_domain = (summary.get("feature_domain") if isinstance(summary, dict) else None) or node.get("summary_feature_domain")
        else:
            file_path = getattr(node, "file_path", None)
            language = getattr(node, "language", None)
            kind = getattr(node, "kind", None)
            summary = getattr(node, "summary", None)
            purpose = getattr(summary, "purpose", None) if summary else getattr(node, "summary_purpose", None)
            feature_domain = getattr(summary, "feature_domain", None) if summary else getattr(node, "summary_feature_domain", None)

        if file_path:
            metadata["file_paths"].add(file_path)
        if language:
            metadata["languages"].add(language)
        if kind:
            # Handle Enum
            metadata["kinds"].add(getattr(kind, "value", str(kind)))
        if purpose:
            metadata["purposes"].add(purpose)
        if feature_domain:
            metadata["feature_domains"].add(feature_domain)

    return metadata


def has_sufficient_file_metadata(file_paths: List[str], available_metadata: Dict, threshold: float = 0.7) -> bool:
    """Check if available metadata is sufficient to skip file detail queries.

    Args:
        file_paths: List of file paths to check
        available_metadata: Metadata from extract_node_metadata()
        threshold: Minimum ratio of files with sufficient metadata (0.0-1.0)

    Returns:
        True if KG query can be skipped, False otherwise
    """
    if not file_paths:
        return False

    files_with_metadata = 0
    for file_path in file_paths:
        # Check if this file has basic metadata available in the extracted sets
        if file_path in available_metadata["file_paths"]:
            files_with_metadata += 1

    return files_with_metadata >= len(file_paths) * threshold


def build_file_context_from_nodes(file_paths: List[str], nodes: List[Any]) -> List[Dict]:
    """Build file context from existing node metadata.

    Returns context similar to changed_files_detail query results.
    """
    context = []

    for file_path in file_paths:
        file_info = {"file_path": file_path}

        # Find nodes for this file path
        for node in nodes:
            if isinstance(node, dict):
                n_path = node.get("file_path")
                language = node.get("language")
                summary = node.get("summary")
                purpose = (summary.get("purpose") if isinstance(summary, dict) else None) or node.get("summary_purpose")
                feature_domain = (summary.get("feature_domain") if isinstance(summary, dict) else None) or node.get("summary_feature_domain")
                children = node.get("children") or []
            else:
                n_path = getattr(node, "file_path", None)
                language = getattr(node, "language", None)
                summary = getattr(node, "summary", None)
                purpose = getattr(summary, "purpose", None) if summary else getattr(node, "summary_purpose", None)
                feature_domain = getattr(summary, "feature_domain", None) if summary else getattr(node, "summary_feature_domain", None)
                children = getattr(node, "children", [])

            if n_path == file_path:
                if language:
                    file_info["language"] = language
                if purpose:
                    file_info["purpose"] = purpose
                if feature_domain:
                    file_info["feature_domain"] = feature_domain
                if children:
                    file_info["children"] = children
                break

        context.append(file_info)

    return context