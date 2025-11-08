from pydantic import BaseModel
from typing import List, Dict, Any, Optional

class Repository(BaseModel):
    name: str
    full_name: str
    description: Optional[str]
    language: Optional[str]
    default_branch: str
    topics: Optional[List[str]] = []
    size: Optional[int] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None

class Commit(BaseModel):
    id: str
    message: str
    author: Dict[str, str]
    timestamp: str
    added: List[str]
    modified: List[str]
    removed: List[str]

class UpdatePayload(BaseModel):
    event_type: str
    repository: Repository
    commits: List[Commit]
    changed_files: List[str]
    file_contents: Dict[str, str]
    current_readme_files: Dict[str, str]  # filename -> content
    installation_id: int

class InitializePayload(BaseModel):
    event_type: str
    repository: Repository
    structure: List[Dict[str, Any]]
    key_files: Dict[str, str]
    package_info: Dict[str, Any]
    installation_id: int

class FileResponse(BaseModel):
    path: str
    content: str
    encoding: str = "utf8"

class APIResponse(BaseModel):
    success: bool
    files: List[FileResponse]
    error: Optional[str] = None
