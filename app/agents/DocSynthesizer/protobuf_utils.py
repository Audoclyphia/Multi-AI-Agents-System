"""
DocSynthesizer tools.

Protobuf task analysis utilities kept as plain functions.
The legacy ``BaseAgentTool`` classes have been removed.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Union


def analyse_protobuf_task(
    task_data: Union[Dict, Any],
) -> Dict[str, Any]:
    """Analyse a protobuf task payload and extract key information.

    Accepts either a raw protobuf message or an already-converted dict.
    Returns a normalised analysis dictionary.
    """
    if hasattr(task_data, "SerializeToString"):
        task_dict = _protobuf_to_dict(task_data)
    elif isinstance(task_data, dict):
        task_dict = task_data
    elif hasattr(task_data, "__dict__"):
        task_dict = task_data.__dict__
    else:
        task_dict = dict(task_data)

    analysis: Dict[str, Any] = {
        "task_type": _extract_task_type(task_dict),
        "repository_info": _extract_repository_info(task_dict),
        "structure": task_dict.get("initialize_task", {}).get("structure", []),
        "package_info": task_dict.get("initialize_task", {}).get("package_info"),
        "config": _extract_config(task_dict),
    }

    if analysis["task_type"] == "update":
        analysis["changed_files"] = task_dict.get("update_task", {}).get("changed_files", [])
        analysis["commits"] = task_dict.get("update_task", {}).get("commits", [])

    return analysis


# -----------------------------------------------------------------------
# Internal helpers
# -----------------------------------------------------------------------

def _protobuf_to_dict(msg: Any) -> Dict[str, Any]:
    result: Dict[str, Any] = {}
    for field in msg.DESCRIPTOR.fields:
        value = getattr(msg, field.name)
        if field.label == field.LABEL_REPEATED:
            result[field.name] = list(value) if hasattr(value, "__iter__") else []
        elif field.type == field.TYPE_MESSAGE and hasattr(value, "DESCRIPTOR"):
            result[field.name] = _protobuf_to_dict(value)
        else:
            result[field.name] = value
    return result


def _extract_task_type(d: Dict) -> str:
    meta = d.get("metadata", {})
    if isinstance(meta, dict) and meta.get("task_type"):
        return str(meta["task_type"]).lower().replace("_task", "")
    if "initialize_task" in d:
        return "initialize"
    if "update_task" in d:
        return "update"
    return "unknown"


def _extract_repository_info(d: Dict) -> Dict[str, Any]:
    for key in ("repository", "initialize_task", "update_task"):
        src = d.get(key, {})
        if isinstance(src, dict):
            repo = src if "full_name" in src else src.get("repository", {})
        else:
            repo = getattr(src, "__dict__", {})
        if repo and isinstance(repo, dict) and repo.get("full_name"):
            return {
                "name": repo.get("name"),
                "full_name": repo.get("full_name"),
                "description": repo.get("description"),
                "language": repo.get("language"),
            }
    return {}


def _extract_config(d: Dict) -> Optional[Dict[str, Any]]:
    """Extract config reference from task payload.

    Since DocumentationConfig now lives in PostgreSQL, the proto only
    carries an optional ``config_id``.  This helper returns a dict with
    that reference (or None if absent).
    """
    for key in ("initialize_task", "update_task"):
        sub = d.get(key, {})
        if isinstance(sub, dict) and sub.get("config_id"):
            return {"config_id": sub["config_id"]}
    # Legacy fallback: inline config dict
    for path in ("config", "initialize_task.config", "update_task.config"):
        parts = path.split(".")
        val = d
        for p in parts:
            val = val.get(p, {}) if isinstance(val, dict) else {}
        if val and isinstance(val, dict):
            return val
    return None
