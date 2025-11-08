from typing import Dict, Any, Optional
from app.agents.CodeInterpreter.workflow import create_code_interpreter_workflow
from app.agents.core.state import CodeInterpreterState
from pathlib import Path

class CodeInterpreter:
    
    def __init__(self, directory_path: str, files):
        current_dir = Path(__file__).parent
        # Go up to app directory
        app_dir = current_dir.parent
        self.directory_path = app_dir / directory_path
        self.workflow = create_code_interpreter_workflow()
        self.files = files
    
    def analyze(self) -> Dict[str, Any]:
        initial_state: CodeInterpreterState = {
            "files": self.files,
            "added_files": {},
            "modified_files": {},
            "deleted_files": [],
            "project_tree": None,
            "chunks": {},
            "embeddings_generated": False,
            "error": None,
            "messages": []
        }
        
        # Run the workflow
        result = self.workflow.invoke(initial_state)
        
        return result