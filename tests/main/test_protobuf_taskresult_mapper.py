from uuid import uuid4

from app.domain.entities.repository import Repository
from app.domain.entities.task import DocumentationTask, TaskMetadata
from app.domain.enums.task_type import TaskStatus, TaskType
from app.infrastructure.messaging.protobuf.generated import documentation_service_pb2 as pb
from app.infrastructure.messaging.protobuf.mapper import ProtobufMapper


def _build_repository() -> Repository:
    return Repository(
        name="repo",
        owner="owner",
        full_name="owner/repo",
        clone_url="https://example.com/owner/repo.git",
        html_url="https://example.com/owner/repo",
        default_branch="main",
        language="python",
        topics=["docs"],
    )


def test_task_wrapper_multi_agent_task_to_task_maps_fields() -> None:
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"

    pb_task = wrapper.multi_agent_task
    pb_task.task_id = str(uuid4())
    pb_task.repo_id = "repo-1"
    pb_task.task_type = pb.TaskType.UPDATE
    pb_task.status = pb.MultiAgentTask.TaskStatus.PARTIAL_SUCCESS
    pb_task.installation_id = "inst-123"

    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"

    # Add a code file to pb_task.files (not just pb_task.added)
    code_file = pb_task.files.add()
    code_file.path = "README.md"
    code_file.content = "# README content"
    code_file.language = "markdown"
    code_file.state = pb.ChangeStatus.ADDED
    
    pb_task.added.append("README.md")
    pb_task.commit_message.append("docs: update readme")
    pb_task.commit_sha.append("abc123")

    modified = pb_task.modified.add()
    modified.uri = "repo://owner/repo/src/main.py#func"
    modified.project_id = "proj-1"
    modified.repo_id = "repo-1"
    modified.name = "func"
    modified.kind = pb.NodeKind.FUNCTION
    modified.file_path = "src/main.py"
    modified.semantic_summary.purpose = "demo"

    err = pb_task.errors.add()
    err.code = "E1"
    err.message = "boom"
    err.context["stage"] = "ingest"

    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")

    assert task.metadata.task_type == TaskType.UPDATE
    assert task.metadata.correlation_id == "corr-1"
    assert task.status == TaskStatus.PARTIAL_SUCCESS
    assert task.config["repo_id"] == "repo-1"
    assert task.config["project_id"] == "proj-1"
    assert task.installation_id == "inst-123"
    # modified_nodes are stored directly on DocumentationTask, not in config
    assert len(task.modified_nodes) == 1
    assert task.modified_nodes[0].get("metadata", {}).get("project_id") == "proj-1"
    # DocumentationTask uses 'files' instead of 'file_changes'
    assert task.files[0].get("path") == "README.md" or task.files[0].get("filename") == "README.md"
    assert task.commit_message[0] == "docs: update readme"


def test_create_task_result_uses_new_schema() -> None:
    task = DocumentationTask(
        metadata=TaskMetadata(task_id=uuid4(), task_type=TaskType.UPDATE),
        repository=_build_repository(),
        installation_id="",
        status=TaskStatus.COMPLETED,
    )

    result = ProtobufMapper.create_task_result(
        task=task,
        status=TaskStatus.COMPLETED,
        generated_files=[{"path": "README.md", "content": "# Demo"}],
        commit_message=["docs: update readme"],
        commit_sha=["abc123"],
        repo_id="repo-1",
        project_id="proj-1",
    )

    assert result.status == pb.TaskResult.TaskStatus.SUCCESS
    assert result.correlation_id == str(task.metadata.task_id)
    assert result.repo_id == "repo-1"
    assert result.project_id == "proj-1"
    assert result.commit_message == "docs: update readme"
    assert result.commit_sha == "abc123"
    assert len(result.generated_files) == 1
    assert result.generated_files[0].path == "README.md"
    assert result.generated_files[0].doc_type == pb.DocumentationType.README
    assert result.stats.total_files == 1


def test_create_task_result_normalizes_repository_identity_from_repo_id() -> None:
    task = DocumentationTask(
        metadata=TaskMetadata(task_id=uuid4(), task_type=TaskType.UPDATE),
        repository=Repository(
            name="",
            owner="",
            full_name="",
            clone_url="",
            html_url="",
            default_branch="",
        ),
        installation_id="",
        status=TaskStatus.COMPLETED,
    )

    result = ProtobufMapper.create_task_result(
        task=task,
        status=TaskStatus.COMPLETED,
        repo_id="octo-org/demo-repo",
    )

    assert result.repo_id == "octo-org/demo-repo"
    assert result.repository.full_name == "octo-org/demo-repo"
    assert result.repository.owner == "octo-org"
    assert result.repository.name == "demo-repo"


def test_create_task_result_uses_installation_id_from_task_config() -> None:
    task = DocumentationTask(
        metadata=TaskMetadata(task_id=uuid4(), task_type=TaskType.UPDATE),
        repository=_build_repository(),
        installation_id="",
        config={"installation_id": "987654"},
        status=TaskStatus.COMPLETED,
    )

    result = ProtobufMapper.create_task_result(
        task=task,
        status=TaskStatus.COMPLETED,
    )

    assert result.installation_id == "987654"


def test_create_task_result_prefers_task_installation_id_over_config() -> None:
    task = DocumentationTask(
        metadata=TaskMetadata(task_id=uuid4(), task_type=TaskType.UPDATE),
        repository=_build_repository(),
        installation_id="123456",
        config={"installation_id": "987654"},
        status=TaskStatus.COMPLETED,
    )

    result = ProtobufMapper.create_task_result(
        task=task,
        status=TaskStatus.COMPLETED,
    )

    assert result.installation_id == "123456"
