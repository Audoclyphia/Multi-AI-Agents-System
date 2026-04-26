from typing import Any, Dict, List, Optional
import json

async def resolve_entity(
    kg_client,
    name: str,
    repo_id: str,
    *,
    file_path: Optional[str] = None,
    kind: Optional[str] = None,
    context_hints: Optional[List[str]] = None,
) -> List[Dict[str, Any]]:
    """Resolve an entity name to specific KG nodes using structural context.
    
    Resolution strategy (ordered by specificity):
    1. Exact URI match (if provided)
    2. Name + file_path + repo_id (unique in practice)
    3. Name + kind + repo_id (may return multiple)
    4. Name + repo_id only (broadest, may be ambiguous)
    
    Returns ranked candidates with confidence scores.
    """
    from .queries import entity_resolution_query
    
    query = entity_resolution_query()
    params = {
        "repo_id": repo_id,
        "name": name,
        "file_path": file_path or "",
        "kind": kind or ""
    }
    
    if not kg_client:
        return []
    
    results = await kg_client.execute_query(query, params)
    
    # Optional: apply context hints to rank candidates, but for now we just return them.
    # The Cypher query should return them roughly ordered or scored if possible.
    return results

def build_disambiguation_label(node: Dict[str, Any]) -> str:
    """Build a human-readable label for the LLM.
    
    Example: "BaseModel (app/models/user.py, User Management domain)"
    Instead of just: "BaseModel"
    """
    name = node.get("name") or "?"
    path = node.get("file_path") or ""
    domain = node.get("summary_feature_domain") or ""
    
    parts = [name]
    if path:
        parts.append(path)
    if domain:
        parts.append(f"{domain} domain")
    
    return f"{parts[0]} ({', '.join(parts[1:])})" if len(parts) > 1 else str(name)
