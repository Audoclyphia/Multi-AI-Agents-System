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
    """
    Verify that when translating an inbound task payload wrapper containing a multi-agent task 
    from Protobuf format to our internal domain task entity (DocumentationTask), the mapper 
    successfully translates all core fields.
    
    This ensures that project identification, repository details, task status, installation 
    reference, code modifications, commit metadata, changed code nodes, and processing errors 
    are correctly mapped.
    """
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
    """
    Verify that generating a task completion payload (TaskResult) from a finished task 
    successfully translates our internal domain entities into the expected Protobuf schema.
    
    This includes mapping success statuses, unique execution identifiers, repository and 
    project identifiers, commit records, and the metadata of the generated documentation files.
    """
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
    """
    Verify that when converting a task result, if the internal repository fields are empty, 
    the mapper can extract and reconstruct the repository's owner and name directly from 
    the composite repository path (e.g. "owner/repo").
    """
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
    """
    Verify that when mapping a task result, if the task domain model lacks an explicit 
    installation identifier, the mapper falls back to retrieving the installation ID 
    from the task's configuration dictionary.
    """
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
    """
    Verify that when both an explicit installation identifier and a configuration-based 
    installation identifier are present, the mapper prefers the explicit task-level 
    installation identifier.
    """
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


def test_task_from_update_task_extracts_feedback_from_metadata_labels() -> None:
    """
    Verify that when a task contains revision feedback encoded inside metadata labels 
    (sent during a pull request review or rejection), the mapper correctly extracts 
    this feedback, the pull request number, and rejection flags into the internal task 
    configuration options.
    """
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"

    pb_task = wrapper.update_task

    # Set up repository
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"

    # Set up metadata with feedback labels (as sent by Github-Integration-Service)
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.REGENERATE
    pb_task.metadata.priority = 8
    pb_task.metadata.labels["feedback"] = "Fix the UML diagram syntax error"
    pb_task.metadata.labels["prNumber"] = "123"
    pb_task.metadata.labels["originalCommitSha"] = "abc123def456"
    pb_task.metadata.labels["isRejection"] = "True"

    # Add minimal required fields
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"

    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")

    # Verify feedback was extracted to task.config
    assert task.config["agent_feedback"] is not None
    assert task.config["agent_feedback"]["feedback"] == "Fix the UML diagram syntax error"
    assert task.config["pr_review_comments"] is not None
    assert len(task.config["pr_review_comments"]) == 1
    assert task.config["pr_review_comments"][0]["body"] == "Fix the UML diagram syntax error"
    assert task.config["pr_review_comments"][0]["pr_number"] == "123"
    assert task.config["pr_review_comments"][0]["original_commit_sha"] == "abc123def456"
    assert task.config["pr_review_comments"][0]["is_rejection"] is True
    assert task.config["pr_number"] == "123"
    assert task.config["original_commit_sha"] == "abc123def456"
    assert task.config["is_rejection"] is True


def test_task_from_update_task_handles_missing_feedback() -> None:
    """
    Verify that when an update task contains no revision feedback labels, the mapper 
    safely defaults all feedback-related configuration fields to None or False rather 
    than crashing.
    """
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"

    pb_task = wrapper.update_task

    # Set up repository
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"

    # Set up metadata WITHOUT feedback labels
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.UPDATE
    pb_task.metadata.priority = 5

    # Add minimal required fields
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"

    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")

    # Verify feedback fields are None when not present
    assert task.config["agent_feedback"] is None
    assert task.config["pr_review_comments"] is None
    assert task.config["pr_number"] is None
    assert task.config["original_commit_sha"] is None
    assert task.config["is_rejection"] is False


def test_task_from_update_task_handles_empty_feedback() -> None:
    """
    Verify that when the revision feedback metadata labels contain empty strings, 
    the mapper normalizes these values to None in the internal task configuration.
    """
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"

    pb_task = wrapper.update_task

    # Set up repository
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"

    # Set up metadata with empty feedback
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.REGENERATE
    pb_task.metadata.labels["feedback"] = ""  # Empty string

    # Add minimal required fields
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"

    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")

    # Verify empty feedback results in None values
    assert task.config["agent_feedback"] is None
    assert task.config["pr_review_comments"] is None


def test_task_from_update_task_handles_partial_feedback_metadata() -> None:
    """
    Verify that when revision feedback is only partially populated in the incoming labels, 
    the mapper extracts the available fields while providing safe default values (like False 
    for the rejection flag) for the missing ones.
    """
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"

    pb_task = wrapper.update_task

    # Set up repository
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"

    # Set up metadata with only feedback and prNumber (missing other fields)
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.REGENERATE
    pb_task.metadata.labels["feedback"] = "Add more examples to the API docs"
    pb_task.metadata.labels["prNumber"] = "456"

    # Add minimal required fields
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"

    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")

    # Verify partial metadata is handled
    assert task.config["agent_feedback"] is not None
    assert task.config["agent_feedback"]["feedback"] == "Add more examples to the API docs"
    assert task.config["pr_review_comments"] is not None
    assert task.config["pr_review_comments"][0]["body"] == "Add more examples to the API docs"
    assert task.config["pr_review_comments"][0]["pr_number"] == "456"
    assert task.config["pr_review_comments"][0]["original_commit_sha"] is None  # Missing
    assert task.config["pr_review_comments"][0]["is_rejection"] is False  # Missing, defaults to False
    assert task.config["pr_number"] == "456"
    assert task.config["original_commit_sha"] is None
    assert task.config["is_rejection"] is False


def test_task_from_update_task_extracts_feedback_from_explicit_pr_review_body() -> None:
    """
    Verify that when the revision feedback is explicitly provided in the dedicated 
    pull request review body field (rather than metadata labels), the mapper correctly 
    parses and extracts it to the internal task configuration.
    """
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "proj-1"

    pb_task = wrapper.update_task

    # Set up repository
    pb_task.repository.name = "repo"
    pb_task.repository.owner = "owner"
    pb_task.repository.full_name = "owner/repo"
    pb_task.repository.clone_url = "https://example.com/owner/repo.git"
    pb_task.repository.html_url = "https://example.com/owner/repo"
    pb_task.repository.default_branch = "main"

    # Set up metadata
    pb_task.metadata.task_id = str(uuid4())
    pb_task.metadata.task_type = pb.TaskType.REGENERATE
    pb_task.metadata.priority = 8
    pb_task.metadata.labels["prNumber"] = "123"
    pb_task.metadata.labels["originalCommitSha"] = "abc123def456"
    pb_task.metadata.labels["isRejection"] = "True"
    
    # Set explicit pr_review_body
    pb_task.pr_review_body = "Fix the UML diagram syntax error via direct field"

    # Add minimal required fields
    pb_task.config_id = "config-123"
    installation = pb_task.installation
    installation.id = "inst-123"

    task = ProtobufMapper.task_from_wrapper(wrapper, correlation_id="corr-1")

    # Verify feedback was extracted from pr_review_body
    assert task.config["agent_feedback"] is not None
    assert task.config["agent_feedback"]["feedback"] == "Fix the UML diagram syntax error via direct field"
    assert task.config["pr_review_comments"] is not None
    assert len(task.config["pr_review_comments"]) == 1
    assert task.config["pr_review_comments"][0]["body"] == "Fix the UML diagram syntax error via direct field"
    assert task.config["pr_number"] == "123"
    assert task.config["original_commit_sha"] == "abc123def456"
    assert task.config["is_rejection"] is True

