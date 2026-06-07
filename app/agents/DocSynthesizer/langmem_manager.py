import uuid
import json
import logging
import inspect
from typing import Any, Dict, List, Optional, Tuple, Union
from datetime import datetime, timezone

from app.infrastructure.llm.provider import get_chat_model

logger = logging.getLogger(__name__)


def _get_consolidation_llm():
    """Return an OpenRouter LLM for memory consolidation.
    
    Explicitly pinned to OpenRouter so memory consolidation always uses the
    OPENROUTER_API_KEY regardless of the default LLM_PROVIDER setting.
    """
    return get_chat_model(provider="openrouter", temperature=0.0)

# ═══════════════════════════════════════════════════════════════════════
# STORE UTILITIES (SUPPORTING BOTH SYNC/ASYNC & DICT/BASESTORE)
# ═══════════════════════════════════════════════════════════════════════

async def _store_put(store: Any, namespace: Tuple[str, ...], key: str, value: Dict[str, Any]) -> bool:
    """Put a value into store, supporting both dict-like and LangGraph BaseStore backends."""
    if store is None:
        return False
    
    # Dict-like store
    if hasattr(store, "__setitem__") or isinstance(store, dict):
        try:
            if namespace not in store:
                store[namespace] = []
            # Append if list, or store directly if not
            if isinstance(store[namespace], list):
                store[namespace].append(value)
            else:
                store[namespace] = value
            return True
        except Exception as exc:
            logger.warning("langmem_manager._store_put(dict): failed (%s)", exc)
            return False

    # LangGraph BaseStore-like backend
    if hasattr(store, "put"):
        try:
            res = store.put(namespace, key, value)
            if inspect.isawaitable(res):
                await res
            return True
        except Exception as exc:
            logger.warning("langmem_manager._store_put(put): failed (%s)", exc)
            return False
            
    return False


async def _store_search(store: Any, namespace: Tuple[str, ...]) -> List[Dict[str, Any]]:
    """Search / retrieve values from store, supporting dict-like and LangGraph BaseStore."""
    if store is None:
        return []

    # Dict-like store
    if hasattr(store, "__getitem__") or isinstance(store, dict):
        try:
            data = store.get(namespace, [])
            return data if isinstance(data, list) else [data] if data else []
        except Exception as exc:
            logger.warning("langmem_manager._store_search(dict): failed (%s)", exc)
            return []

    # LangGraph BaseStore-like backend
    if hasattr(store, "search"):
        try:
            res = store.search(namespace)
            if inspect.isawaitable(res):
                items = await res
            else:
                items = res
            
            entries = []
            for item in items or []:
                if hasattr(item, "value"):
                    entries.append(item.value)
                elif isinstance(item, dict) and "value" in item:
                    entries.append(item["value"])
            return entries
        except Exception as exc:
            logger.warning("langmem_manager._store_search(search): failed (%s)", exc)
            return []

    return []


# ═══════════════════════════════════════════════════════════════════════
# LANGMEM MANAGER IMPLEMENTATION
# ═══════════════════════════════════════════════════════════════════════

async def record_episodic_memory(
    store: Any,
    project_id: str,
    repo_id: str,
    content: Union[str, Dict[str, Any]],
    metadata: Optional[Dict[str, Any]] = None,
) -> bool:
    """Record a raw interaction or failure to episodic memory.
    
    Namespace: ("audoclyphia", project_id, repo_id, "episodic")
    """
    namespace = ("audoclyphia", project_id, repo_id, "episodic")
    key = f"epi_{uuid.uuid4().hex}"
    
    entry = {
        "content": content,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "metadata": metadata or {},
    }
    
    return await _store_put(store, namespace, key, entry)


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
    
    Namespaces:
      - Semantic: ("audoclyphia", project_id, repo_id, "semantic")
      - Project Procedural: ("audoclyphia", project_id, "procedural")
      - Global Procedural: ("audoclyphia", "skills", doc_type, language)
      - Episodic: ("audoclyphia", project_id, repo_id, "episodic")
    """
    # 1. Semantic memory
    semantic_namespace = ("audoclyphia", project_id, repo_id, "semantic")
    semantic_entries = await _store_search(store, semantic_namespace)
    
    # 2. Project procedural rules
    proj_procedural_namespace = ("audoclyphia", project_id, "procedural")
    proj_rules = await _store_search(store, proj_procedural_namespace)
    
    # 3. Global procedural rules
    global_procedural_namespace = ("audoclyphia", "skills", doc_type, language)
    global_rules = await _store_search(store, global_procedural_namespace)
    
    # 4. Episodic memories
    episodic_namespace = ("audoclyphia", project_id, repo_id, "episodic")
    episodes = await _store_search(store, episodic_namespace)
    
    # Optional fallback/merge with user preferences if user_id is provided
    user_prefs = []
    if user_id:
        user_prefs_namespace = ("_user_", user_id)
        user_prefs = await _store_search(store, user_prefs_namespace)
        
    return {
        "semantic": semantic_entries,
        "procedural_project": proj_rules,
        "procedural_global": global_rules,
        "episodic": episodes,
        "user_preferences": user_prefs,
    }


from pydantic import BaseModel, Field
from langmem import create_memory_manager

class ProceduralRule(BaseModel):
    rule: str = Field(description="Short, descriptive title of the rule")
    context: str = Field(description="When this rule applies (e.g. python files, readme generation, comment formatting)")
    instruction: str = Field(description="Concrete action steps the agent should take or avoid")


async def trigger_memory_consolidation(
    store: Any,
    project_id: str,
    repo_id: str,
    agent_name: str,
) -> bool:
    """Consolidate raw episodic memories into general procedural rules using the langmem library.
    
    Uses langmem's create_memory_manager to extract/update memories from episodes.
    """
    episodic_namespace = ("audoclyphia", project_id, repo_id, "episodic")
    episodes = await _store_search(store, episodic_namespace)
    
    if not episodes:
        logger.info("No episodic memories found for consolidation.")
        return False
        
    proj_procedural_namespace = ("audoclyphia", project_id, "procedural")
    existing_rules = await _store_search(store, proj_procedural_namespace)
    
    # 1. Format the episodic entries as a series of conversation turns for langmem
    messages = []
    for epi in episodes:
        content = epi.get("content")
        meta = epi.get("metadata", {})
        messages.append({
            "role": "user",
            "content": f"Feedback/Event: {content}\nMetadata: {meta}"
        })
        messages.append({
            "role": "assistant",
            "content": "Understood. I will extract a general rule from this to prevent it from happening again."
        })
        
    # 2. Format existing rules into instances of ProceduralRule
    existing = []
    for rule in existing_rules:
        existing.append(ProceduralRule(
            rule=rule.get("rule") or "",
            context=rule.get("context") or "",
            instruction=rule.get("instruction") or ""
        ))
        
    try:
        # 3. Initialize the memory manager using the langmem library
        llm = _get_consolidation_llm()
        instructions = (
            "You are a senior Long-Term Memory Manager.\n"
            "Analyze the provided feedback/success/failure events (episodic memories) and consolidate them into actionable, high-quality guidelines and rules (ProceduralRule schema).\n"
            "Try to extract generalized, distinct, non-overlapping rules that the agent must follow to avoid repeating past failures or to repeat successful patterns.\n"
            "Update, refine, or merge with existing rules where applicable."
        )
        
        manager = create_memory_manager(
            llm,
            schemas=[ProceduralRule],
            instructions=instructions,
        )
        
        # 4. Invoke the langmem manager
        result = await manager.ainvoke({"messages": messages, "existing": existing})
        
        # 5. Extract results from memories list
        rules = []
        for mem in result.get("memories", []):
            rules.append({
                "rule": mem.rule,
                "context": mem.context,
                "instruction": mem.instruction,
            })
            
        # Write consolidated rules back to project procedural memory
        if hasattr(store, "__setitem__") or isinstance(store, dict):
            store[proj_procedural_namespace] = rules
        else:
            # Overwrite or write key
            for idx, rule in enumerate(rules):
                key = f"rule_{idx}"
                await _store_put(store, proj_procedural_namespace, key, rule)
                
        logger.info("Successfully consolidated %d episodic memories into %d procedural rules using langmem.", len(episodes), len(rules))
        return True
    except Exception as exc:
        logger.error("Failed to consolidate memory for agent %s: %s", agent_name, exc)
        return False
