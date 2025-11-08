from typing import Dict, Any

class TreeCache:
    
    def __init__(self):
        self._cache: Dict[int, Any] = {}  # {project_id: tree}
    
    def get(self, project_id: int):
        if project_id in self._cache:
            tree = self._cache[project_id]
            return tree
        return None
    
    def set(self, project_id: int, tree):
        self._cache[project_id] = tree

    def invalidate(self, project_id: int):
        if project_id in self._cache:
            del self._cache[project_id]

# Global cache instance
tree_cache = TreeCache()