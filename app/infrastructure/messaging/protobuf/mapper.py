"""
Protobuf <-> Domain Entity Mapper

Handles conversion between protobuf messages and Python domain entities.
"""

from typing import Dict, Any, List, Optional
from datetime import datetime, timezone
from uuid import UUID
import logging

from google.protobuf.timestamp_pb2 import Timestamp
from google.protobuf.message import Message

from .generated import documentation_service_pb2 as pb
from ....domain.entities.task import (
    DocumentationTask,
    TaskMetadata,
    FileChange,
    FileContent,
    FileChangeStatus
)
from ....domain.entities.repository import Repository
from ....domain.enums.task_type import TaskType, TaskStatus
from ....domain.enums.KG_Schema.node import Node


logger = logging.getLogger(__name__)


class ProtobufMapper:
    """Maps between protobuf messages and domain entities."""
    
    # ==================== Timestamp Helpers ====================
    
    @staticmethod
    def timestamp_to_datetime(ts: Timestamp) -> datetime:
        """Convert protobuf Timestamp to Python datetime."""
        if ts.seconds == 0 and ts.nanos == 0:
            return datetime.now(timezone.utc)
        return datetime.fromtimestamp(ts.seconds + ts.nanos / 1e9, tz=timezone.utc)
    
    @staticmethod
    def datetime_to_timestamp(dt: datetime) -> Timestamp:
        """Convert Python datetime to protobuf Timestamp."""
        ts = Timestamp()
        ts.FromDatetime(dt)
        return ts
    
    # ==================== Enum Mappings ====================
    
    @staticmethod
    def pb_task_type_to_domain(pb_type: pb.TaskType) -> TaskType:
        """Convert protobuf TaskType to domain TaskType."""
        mapping = {
            pb.TaskType.UNKNOWN_TASK: TaskType.UNKNOWN,
            pb.TaskType.INITIALIZE: TaskType.INITIALIZE,
            pb.TaskType.UPDATE: TaskType.UPDATE,
            pb.TaskType.REGENERATE: TaskType.REGENERATE,
            pb.TaskType.VALIDATE: TaskType.UNKNOWN,  # Map to closest
        }
        return mapping.get(pb_type, TaskType.UNKNOWN)
    
    @staticmethod
    def domain_task_type_to_pb(domain_type: TaskType) -> pb.TaskType:
        """Convert domain TaskType to protobuf TaskType."""
        mapping = {
            TaskType.UNKNOWN: pb.TaskType.UNKNOWN_TASK,
            TaskType.INITIALIZE: pb.TaskType.INITIALIZE,
            TaskType.UPDATE: pb.TaskType.UPDATE,
            TaskType.REGENERATE: pb.TaskType.REGENERATE,
            TaskType.PARTIAL: pb.TaskType.UPDATE,  # Map to closest
        }
        return mapping.get(domain_type, pb.TaskType.UNKNOWN_TASK)
    
    @staticmethod
    def pb_file_status_to_domain(pb_status: pb.FileChange.ChangeStatus) -> FileChangeStatus:
        """Convert protobuf ChangeStatus to domain FileChangeStatus."""
        mapping = {
            pb.FileChange.ChangeStatus.ADDED: FileChangeStatus.ADDED,
            pb.FileChange.ChangeStatus.MODIFIED: FileChangeStatus.MODIFIED,
            pb.FileChange.ChangeStatus.DELETED: FileChangeStatus.DELETED,
            pb.FileChange.ChangeStatus.RENAMED: FileChangeStatus.RENAMED,
        }
        return mapping.get(pb_status, FileChangeStatus.MODIFIED)
    
    @staticmethod
    def domain_node_kind_to_pb(kind) -> pb.NodeKind:
        """Convert domain NodeKind string to protobuf NodeKind."""
        mapping = {
            "REPOSITORY": pb.NodeKind.REPOSITORY,
            "FILE": pb.NodeKind.FILE,
            "MODULE": pb.NodeKind.MODULE,
            "CLASS": pb.NodeKind.CLASS,
            "INTERFACE": pb.NodeKind.INTERFACE,
            "FUNCTION": pb.NodeKind.FUNCTION,
            "ENDPOINT": pb.NodeKind.ENDPOINT,
            "CLUSTER": pb.NodeKind.CLUSTER,
        }
        return mapping.get(str(kind), pb.NodeKind.FILE)

    @classmethod
    def node_to_pb(cls, node: Node) -> pb.Node:
        """Convert domain Node to protobuf Node."""
        pb_node = pb.Node()
        pb_node.uri = node.uri
        pb_node.repo_id = node.repo_id
        pb_node.name = node.name
        pb_node.kind = cls.domain_node_kind_to_pb(node.kind)
        pb_node.file_path = node.file_path
        if node.language:
            pb_node.language = node.language
        if node.code_snippet:
            pb_node.code_snippet = node.code_snippet
        if node.summary:
            pb_node.semantic_summary.purpose = node.summary.purpose
            pb_node.semantic_summary.feature_domain = node.summary.feature_domain
            if node.summary.complexity_score is not None:
                pb_node.semantic_summary.complexity_score = node.summary.complexity_score
        return pb_node

    @staticmethod
    def domain_task_status_to_pb(status: TaskStatus) -> pb.TaskResult.TaskStatus:
        """Convert domain TaskStatus to protobuf TaskStatus."""
        mapping = {
            TaskStatus.COMPLETED: pb.TaskResult.TaskStatus.SUCCESS,
            TaskStatus.PARTIAL_SUCCESS: pb.TaskResult.TaskStatus.PARTIAL_SUCCESS,
            TaskStatus.FAILED: pb.TaskResult.TaskStatus.FAILED,
            TaskStatus.CANCELLED: pb.TaskResult.TaskStatus.CANCELLED,
            TaskStatus.TIMEOUT: pb.TaskResult.TaskStatus.TIMEOUT,
            TaskStatus.PENDING: pb.TaskResult.TaskStatus.SUCCESS,
            TaskStatus.IN_PROGRESS: pb.TaskResult.TaskStatus.SUCCESS,
        }
        return mapping.get(status, pb.TaskResult.TaskStatus.FAILED)
    
    # ==================== From Protobuf ====================
    
    @classmethod
    def repository_from_pb(cls, pb_repo: pb.Repository) -> Repository:
        """Convert protobuf Repository to domain Repository."""
        return Repository(
            name=pb_repo.name,
            owner=pb_repo.owner,
            full_name=pb_repo.full_name,
            clone_url=pb_repo.clone_url,
            html_url=pb_repo.html_url,
            default_branch=pb_repo.default_branch,
            description=pb_repo.description if pb_repo.HasField('description') else None,
            language=pb_repo.language if pb_repo.HasField('language') else None,
            topics=list(pb_repo.topics),
            is_private=pb_repo.is_private,
            size=pb_repo.size,
            forks_count=pb_repo.forks_count,
            stargazers_count=pb_repo.stargazers_count,
            watchers_count=pb_repo.watchers_count,
            open_issues_count=pb_repo.open_issues_count,
        )
    
    @classmethod
    def task_metadata_from_pb(cls, pb_meta: pb.TaskMetadata) -> TaskMetadata:
        """Convert protobuf TaskMetadata to domain TaskMetadata."""
        return TaskMetadata(
            task_id=UUID(pb_meta.task_id) if pb_meta.task_id else None,
            correlation_id=pb_meta.correlation_id or None,
            task_type=cls.pb_task_type_to_domain(pb_meta.task_type),
            source_service=pb_meta.source_service or "unknown",
            created_at=cls.timestamp_to_datetime(pb_meta.created_at),
            scheduled_for=cls.timestamp_to_datetime(pb_meta.scheduled_for) if pb_meta.HasField('scheduled_for') else None,
            priority=pb_meta.priority if pb_meta.priority else 5,
            labels=dict(pb_meta.labels),
        )
    
    @classmethod
    def file_change_from_pb(cls, pb_change: pb.FileChange) -> FileChange:
        """Convert protobuf FileChange to domain FileChange."""
        return FileChange(
            filename=pb_change.filename,
            status=cls.pb_file_status_to_domain(pb_change.status),
            additions=pb_change.additions,
            deletions=pb_change.deletions,
            patch=pb_change.patch or None,
            previous_filename=pb_change.previous_filename if pb_change.HasField('previous_filename') else None,
        )
    
    @classmethod
    def file_content_from_pb(cls, pb_content: pb.FileContent) -> FileContent:
        """Convert protobuf FileContent to domain FileContent."""
        return FileContent(
            path=pb_content.path,
            content=pb_content.content,
            name=pb_content.name or "",
            encoding=pb_content.encoding or "utf-8",
            size=pb_content.size,
            sha=pb_content.sha or None,
        )
    
    @classmethod
    def task_from_initialize(cls, pb_task: pb.InitializeTask) -> DocumentationTask:
        """Convert InitializeTask protobuf to domain DocumentationTask."""
        metadata = cls.task_metadata_from_pb(pb_task.metadata)
        repository = cls.repository_from_pb(pb_task.repository)
        
        # Extract file contents from key_files and sample_files
        file_contents = {}
        for fc in pb_task.key_files:
            file_contents[fc.path] = cls.file_content_from_pb(fc)
        for fc in pb_task.sample_files:
            file_contents[fc.path] = cls.file_content_from_pb(fc)
        
        return DocumentationTask(
            metadata=metadata,
            repository=repository,
            installation_id=pb_task.installation.id if pb_task.HasField('installation') else "",
            file_changes=[],  # Initialize tasks don't have file changes
            file_contents=file_contents,
            status=TaskStatus.PENDING,
        )
    
    @classmethod
    def task_from_update(cls, pb_task: pb.UpdateTask) -> DocumentationTask:
        """Convert UpdateTask protobuf to domain DocumentationTask."""
        metadata = cls.task_metadata_from_pb(pb_task.metadata)
        repository = cls.repository_from_pb(pb_task.repository)
        
        # Extract file changes
        file_changes = [cls.file_change_from_pb(fc) for fc in pb_task.changed_files]
        
        # Extract file contents
        file_contents = {
            path: cls.file_content_from_pb(fc) 
            for path, fc in pb_task.file_contents.items()
        }
        
        commit_messages = [commit.message for commit in pb_task.commits]
        logger.info(f"Commit messages: {commit_messages}")
        
        return DocumentationTask(
            metadata=metadata,
            repository=repository,
            installation_id=pb_task.installation.id if pb_task.HasField('installation') else "",
            file_changes=file_changes,
            file_contents=file_contents,
            status=TaskStatus.PENDING,
            commit_message=commit_messages,
        )
    
    @classmethod
    def task_from_wrapper(cls, wrapper: pb.TaskWrapper) -> DocumentationTask:
        """Convert TaskWrapper protobuf to domain DocumentationTask."""
        task_field = wrapper.WhichOneof('task')
        
        if task_field == 'initialize_task':
            return cls.task_from_initialize(wrapper.initialize_task)
        elif task_field == 'update_task':
            return cls.task_from_update(wrapper.update_task)
        else:
            raise ValueError(f"Unknown task type in wrapper: {task_field}")
    
    # ==================== To Protobuf ====================
    
    @classmethod
    def repository_to_pb(cls, repo: Repository) -> pb.Repository:
        """Convert domain Repository to protobuf Repository."""
        pb_repo = pb.Repository()
        pb_repo.name = repo.name
        pb_repo.owner = repo.owner
        pb_repo.full_name = repo.full_name
        pb_repo.clone_url = repo.clone_url
        pb_repo.html_url = repo.html_url
        pb_repo.default_branch = repo.default_branch
        if repo.description:
            pb_repo.description = repo.description
        if repo.language:
            pb_repo.language = repo.language
        pb_repo.topics.extend(repo.topics)
        pb_repo.is_private = repo.is_private
        pb_repo.size = repo.size
        pb_repo.forks_count = repo.forks_count
        pb_repo.stargazers_count = repo.stargazers_count
        pb_repo.watchers_count = repo.watchers_count
        pb_repo.open_issues_count = repo.open_issues_count
        return pb_repo
    
    @classmethod
    def create_task_result(
        cls,
        task: DocumentationTask,
        status: TaskStatus,
        commit_sha: List[str] = None,
        commit_message: List[str] = None,
        generated_files: List[Dict[str, Any]] = None,
        pull_request_url: str = None,
        errors: List[Dict[str, str]] = None,
        repo_id: str = None,
        project_id: str = None
    ) -> pb.TaskResult:
        """Create a TaskResult protobuf message from Multi-Agent generation output.
        
        Args:
            task: The original documentation task
            status: Task completion status
            commit_sha: List of commit SHAs (if files were committed)
            commit_message: List of commit messages
            generated_files: List of generated documentation files with metadata
            pull_request_url: URL of created pull request (if any)
            errors: List of error details
            repo_id: Repository ID from knowledge graph
            project_id: Project ID (optional)
        """
        result = pb.TaskResult()
        
        # Task identifiers
        result.task_id = str(task.metadata.task_id)
        result.status = cls.domain_task_status_to_pb(status)
        
        # Repository context
        result.repository.CopyFrom(cls.repository_to_pb(task.repository))
        
        # Repository IDs
        if repo_id:
            result.repo_id = repo_id
        if project_id:
            result.project_id = project_id
        
        # Git info
        if commit_sha:
            result.commit_sha.extend(commit_sha)
        if pull_request_url:
            result.pull_request_url = pull_request_url
        if commit_message:
            result.commit_message.extend(commit_message)
        
        # For Multi-Agent service, we track generated documentation files
        # The 'added' field can contain file paths of generated docs
        if generated_files:
            for file_info in generated_files:
                if isinstance(file_info, dict) and 'path' in file_info:
                    result.added.append(file_info['path'])
        
        # Timestamps
        result.started_at.CopyFrom(cls.datetime_to_timestamp(task.metadata.created_at))
        result.completed_at.CopyFrom(cls.datetime_to_timestamp(datetime.now(timezone.utc)))
        
        return result


# Singleton instance for convenience
mapper = ProtobufMapper()
