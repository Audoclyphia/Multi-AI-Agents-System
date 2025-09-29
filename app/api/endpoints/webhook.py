from fastapi import APIRouter, HTTPException
from app.api.models import UpdatePayload, InitializePayload, APIResponse, FileResponse, Repository
from app.graphs.main_graph import create_main_workflow
from app.core.state import MainWorkflowState
from typing import List
import asyncio
import base64
import os

router = APIRouter()

async def _run_workflow_in_thread(workflow, initial_state):
    loop = asyncio.get_event_loop()
    # run the potentially blocking workflow.invoke in a threadpool
    result = await loop.run_in_executor(None, workflow.invoke, initial_state)
    return result

@router.post("/initialize", response_model=APIResponse)
async def initialize_repository(payload: InitializePayload):
    try:
        workflow = create_main_workflow()
        initial_state: MainWorkflowState = {
            "repository_url": f"https://github.com/{payload.repository.full_name}",
            "repository_path": None,
            "repository_name": payload.repository.name,
            "repository_description": payload.repository.description or "",
            "existing_readme_files": {},
            "code_interpreter_state": {
                "directory_path": "",
                "files": [{"id": path, "text": content} for path, content in payload.key_files.items()],
                "chunks": [],
                "embeddings_generated": False,
                "query": None,
                "query_results": None,
                "error": None,
                "messages": [],
                "summary": ""
            },
            "doc_synthesizer_state": None,
            "current_agent": "code_interpreter",
            "completed_agents": [],
            "final_output": {},
            "error": None
        }

        result = await _run_workflow_in_thread(workflow, initial_state)
        files = _extract_files_from_result(result, payload.repository)
        return APIResponse(success=True, files=files)
    except Exception as e:
        return APIResponse(success=False, files=[], error=str(e))

@router.post("/update", response_model=APIResponse)
async def update_repository(payload: UpdatePayload):
    try:
        print("ALLLOOOOOO!!!!!")
        workflow = create_main_workflow()
        print("the payload from github: ", payload)

        initial_state: MainWorkflowState = {
            "repository_url": f"https://github.com/{payload.repository.full_name}",
            "repository_path": None,
            "repository_name": payload.repository.name,
            "repository_description": payload.repository.description or "",
            "existing_readme_files": payload.current_readme_files,
            "code_interpreter_state": {
                "directory_path": "",
                "files": [{"id": path, "text": content} for path, content in payload.file_contents.items()],
                "chunks": [],
                "embeddings_generated": False,
                "query": f"Analyze changes in files: {', '.join(payload.changed_files)}",
                "query_results": None,
                "error": None,
                "messages": [],
                "summary": ""
            },
            "doc_synthesizer_state": None,
            "current_agent": "code_interpreter",
            "completed_agents": [],
            "final_output": {},
            "error": None
        }

        result = await _run_workflow_in_thread(workflow, initial_state)
        files = _extract_files_from_result(result, payload.repository, payload.changed_files)
        return APIResponse(success=True, files=files)
    except Exception as e:
        return APIResponse(success=False, files=[], error=str(e))

def _extract_files_from_result(result: MainWorkflowState, repository: Repository, changed_files: List[str] = None) -> List[FileResponse]:
    """Extract files from workflow result and format for response"""
    files = []
    
    # Get documentation from doc synthesizer
    doc_state = result.get("doc_synthesizer_state", {})
    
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
    
    # Placeholder for future diagram integration
    # When diagram generator is ready, add:
    # if diagrams := result.get("diagram_generator_state", {}).get("diagrams"):
    #     for diagram_name, diagram_content in diagrams.items():
    #         files.append(FileResponse(
    #             path=f"docs/{diagram_name}.png",
    #             content=base64.b64encode(diagram_content).decode(),
    #             encoding="base64"
    #         ))
    
    return files
