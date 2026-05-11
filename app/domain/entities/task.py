from dataclasses import dataclass, field
from typing import Optional, Dict, Any, List
from datetime import datetime, timezone
from uuid import UUID, uuid4
from enum import Enum

from app.domain.enums.task_type import TaskType, TaskStatus
from app.domain.enums.KG_Schema.node import Node
from app.domain.entities.repository import Repository


def _utc_now() -> datetime:
    """Returns current UTC time as timezone-aware datetime."""
    return datetime.now(timezone.utc)


class FileChangeStatus(str, Enum):
    """Enum for file change statuses."""
    ADDED = "ADDED"
    MODIFIED = "MODIFIED"
    DELETED = "DELETED"
    RENAMED = "RENAMED"
    COPIED = "COPIED"


@dataclass
class TaskMetadata:
    task_id: UUID = field(default_factory=uuid4)
    correlation_id: Optional[str] = None
    task_type: TaskType = TaskType.UNKNOWN
    source_service: str = "unknown"
    created_at: datetime = field(default_factory=_utc_now)
    scheduled_for: Optional[datetime] = None
    priority: int = 5
    labels: Dict[str, str] = field(default_factory=dict)
    
    def __post_init__(self):
        if not 1 <= self.priority <= 10:
            raise ValueError(f"Priority must be between 1 and 10, got {self.priority}")


@dataclass
class FileChange:
    filename: str
    status: FileChangeStatus
    additions: int = 0
    deletions: int = 0
    patch: Optional[str] = None
    previous_filename: Optional[str] = None
    
    def __post_init__(self):
        # Convert string to enum if needed (for deserialization)
        if isinstance(self.status, str):
            self.status = FileChangeStatus(self.status)
        
        if self.additions < 0 or self.deletions < 0:
            raise ValueError("additions and deletions cannot be negative")
        
        if self.status == FileChangeStatus.RENAMED and not self.previous_filename:
            raise ValueError("previous_filename required for RENAMED status")


@dataclass
class FileContent:
    path: str
    content: str
    encoding: str = "utf-8"
    size: int = 0
    sha: Optional[str] = None
    
    def __post_init__(self):
        # Auto-calculate size if not provided
        if self.size == 0 and self.content:
            self.size = len(self.content.encode(self.encoding))


@dataclass
class DocumentationTask:
    metadata: TaskMetadata
    repository: Repository
    installation_id: str
    
    added_nodes: List[str] = field(default_factory=list)
    modified_nodes: List[Node] = field(default_factory=list)
    deleted_nodes: List[Node] = field(default_factory=list)
    files: List[Dict[str, Any]] = field(default_factory=list)
    
    commit_message: List[str] = field(default_factory=list)
    config: Dict[str, Any] = field(default_factory=dict)
    status: TaskStatus = TaskStatus.PENDING
    
    @property
    def task_id(self) -> UUID:
        return self.metadata.task_id