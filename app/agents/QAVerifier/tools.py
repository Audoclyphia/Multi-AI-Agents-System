"""
QAVerifier tools — deterministic utilities, no LLM calls.
"""
import re
from typing import Set, List, Dict, Any
from ...infrastructure.knowledge_graph.entity_resolution import resolve_entity


# Token pattern: PascalCase, camelCase, snake_case identifiers ≥ 3 chars
_IDENTIFIER_RE = re.compile(
    r'\b([A-Z][a-zA-Z0-9]{2,}|[a-z][a-z0-9_]*[A-Z][a-zA-Z0-9]*|[a-z_]{3,})\b'
)

_STOP_WORDS = {"the", "and", "for", "with", "this", "that", "are", "not",
             "use", "can", "may", "will", "from", "into", "via", "its",
             "each", "has", "all", "any", "you", "how", "see", "etc"}

def extract_entity_tokens(text: str) -> Set[str]:
    """
    Extract candidate code entity names from generated documentation.
    Returns identifiers likely to be class/function/module names.
    Filters out common English stop-words and short tokens.
    """
    raw = set(_IDENTIFIER_RE.findall(text))
    return {t for t in raw if t.lower() not in _STOP_WORDS and len(t) >= 3}


def _normalize_entity_name(name: str) -> str:
    """
    Normalize an entity name for fuzzy matching.

    Strips non-alphanumeric characters and lowercases so that
    ``AuthService``, ``auth_service``, and ``auth-service``
    all collapse to the same canonical form.
    """
    return re.sub(r"[^a-zA-Z0-9]", "", name).lower()


def check_entity_existence(
    tokens: Set[str],
    kg_entity_inventory: Set[str],
) -> Dict[str, Any]:
    """
    Cross-check extracted tokens against the KG entity name inventory.
    Returns hallucination_rate and lists of known/unknown tokens.
    """
    normalized_inventory = {_normalize_entity_name(n) for n in kg_entity_inventory}
    known, unknown = [], []
    for t in tokens:
        (known if _normalize_entity_name(t) in normalized_inventory else unknown).append(t)
    total = len(tokens) or 1
    return {
        "hallucination_rate": len(unknown) / total,
        "known": known,
        "unknown": unknown,
        "total": total,
    }