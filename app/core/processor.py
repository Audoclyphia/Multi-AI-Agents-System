import logging
from app.api.models import InitializePayload, UpdatePayload, FileResponse, Repository
from app.graphs.main_graph import create_main_workflow
from app.agents.core.state import MainWorkflowState
from typing import List, Dict, Any

logger = logging.getLogger(__name__)

def process_task(payload: Dict[str, Any]) -> Dict[str, Any]:
    """
    Router function that determines the task type and runs the appropriate workflow.
    """
    task_type = payload.get("task_type")
    
    logger.info(f"Processing task type: {task_type}")

    if task_type == "INITIALIZE":
        return handle_initialization(payload)
    elif task_type == "UPDATE":
        return handle_update(payload)
    else:
        logger.warning(f"Unknown task type: {task_type}")
        return None

def handle_initialization(data: Dict[str, Any]) -> Dict[str, Any]:
    try:
        # 1. Validate Payload using Pydantic (ensures data integrity)
        # Note: We adapt the raw dict to the Pydantic model
        payload = InitializePayload(
            event_type="initialization", # Internal mapping
            repository=data["repository"],
            structure=data["structure"],
            key_files=data["key_files"],
            package_info=data["package_info"],
            installation_id=data["installation_id"]
        )

        workflow = create_main_workflow()
        
        # 2. Prepare LangGraph State
        initial_state: MainWorkflowState = {
            "repository_url": f"https://github.com/{payload.repository.full_name}",
            "repository_id": payload.repository.full_name,
            "repository_path": None,
            "repository_name": payload.repository.name,
            "repository_description": payload.repository.description or "",
            "existing_readme_files": {},
            "code_interpreter_state": {
                "files": [{"id": path, "text": content} for path, content in payload.key_files.items()],
                "project_tree": None,
                "added_files": [],
                "modified_files": [],
                "deleted_files": [],
                "chunks": {},
                "relations": None,
                "error": None,
                "messages": []
            },
            "doc_synthesizer_state": None,
            "current_agent": "code_interpreter",
            "completed_agents": [],
            "final_output": {},
            "error": None
        }
        
        # 3. Invoke AI Workflow
        result_state = workflow.invoke(initial_state)
        
        # 4. Extract Files
        files = _extract_files_from_result(result_state, payload.repository)
        
        # 5. Return payload for Node.js Consumer
        return {
            "success": True,
            "task_type": "INITIALIZE",
            "installation_id": payload.installation_id,
            "repository": data["repository"],
            "files": [f.dict() for f in files],
            "commit_message": "🎉 AutoDoc: Initialized project documentation"
        }

    except Exception as e:
        logger.error(f"Error in initialization: {str(e)}")
        return _error_response(data, str(e))

def handle_update(data: Dict[str, Any]) -> Dict[str, Any]:
    try:
        payload = UpdatePayload(
            event_type="push",
            repository=data["repository"],
            commits=data["commits"],
            changed_files=data["changed_files"],
            file_contents=data["file_contents"],
            current_readme_files=data["current_readme_files"],
            installation_id=data["installation_id"]
        )

        logger.info(f"Update for {payload.repository.full_name}, changed files: {len(payload.changed_files)}")
        workflow = create_main_workflow()
        
        # Extract file changes from commits
        added_files = []
        modified_files = []
        deleted_files = []
        for commit in payload.commits:
            added_files.extend(commit.added)
            modified_files.extend(commit.modified)
            deleted_files.extend(commit.removed)
        
        initial_state: MainWorkflowState = {
            "repository_url": f"https://github.com/{payload.repository.full_name}",
            "repository_id": payload.repository.full_name,
            "repository_path": None,
            "repository_name": payload.repository.name,
            "repository_description": payload.repository.description or "",
            "existing_readme_files": payload.current_readme_files,
            "code_interpreter_state": {
                "files": [{"id": path, "text": content} for path, content in payload.file_contents.items()],
                "project_tree": None,
                "added_files": added_files,
                "modified_files": modified_files,
                "deleted_files": deleted_files,
                "chunks": {},
                "relations": None,
                "error": None,
                "messages": []
            },
            "doc_synthesizer_state": None,
            "current_agent": "code_interpreter", 
            "completed_agents": [],
            "final_output": {},
            "error": None
        }
        
        result_state = workflow.invoke(initial_state)
        
        files = _extract_files_from_result(result_state, payload.repository, payload.changed_files)
        
        return {
            "success": True,
            "task_type": "UPDATE",
            "installation_id": payload.installation_id,
            "repository": data["repository"],
            "files": [f.dict() for f in files],
            "commit_message": f"📝 AutoDoc: Updated docs for {len(payload.commits)} commits"
        }
        
    except Exception as e:
        logger.error(f"Error in update: {str(e)}")
        return _error_response(data, str(e))

def _extract_files_from_result(result: MainWorkflowState, repository: Repository, changed_files: List[str] = None) -> List[FileResponse]:
    """Extract files from workflow result and format for response"""
    files = []
    
    if not result:
        return files
    
    # Get documentation from doc synthesizer
    doc_state = result.get("doc_synthesizer_state", {}) or {}
    
    # README.md
    if readme_content := doc_state.get("readme_content"):
        files.append(FileResponse(
            path="README.md",
            content=readme_content,
            encoding="utf8"
        ))
    
    # Updated code files with comments/docstrings
    code_comments = doc_state.get("code_comments", {})
    docstrings = doc_state.get("docstrings", {})
    
    for file_path, content in code_comments.items():
        # Only include changed files for updates, all files for initialization
        if changed_files is None or any(cf in file_path for cf in changed_files):
            files.append(FileResponse(
                path=file_path,
                content=content,
                encoding="utf8"
            ))
    
    for file_path, content in docstrings.items():
        if changed_files is None or any(cf in file_path for cf in changed_files):
            # Avoid duplicates if same file has both comments and docstrings
            if not any(f.path == file_path for f in files):
                files.append(FileResponse(
                    path=file_path,
                    content=content,
                    encoding="utf8"
                ))
    
    # API Documentation
    if api_docs := doc_state.get("api_documentation"):
        files.append(FileResponse(
            path="docs/API.md",
            content=api_docs,
            encoding="utf8"
        ))
    
    return files

def _error_response(original_data, error_msg):
    return {
        "success": False,
        "installation_id": original_data.get("installation_id"),
        "repository": original_data.get("repository"),
        "error": error_msg,
        "files": []
    }