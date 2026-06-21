"""Shared helper utilities for DocSynthesizer sub-agent nodes.

DRY extraction of common functions used by both the README agent and
the UML Diagram agent.
"""

from __future__ import annotations

import json
import logging
from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Internal retrieval identifiers that must NEVER appear in any LLM-facing
# prompt.  Leaking these causes the LLM to model the retrieval pipeline
# itself (e.g. treating get_repository_overview as an application service).
# ---------------------------------------------------------------------------
_INTERNAL_SOURCES: frozenset = frozenset({
    "get_repository_overview",
    "get_cluster_summaries",
    "repository_dependencies",
    "relational",
    "semantic",
    "cypher_query",
    "get_node_code_snippets",
    "get_file_details",
    "semantic_search",
    "get_architecture_components",
    "service_components",
})

_INTERNAL_SOURCE_LABELS: dict = {
    "get_repository_overview": "Repository Structure",
    "get_cluster_summaries": "Feature Clusters",
    "repository_dependencies": "Dependencies",
    "relational": "Code Graph Data",
    "semantic": "Semantic Search Results",
    "cypher_query": "Code Graph Data",
    "get_node_code_snippets": "Code Snippets",
    "get_file_details": "File Details",
    "semantic_search": "Semantic Search Results",
    "get_architecture_components": "Architecture Components",
    "service_components": "Service Components",
}

# Batch query prefixes that look like tool calls and must be masked
_INTERNAL_BATCH_PREFIXES: tuple = (
    "get_repository_overview(",
    "get_cluster_summaries(",
    "repository_dependencies(",
    "batch:",
    "cypher_query(",
    "get_node_code_snippets(",
    "get_file_details(",
    "semantic_search(",
    "get_architecture_components(",
    "service_components(",
)


def _sanitize_source_label(source: str, name: str = "") -> str:
    """Return a safe display label for a context chunk's source field.

    Replaces internal tool identifiers with neutral content-type strings so
    they are never surfaced to the LLM as application entity names.
    """
    if not source or source == "?":
        return name.strip() or "Context"
    friendly = _INTERNAL_SOURCE_LABELS.get(source)
    if friendly:
        return friendly
    if source.lower() in _INTERNAL_SOURCES:
        return name.strip() or "Code Graph Data"
    return source


def _sanitize_query_label(query: str, source: str = "") -> str:
    """Return a safe display label for a context chunk's query field.

    Masks raw tool-call strings (e.g. ``get_repository_overview(repo_id)``) so
    the LLM never confuses retrieval method names with user application code.
    """
    q = (query or "").strip()
    if not q or q == "?":
        return ""
    for prefix in _INTERNAL_BATCH_PREFIXES:
        if q.lower().startswith(prefix.lower()):
            # Return the friendly source label instead
            return _INTERNAL_SOURCE_LABELS.get(source, "Code Graph Data")
    # Also mask any query that matches an internal source name exactly
    if q.lower() in _INTERNAL_SOURCES:
        return _INTERNAL_SOURCE_LABELS.get(q.lower(), "Code Graph Data")
    return q

_MAX_RESULT_ROWS = 60
# Default character limit applied to every plain-string value.
# Fields listed in _VERBATIM_KEYS are exempt so code snippets and purpose summaries
# are never clipped — the LLM needs the full text to generate correct documentation.
_DEFAULT_TEXT_LIMIT: int = 1000
_VERBATIM_KEYS: frozenset = frozenset({
    "code_snippet",
    "code_fragment",
    # Cluster / community purpose & feature-domain fields must never be truncated
    # so the LLM receives complete descriptions when generating documentation.
    "purpose",
    "summary_purpose",
    "feature_domain",
    "summary_feature_domain",
})


async def invoke_tool(tool_map: Dict, name: str, args: Dict) -> str:
    """Invoke a LangChain tool by name, returning a JSON string or error.

    Parameters
    ----------
    tool_map:
        Mapping of tool name → tool instance (built from ``config["configurable"]["tools"]``).
    name:
        Name of the tool to invoke.
    args:
        Keyword arguments forwarded to ``tool.ainvoke()``.
    """
    t = tool_map.get(name)
    if t is None:
        return json.dumps({"error": f"Tool '{name}' not found"})
    try:
        result = await t.ainvoke(args)
        return result if isinstance(result, str) else json.dumps(result, default=str)
    except Exception as exc:
        logger.warning("Tool %s failed: %s", name, exc)
        return json.dumps({"error": str(exc)})


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------

def _clean_value(
    v: Any,
    text_limit: Optional[int],
    key: Optional[str] = None,
) -> Any:
    """Recursively clean a single value.

    * Strips ``None`` items from lists.
    * Removes ``metadata`` and ``None``-valued keys from nested dicts.
    * Truncates long strings (skips keys listed in ``_VERBATIM_KEYS``).
    """
    if v is None:
        return None
    if isinstance(v, str):
        if text_limit and key not in _VERBATIM_KEYS and len(v) > text_limit:
            return v[:text_limit] + "\u2026"  # ellipsis char
        return v
    if isinstance(v, dict):
        out: Dict[str, Any] = {}
        for k2, v2 in v.items():
            if k2 == "metadata" or v2 is None:
                continue
            cleaned = _clean_value(v2, text_limit, k2)
            if cleaned is not None:
                out[k2] = cleaned
        return out
    if isinstance(v, list):
        result = [_clean_value(item, text_limit) for item in v]
        return [item for item in result if item is not None]
    return v


def _hoist_shared_keys(
    rows: List[Dict[str, Any]],
) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Find columns where every row carries the same value and hoist them.

    Returns ``(shared_dict, stripped_rows)``.
    When ``shared_dict`` is non-empty, the caller emits a compact ``_shared``
    header so the LLM sees repeated context once, not once per row.

    Only operates when there are at least two rows.
    """
    if len(rows) < 2:
        return {}, rows

    first = rows[0]
    shared: Dict[str, Any] = {}
    for key, first_val in first.items():
        try:
            if all(key in r and r[key] == first_val for r in rows):
                shared[key] = first_val
        except Exception:  # noqa: BLE001
            pass

    if not shared:
        return {}, rows

    stripped = [{k: v for k, v in r.items() if k not in shared} for r in rows]
    return shared, stripped


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def pivot_rows(
    rows: List[Dict[str, Any]],
    pivot_keys: List[str],
    values_key: str = "items",
) -> List[Dict[str, Any]]:
    """Collapse rows that share the same pivot-key values into grouped records.

    For example, ``call_chain`` rows always share ``caller_name`` /
    ``caller_file`` (the query starts from a single ``LIMIT 1`` node).
    Pivoting turns N flat rows into one compact record::

        {caller_name: "train", caller_file: "model.py",
         callees: [{callee_name: "activate", hops: 1, ...}, ...]}

    Parameters
    ----------
    rows:
        Raw rows from ``ctx.execute()``.
    pivot_keys:
        Column names whose values serve as the grouping key.
    values_key:
        Key used for the list of grouped rows in each output record.
    """
    if not rows:
        return rows

    groups: Dict[tuple, List[Dict[str, Any]]] = defaultdict(list)
    for row in rows:
        key_tuple = tuple(row.get(pk) for pk in pivot_keys)
        groups[key_tuple].append({k: v for k, v in row.items() if k not in pivot_keys})

    result: List[Dict[str, Any]] = []
    for key_tuple, items in groups.items():
        record: Dict[str, Any] = {}
        for i, pk in enumerate(pivot_keys):
            if key_tuple[i] is not None:
                record[pk] = key_tuple[i]
        record[values_key] = items
        result.append(record)
    return result


def truncate_rows(
    rows: List[Dict[str, Any]],
    limit: int = _MAX_RESULT_ROWS,
    text_limit: Optional[int] = _DEFAULT_TEXT_LIMIT,
) -> str:
    """Serialise KG result rows to compact JSON, applying several optimisations.

    Optimisations applied (in order):

    1. **Row cap** — only the first ``limit`` rows are kept; a comment suffix
       records how many were dropped so the LLM knows data was cut.
    2. **Null + metadata pruning** — ``None``-valued keys and the ``metadata``
       key are removed from every row (including nested dicts/lists).
    3. **String trimming** — plain-string values longer than ``text_limit``
       chars are clipped with an ellipsis.  Pass ``text_limit=None`` to
       disable (e.g. for ``get_node_code_snippets``).
       Fields in ``_VERBATIM_KEYS`` (``code_snippet``, ``code_fragment``)
       are always kept verbatim.
    4. **Constant-column hoisting** — when all rows share the same value for
       a column it is lifted to a ``"_shared"`` header dict and removed from
       each row, eliminating redundancy.
    5. **Compact serialisation** — no indentation; uses ``(',', ': ')``
       separators to keep JSON human-readable while removing newlines.
    """
    if not rows:
        return "[]"

    overflow = max(0, len(rows) - limit)
    trimmed = rows[:limit]

    # Steps 2 & 3: clean each row (null pruning, metadata removal, text trimming)
    cleaned: List[Dict[str, Any]] = []
    for row in trimmed:
        out: Dict[str, Any] = {}
        for k, v in row.items():
            if k == "metadata" or v is None:
                continue
            cv = _clean_value(v, text_limit, k)
            if cv is not None:
                out[k] = cv
        cleaned.append(out)

    # Step 4: hoist columns that are identical across every row
    shared, cleaned = _hoist_shared_keys(cleaned)

    # Step 5: build final payload
    if shared:
        payload: Any = {"_shared": shared, "rows": cleaned}
    else:
        payload = cleaned

    suffix = f"  // {overflow} more rows omitted" if overflow else ""
    try:
        return json.dumps(payload, separators=(",", ": "), default=str, ensure_ascii=False) + suffix
    except TypeError:
        return str(payload) + suffix


def is_empty_or_error_chunk_data(data: Any) -> bool:
    """Return True when a context chunk's parsed data carries no useful information.

    Matches: empty list, empty dict, or any dict containing an ``"error"`` key.
    Used by both the prompt renderer and the context digest builder to filter
    noise chunks before they reach the LLM.
    """
    if isinstance(data, list):
        return len(data) == 0
    if isinstance(data, dict):
        return len(data) == 0 or "error" in data
    return False


def build_tool_map(tools: List) -> Dict[str, Any]:
    """Build a name → tool mapping from a list of LangChain tools."""
    return {getattr(t, "name", str(t)): t for t in tools}


# -----------------------------------------------------------------------
# Context digest (compact summary for LLM gap-fill)
# -----------------------------------------------------------------------

def build_context_digest(
    context_chunks: List[Dict[str, Any]], max_chars: int = 3000
) -> str:
    """Build a compact text digest of collected context for the gap-fill LLM."""
    if not context_chunks:
        return "(No context collected yet.)"

    lines: List[str] = []
    used = 0
    displayed = 0
    for e in context_chunks:
        source_raw = e.get("source", "?")
        query_raw = (e.get("query") or "").strip()[:120]
        name_raw = (e.get("name") or "").strip()
        data_str = str(e.get("data", ""))

        try:
            data = json.loads(data_str) if isinstance(data_str, str) else data_str
        except (json.JSONDecodeError, TypeError):
            data = data_str

        # Skip chunks with empty or error data — they add label noise without
        # grounding data and pollute the gap-fill LLM's view of available context.
        if is_empty_or_error_chunk_data(data):
            continue

        displayed += 1
        if isinstance(data, list):
            preview = f"{len(data)} records"
            if data and isinstance(data[0], dict):
                keys = list(data[0].keys())[:4]
                preview += f" (keys: {', '.join(keys)})"
        elif isinstance(data, dict):
            keys = list(data.keys())[:5]
            preview = f"dict with keys: {', '.join(keys)}"
        else:
            preview = str(data)[:150]

        # Sanitize source and query so internal tool names never reach the LLM
        source_display = _sanitize_source_label(source_raw, name_raw)
        query_display = _sanitize_query_label(query_raw, source_raw)
        label = f"{source_display}" + (f" — {query_display}" if query_display and query_display != source_display else "")

        line = f"  {displayed}. [{label}] → {preview}"
        if used + len(line) > max_chars:
            lines.append(f"  ... (more chunks omitted)")
            break
        lines.append(line)
        used += len(line)

    if not lines:
        return "(No context collected yet.)"
    return "\n".join(lines)
