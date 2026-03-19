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

Pool caps (per namespace):
    good entries   : 20
    bad/fix entries: 10
"""

from __future__ import annotations

import hashlib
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


def _key(entry_type: str, fingerprint: str) -> str:
    """Build a stable storage key from type + short hash."""
    return f"{entry_type}_{fingerprint[:10]}"


def _fingerprint(text: str) -> str:
    return hashlib.md5(text.encode("utf-8", errors="replace")).hexdigest()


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
    try:
        return store.get(namespace, [])
    except Exception as exc:
        logger.warning("memory_manager.read: failed (%s)", exc)
        return []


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
    """Append new_entries to the namespace pool, respecting caps.

    Returns the number of entries actually stored.
    """
    if store is None or not new_entries:
        return 0

    namespace = (agent_name, repository_id)
    try:
        existing: List[Dict[str, Any]] = store.get(namespace, [])
        existing_keys = {e.get("_key") for e in existing}

        added = 0
        for entry in new_entries:
            # Build a fingerprint from the most distinctive field
            text = (
                entry.get("content_preview")
                or entry.get("comment")
                or entry.get("description")
                or entry.get("doc_preview")
                or entry.get("bad_content_preview")
                or entry.get("bad_comment")
                or str(entry)
            )
            fp  = _fingerprint(text)
            key = _key(entry.get("type", "unknown"), fp)

            if key in existing_keys:
                continue  # deduplicate

            entry["_key"] = key
            existing.append(entry)
            existing_keys.add(key)
            added += 1

        # Apply caps — keep most recent entries
        good_pool = [e for e in existing if e.get("type") in _GOOD_TYPES][-_GOOD_CAP:]
        bad_pool  = [e for e in existing if e.get("type") in _BAD_TYPES ][-_BAD_CAP:]
        store[namespace] = good_pool + bad_pool

        if added:
            logger.info(
                "memory_manager.write [%s/%s]: +%d entries (pool: %d good, %d bad)",
                agent_name, repository_id, added, len(good_pool), len(bad_pool),
            )
        return added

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