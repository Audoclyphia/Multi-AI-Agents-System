from typing import TypedDict, List, Dict, Any, Optional
from langchain_core.messages import BaseMessage
from app.model.tree import Tree

class CodeInterpreterState(TypedDict):
    files: List[Dict[str, str]]  # [{"id": filepath, "text": content}]
    added_files: List[str]
    modified_files: List[str]
    deleted_files: List[str]

    project_tree: Tree

    chunks: Dict[str, Any]  # {filepath: chunk}

    relations: Any
    
    error: Optional[str]
    messages: List[BaseMessage]