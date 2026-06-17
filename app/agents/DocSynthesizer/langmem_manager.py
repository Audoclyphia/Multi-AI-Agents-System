"""LangMem manager — episodic recording, cross-run retrieval, and consolidation.

Uses the LangGraph BaseStore interface (put / get / search) directly on the
store that is passed in — no custom wrapper needed.  The store can be any
implementation that exposes that interface (SupabaseMemoryStore,
InMemoryStore, AsyncPostgresStore, …).

Namespace conventions
---------------------
Episodic     : ("audoclyphia", project_id, repo_id, "episodic")
Semantic     : ("audoclyphia", project_id, repo_id, "semantic")
Project proc.: ("audoclyphia", project_id, "procedural")
Global proc. : ("audoclyphia", "skills", doc_type, language)
User prefs   : ("_user_", user_id)

Only trigger_memory_consolidation() uses the langmem library
(create_memory_manager).  Everything else is plain store I/O.
"""

from __future__ import annotations

import json
import re
import uuid
import logging
import inspect
from typing import Any, Dict, List, Optional, Tuple, Union
from datetime import datetime, timezone

from pydantic import BaseModel, Field

from app.infrastructure.llm.provider import get_chat_model

logger = logging.getLogger(__name__)


# ═══════════════════════════════════════════════════════════════════════
# LLM helper
# ═══════════════════════════════════════════════════════════════════════

def _get_consolidation_llm():
    """Return an OpenRouter LLM for memory consolidation.

    Explicitly pinned to OpenRouter so memory consolidation always uses the
    OPENROUTER_API_KEY regardless of the default LLM_PROVIDER setting.
    """
    return get_chat_model(provider="openrouter", temperature=0.0)


# ═══════════════════════════════════════════════════════════════════════
# STORE HELPERS  (thin async wrappers over the native BaseStore API)
# ═══════════════════════════════════════════════════════════════════════

def _is_dict_store(store: Any) -> bool:
    """True when the store is a plain dict (used in tests / in-process runs)."""
    return isinstance(store, dict) or (
        hasattr(store, "__setitem__") and hasattr(store, "get") and not hasattr(store, "put")
    )


async def _put(store: Any, namespace: Tuple[str, ...], key: str, value: Dict[str, Any]) -> bool:
    """Put one entry into the store.

    * Plain dict (tests): appends value to store[namespace] list.
    * LangGraph BaseStore (SupabaseMemoryStore, InMemoryStore, …): calls store.put().
    """
    if store is None:
        return False

    # ── Plain dict store (test / in-process path) ──────────────────────
    if _is_dict_store(store):
        try:
            if namespace not in store:
                store[namespace] = []
            if isinstance(store[namespace], list):
                store[namespace].append(value)
            else:
                store[namespace] = value
            return True
        except Exception as exc:
            logger.warning("langmem_manager._put(dict/%s): failed — %s", namespace, exc)
            return False

    # ── LangGraph BaseStore path ────────────────────────────────────────
    try:
        res = store.put(namespace, key, value)
        if inspect.isawaitable(res):
            await res
        return True
    except Exception as exc:
        logger.warning("langmem_manager._put(%s): failed — %s", namespace, exc)
        return False


async def _search(store: Any, namespace: Tuple[str, ...]) -> List[Dict[str, Any]]:
    """Return all entries for a namespace.

    * Plain dict (tests): returns store[namespace] list directly.
    * LangGraph BaseStore: calls store.search(), unwraps .value from each item.
    """
    if store is None:
        return []

    # ── Plain dict store ────────────────────────────────────────────────
    if _is_dict_store(store):
        try:
            data = store.get(namespace, [])
            return data if isinstance(data, list) else ([data] if data else [])
        except Exception as exc:
            logger.warning("langmem_manager._search(dict/%s): failed — %s", namespace, exc)
            return []

    # ── LangGraph BaseStore path ────────────────────────────────────────
    try:
        res = store.search(namespace)
        if inspect.isawaitable(res):
            items = await res
        else:
            items = res

        entries: List[Dict[str, Any]] = []
        for item in items or []:
            if hasattr(item, "value"):
                entries.append(item.value)
            elif isinstance(item, dict) and "value" in item:
                entries.append(item["value"])
        return entries
    except Exception as exc:
        logger.warning("langmem_manager._search(%s): failed — %s", namespace, exc)
        return []


# ═══════════════════════════════════════════════════════════════════════
# EPISODIC MEMORY
# ═══════════════════════════════════════════════════════════════════════

async def record_episodic_memory(
    store: Any,
    project_id: str,
    repo_id: str,
    content: Union[str, Dict[str, Any]],
    metadata: Optional[Dict[str, Any]] = None,
) -> bool:
    """Record a raw interaction or failure event to episodic memory.

    Namespace: ("audoclyphia", project_id, repo_id, "episodic")
    """
    if store is None:
        logger.warning(
            "langmem_manager.record_episodic_memory: store is None — "
            "memory for repo %s was not persisted",
            repo_id,
        )
        return False

    namespace = ("audoclyphia", project_id, repo_id, "episodic")
    key = f"epi_{uuid.uuid4().hex}"

    entry = {
        "content": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata or {},
    }

    ok = await _put(store, namespace, key, entry)
    if not ok:
        logger.warning(
            "langmem_manager.record_episodic_memory: _put failed for repo %s",
            repo_id,
        )
    return ok


# ═══════════════════════════════════════════════════════════════════════
# EPISODIC → FLAT MEMORY CONVERSION  (for Comment Agent prompt injection)
# ═══════════════════════════════════════════════════════════════════════

def episodic_entries_to_comment_memories(
    episodes: List[Dict[str, Any]],
    default_language: str = "python",
) -> List[Dict[str, Any]]:
    """Convert LangMem episodic entries into CommentAgent flat memory dicts.

    Supports quality-check events, QA verifier failures, and generic failure
    metadata so cross-run memories can be matched by purpose in prompts.
    """
    flat_memories: List[Dict[str, Any]] = []

    for ep in episodes:
        content = str(ep.get("content", ""))
        meta = ep.get("metadata") or {}
        language = meta.get("language") or default_language
        kind = meta.get("kind", "")
        purpose = (
            meta.get("purpose")
            or meta.get("node_purpose")
            or ""
        )

        if "[Quality check success]" in content:
            comment_text = content.replace("[Quality check success]", "").strip()
            flat_memories.append({
                "type": "good_example",
                "kind": kind,
                "language": language,
                "purpose": purpose,
                "comment": comment_text,
            })
        elif "[Quality check failure]" in content:
            body = content.replace("[Quality check failure]", "").strip()
            bad_comment = meta.get("bad_comment", "")
            if "Bad comment:" in body and not bad_comment:
                parts = body.split("Bad comment:", 1)
                body = parts[0].strip().rstrip(".")
                bad_comment = parts[1].strip() if len(parts) > 1 else ""
            flat_memories.append({
                "type": "failure_pattern",
                "kind": kind,
                "language": language,
                "purpose": purpose,
                "failure_reason": body,
                "bad_comment": bad_comment,
            })
        elif "[QA failure]" in content:
            reason = content.split("Reason:", 1)[-1].strip() if "Reason:" in content else content
            flat_memories.append({
                "type": "failure_pattern",
                "kind": kind or "FUNCTION",
                "language": language,
                "purpose": purpose or "QA verifier failure correction",
                "failure_reason": reason,
                "bad_comment": meta.get("bad_comment", ""),
            })

    return flat_memories


# ═══════════════════════════════════════════════════════════════════════
# READ MEMORIES  (retrieves all four memory layers for an agent)
# ═══════════════════════════════════════════════════════════════════════

async def read_memories_for_agent(
    store: Any,
    project_id: str,
    repo_id: str,
    agent_name: str,
    doc_type: str,
    language: str,
    user_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Retrieve episodic, procedural (global + project), and semantic memories.

    Namespaces
    ----------
    Semantic          : ("audoclyphia", project_id, repo_id, "semantic")
    Project Procedural: ("audoclyphia", project_id, "procedural")
    Global Procedural : ("audoclyphia", "skills", doc_type, language)
    Episodic          : ("audoclyphia", project_id, repo_id, "episodic")
    User Preferences  : ("_user_", user_id)   — only when user_id is given
    """
    semantic_entries   = await _search(store, ("audoclyphia", project_id, repo_id, "semantic"))
    proj_rules         = await _search(store, ("audoclyphia", project_id, "procedural"))
    global_rules       = await _search(store, ("audoclyphia", "skills", doc_type, language))
    episodes           = await _search(store, ("audoclyphia", project_id, repo_id, "episodic"))

    user_prefs: List[Dict[str, Any]] = []
    if user_id:
        user_prefs = await _search(store, ("_user_", user_id))

    return {
        "semantic":            semantic_entries,
        "procedural_project":  proj_rules,
        "procedural_global":   global_rules,
        "episodic":            episodes,
        "user_preferences":    user_prefs,
    }


# ═══════════════════════════════════════════════════════════════════════
# PROCEDURAL RULE SCHEMA
# ═══════════════════════════════════════════════════════════════════════

class ProceduralRule(BaseModel):
    rule: str        = Field(description="Short, descriptive title of the rule")
    context: str     = Field(description="When this rule applies (e.g. python files, readme generation, comment formatting)")
    instruction: str = Field(description="Concrete action steps the agent should take or avoid")


# ═══════════════════════════════════════════════════════════════════════
# CONSOLIDATION  (episodic events → ProceduralRules via langmem library)
# ═══════════════════════════════════════════════════════════════════════

async def trigger_memory_consolidation(
    store: Any,
    project_id: str,
    repo_id: str,
    agent_name: str,
) -> bool:
    """Consolidate raw episodic memories into procedural rules.

    Calls the LLM directly with a JSON-first prompt — no langmem tool-calling
    dependency, works with any model (qwen, llama, gemini, claude, …).

    Steps
    -----
    1. Load episodic events from ("audoclyphia", project_id, repo_id, "episodic")
    2. Load existing rules from  ("audoclyphia", project_id, "procedural")
    3. Call LLM with an explicit JSON schema prompt
    4. Parse response and write updated rules back to the procedural namespace
    """
    episodic_namespace   = ("audoclyphia", project_id, repo_id, "episodic")
    procedural_namespace = ("audoclyphia", project_id, "procedural")

    episodes       = await _search(store, episodic_namespace)
    existing_rules = await _search(store, procedural_namespace)

    if not episodes:
        logger.info("langmem_manager.trigger_memory_consolidation: no episodes — skipping")
        return False

    try:
        llm = _get_consolidation_llm()

        # ── Build event summary block ───────────────────────────────────────
        events_text = ""
        for i, epi in enumerate(episodes, 1):
            content = epi.get("content", "")
            meta    = epi.get("metadata", {})
            kind    = meta.get("kind", "")
            lang    = meta.get("language", "")
            purpose = meta.get("purpose", "")
            events_text += f"\nEvent {i}:"
            events_text += f"\n  Content : {content}"
            if kind:    events_text += f"\n  Kind    : {kind}"
            if lang:    events_text += f"\n  Language: {lang}"
            if purpose: events_text += f"\n  Purpose : {purpose}"
            events_text += "\n"

        # ── Build existing rules block ─────────────────────────────────────────
        existing_text = "None" if not existing_rules else ""
        for j, r in enumerate(existing_rules, 1):
            existing_text += (
                f"\nRule {j}: {r.get('rule','')}\n"
                f"  Context    : {r.get('context','')}\n"
                f"  Instruction: {r.get('instruction','')}\n"
            )

        # ── Prompt ───────────────────────────────────────────────────────────
        system_prompt = (
            "You are a Long-Term Memory Manager for an AI coding agent.\n"
            "Your job: analyze failure and success events, then extract actionable procedural rules "
            "the agent must follow to improve its output quality.\n\n"
            "OUTPUT FORMAT — respond with ONLY a valid JSON array, no other text:\n"
            '[{"rule": "short title", "context": "when this applies", "instruction": "what to do"}]\n\n'
            "Rules for extraction:\n"
            "- Extract 1 rule per distinct failure pattern\n"
            "- Rules must be specific and actionable (not vague like \'write good comments\')\n"
            "- Merge or update existing rules if the new event refines them\n"
            "- Always produce at least 1 rule when there are failure events\n"
            "- Return [] ONLY if all events are successes with no lessons to record"
        )

        user_prompt = (
            f"FAILURE/SUCCESS EVENTS ({len(episodes)} total):\n"
            f"{events_text}\n"
            f"EXISTING RULES:\n{existing_text}\n\n"
            "Return the updated full rule set as a JSON array:"
        )

        # ── Call LLM ─────────────────────────────────────────────────────────────
        from langchain_core.messages import HumanMessage, SystemMessage
        response = await llm.ainvoke([
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_prompt),
        ])
        raw_text = response.content if hasattr(response, "content") else str(response)
        logger.debug(
            "langmem_manager.trigger_memory_consolidation: raw LLM response: %r", raw_text
        )

        # ── Parse JSON ──────────────────────────────────────────────────────────────
        # Strip code fences if the model wraps in ```json ... ```
        cleaned = raw_text.strip()
        code_fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", cleaned)
        if code_fence:
            cleaned = code_fence.group(1).strip()

        # Find the JSON array in the response (handles leading/trailing prose)
        array_match = re.search(r"(\[.*\])", cleaned, re.DOTALL)
        if array_match:
            cleaned = array_match.group(1)

        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as je:
            logger.warning(
                "langmem_manager.trigger_memory_consolidation: JSON parse failed — %s\nRaw: %r",
                je, raw_text,
            )
            parsed = []

        rules: List[Dict[str, Any]] = [
            {
                "rule":        r.get("rule", ""),
                "context":     r.get("context", ""),
                "instruction": r.get("instruction", ""),
                "agent":       agent_name,   # stored so SupabaseMemoryStore sets agent_name column
            }
            for r in (parsed if isinstance(parsed, list) else [])
            if isinstance(r, dict) and r.get("rule")
        ]

        # ── Write back ─────────────────────────────────────────────────────────────
        if _is_dict_store(store):
            store[procedural_namespace] = rules
        else:
            for idx, rule in enumerate(rules):
                await _put(store, procedural_namespace, f"rule_{idx}", rule)

        logger.info(
            "langmem_manager.trigger_memory_consolidation: %d episodes → %d procedural rules",
            len(episodes),
            len(rules),
        )
        return True

    except Exception as exc:
        logger.error(
            "langmem_manager.trigger_memory_consolidation: failed for agent %s — %s",
            agent_name,
            exc,
        )
        return False
