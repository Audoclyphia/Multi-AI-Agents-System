from typing import TypedDict, List, Dict, Any, Optional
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


class DocSynthesizerState(TypedDict):
    # Input from Code Interpreter
    code_analysis: Optional[Dict[str, Any]]
    repository_structure: Optional[Dict[str, Any]]
    
    # Doc Synthesizer specific
    readme_content: Optional[str]
    existing_readme: Optional[str]
    existing_readme_files: Dict[str, str]  # filename -> content
    readme_decision: Optional[str]  # "CREATE", "UPDATE", "END"
    readme_insights: Optional[str]  # What needs to be updated
    code_comments: Dict[str, str]  # file_path -> updated_content
    docstrings: Dict[str, str]     # file_path -> updated_content
    api_documentation: Optional[str]
    
    # Processing state
    current_task: str  # "readme", "comments", "docstrings", "api_docs"
    completed_tasks: List[str]
    error: Optional[str]
    messages: List[BaseMessage]



# Main orchestrator state (combines all agents)
class MainWorkflowState(TypedDict):
    # Repository info
    repository_url: str
    repository_path: Optional[str]
    repository_name: str
    repository_description: str
    existing_readme_files: Dict[str, str]  # filename -> content
    
    # Agent states
    code_interpreter_state: Optional[CodeInterpreterState]
    doc_synthesizer_state: Optional[DocSynthesizerState]
    
    # Workflow control
    current_agent: str
    completed_agents: List[str]
    final_output: Dict[str, Any]
    error: Optional[str]