from __future__ import annotations

import asyncio
from typing import Any, Dict, List

from app.agents.changelogComposer.nodes import (
    evaluate_worth_node,
    query_kg_node,
)
from app.agents.changelogComposer.tools import (
    ChangeEvaluatorTool,
    CommitCategorizerTool,
    CommitFetcherTool,
    DescriptionGeneratorTool,
)
from app.domain.enums.KG_Schema.node import Node, NodeKind, SemanticSummary


def _make_node(
    *,
    uri: str,
    name: str,
    kind: NodeKind = NodeKind.FUNCTION,
    file_path: str = "src/demo.py",
    summary_purpose: str | None = None,
    repo_id: str = "test-repo",
) -> Node:
    summary = SemanticSummary(purpose=summary_purpose) if summary_purpose is not None else None
    return Node(
        uri=uri,
        name=name,
        kind=kind,
        file_path=file_path,
        summary=summary,
        repo_id=repo_id,
    )


def test_commit_fetcher_extracts_last_commit_and_coerces_nodes() -> None:
    modified = _make_node(
        uri="repo://demo/src/service.py#update_user",
        name="update_user",
        summary_purpose="Update user profile fields",
    )
    deleted = _make_node(
        uri="repo://demo/src/legacy.py#old_fn",
        name="old_fn",
        summary_purpose="Legacy helper",
    )

    task_data: Dict[str, Any] = {
        "commit_message": ["feat: first", "feat: second"],
        "config": {
            "added": ["repo://demo/src/new.py#new_fn"],
            "modified_nodes": [modified.model_dump()],
            "deleted_nodes": [deleted.model_dump()],
            "commit_sha": ["1111111", "2222222"],
        },
    }

    tool = CommitFetcherTool()
    commit, added, modified_nodes, deleted_nodes = tool.extract_commit(task_data)

    assert commit is not None
    assert commit["sha"] == "2222222"
    assert commit["message"] == "- feat: first\n- feat: second"
    assert added == ["repo://demo/src/new.py#new_fn"]
    assert len(modified_nodes) == 1
    assert isinstance(modified_nodes[0], Node)
    assert modified_nodes[0].uri == modified.uri
    assert len(deleted_nodes) == 1
    assert isinstance(deleted_nodes[0], Node)
    assert deleted_nodes[0].uri == deleted.uri


class _FakeKGQuery:
    def __init__(self, node_map: Dict[str, Node]) -> None:
        self.node_map = node_map
        self.calls: List[tuple[list[str], str]] = []

    def get_context_for_nodes(self, nodes_uris: List[str], repository_id: str) -> Dict[str, Node]:
        self.calls.append((list(nodes_uris), repository_id))
        return self.node_map


def test_query_kg_node_builds_status_scoped_context() -> None:
    added_uri = "repo://demo/src/new.py#new_fn"
    modified_old = _make_node(
        uri="repo://demo/src/service.py#update_user",
        name="update_user",
        summary_purpose="Old profile update behavior",
    )
    modified_new = _make_node(
        uri=modified_old.uri,
        name="update_user",
        summary_purpose="Support avatar updates in profile flow",
    )
    deleted = _make_node(
        uri="repo://demo/src/legacy.py#old_fn",
        name="old_fn",
        summary_purpose="Legacy helper",
    )

    fake_kg = _FakeKGQuery(
        {
            added_uri: _make_node(
                uri=added_uri,
                name="new_fn",
                summary_purpose="Create a new onboarding endpoint",
            ),
            modified_old.uri: modified_new,
        }
    )

    state: Dict[str, Any] = {
        "added": [added_uri],
        "modified": [modified_old],
        "deleted": [deleted],
        "repository_id": "demo/repo",
        "errors": [],
    }
    config = {
        "configurable": {
            "kg_query": fake_kg,
            "task_data": {"repository": {"full_name": "demo/repo"}},
        }
    }

    result = asyncio.run(query_kg_node(state, config))

    assert result["kg_query_success"] is True
    assert result["current_step"] == "evaluate_worth"
    assert fake_kg.calls == [([added_uri, modified_old.uri], "demo/repo")]

    kg_context = result["kg_context"]
    assert kg_context[added_uri]["status"] == "ADDED"
    assert kg_context[added_uri]["summary_purpose"] == "Create a new onboarding endpoint"
    assert kg_context[modified_old.uri]["status"] == "MODIFIED"
    assert kg_context[modified_old.uri]["summary_purpose"] == "Support avatar updates in profile flow"
    assert kg_context[modified_old.uri]["old_summary"] == "Old profile update behavior"
    assert kg_context[deleted.uri]["status"] == "DELETED"
    assert kg_context[deleted.uri]["summary_purpose"] == "Legacy helper"


def test_query_kg_node_handles_empty_lists() -> None:
    fake_kg = _FakeKGQuery({})
    state: Dict[str, Any] = {
        "added": None,
        "modified": None,
        "deleted": None,
        "repository_id": "demo/repo",
        "errors": [],
    }

    result = asyncio.run(query_kg_node(state, {"configurable": {"kg_query": fake_kg}}))

    assert result["kg_context"] == {}
    assert result["kg_query_success"] is False
    assert result["current_step"] == "evaluate_worth"
    assert fake_kg.calls == []


def test_evaluate_worth_node_consumes_kg_context_only() -> None:
    class _Evaluator:
        def __init__(self) -> None:
            self.last_call = None

        async def evaluate_worth(self, commit: Dict[str, Any], kg_context: Dict[str, Any], memory_context: str = "") -> Dict[str, Any]:
            self.last_call = (commit, kg_context, memory_context)
            return {"is_worth_logging": False}

    evaluator = _Evaluator()
    state: Dict[str, Any] = {
        "repository_id": "demo/repo",
        "user_id": None,
        "commit": {"sha": "abcd1234", "message": "docs: format"},
        "kg_context": {
            "repo://demo/README.md": {
                "uri": "repo://demo/README.md",
                "name": "README.md",
                "status": "MODIFIED",
            }
        },
        "errors": [],
    }

    result = asyncio.run(
        evaluate_worth_node(
            state,
            {
                "configurable": {
                    "evaluator": evaluator,
                    "store": {},
                }
            },
        )
    )

    assert evaluator.last_call is not None
    assert result["evaluated_commit"]["is_worth_logging"] is False
    assert result["current_step"] == "output"


def test_change_evaluator_docs_only_is_not_worth() -> None:
    tool = ChangeEvaluatorTool(llm=None)
    commit = {"sha": "x", "message": "docs: update readme"}
    kg_context = {
        "repo://demo/README.md": {
            "uri": "repo://demo/README.md",
            "name": "README.md",
            "status": "MODIFIED",
        }
    }

    result = asyncio.run(tool.evaluate_worth(commit, kg_context))

    assert result["is_worth_logging"] is False
    assert result["confidence"] == 0.95


def test_categorizer_and_description_generator_use_kg_context_statuses() -> None:
    commit = {"sha": "abc", "message": "chore: repo maintenance"}
    kg_context = {
        "repo://demo/src/new.py#new_fn": {
            "uri": "repo://demo/src/new.py#new_fn",
            "name": "new_fn",
            "status": "ADDED",
            "summary_purpose": "Create a new onboarding endpoint",
        },
        "repo://demo/src/service.py#update_user": {
            "uri": "repo://demo/src/service.py#update_user",
            "name": "update_user",
            "status": "MODIFIED",
            "summary_purpose": "Support avatar updates in profile flow",
            "old_summary": "Old profile update behavior",
        },
        "repo://demo/src/legacy.py#old_fn": {
            "uri": "repo://demo/src/legacy.py#old_fn",
            "name": "old_fn",
            "status": "DELETED",
            "summary_purpose": "Legacy helper",
        },
    }

    categorizer = CommitCategorizerTool(llm=None)
    category_result = asyncio.run(categorizer.categorize(commit, kg_context))
    categories = {g["category"] for g in category_result["change_groups"]}

    assert {"Added", "Changed", "Removed"}.issubset(categories)

    generator = DescriptionGeneratorTool(llm=None)
    described = asyncio.run(
        generator.generate_descriptions_for_groups(
            commit,
            category_result["change_groups"],
            kg_context,
        )
    )

    descriptions = {item["category"]: item["description"] for item in described}
    assert descriptions["Added"].startswith("Add")
    assert descriptions["Removed"].startswith("Remove")
    assert descriptions["Changed"].startswith("Update")
