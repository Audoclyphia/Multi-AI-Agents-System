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
# EMBEDDING MODEL CACHE
# ═══════════════════════════════════════════════════════════════════════

_embedding_model = None
_embedding_model_lock = None


def _get_embedding_model():
    """Load and cache the sentence-transformers embedding model."""
    global _embedding_model, _embedding_model_lock
    if _embedding_model is not None:
        return _embedding_model
    
    if _embedding_model_lock is None:
        import threading
        _embedding_model_lock = threading.Lock()
    
    with _embedding_model_lock:
        if _embedding_model is not None:
            return _embedding_model
        
        try:
            from sentence_transformers import SentenceTransformer
            from app.config.settings import get_settings
            
            model_name = get_settings().llm.embedding_model_name or "sentence-transformers/all-mpnet-base-v2"
            logger.info("langmem_manager: loading embedding model: %s", model_name)
            _embedding_model = SentenceTransformer(model_name)
            logger.info("langmem_manager: embedding model loaded")
            return _embedding_model
        except ImportError:
            logger.warning("langmem_manager: sentence-transformers not installed, embeddings disabled")
            return None
        except Exception as exc:
            logger.warning("langmem_manager: failed to load embedding model: %s", exc)
            return None


def generate_embedding(text: str) -> List[float]:
    """Generate embedding vector for text using sentence-transformers.
    
    Raises RuntimeError if embedding model is not available.
    """
    if not text or not text.strip():
        raise ValueError("Text cannot be empty")
    
    model = _get_embedding_model()
    if model is None:
        raise RuntimeError("Embedding model not available - check EMBEDDING_MODEL_NAME env var")
    
    try:
        embedding = model.encode(text, convert_to_numpy=False)
        return embedding.tolist() if hasattr(embedding, 'tolist') else list(embedding)
    except Exception as exc:
        logger.error("langmem_manager.generate_embedding: failed - %s", exc)
        raise RuntimeError(f"Failed to generate embedding: {exc}")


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


async def _put(store: Any, namespace: Tuple[str, ...], key: str, value: Dict[str, Any], *, embedding: Optional[List[float]] = None) -> bool:
    """Put one entry into the store.

    * Plain dict (tests): appends value to store[namespace] list (embedding ignored).
    * LangGraph BaseStore (SupabaseMemoryStore, InMemoryStore, …): calls store.put() with embedding.
    """
    # DIAGNOSTIC LOGGING
    logger.info(
        "_put CALLED:\n"
        "  store_type     = %s\n"
        "  namespace      = %s\n"
        "  key            = %s\n"
        "  is_dict_store  = %s\n"
        "  has_embedding  = %s",
        type(store).__name__ if store else "None",
        namespace,
        key,
        _is_dict_store(store) if store else "N/A",
        embedding is not None,
    )
    
    if store is None:
        logger.error("_put: store is None, returning False")
        return False

    # ── Plain dict store (test / in-process path) ──────────────────────
    if _is_dict_store(store):
        logger.info("_put: using dict store path")
        try:
            if namespace not in store:
                store[namespace] = []
            if isinstance(store[namespace], list):
                # For dict stores, include embedding in value for testing
                entry_with_embedding = value.copy()
                if embedding is not None:
                    entry_with_embedding["embedding"] = embedding
                store[namespace].append(entry_with_embedding)
            else:
                store[namespace] = value
            logger.info("_put: dict store write SUCCESS")
            return True
        except Exception as exc:
            logger.warning("langmem_manager._put(dict/%s): failed — %s", namespace, exc)
            logger.exception("Full traceback:")
            return False

    # ── LangGraph BaseStore path ────────────────────────────────────────
    logger.info("_put: using LangGraph BaseStore path")
    try:
        # Check if store.put accepts embedding parameter
        import inspect
        sig = inspect.signature(store.put)
        has_embedding_param = "embedding" in sig.parameters
        
        logger.info("_put: store.put has embedding parameter = %s", has_embedding_param)
        logger.info("_put: calling store.put...")
        
        if has_embedding_param:
            res = store.put(namespace, key, value, embedding=embedding)
        else:
            # Fallback for stores that don't support embedding
            res = store.put(namespace, key, value)
        
        is_awaitable = inspect.isawaitable(res)
        logger.info("_put: store.put returned, is_awaitable = %s", is_awaitable)
        
        if is_awaitable:
            logger.info("_put: awaiting store.put result...")
            await res
            logger.info("_put: await completed successfully")
        
        logger.info("_put: BaseStore write SUCCESS")
        return True
    except Exception as exc:
        logger.error("langmem_manager._put(%s): FAILED — %s", namespace, exc)
        logger.exception("Full traceback:")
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
    function_name: Optional[str] = None,
) -> bool:
    """Record a raw interaction or failure event to episodic memory.

    Namespace: ("audoclyphia", project_id, repo_id, "episodic")
    
    Args:
        store: Memory store instance
        project_id: Project identifier
        repo_id: Repository identifier
        content: Event content (success/failure message)
        metadata: Additional metadata (kind, language, purpose, etc.)
        function_name: Optional function name for targeted retrieval
    """
    # DIAGNOSTIC LOGGING
    logger.info(
        "=" * 80 + "\nrecord_episodic_memory CALLED:\n"
        "  store_type = %s\n"
        "  project_id = %s\n"
        "  repo_id    = %s\n"
        "  content    = %s\n" +
        "=" * 80,
        type(store).__name__ if store else "None",
        project_id,
        repo_id,
        content[:100] if isinstance(content, str) else str(content)[:100],
    )
    
    if store is None:
        logger.warning(
            "langmem_manager.record_episodic_memory: store is None — "
            "memory for repo %s was not persisted",
            repo_id,
        )
        return False

    namespace = ("audoclyphia", project_id, repo_id, "episodic")
    key = f"epi_{uuid.uuid4().hex}"

    # Add function_name to metadata if provided
    enhanced_metadata = metadata.copy() if metadata else {}
    if function_name:
        enhanced_metadata["function_name"] = function_name

    entry = {
        "content": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "metadata": enhanced_metadata,
    }

    logger.info(
        "record_episodic_memory: calling _put with namespace=%s, key=%s",
        namespace,
        key,
    )
    
    ok = await _put(store, namespace, key, entry)
    
    logger.info(
        "record_episodic_memory: _put returned ok=%s\n" + "=" * 80,
        ok,
    )
    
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
# SEMANTIC MEMORY
# ═══════════════════════════════════════════════════════════════════════

async def record_semantic_memory(
    store: Any,
    project_id: str,
    repo_id: str,
    context: str,
    purpose: str,
    generated_doc: str,
    language: str = "python",
    code_snippet: Optional[str] = None,
    metadata: Optional[Dict[str, Any]] = None,
) -> bool:
    """Record a semantic memory entry with embedding for similarity search.

    Namespace: ("audoclyphia", project_id, repo_id, "semantic")
    
    Args:
        store: Memory store instance
        project_id: Project identifier
        repo_id: Repository identifier
        context: Context description (e.g., "FUNCTION validateToken - JWT auth")
        purpose: Purpose of the documented item
        generated_doc: The generated documentation
        language: Programming language
        code_snippet: Optional code snippet for context
        metadata: Additional metadata (agent, node_kind, etc.)
    
    Returns:
        True if successfully recorded, False otherwise
    """
    if store is None:
        logger.warning(
            "langmem_manager.record_semantic_memory: store is None — "
            "semantic memory for repo %s was not persisted",
            repo_id,
        )
        return False

    namespace = ("audoclyphia", project_id, repo_id, "semantic")
    key = f"sem_{uuid.uuid4().hex}"

    # Generate embedding for similarity search
    embedding_text = f"{context} {purpose}"
    try:
        embedding = generate_embedding(embedding_text)
    except (RuntimeError, ValueError) as exc:
        logger.warning(
            "langmem_manager.record_semantic_memory: failed to generate embedding - %s",
            exc,
        )
        return False

    # Entry value does NOT include embedding - it goes in the embedding column
    entry = {
        "context": context,
        "purpose": purpose,
        "generated_doc": generated_doc,
        "language": language,
        "code_snippet": code_snippet,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata or {},
    }

    # Pass embedding separately to put method
    ok = await _put(store, namespace, key, entry, embedding=embedding)
    if not ok:
        logger.warning(
            "langmem_manager.record_semantic_memory: _put failed for repo %s",
            repo_id,
        )
    return ok


async def search_semantic_similar(
    store: Any,
    project_id: str,
    repo_id: str,
    query_context: str,
    query_purpose: str,
    *,
    limit: int = 5,
    similarity_threshold: float = 0.7,
) -> List[Dict[str, Any]]:
    """Search semantic memory for similar contexts using vector similarity.

    Args:
        store: Memory store instance
        project_id: Project identifier
        repo_id: Repository identifier
        query_context: Context description to search for
        query_purpose: Purpose description to search for
        limit: Maximum number of results
        similarity_threshold: Minimum cosine similarity (0-1)

    Returns:
        List of similar semantic entries with similarity scores
    """
    if store is None:
        logger.warning("langmem_manager.search_semantic_similar: store is None")
        return []

    # Generate query embedding
    query_text = f"{query_context} {query_purpose}"
    try:
        query_embedding = generate_embedding(query_text)
    except (RuntimeError, ValueError) as exc:
        logger.warning(
            "langmem_manager.search_semantic_similar: failed to generate query embedding - %s",
            exc,
        )
        return []

    namespace = ("audoclyphia", project_id, repo_id, "semantic")

    # Check if store supports vector search
    if hasattr(store, "search_similar"):
        try:
            items = await store.search_similar(
                namespace=namespace,
                query_embedding=query_embedding,
                limit=limit,
                similarity_threshold=similarity_threshold,
            )
            
            results = []
            for item in items:
                result = item.value.copy()
                result["similarity"] = getattr(item, "similarity", 0.0)
                results.append(result)
            
            logger.info(
                "langmem_manager.search_semantic_similar: found %d similar entries",
                len(results),
            )
            return results
        except Exception as exc:
            logger.warning(
                "langmem_manager.search_semantic_similar: vector search failed - %s",
                exc,
            )
            return []
    else:
        # Fallback: retrieve all and compute similarity locally
        logger.info("langmem_manager.search_semantic_similar: store does not support vector search, using fallback")
        all_entries = await _search(store, namespace)
        
        # Compute cosine similarity locally
        try:
            from scipy.spatial.distance import cosine
        except ImportError:
            logger.warning("langmem_manager.search_semantic_similar: scipy not available, returning empty")
            return []
        
        results = []
        for entry in all_entries:
            entry_embedding = entry.get("embedding")
            if entry_embedding and isinstance(entry_embedding, list):
                similarity = 1 - cosine(query_embedding, entry_embedding)
                if similarity >= similarity_threshold:
                    result = entry.copy()
                    result["similarity"] = similarity
                    results.append(result)
        
        # Sort by similarity and limit
        results.sort(key=lambda x: x["similarity"], reverse=True)
        return results[:limit]


async def search_episodic_similar(
    store: Any,
    project_id: str,
    repo_id: str,
    query_purpose: str,
    function_name: Optional[str] = None,
    *,
    limit: int = 10,
) -> List[Dict[str, Any]]:
    """Search episodic memory for similar events using purpose similarity.

    First tries exact function_name match, then falls back to purpose-based similarity.

    Args:
        store: Memory store instance
        project_id: Project identifier
        repo_id: Repository identifier
        query_purpose: Purpose description to search for
        function_name: Optional exact function name to match
        limit: Maximum number of results

    Returns:
        List of similar episodic entries
    """
    if store is None:
        logger.warning("langmem_manager.search_episodic_similar: store is None")
        return []

    namespace = ("audoclyphia", project_id, repo_id, "episodic")
    all_entries = await _search(store, namespace)

    # If function_name provided, try exact match first
    if function_name:
        exact_matches = [
            e for e in all_entries
            if e.get("metadata", {}).get("function_name") == function_name
        ]
        if exact_matches:
            logger.info(
                "langmem_manager.search_episodic_similar: found %d exact matches for function %s",
                len(exact_matches),
                function_name,
            )
            return exact_matches[:limit]

    # Otherwise, use purpose-based similarity
    if not query_purpose:
        # No purpose, return most recent entries
        return all_entries[:limit]

    # Compute purpose similarity using embeddings
    try:
        query_embedding = generate_embedding(query_purpose)
    except (RuntimeError, ValueError) as exc:
        logger.warning(
            "langmem_manager.search_episodic_similar: failed to generate query embedding - %s",
            exc,
        )
        return all_entries[:limit]

    # Compute similarity for entries with purpose
    try:
        from scipy.spatial.distance import cosine
    except ImportError:
        logger.warning("langmem_manager.search_episodic_similar: scipy not available, returning recent entries")
        return all_entries[:limit]
    
    scored = []
    for entry in all_entries:
        entry_purpose = entry.get("metadata", {}).get("purpose", "")
        if entry_purpose:
            try:
                entry_embedding = generate_embedding(entry_purpose)
                similarity = 1 - cosine(query_embedding, entry_embedding)
                scored.append((entry, similarity))
            except (RuntimeError, ValueError):
                # Skip entries where embedding generation fails
                continue

    # Sort by similarity and return top results
    scored.sort(key=lambda x: x[1], reverse=True)
    results = [entry for entry, _ in scored[:limit]]
    
    logger.info(
        "langmem_manager.search_episodic_similar: found %d similar episodic entries",
        len(results),
    )
    return results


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
    query_purpose: Optional[str] = None,
    function_name: Optional[str] = None,
    use_similarity: bool = True,
) -> Dict[str, Any]:
    """Retrieve episodic, procedural (global + project), and semantic memories.

    Namespaces
    ----------
    Semantic          : ("audoclyphia", project_id, repo_id, "semantic")
    Project Procedural: ("audoclyphia", project_id, "procedural")
    Global Procedural : ("audoclyphia", "skills", doc_type, language)
    Episodic          : ("audoclyphia", project_id, repo_id, "episodic")
    User Preferences  : ("_user_", user_id)   — only when user_id is given

    Args:
        store: Memory store instance
        project_id: Project identifier
        repo_id: Repository identifier
        agent_name: Agent name (for logging)
        doc_type: Document type
        language: Programming language
        user_id: Optional user ID for preferences
        query_purpose: Optional purpose for similarity-based episodic retrieval
        function_name: Optional function name for exact episodic match
        use_similarity: If True, use similarity search for episodic memory
    """
    semantic_entries   = await _search(store, ("audoclyphia", project_id, repo_id, "semantic"))
    proj_rules         = await _search(store, ("audoclyphia", project_id, "procedural"))
    global_rules       = await _search(store, ("audoclyphia", "skills", doc_type, language))
    
    # Use similarity search for episodic if requested, otherwise retrieve all
    if use_similarity and (query_purpose or function_name):
        episodes = await search_episodic_similar(
            store=store,
            project_id=project_id,
            repo_id=repo_id,
            query_purpose=query_purpose or "",
            function_name=function_name,
            limit=20,
        )
    else:
        episodes = await _search(store, ("audoclyphia", project_id, repo_id, "episodic"))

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
