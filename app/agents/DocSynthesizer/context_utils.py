"""Shared context helpers for DocSynthesizer family nodes."""

from __future__ import annotations

import json
from typing import Any, Dict, List, Optional, Tuple


def safe_json_loads(payload: Any) -> Any:
    """Best-effort JSON parse; return original payload when parsing fails."""
    if isinstance(payload, str):
        try:
            return json.loads(payload)
        except (json.JSONDecodeError, TypeError):
            return payload
    return payload


def extract_rows(payload: Any) -> List[Dict[str, Any]]:
    """Normalize list/dict/{rows:[...]} payloads into a list of dict rows."""
    parsed = safe_json_loads(payload)
    if isinstance(parsed, list):
        return [row for row in parsed if isinstance(row, dict)]
    if isinstance(parsed, dict):
        rows = parsed.get("rows")
        if isinstance(rows, list):
            return [row for row in rows if isinstance(row, dict)]
        return [parsed]
    return []


def find_context_chunk(
    chunks: List[Dict[str, Any]],
    *,
    source: Optional[str] = None,
    query: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Return first chunk matching source/query filters."""
    for chunk in chunks:
        if source and chunk.get("source") != source:
            continue
        if query and chunk.get("query") != query:
            continue
        return chunk
    return None


def normalise_path(path: Any) -> str:
    """Normalize path separators and surrounding whitespace."""
    if not path:
        return ""
    return str(path).replace("\\", "/").strip()


def merge_entry_point_details(
    entry_points: List[Any],
    detail_rows: List[Dict[str, Any]],
) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Merge path-only entry points and snippet-rich detail rows by normalized path."""
    merged: Dict[str, Dict[str, Any]] = {}

    for raw_path in entry_points or []:
        path = normalise_path(raw_path)
        if path:
            merged[path] = {"file_path": path}

    for row in detail_rows:
        path = normalise_path(row.get("file_path") or row.get("path"))
        if not path:
            continue
        item = dict(merged.get(path) or {"file_path": path})
        for key in ("name", "kind", "purpose", "feature_domain", "code_snippet"):
            value = row.get(key)
            if value:
                item[key] = value
        merged[path] = item

    merged_paths = sorted(merged.keys())
    merged_details = [merged[path] for path in merged_paths]
    return merged_paths, merged_details
