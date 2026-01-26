from abc import ABC, abstractmethod
from typing import Dict, Any, List, Optional, Callable, Type
from functools import wraps
import asyncio
import logging

from pydantic import BaseModel
from langchain.tools import BaseTool, StructuredTool

from ...domain.entities.repository import Repository
from ...domain.entities.file import File


logger = logging.getLogger(__name__)


class BaseAgentTool(ABC):
    """Abstract base for all agent tools."""
    
    def __init__(self, tool_name: str, tool_description: str, category: str = "general"):
        self.name = tool_name
        self.description = tool_description
        self.category = category
        self._validate_tool()
    
    def _validate_tool(self) -> None:
        """Validate tool configuration."""
        if not self.name:
            raise ValueError("Tool must have a name")
        if not self.description:
            raise ValueError("Tool must have a description")
    
    @abstractmethod
    async def execute(self, **kwargs) -> Any:
        """Execute tool logic."""
        pass
    
    def to_langchain_tool(self) -> BaseTool:
        """Convert to LangChain tool."""
        return StructuredTool.from_function(
            coroutine=self.execute,  # Use async directly
            name=self.name,
            description=self.description,
            args_schema=self._get_args_schema()
        )
    
    def _get_args_schema(self) -> Optional[Type[BaseModel]]:
        """Get Pydantic model for tool arguments. Override in subclasses."""
        return None


def agent_tool(name: str, description: str, category: str = "general"):
    """Decorator to register functions as agent tools."""
    def decorator(func: Callable):
        @wraps(func)
        async def wrapper(*args, **kwargs):
            if asyncio.iscoroutinefunction(func):
                return await func(*args, **kwargs)
            return func(*args, **kwargs)
        
        wrapper.tool_name = name
        wrapper.tool_description = description
        wrapper.tool_category = category
        wrapper.is_agent_tool = True
        return wrapper
    return decorator


# ============== Tool Input Schemas ==============

class VectorSearchInput(BaseModel):
    """Input schema for vector store search."""
    query: str
    k: int = 5
    filters: Dict[str, Any] = {}


class KnowledgeGraphInput(BaseModel):
    """Input schema for knowledge graph queries."""
    query_type: str  # "dependencies", "relationships", "patterns"
    params: Dict[str, Any]


class FileAnalysisInput(BaseModel):
    """Input schema for file analysis."""
    path: Optional[str] = None
    include_content: bool = False


# ============== Common Tools ==============

class VectorStoreSearchTool(BaseAgentTool):
    """Tool for searching vector store for similar code/documentation."""
    
    def __init__(self, vector_store: "ChromaVectorStore"):
        super().__init__(
            tool_name="search_vector_store",
            tool_description="Search for similar code snippets or documentation in vector store",
            category="retrieval"
        )
        self.vector_store = vector_store
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return VectorSearchInput
    
    async def execute(
        self, 
        query: str, 
        k: int = 5, 
        filters: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> List[Dict[str, Any]]:
        """Search vector store for similar content."""
        try:
            results = await self.vector_store.similarity_search(
                query=query,
                k=k,
                filters=filters or {}
            )
            logger.debug(f"Vector search for '{query[:50]}...' returned {len(results)} results")
            return results
        except Exception as e:
            logger.error(f"Vector store search failed: {e}")
            return [{"error": str(e), "query": query}]


class KnowledgeGraphQueryTool(BaseAgentTool):
    """Tool for querying knowledge graph for code relationships."""
    
    def __init__(self, knowledge_graph: "Neo4jService"):
        super().__init__(
            tool_name="query_knowledge_graph",
            tool_description="Query knowledge graph for code relationships, dependencies, and patterns",
            category="retrieval"
        )
        self.knowledge_graph = knowledge_graph
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return KnowledgeGraphInput
    
    async def execute(
        self, 
        query_type: str, 
        params: Dict[str, Any],
        **kwargs
    ) -> List[Dict[str, Any]]:
        """Execute knowledge graph query."""
        query_handlers = {
            "dependencies": self.knowledge_graph.get_code_dependencies,
            "relationships": self.knowledge_graph.get_entity_relationships,
            "patterns": self.knowledge_graph.find_code_patterns,
            "structure": self.knowledge_graph.get_code_structure,
        }
        
        handler = query_handlers.get(query_type)
        if not handler:
            return [{"error": f"Unknown query type: {query_type}", "valid_types": list(query_handlers.keys())}]
        
        try:
            results = await handler(**params)
            logger.debug(f"KG query '{query_type}' returned {len(results)} results")
            return results
        except Exception as e:
            logger.error(f"Knowledge graph query failed: {e}")
            return [{"error": str(e), "query_type": query_type}]


class FileSystemTool(BaseAgentTool):
    """Tool for reading and analyzing file system structure."""
    
    def __init__(self):
        super().__init__(
            tool_name="analyze_file_structure",
            tool_description="Analyze repository file structure and relationships",
            category="analysis"
        )
    
    def _get_args_schema(self) -> Type[BaseModel]:
        return FileAnalysisInput
    
    async def execute(
        self, 
        files: List[File],
        path: Optional[str] = None,
        **kwargs
    ) -> Dict[str, Any]:
        """Analyze file structure."""
        try:
            if path:
                return self._analyze_path(files, path)
            
            return {
                "total_files": len(files),
                "file_types": self._categorize_files(files),
                "directory_structure": self._get_directory_tree(files),
                "main_entries": self._find_main_entries(files)
            }
        except Exception as e:
            logger.error(f"File analysis failed: {e}")
            return {"error": str(e)}
    
    def _analyze_path(self, files: List[File], path: str) -> Dict[str, Any]:
        """Analyze specific file/directory path."""
        matching_files = [f for f in files if f.path.startswith(path)]
        return {
            "path": path,
            "file_count": len(matching_files),
            "files": [{"path": f.path, "language": f.language} for f in matching_files[:20]],
            "extensions": self._categorize_files(matching_files)
        }
    
    def _categorize_files(self, files: List[File]) -> Dict[str, int]:
        """Categorize files by extension."""
        categories: Dict[str, int] = {}
        for file in files:
            ext = file.extension if file.extension else 'no_extension'
            categories[ext] = categories.get(ext, 0) + 1
        return dict(sorted(categories.items(), key=lambda x: x[1], reverse=True))
    
    def _get_directory_tree(self, files: List[File], max_depth: int = 3) -> Dict[str, Any]:
        """Get directory tree structure."""
        tree: Dict[str, Any] = {"name": "root", "children": {}, "file_count": 0}
        
        for file in files:
            parts = file.path.split('/')
            current = tree
            
            for i, part in enumerate(parts[:-1]):  # Exclude filename
                if i >= max_depth:
                    break
                if part not in current["children"]:
                    current["children"][part] = {"name": part, "children": {}, "file_count": 0}
                current = current["children"][part]
                current["file_count"] += 1
        
        return tree
    
    def _find_main_entries(self, files: List[File]) -> List[str]:
        """Find main entry points."""
        main_patterns = [
            'main.py', 'app.py', 'index.py', 'server.py', '__main__.py',
            'main.js', 'index.js', 'app.js', 'server.js',
            'main.ts', 'index.ts', 'app.ts',
            'main.go', 'main.rs', 'Main.java',
        ]
        found = []
        for file in files:
            filename = file.filename
            if filename in main_patterns:
                found.append(file.path)
        return found


# ============== Tool Registry ==============

class ToolRegistry:
    """Registry for managing agent tools (Singleton)."""
    
    _instance: Optional["ToolRegistry"] = None
    _tools: Dict[str, BaseAgentTool]
    
    def __new__(cls) -> "ToolRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._tools = {}
        return cls._instance
    
    def register_tool(self, tool: BaseAgentTool) -> None:
        """Register a tool in the registry."""
        if tool.name in self._tools:
            logger.warning(f"Tool '{tool.name}' already registered, overwriting")
        self._tools[tool.name] = tool
        logger.debug(f"Registered tool: {tool.name}")
    
    def unregister_tool(self, name: str) -> bool:
        """Unregister a tool by name."""
        if name in self._tools:
            del self._tools[name]
            return True
        return False
    
    def get_tool(self, name: str) -> Optional[BaseAgentTool]:
        """Get tool by name."""
        return self._tools.get(name)
    
    def get_all_tools(self) -> List[BaseAgentTool]:
        """Get all registered tools."""
        return list(self._tools.values())
    
    def get_tools_by_category(self, category: str) -> List[BaseAgentTool]:
        """Get tools by category."""
        return [tool for tool in self._tools.values() if tool.category == category]
    
    def get_langchain_tools(self) -> List[BaseTool]:
        """Get all tools as LangChain tools."""
        return [tool.to_langchain_tool() for tool in self._tools.values()]


# Global registry instance
tool_registry = ToolRegistry()