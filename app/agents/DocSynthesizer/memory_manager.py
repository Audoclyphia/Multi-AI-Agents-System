"""Shared memory manager for all DocSynthesizer agents.

All agents use a single store (passed from the OrchestratorAgent) and
write/read via this module so the logic lives in one place.

Namespace convention:
    ("agent_name", "repository_id")

    e.g. ("readme", "my-org/api-service")
         ("uml",    "my-org/api-service")
         ("changelog", "my-org/api-service")
         ("api",    "my-org/api-service")
         ("comment", "my-org/api-service")

Entry types stored per agent:

    README:
        good_section  — {type, section, content_preview, tone, audience}
        bad_section   — {type, section, failure_reason, bad_content_preview}

    UML:
        good_diagram  — {type, diagram_type, scope, content_preview}
        render_fix    — {type, diagram_type, error, fix_applied}

    Changelog:
        good_entry    — {type, category, description, commit_pattern}
        false_positive — {type, commit_pattern, reason_not_worth_logging}

    API:
        good_endpoint — {type, endpoint_pattern, method, doc_preview}
        reflection_fix — {type, endpoint_pattern, issue_type, fix_applied}

    Comment:
        good_example  — {type, kind, language, purpose, comment}
        failure_pattern — {type, kind, language, failure_reason, bad_comment}

Hierarchical Memory (New):
    Global namespace: ("_global_", agent_name) - cross-repo learning
    User namespace: ("_user_", user_id) - user preferences
    Repo namespace: (agent_name, repository_id) - repo-specific learning

Pool caps (per namespace):
    good entries   : 20
    bad/fix entries: 10
"""

from __future__ import annotations

import hashlib
import inspect
import logging
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

# ── Pool size caps ────────────────────────────────────────────────────
_GOOD_CAP = 20
_BAD_CAP  = 10

# ── Entry type classification ─────────────────────────────────────────
_GOOD_TYPES = {
    "good_section", "good_diagram", "good_entry",
    "good_endpoint", "good_example",
}
_BAD_TYPES = {
    "bad_section", "render_fix", "false_positive",
    "reflection_fix", "failure_pattern",
}

# Conservative global-write policy: hierarchical global writes are filtered
# by agent/type and minimum signal quality before being persisted.
_GLOBAL_WRITE_ALLOWLIST: Dict[str, set[str]] = {
    "readme": {"good_section", "bad_section"},
    "uml": {"good_diagram", "render_fix"},
    "changelog": {"good_entry", "false_positive"},
    "api": {"good_endpoint", "reflection_fix"},
    "comment": {"good_example", "failure_pattern"},
}
_GLOBAL_MIN_TEXT_LEN = 3


def _entry_scope_key(entry: Dict[str, Any], agent_name: str) -> Optional[Tuple[Any, ...]]:
    """Determine the scope key for a given entry to group/compact related entries."""
    name = agent_name.lower().replace("_agent", "")
    entry_type = entry.get("type", "")
    
    if name == "readme":
        section = entry.get("section")
        if section:
            return ("readme", entry_type, section)
    elif name == "uml":
        diag_type = entry.get("diagram_type")
        if diag_type:
            return ("uml", entry_type, diag_type)
    elif name == "api":
        pattern = entry.get("endpoint_pattern")
        if pattern:
            return ("api", entry_type, pattern)
    elif name == "comment":
        kind = entry.get("kind")
        lang = entry.get("language")
        if kind and lang:
            return ("comment", entry_type, kind, lang)
    elif name == "changelog":
        cat = entry.get("category")
        pat = entry.get("commit_pattern")
        scope_val = cat or pat
        if scope_val:
            return ("changelog", entry_type, scope_val)
            
    return None


def _merge_entries(old_entry: Dict[str, Any], new_entry: Dict[str, Any]) -> Dict[str, Any]:
    """Merge text fields of two conflicting/overlapping entries and keep latest non-text fields."""
    merged = old_entry.copy()
    text_fields = {
        "failure_reason", "bad_content_preview", "bad_comment", "error",
        "fix_applied", "reason_not_worth_logging", "issue_type",
        "content_preview", "doc_preview", "description", "comment", "purpose"
    }
    for key, val in new_entry.items():
        if key in text_fields:
            old_val = str(old_entry.get(key) or "").strip()
            new_val = str(val or "").strip()
            if not old_val:
                merged[key] = new_val
            elif not new_val:
                merged[key] = old_val
            elif old_val == new_val:
                merged[key] = old_val
            else:
                old_parts = [p.strip() for p in old_val.split("; ") if p.strip()]
                new_parts = [p.strip() for p in new_val.split("; ") if p.strip()]
                combined = list(old_parts)
                for p in new_parts:
                    if p not in combined:
                        combined.append(p)
                merged[key] = "; ".join(combined)
        else:
            merged[key] = val
    return merged


def _compact_pool(
    existing: List[Dict[str, Any]],
    new_entries: List[Dict[str, Any]],
    agent_name: str,
) -> List[Dict[str, Any]]:
    """Compact the combined pool of existing and new memories by scope key."""
    compacted_by_scope: Dict[Tuple[Any, ...], Dict[str, Any]] = {}
    no_scope_entries: List[Dict[str, Any]] = []
    
    # 1. Process existing
    for entry in existing:
        skey = _entry_scope_key(entry, agent_name)
        if skey is not None:
            if skey in compacted_by_scope:
                compacted_by_scope[skey] = _merge_entries(compacted_by_scope[skey], entry)
            else:
                compacted_by_scope[skey] = entry
        else:
            no_scope_entries.append(entry)
            
    # 2. Process new entries
    for entry in new_entries:
        skey = _entry_scope_key(entry, agent_name)
        if skey is not None:
            if skey in compacted_by_scope:
                compacted_by_scope[skey] = _merge_entries(compacted_by_scope[skey], entry)
            else:
                compacted_by_scope[skey] = entry
        else:
            no_scope_entries.append(entry)
            
    # 3. Construct and fingerprint final pool
    final_entries: List[Dict[str, Any]] = []
    for skey, entry in compacted_by_scope.items():
        text = _entry_signal_text(entry) or str(entry)
        fp = _fingerprint(text)
        entry["_key"] = _key(entry.get("type", "unknown"), fp)
        final_entries.append(entry)
        
    for entry in no_scope_entries:
        if "_key" not in entry:
            text = _entry_signal_text(entry) or str(entry)
            fp = _fingerprint(text)
            entry["_key"] = _key(entry.get("type", "unknown"), fp)
        final_entries.append(entry)
        
    return final_entries


# Key used when persisting namespace pools into LangGraph BaseStore-like
# backends that use (namespace, key, value) semantics.
_NAMESPACE_ENTRIES_KEY = "_entries"


def _key(entry_type: str, fingerprint: str) -> str:
    """Build a stable storage key from type + short hash."""
    return f"{entry_type}_{fingerprint[:10]}"


def _fingerprint(text: str) -> str:
    return hashlib.md5(text.encode("utf-8", errors="replace")).hexdigest()


def _entry_signal_text(entry: Dict[str, Any]) -> str:
    """Pick the most informative free-text value from a memory entry."""
    return str(
        entry.get("content_preview")
        or entry.get("doc_preview")
        or entry.get("description")
        or entry.get("comment")
        or entry.get("bad_content_preview")
        or entry.get("bad_comment")
        or entry.get("error")
        or entry.get("failure_reason")
        or entry.get("reason_not_worth_logging")
        or entry.get("fix_applied")
        or ""
    ).strip()


def _passes_global_quality_gate(entry: Dict[str, Any]) -> bool:
    """Return True when an entry carries enough signal for global sharing."""
    text = _entry_signal_text(entry)
    if len(text) < _GLOBAL_MIN_TEXT_LEN:
        return False

    entry_type = str(entry.get("type", "")).strip()
    if entry_type in {"render_fix", "reflection_fix"}:
        has_problem = bool(str(entry.get("error") or entry.get("failure_reason") or "").strip())
        has_fix = bool(str(entry.get("fix_applied") or "").strip())
        return has_problem and has_fix

    if entry_type == "failure_pattern":
        has_problem = bool(str(entry.get("error") or entry.get("failure_reason") or "").strip())
        return has_problem

    if entry_type == "false_positive":
        return bool(str(entry.get("reason_not_worth_logging") or "").strip())

    return True


def _filter_global_write_entries(
    agent_name: str,
    entries: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Filter candidate global entries through allowlist and quality gates."""
    allowed_types = _GLOBAL_WRITE_ALLOWLIST.get(agent_name, set())
    if not allowed_types:
        return []

    filtered: List[Dict[str, Any]] = []
    for entry in entries:
        entry_type = str(entry.get("type", "")).strip()
        if entry_type not in allowed_types:
            continue
        if not _passes_global_quality_gate(entry):
            continue
        filtered.append(entry)
    return filtered


def _is_dict_like_store(store: Any) -> bool:
    """Return True when store behaves like a mutable mapping namespace store."""
    return isinstance(store, dict) or (
        hasattr(store, "get")
        and hasattr(store, "__setitem__")
        and not hasattr(store, "put")
    )


def _entries_from_item(item: Any) -> List[Dict[str, Any]]:
    """Extract list payload from BaseStore item/value wrappers."""
    if item is None:
        return []

    value = getattr(item, "value", item)

    if isinstance(value, dict):
        entries = value.get("entries")
        if isinstance(entries, list):
            return entries
        return []

    if isinstance(value, list):
        return value

    return []


def _load_namespace_entries(store: Any, namespace: Tuple[str, str]) -> List[Dict[str, Any]]:
    """Load a namespace list from either dict-like or LangGraph store backends."""
    if store is None:
        return []

    # Legacy in-process dict backend
    if _is_dict_like_store(store):
        try:
            data = store.get(namespace, [])
            return data if isinstance(data, list) else []
        except Exception as exc:
            logger.warning("memory_manager.load_namespace(dict): failed (%s)", exc)
            return []

    # LangGraph BaseStore-style backend (namespace + key)
    if hasattr(store, "get"):
        try:
            item = store.get(namespace, _NAMESPACE_ENTRIES_KEY)
            if inspect.isawaitable(item):
                logger.warning(
                    "memory_manager.load_namespace: async store.get detected; "
                    "sync memory manager cannot await it"
                )
                return []
            return _entries_from_item(item)
        except Exception:
            # Fall back to search() when get() is unavailable or incompatible.
            pass

    if hasattr(store, "search"):
        try:
            items = store.search(namespace)
            if inspect.isawaitable(items):
                logger.warning(
                    "memory_manager.load_namespace: async store.search detected; "
                    "sync memory manager cannot await it"
                )
                return []
            for item in items or []:
                key = getattr(item, "key", None)
                if key == _NAMESPACE_ENTRIES_KEY:
                    return _entries_from_item(item)
            return []
        except Exception as exc:
            logger.warning("memory_manager.load_namespace(search): failed (%s)", exc)
            return []

    return []


def _save_namespace_entries(
    store: Any,
    namespace: Tuple[str, str],
    entries: List[Dict[str, Any]],
) -> bool:
    """Persist a namespace list into dict-like or LangGraph store backends."""
    if store is None:
        return False

    if _is_dict_like_store(store):
        try:
            store[namespace] = entries
            return True
        except Exception as exc:
            logger.warning("memory_manager.save_namespace(dict): failed (%s)", exc)
            return False

    if hasattr(store, "put"):
        try:
            result = store.put(namespace, _NAMESPACE_ENTRIES_KEY, {"entries": entries})
            if inspect.isawaitable(result):
                logger.warning(
                    "memory_manager.save_namespace: async store.put detected; "
                    "sync memory manager cannot await it"
                )
                return False
            return True
        except Exception as exc:
            logger.warning("memory_manager.save_namespace(put): failed (%s)", exc)
            return False

    return False


# ═══════════════════════════════════════════════════════════════════════
# READ
# ═══════════════════════════════════════════════════════════════════════

def read_memories(
    store: Any,
    agent_name: str,
    repository_id: str,
) -> List[Dict[str, Any]]:
    """Load all memory entries for (agent_name, repository_id).

    Returns an empty list when the store is None or the namespace is empty.
    """
    if store is None:
        return []
    namespace = (agent_name, repository_id)
    return _load_namespace_entries(store, namespace)


def filter_memories(
    memories: List[Dict[str, Any]],
    entry_types: Optional[List[str]] = None,
    limit_good: int = 3,
    limit_bad: int = 2,
) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Split memories into (good_examples, bad_examples) with limits.

    Parameters
    ----------
    memories:
        All entries from the store namespace.
    entry_types:
        When provided, only include entries whose ``type`` is in this list.
    limit_good:
        Max good entries to return.
    limit_bad:
        Max bad entries to return.
    """
    if entry_types:
        memories = [m for m in memories if m.get("type") in entry_types]

    good = [m for m in memories if m.get("type") in _GOOD_TYPES][-limit_good:]
    bad  = [m for m in memories if m.get("type") in _BAD_TYPES ][-limit_bad:]
    return good, bad


# ═══════════════════════════════════════════════════════════════════════
# WRITE
# ═══════════════════════════════════════════════════════════════════════

def write_memories(
    store: Any,
    agent_name: str,
    repository_id: str,
    new_entries: List[Dict[str, Any]],
) -> int:
    """Append new_entries to the namespace pool, respecting caps and compacting.

    Returns the number of entries actually stored.
    """
    if store is None or not new_entries:
        return 0

    namespace = (agent_name, repository_id)
    try:
        existing: List[Dict[str, Any]] = _load_namespace_entries(store, namespace)
        combined = _compact_pool(existing, new_entries, agent_name)

        # Apply caps — keep most recent entries
        good_pool = [e for e in combined if e.get("type") in _GOOD_TYPES][-_GOOD_CAP:]
        bad_pool  = [e for e in combined if e.get("type") in _BAD_TYPES ][-_BAD_CAP:]
        if not _save_namespace_entries(store, namespace, good_pool + bad_pool):
            return 0

        logger.info(
            "memory_manager.write [%s/%s]: processed %d new entries (pool: %d good, %d bad)",
            agent_name, repository_id, len(new_entries), len(good_pool), len(bad_pool),
        )
        return len(new_entries)

    except Exception as exc:
        logger.warning("memory_manager.write: failed (%s)", exc)
        return 0


# ═══════════════════════════════════════════════════════════════════════
# PROMPT INJECTION HELPERS  (return ready-to-embed strings)
# ═══════════════════════════════════════════════════════════════════════

def build_memory_context(
    good: List[Dict[str, Any]],
    bad: List[Dict[str, Any]],
    good_label: str = "Good examples from previous runs",
    bad_label: str = "What NOT to do (past failures)",
) -> str:
    """Build a compact memory context block for injection into prompts.

    Returns an empty string when both lists are empty so callers can
    safely concatenate without adding blank sections.
    """
    if not good and not bad:
        return ""

    parts: List[str] = []

    if good:
        lines = []
        for m in good:
            # Pick the most descriptive field available
            preview = (
                m.get("content_preview")
                or m.get("comment")
                or m.get("description")
                or m.get("doc_preview")
                or ""
            )[:200]
            context = (
                m.get("section")
                or m.get("diagram_type")
                or m.get("category")
                or m.get("endpoint_pattern")
                or m.get("kind")
                or ""
            )
            if context:
                lines.append(f"  [{context}] {preview}")
            else:
                lines.append(f"  {preview}")
        parts.append(f"## {good_label}\n" + "\n".join(lines))

    if bad:
        lines = []
        for m in bad:
            reason = (
                m.get("failure_reason")
                or m.get("error")
                or m.get("issue_type")
                or m.get("reason_not_worth_logging")
                or ""
            )
            bad_ex = (
                m.get("bad_content_preview")
                or m.get("bad_comment")
                or ""
            )[:150]
            context = (
                m.get("section")
                or m.get("diagram_type")
                or m.get("endpoint_pattern")
                or m.get("kind")
                or ""
            )
            fix = m.get("fix_applied", "")
            line = f"  Failed"
            if context:
                line += f" [{context}]"
            if reason:
                line += f": {reason}"
            if fix:
                line += f"\n    Fix: {fix[:200]}"
            if bad_ex:
                line += f'\n    Bad output was: "{bad_ex}"'
            lines.append(line)
        parts.append(f"## {bad_label}\n" + "\n".join(lines))

    return "\n\n".join(parts)


# ═══════════════════════════════════════════════════════════════════════
# HIERARCHICAL MEMORY (Global + User + Repo)
# ═══════════════════════════════════════════════════════════════════════

# Pool caps for global and user namespaces
_GLOBAL_GOOD_CAP = 50
_GLOBAL_BAD_CAP = 25
_USER_PREF_CAP = 20


def read_global_memories(
    store: Any,
    agent_name: str,
) -> List[Dict[str, Any]]:
    """Load global memories for cross-repo learning.

    Global namespace: ("_global_", agent_name)
    These memories aggregate patterns across all repositories.
    """
    if store is None:
        return []
    namespace = ("_global_", agent_name)
    return _load_namespace_entries(store, namespace)


def write_global_memories(
    store: Any,
    agent_name: str,
    new_entries: List[Dict[str, Any]],
) -> int:
    """Write memories to global namespace for cross-repo learning.

    Use this for patterns that should be shared across all repositories,
    e.g., common LLM failures, universal fixes.
    """
    if store is None or not new_entries:
        return 0

    namespace = ("_global_", agent_name)
    try:
        existing: List[Dict[str, Any]] = _load_namespace_entries(store, namespace)
        combined = _compact_pool(existing, new_entries, agent_name)

        # Apply global caps (larger than repo-specific caps)
        good_pool = [e for e in combined if e.get("type") in _GOOD_TYPES][-_GLOBAL_GOOD_CAP:]
        bad_pool = [e for e in combined if e.get("type") in _BAD_TYPES][-_GLOBAL_BAD_CAP:]
        if not _save_namespace_entries(store, namespace, good_pool + bad_pool):
            return 0

        logger.info(
            "memory_manager.write_global [%s]: processed %d new entries (pool: %d good, %d bad)",
            agent_name, len(new_entries), len(good_pool), len(bad_pool),
        )
        return len(new_entries)

    except Exception as exc:
        logger.warning("memory_manager.write_global: failed (%s)", exc)
        return 0


def read_user_preferences(
    store: Any,
    user_id: str,
) -> List[Dict[str, Any]]:
    """Load user preferences.

    User namespace: ("_user_", user_id)
    Stores user-specific preferences like tone, audience, doc structure.
    """
    if store is None:
        return []
    namespace = ("_user_", user_id)
    return _load_namespace_entries(store, namespace)


def write_user_preferences(
    store: Any,
    user_id: str,
    preferences: List[Dict[str, Any]],
) -> int:
    """Write user preferences.

    Each preference entry should have:
    - type: str (e.g., "preference", "feedback")
    - category: str (e.g., "tone", "audience", "structure")
    - value: Any (the preference value)
    - timestamp: str (ISO format)
    """
    if store is None or not preferences:
        return 0

    namespace = ("_user_", user_id)
    try:
        existing: List[Dict[str, Any]] = _load_namespace_entries(store, namespace)

        added = 0
        for pref in preferences:
            # Deduplicate by category + value
            category = pref.get("category", "")
            value = str(pref.get("value", ""))
            fp = _fingerprint(f"{category}:{value}")
            key = _key("pref", fp)

            # Remove existing entry for same category to keep latest
            existing = [e for e in existing if e.get("category") != category]

            pref["_key"] = key
            existing.append(pref)
            added += 1

        # Apply cap
        updated = existing[-_USER_PREF_CAP:]
        if not _save_namespace_entries(store, namespace, updated):
            return 0

        if added:
            logger.info(
                "memory_manager.write_user_prefs [%s]: +%d entries (total: %d)",
                user_id, added, len(updated),
            )
        return added

    except Exception as exc:
        logger.warning("memory_manager.write_user_prefs: failed (%s)", exc)
        return 0


def build_user_preference_context(
    preferences: List[Dict[str, Any]],
) -> str:
    """Build a context block from user preferences for prompt injection.

    Returns an empty string if no preferences.
    """
    if not preferences:
        return ""

    lines = ["## User Preferences"]

    # Group by category
    by_category: Dict[str, List[str]] = {}
    for pref in preferences:
        cat = pref.get("category", "general")
        val = pref.get("value")
        if val is not None:
            by_category.setdefault(cat, []).append(str(val))

    for cat, values in by_category.items():
        # Get the most recent value (last in list)
        latest = values[-1] if values else ""
        if latest:
            lines.append(f"  {cat.replace('_', ' ').title()}: {latest}")

    return "\n".join(lines)


def read_memories_hierarchical(
    store: Any,
    agent_name: str,
    repository_id: str,
    user_id: Optional[str] = None,
    limit_global_good: int = 3,
    limit_global_bad: int = 2,
    limit_repo_good: int = 3,
    limit_repo_bad: int = 2,
) -> Tuple[
    Tuple[List[Dict[str, Any]], List[Dict[str, Any]]],
    Tuple[List[Dict[str, Any]], List[Dict[str, Any]]],
    List[Dict[str, Any]],
]:
    """Read memories from all three hierarchy levels.

    Returns a tuple of (global_memories, repo_memories, user_preferences).

    Parameters
    ----------
    store:
        The shared memory store.
    agent_name:
        Name of the agent (e.g., "readme", "uml").
    repository_id:
        Repository identifier.
    user_id:
        Optional user ID for user-specific preferences.
    limit_global_good, limit_global_bad:
        Limits for global cross-repo memories.
    limit_repo_good, limit_repo_bad:
        Limits for repo-specific memories.

    Returns
    -------
    Tuple of (global_good, global_bad), (repo_good, repo_bad), user_preferences
    """
    # Read global memories (cross-repo)
    global_memories = read_global_memories(store, agent_name)
    global_good, global_bad = filter_memories(
        global_memories, limit_good=limit_global_good, limit_bad=limit_global_bad
    )

    # Read repo-specific memories
    repo_memories = read_memories(store, agent_name, repository_id)
    repo_good, repo_bad = filter_memories(
        repo_memories, limit_good=limit_repo_good, limit_bad=limit_repo_bad
    )

    # Read user preferences
    user_prefs = []
    if user_id:
        user_prefs = read_user_preferences(store, user_id)

    return (global_good, global_bad), (repo_good, repo_bad), user_prefs


def write_memories_hierarchical(
    store: Any,
    agent_name: str,
    repository_id: str,
    entries: List[Dict[str, Any]],
    scope: str = "repo",
    user_id: Optional[str] = None,
) -> int:
    """Write memories to the appropriate scope in the hierarchy.

    Parameters
    ----------
    store:
        The shared memory store.
    agent_name:
        Name of the agent.
    repository_id:
        Repository identifier (used for "repo" scope).
    entries:
        List of memory entries to write.
    scope:
        Where to write: "global", "repo", or "user".
    user_id:
        Required when scope="user", optional for other scopes.

    Returns
    -------
    Number of entries written.
    """
    if scope == "global":
        allowed_entries = _filter_global_write_entries(agent_name, entries)
        if not allowed_entries:
            return 0
        return write_global_memories(store, agent_name, allowed_entries)
    elif scope == "user" and user_id:
        return write_user_preferences(store, user_id, entries)
    else:
        # Default to repo scope
        return write_memories(store, agent_name, repository_id, entries)


def build_hierarchical_memory_context(
    global_good: List[Dict[str, Any]],
    global_bad: List[Dict[str, Any]],
    repo_good: List[Dict[str, Any]],
    repo_bad: List[Dict[str, Any]],
    user_preferences: Optional[List[Dict[str, Any]]] = None,
) -> str:
    """Build a combined memory context from all hierarchy levels.

    Order in output:
    1. User preferences (highest priority - user knows what they want)
    2. Repo-specific memories (contextual to this repository)
    3. Global memories (general patterns across all repos)
    """
    parts = []

    # User preferences first (highest priority)
    if user_preferences:
        user_ctx = build_user_preference_context(user_preferences)
        if user_ctx:
            parts.append(user_ctx)

    # Repo-specific memories (contextual relevance)
    repo_ctx = build_memory_context(
        repo_good, repo_bad,
        good_label="Past successes for this repository",
        bad_label="Past issues to avoid in this repository",
    )
    if repo_ctx:
        parts.append(repo_ctx)

    # Global memories (general patterns)
    global_ctx = build_memory_context(
        global_good, global_bad,
        good_label="General patterns that work well",
        bad_label="Common mistakes to avoid",
    )
    if global_ctx:
        parts.append(global_ctx)

    return "\n\n".join(parts)