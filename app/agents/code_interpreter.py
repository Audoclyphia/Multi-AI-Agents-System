from typing import Dict, Any, Optional
from graphs.workflows.code_interpreter import create_code_interpreter_workflow
from core.state import CodeInterpreterState
from pathlib import Path

class CodeInterpreter:
    
    def __init__(self, directory_path: str):
        current_dir = Path(__file__).parent
        app_dir = current_dir.parent
        # Keep directory_path as a string. If they passed a relative path, make it relative to app_dir
        full_path = (app_dir / directory_path) if directory_path else app_dir
        self.directory_path = str(full_path)

        self.workflow = create_code_interpreter_workflow()
    
    def analyze(self, query: Optional[str] = None) -> Dict[str, Any]:
        initial_state: CodeInterpreterState = {
            "directory_path": self.directory_path,
            "files": [],
            "chunks": [],
            "embeddings_generated": False,
            "query": query,
            "query_results": None,
            "error": None,
            "messages": [],
            "summary": ""
        }
        
        # Run the workflow
        result = self.workflow.invoke(initial_state)
        
        return result
    
    def query(self, question: str) -> str:
        # Assuming embeddings are already generated
        state: CodeInterpreterState = {
            "directory_path": self.directory_path,
            "files": [],
            "chunks": [],
            "embeddings_generated": True,
            "query": question,
            "query_results": None,
            "error": None,
            "messages": [],
            "summary": ""
        }
        
        # Run only the query part
        result = self.workflow.invoke(state)
        
        return result.get("query_results", "No results found")