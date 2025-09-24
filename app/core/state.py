from typing import TypedDict, List, Dict, Optional
from langchain_core.messages import BaseMessage

class CodeInterpreterState(TypedDict):
    directory_path: str
    files: List[Dict[str, str]]  # [{"id": filename, "text": content}]
    chunks: List[Dict[str, str]]  # [{"id": chunk_id, "text": chunk_content}]
    embeddings_generated: bool
    query: Optional[str]
    query_results: Optional[str]
    error: Optional[str]
    messages: List[BaseMessage]
    summary: str