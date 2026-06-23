"""
Protobuf <-> Domain Entity Mapper

Handles conversion between protobuf messages and Python domain entities.
"""

import logging
from typing import Dict, Any, List, Optional
import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

from google.protobuf.timestamp_pb2 import Timestamp

from .generated import documentation_service_pb2 as pb
from ....domain.entities.task import (
    DocumentationTask,
    TaskMetadata,
)
from ....domain.entities.repository import Repository
from ....domain.entities.documentation import DocumentationFile

logger = logging.getLogger(__name__)
from ....domain.enums.task_type import TaskType, TaskStatus
from ....domain.enums.KG_Schema.node import Node, NodeKind, SemanticSummary


class ProtobufMapper:
    """Maps between protobuf messages and domain entities."""

    @staticmethod
    def _normalize_repository_identity(
        name: Optional[str],
        owner: Optional[str],
        full_name: Optional[str],
    ) -> tuple[str, str, str]:
        """Best-effort normalization of repository identity fields."""
        resolved_name = str(name or "").strip()
        resolved_owner = str(owner or "").strip()
        resolved_full_name = str(full_name or "").strip()

        if resolved_full_name.startswith("repo://"):
            resolved_full_name = resolved_full_name[len("repo://") :]

        if (not resolved_owner or not resolved_name) and resolved_full_name and "/" in resolved_full_name:
            parts = [part for part in resolved_full_name.split("/") if part]
            if len(parts) >= 2:
                if not resolved_owner:
                    resolved_owner = parts[-2]
                if not resolved_name:
                    resolved_name = parts[-1]

        if not resolved_full_name and resolved_owner and resolved_name:
            resolved_full_name = f"{resolved_owner}/{resolved_name}"

        return resolved_name, resolved_owner, resolved_full_name
    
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
    def pb_node_kind_to_domain(pb_kind: pb.NodeKind) -> NodeKind:
        """Convert protobuf NodeKind to domain NodeKind."""
        mapping = {
            pb.NodeKind.REPOSITORY: NodeKind.REPOSITORY,
            pb.NodeKind.FILE: NodeKind.FILE,
            pb.NodeKind.MODULE: NodeKind.MODULE,
            pb.NodeKind.CLASS: NodeKind.CLASS,
            pb.NodeKind.INTERFACE: NodeKind.INTERFACE,
            pb.NodeKind.FUNCTION: NodeKind.FUNCTION,
            pb.NodeKind.ENDPOINT: NodeKind.ENDPOINT,
            pb.NodeKind.CLUSTER: NodeKind.CLUSTER,
        }
        return mapping.get(pb_kind, NodeKind.FILE)

    @classmethod
    def node_from_pb(cls, pb_node: pb.Node) -> Node:
        """Convert protobuf Node to domain Node."""
        summary = None
        if pb_node.HasField("semantic_summary"):
            summary = SemanticSummary(
                purpose=pb_node.semantic_summary.purpose if pb_node.semantic_summary.HasField("purpose") else "",
                feature_domain=(
                    pb_node.semantic_summary.feature_domain
                    if pb_node.semantic_summary.HasField("feature_domain")
                    else ""
                ),
                complexity_score=(
                    pb_node.semantic_summary.complexity_score
                    if pb_node.semantic_summary.HasField("complexity_score")
                    else None
                ),
            )

        metadata: Dict[str, Any] = {}
        if pb_node.HasField("metadata") and pb_node.metadata:
            try:
                metadata = json.loads(pb_node.metadata)
            except json.JSONDecodeError:
                pass
        
        if pb_node.project_id:
            metadata["project_id"] = pb_node.project_id
        if pb_node.repo_id:
            metadata["repo_id"] = pb_node.repo_id

        return Node(
            uri=pb_node.uri,
            project_id=pb_node.project_id if pb_node.project_id else "",
            repo_id=pb_node.repo_id if pb_node.repo_id else "",
            name=pb_node.name,
            kind=cls.pb_node_kind_to_domain(pb_node.kind),
            file_path=pb_node.file_path,
            language=pb_node.language if pb_node.HasField("language") else None,
            code_snippet=pb_node.code_snippet if pb_node.HasField("code_snippet") else None,
            summary=summary,
            metadata=metadata,
        )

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

    @staticmethod
    def pb_multi_task_status_to_domain(pb_status: pb.MultiAgentTask.TaskStatus) -> TaskStatus:
        """Convert protobuf MultiAgentTask status to domain TaskStatus."""
        mapping = {
            pb.MultiAgentTask.TaskStatus.SUCCESS: TaskStatus.COMPLETED,
            pb.MultiAgentTask.TaskStatus.PARTIAL_SUCCESS: TaskStatus.PARTIAL_SUCCESS,
            pb.MultiAgentTask.TaskStatus.FAILED: TaskStatus.FAILED,
            pb.MultiAgentTask.TaskStatus.CANCELLED: TaskStatus.CANCELLED,
            pb.MultiAgentTask.TaskStatus.TIMEOUT: TaskStatus.TIMEOUT,
        }
        return mapping.get(pb_status, TaskStatus.FAILED)
    
    # ==================== From Protobuf ====================
    
    @classmethod
    def repository_from_pb(cls, pb_repo: pb.Repository) -> Repository:
        """Convert protobuf Repository to domain Repository."""
        name, owner, full_name = cls._normalize_repository_identity(
            name=pb_repo.name,
            owner=pb_repo.owner,
            full_name=pb_repo.full_name,
        )

        return Repository(
            name=name,
            owner=owner,
            full_name=full_name,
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
            task_id=UUID(pb_meta.task_id) if pb_meta.task_id else uuid4(),
            correlation_id=pb_meta.correlation_id or None,
            task_type=cls.pb_task_type_to_domain(pb_meta.task_type),
            source_service=pb_meta.source_service or "unknown",
            created_at=cls.timestamp_to_datetime(pb_meta.created_at),
            scheduled_for=cls.timestamp_to_datetime(pb_meta.scheduled_for) if pb_meta.HasField('scheduled_for') else None,
            priority=pb_meta.priority if pb_meta.priority else 5,
            labels=dict(pb_meta.labels),
        )
    
    @classmethod
    def task_from_multi_agent_task(
        cls,
        pb_task: pb.MultiAgentTask,
        project_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> DocumentationTask:
        """Convert MultiAgentTask protobuf to domain DocumentationTask."""
        repository = cls.repository_from_pb(pb_task.repository)

        metadata = TaskMetadata(
            task_id=UUID(pb_task.task_id) if pb_task.task_id else uuid4(),
            correlation_id=correlation_id,
            task_type=cls.pb_task_type_to_domain(pb_task.task_type),
            source_service="indexing-pipeline",
            created_at=(
                cls.timestamp_to_datetime(pb_task.started_at)
                if pb_task.HasField("started_at")
                else datetime.now(timezone.utc)
            ),
            priority=5,
            labels={},
        )

        code_files: List[Dict[str, Any]] = []
        for pb_file in pb_task.files:
            path = str(pb_file.path or "").strip()
            if not path:
                continue

            content = str(pb_file.content or "")
            language = str(pb_file.language or "").strip()
            try:
                state = pb.ChangeStatus.Name(pb_file.state)
            except ValueError:
                state = "ADDED"

            code_files.append(
                {
                    "path": path,
                    "content": content,
                    "language": language,
                    "state": state,
                }
            )

        errors: List[Dict[str, Any]] = []
        for error in pb_task.errors:
            errors.append({
                "code": error.code,
                "message": error.message,
                "stack_trace": error.stack_trace if error.HasField("stack_trace") else None,
                "context": dict(error.context),
                "occurred_at": (
                    cls.timestamp_to_datetime(error.occurred_at).isoformat()
                    if error.HasField("occurred_at")
                    else None
                ),
            })

        installation_id = str(pb_task.installation_id or "").strip()

        task = DocumentationTask(
            metadata=metadata,
            repository=repository,
            installation_id=installation_id,
            added_nodes=list(pb_task.added),
            modified_nodes=[cls.node_from_pb(n).model_dump() for n in pb_task.modified],
            deleted_nodes=[cls.node_from_pb(n).model_dump() for n in pb_task.deleted],
            files=code_files,
            commit_message=list(pb_task.commit_message),
            status=cls.pb_multi_task_status_to_domain(pb_task.status),
            config={
                "repo_id": pb_task.repo_id,
                "project_id": project_id,
                "installation_id": installation_id,
                "errors": errors,
                "commit_sha": list(pb_task.commit_sha),
                "pull_request_url": (
                    pb_task.pull_request_url
                    if pb_task.HasField("pull_request_url")
                    else None
                ),
                "correlation_id": correlation_id,
            },
        )
        return task

    @classmethod
    def task_from_update_task(
        cls,
        pb_task: pb.UpdateTask,
        project_id: Optional[str] = None,
        correlation_id: Optional[str] = None,
    ) -> DocumentationTask:
        """Convert UpdateTask protobuf to domain DocumentationTask."""
        repository = cls.repository_from_pb(pb_task.repository)
        metadata = cls.task_metadata_from_pb(pb_task.metadata)

        # Convert commits
        commits = []
        for pb_commit in pb_task.commits:
            commits.append({
                "sha": str(pb_commit.sha),
                "message": str(pb_commit.message),
            })

        # Convert changed files
        changed_files = []
        for pb_file in pb_task.changed_files:
            changed_files.append({
                "filename": str(pb_file.filename),
                "status": pb.ChangeStatus.Name(pb_file.status),
            })

        # Convert file contents
        file_contents = {}
        for path, pb_content in pb_task.file_contents.items():
            file_contents[str(path)] = str(pb_content.content)

        # Convert current readme files
        readme_files = []
        for pb_readme in pb_task.current_readme_files:
            readme_files.append({
                "path": str(pb_readme.path),
                "content": str(pb_readme.content),
            })

        # Extract PR review feedback from metadata.labels or explicit pr_review_body
        agent_feedback = None
        pr_review_comments = None
        pr_number = None
        original_commit_sha = None
        is_rejection = False
        
        feedback_text = None
        if pb_task.HasField('pr_review_body') and pb_task.pr_review_body:
            feedback_text = pb_task.pr_review_body
        
        if pb_task.HasField('metadata'):
            labels = dict(pb_task.metadata.labels)
            if not feedback_text:
                feedback_text = labels.get("feedback")
            
            logger.debug(
                "ProtobufMapper: Checking for feedback in metadata.labels or pr_review_body. "
                "Task ID: %s, Labels keys: %s, Feedback present: %s",
                metadata.task_id if metadata else "unknown",
                list(labels.keys()),
                feedback_text is not None
            )
            
            if feedback_text:
                # Extract PR-related metadata
                pr_number = labels.get("prNumber")
                original_commit_sha = labels.get("originalCommitSha")
                is_rejection = labels.get("isRejection") == "True"
                
                logger.info(
                    "ProtobufMapper: Extracted PR review feedback. "
                    "Task ID: %s, PR Number: %s, Original Commit SHA: %s, Is Rejection: %s, "
                    "Feedback length: %d chars",
                    metadata.task_id if metadata else "unknown",
                    pr_number,
                    original_commit_sha,
                    is_rejection,
                    len(feedback_text)
                )
                
                # Build agent_feedback structure for orchestrator
                agent_feedback = {"feedback": feedback_text}
                
                # Build pr_review_comments structure
                pr_review_comments = [{
                    "body": feedback_text,
                    "pr_number": pr_number,
                    "original_commit_sha": original_commit_sha,
                    "is_rejection": is_rejection,
                }]
            else:
                logger.debug(
                    "ProtobufMapper: No feedback found. "
                    "Task ID: %s, Available labels: %s",
                    metadata.task_id if metadata else "unknown",
                    list(labels.keys())
                )
        else:
            logger.debug(
                "ProtobufMapper: UpdateTask has no metadata field. "
                "Task ID: %s",
                metadata.task_id if metadata else "unknown"
            )

        task = DocumentationTask(
            metadata=metadata,
            repository=repository,
            installation_id=str(pb_task.installation.id) if pb_task.HasField('installation') else None,
            added_nodes=[],  # Update tasks don't have added nodes
            modified_nodes=[],  # Update tasks don't have modified nodes
            deleted_nodes=[],  # Update tasks don't have deleted nodes
            files=[],  # Update tasks use changed_files instead
            commit_message=[c["message"] for c in commits],
            status=TaskStatus.PENDING,
            config={
                "repo_id": repository.full_name,
                "project_id": project_id,
                "config_id": str(pb_task.config_id) if pb_task.HasField('config_id') else None,
                "commits": commits,
                "changed_files": changed_files,
                "file_contents": file_contents,
                "current_readme_files": readme_files,
                "agent_feedback": agent_feedback,
                "pr_review_comments": pr_review_comments,
                "pr_number": pr_number,
                "original_commit_sha": original_commit_sha,
                "is_rejection": is_rejection,
            },
        )
        return task

    @classmethod
    def task_from_wrapper(
        cls,
        wrapper: pb.TaskWrapper,
        correlation_id: Optional[str] = None,
    ) -> DocumentationTask:
        """Convert inbound TaskWrapper to domain DocumentationTask."""
        task_field = wrapper.WhichOneof("task")
        
        if task_field == "multi_agent_task":
            return cls.task_from_multi_agent_task(
                wrapper.multi_agent_task,
                project_id=wrapper.project_id or None,
                correlation_id=correlation_id,
            )
        elif task_field == "update_task":
            return cls.task_from_update_task(
                wrapper.update_task,
                project_id=wrapper.project_id or None,
                correlation_id=correlation_id,
            )
        else:
            raise ValueError(f"Unsupported inbound task type '{task_field}'. Expected 'multi_agent_task' or 'update_task'.")
    
    # ==================== To Protobuf ====================

    @staticmethod
    def _doc_type_from_value(doc_type: Any, path: str) -> pb.DocumentationType:
        if isinstance(doc_type, int):
            try:
                return pb.DocumentationType(doc_type)
            except ValueError:
                pass

        if isinstance(doc_type, str):
            normalized = doc_type.strip().upper()
            mapping = {
                "README": pb.DocumentationType.README,
                "API_REFERENCE": pb.DocumentationType.API_REFERENCE,
                "CHANGELOG": pb.DocumentationType.CHANGELOG,
                "DIAGRAM": pb.DocumentationType.DIAGRAM,
                "CODE_FILE": pb.DocumentationType.CODE_FILE,
            }
            if normalized in mapping:
                return mapping[normalized]

        lower = path.lower()
        if lower.endswith("changelog.md"):
            return pb.DocumentationType.CHANGELOG
        if lower.endswith(".mmd") or lower.endswith(".puml") or "diagram" in lower:
            return pb.DocumentationType.DIAGRAM
        if lower.endswith(".py") or lower.endswith(".js") or lower.endswith(".ts"):
            return pb.DocumentationType.CODE_FILE
        if "api" in lower:
            return pb.DocumentationType.API_REFERENCE
        return pb.DocumentationType.README

    @staticmethod
    def _output_format_from_value(output_format: Any) -> pb.OutputFormat:
        if isinstance(output_format, int):
            try:
                return pb.OutputFormat(output_format)
            except ValueError:
                pass

        if isinstance(output_format, str):
            normalized = output_format.strip().upper()
            mapping = {
                "MARKDOWN": pb.OutputFormat.MARKDOWN,
                "ASCIIDOC": pb.OutputFormat.ASCIIDOC,
                "RESTRUCTURED_TEXT": pb.OutputFormat.RESTRUCTURED_TEXT,
                "HTML": pb.OutputFormat.HTML,
                "PDF": pb.OutputFormat.PDF,
                "MERMAID": pb.OutputFormat.MERMAID,
                "PLANTUML": pb.OutputFormat.PLANTUML,
                "YAML": pb.OutputFormat.YAML,
                "CODE": pb.OutputFormat.CODE,
            }
            if normalized in mapping:
                return mapping[normalized]

        return pb.OutputFormat.MARKDOWN
    
    @classmethod
    def repository_to_pb(cls, repo: Repository) -> pb.Repository:
        """Convert domain Repository to protobuf Repository."""
        name, owner, full_name = cls._normalize_repository_identity(
            name=repo.name,
            owner=repo.owner,
            full_name=repo.full_name,
        )

        pb_repo = pb.Repository()
        pb_repo.name = name
        pb_repo.owner = owner
        pb_repo.full_name = full_name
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
        generated_files: List[DocumentationFile] = None,
        pull_request_url: str = None,
        errors: List[Dict[str, Any]] = None,
        repo_id: str = None,
        project_id: str = None,
        original_task: Optional[pb.TaskWrapper] = None,
    ) -> pb.TaskResult:
        """Create TaskResult protobuf message for publishing."""
        result = pb.TaskResult()

        started_at = task.metadata.created_at
        completed_at = datetime.now(timezone.utc)

        # Task identifiers
        result.task_id = str(task.metadata.task_id)
        result.correlation_id = (
            task.metadata.correlation_id
            or str(task.config.get("correlation_id") or str(task.metadata.task_id))
        )
        result.status = cls.domain_task_status_to_pb(status)

        # Repository IDs
        if repo_id:
            result.repo_id = repo_id
        elif task.config.get("repo_id"):
            result.repo_id = str(task.config.get("repo_id"))
        elif task.repository and task.repository.full_name:
            result.repo_id = task.repository.full_name

        resolved_repo_name, resolved_repo_owner, resolved_repo_full_name = cls._normalize_repository_identity(
            name=task.repository.name,
            owner=task.repository.owner,
            full_name=(task.repository.full_name or result.repo_id),
        )

        # Repository context
        pb_repo = cls.repository_to_pb(task.repository)
        if resolved_repo_name:
            pb_repo.name = resolved_repo_name
        if resolved_repo_owner:
            pb_repo.owner = resolved_repo_owner
        if resolved_repo_full_name:
            pb_repo.full_name = resolved_repo_full_name
        result.repository.CopyFrom(pb_repo)

        resolved_project_id = project_id or task.config.get("project_id")
        if resolved_project_id:
            result.project_id = str(resolved_project_id)

        # Git info
        effective_commit_message = commit_message or task.commit_message or []
        if effective_commit_message:
            result.commit_message = str(effective_commit_message[0])

        effective_commit_sha = commit_sha or task.config.get("commit_sha") or []
        if effective_commit_sha:
            result.commit_sha = str(effective_commit_sha[0])

        if pull_request_url:
            result.pull_request_url = pull_request_url
        elif task.config.get("pull_request_url"):
            result.pull_request_url = str(task.config.get("pull_request_url"))

        # Generated file payload
        if generated_files:
            for file_info in generated_files:
                pb_file = result.generated_files.add()
                
                if isinstance(file_info, dict):
                    path = file_info.get("path")
                    content = file_info.get("content")
                    fmt = file_info.get("format")
                    doc_type = file_info.get("doc_type")
                    is_main_readme = file_info.get("is_main_readme", False)
                    metadata = file_info.get("metadata")
                    warnings = file_info.get("warnings")
                else:
                    path = getattr(file_info, "path", None)
                    content = getattr(file_info, "content", None)
                    fmt = getattr(file_info, "format", None)
                    doc_type = getattr(file_info, "doc_type", None)
                    is_main_readme = getattr(file_info, "is_main_readme", False)
                    metadata = getattr(file_info, "metadata", None)
                    warnings = getattr(file_info, "warnings", None)

                pb_file.path = str(path or "")
                pb_file.content = str(content or "")
                pb_file.format = cls._output_format_from_value(fmt)
                pb_file.doc_type = cls._doc_type_from_value(doc_type, pb_file.path)
                pb_file.is_main_readme = bool(is_main_readme)

                if isinstance(metadata, dict):
                    for key, value in metadata.items():
                        pb_file.metadata[str(key)] = str(value)

                if isinstance(warnings, list):
                    pb_file.warnings.extend(str(w) for w in warnings)

        # Stats
        result.stats.total_files = len(result.generated_files)
        result.stats.total_tokens = int(task.config.get("total_tokens", 0) or 0)
        result.stats.api_calls = int(task.config.get("api_calls", 0) or 0)
        result.stats.processing_time_seconds = max(
            0.0,
            (completed_at - started_at).total_seconds(),
        )

        models_used = task.config.get("models_used")
        if isinstance(models_used, list):
            result.stats.models_used.extend(str(model) for model in models_used)

        token_usage = task.config.get("token_usage")
        if isinstance(token_usage, dict):
            for key, value in token_usage.items():
                try:
                    result.stats.token_usage[str(key)] = int(value)
                except (TypeError, ValueError):
                    continue

        if errors:
            for err in errors:
                pb_error = pb.ErrorDetail()
                pb_error.code = str(err.get("code", "UNKNOWN"))
                pb_error.message = str(err.get("message", ""))
                stack_trace = err.get("stack_trace")
                if stack_trace:
                    pb_error.stack_trace = str(stack_trace)
                context = err.get("context") or {}
                if isinstance(context, dict):
                    for key, value in context.items():
                        pb_error.context[str(key)] = str(value)
                result.errors.add().CopyFrom(pb_error)

        warnings = task.config.get("warnings")
        if isinstance(warnings, list):
            result.warnings.extend(str(w) for w in warnings)

        # Timestamps
        result.started_at.CopyFrom(cls.datetime_to_timestamp(started_at))
        result.completed_at.CopyFrom(cls.datetime_to_timestamp(completed_at))

        installation_id = str(
            task.installation_id
            or task.config.get("installation_id")
            or task.config.get("installationId")
            or task.config.get("github_installation_id")
            or ""
        ).strip()
        result.installation_id = installation_id

        if original_task is not None:
            result.original_task.CopyFrom(original_task)

        return result


# Singleton instance for convenience
mapper = ProtobufMapper()
