import pytest

# Mark all tests in this file as integration tests
pytestmark = pytest.mark.integration

from uuid import uuid4

from app.domain.enums.task_type import TaskStatus, TaskType
from app.infrastructure.messaging.protobuf.generated import documentation_service_pb2 as pb
from app.infrastructure.messaging.rabbitmq.service import RabbitMQService


class _DummyMethod:
    delivery_tag = 1


class _DummyChannel:
    def __init__(self) -> None:
        self.acked: list[int] = []

    def basic_ack(self, delivery_tag: int) -> None:
        self.acked.append(delivery_tag)


class _PublishingChannel:
    def __init__(self) -> None:
        self.published: list[dict] = []

    def basic_publish(self, exchange, routing_key, body, properties) -> None:
        self.published.append(
            {
                "exchange": exchange,
                "routing_key": routing_key,
                "body": body,
                "properties": properties,
            }
        )


def _build_task_wrapper_message() -> bytes:
    wrapper = pb.TaskWrapper()
    wrapper.project_id = "project-1"

    task = wrapper.multi_agent_task
    task.task_id = str(uuid4())
    task.repo_id = "repo-123"
    task.task_type = pb.TaskType.UPDATE
    task.status = pb.MultiAgentTask.TaskStatus.SUCCESS
    task.installation_id = "inst-123"

    task.repository.name = "repo"
    task.repository.owner = "owner"
    task.repository.full_name = "owner/repo"
    task.repository.clone_url = "https://example.com/owner/repo.git"
    task.repository.html_url = "https://example.com/owner/repo"
    task.repository.default_branch = "main"

    task.added.append("README.md")
    task.commit_message.append("docs: update readme")

    modified = task.modified.add()
    modified.uri = "repo://owner/repo/src/main.py#func"
    modified.project_id = "project-1"
    modified.repo_id = "repo-123"
    modified.name = "func"
    modified.kind = pb.NodeKind.FUNCTION
    modified.file_path = "src/main.py"

    return wrapper.SerializeToString()


def test_handle_message_ingests_multiagent_task_and_publishes(monkeypatch) -> None:
    service = RabbitMQService()
    channel = _DummyChannel()

    published = {}

    def _fake_publish_task_result(**kwargs):
        published.update(kwargs)
        return True

    monkeypatch.setattr(service, "publish_task_result", _fake_publish_task_result)

    body = _build_task_wrapper_message()

    def _handler(task):
        assert task.metadata.task_type == TaskType.UPDATE
        assert task.config["repo_id"] == "repo-123"
        # DocumentationTask uses 'added_nodes' for the 'added' field from protobuf
        assert "README.md" in task.added_nodes
        return {
            "status": TaskStatus.COMPLETED,
            "generated_files": [{"path": "README.md", "content": "# Demo"}],
            "repo_id": "repo-123",
            "project_id": "project-1",
        }

    service._handle_message(channel, _DummyMethod(), None, body, _handler)

    assert channel.acked == [1]
    assert published["status"] == TaskStatus.COMPLETED
    assert published["repo_id"] == "repo-123"
    assert published["project_id"] == "project-1"
    assert published["task"].installation_id == "inst-123"
    assert "original_task_wrapper" in published


def test_publish_result_emits_decodable_taskresult_with_type_metadata(monkeypatch) -> None:
    service = RabbitMQService()
    channel = _PublishingChannel()

    monkeypatch.setattr(service, "_require_pika", lambda: None)
    monkeypatch.setattr(service, "_ensure_connected", lambda: None)
    service.channel = channel

    result = pb.TaskResult()
    result.task_id = str(uuid4())
    result.correlation_id = "corr-123"
    result.repo_id = "repo-123"
    result.status = pb.TaskResult.TaskStatus.SUCCESS

    ok = service.publish_result(result)

    assert ok is True
    assert len(channel.published) == 1

    published = channel.published[0]
    assert published["routing_key"] == service.settings.output_queue

    decoded = pb.TaskResult()
    decoded.ParseFromString(published["body"])
    assert decoded.task_id == result.task_id
    assert decoded.correlation_id == "corr-123"
    assert decoded.status == pb.TaskResult.TaskStatus.SUCCESS

    props = published["properties"]
    assert props.content_type == "application/x-protobuf"
    assert props.content_encoding == "binary"
    assert props.type == "documentation.TaskResult"
    assert props.correlation_id == "corr-123"
    assert props.headers["protobuf_message_type"] == "documentation.TaskResult"
