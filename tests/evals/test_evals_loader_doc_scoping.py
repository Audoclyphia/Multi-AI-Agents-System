import json

from evals.loaders import discover_artifact_repositories, load_repo_artifacts


def _write_json(path, payload):
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_load_repo_artifacts_extracts_document_type_kg_entities(tmp_path):
    repo_dir = tmp_path / "experiments" / "7" / "DemoRepo_update"
    repo_dir.mkdir(parents=True)
    (repo_dir / "README.md").write_text("# Demo repo\n", encoding="utf-8")

    kg_payload = {
        "entities": [
            {
                "source": "get_repository_overview",
                "query": "get_repository_overview(repo_id)",
                "data": json.dumps(
                    {
                        "name": "DemoRepo",
                        "files": ["routers/users.js", "models/user.js"],
                    }
                ),
                "relevant_sections": ["title_description", "project_structure"],
            },
            {
                "source": "relational",
                "query": "batch:classes_and_interfaces",
                "data": json.dumps({"rows": [{"name": "UserController"}]}),
                "relevant_sections": [],
            },
            {
                "source": "relational",
                "query": "batch:api_endpoints",
                "data": json.dumps({"rows": [{"operationId": "listUsers"}]}),
                "relevant_sections": ["api_endpoints"],
            },
        ]
    }

    _write_json(repo_dir / "kg_entities.json", kg_payload)

    artifacts = load_repo_artifacts(repo_dir)

    assert artifacts.lifecycle_stage == "update"
    assert artifacts.experiment_batch == "7"
    assert artifacts.knowledge_graph_entities is not None
    assert artifacts.knowledge_graph_entities_by_document_type is not None
    assert "readme" in artifacts.knowledge_graph_entities_by_document_type
    assert "api" in artifacts.knowledge_graph_entities_by_document_type
    assert len(artifacts.knowledge_graph_entities_by_document_type["readme"]) > 0
    assert len(artifacts.knowledge_graph_entities_by_document_type["api"]) > 0


def test_discover_artifact_repositories_reads_nested_experiments(tmp_path):
    artifacts_root = tmp_path / "orchestrator"

    nested_repo = artifacts_root / "experiments" / "7" / "audoclyphia-evals_NestedRepo"
    nested_repo.mkdir(parents=True)
    (nested_repo / "README.md").write_text("# Nested\n", encoding="utf-8")

    direct_repo = artifacts_root / "audoclyphia-evals_DirectRepo"
    direct_repo.mkdir(parents=True)
    (direct_repo / "README.md").write_text("# Direct\n", encoding="utf-8")

    discovered = discover_artifact_repositories(artifacts_root)
    discovered_names = {repo.repo_name for repo in discovered}

    assert "audoclyphia-evals_NestedRepo" in discovered_names
    assert "audoclyphia-evals_DirectRepo" in discovered_names


def test_discover_artifact_repositories_root_only_excludes_experiments(tmp_path):
    artifacts_root = tmp_path / "orchestrator"

    nested_repo = artifacts_root / "experiments" / "7" / "audoclyphia-evals_NestedRepo"
    nested_repo.mkdir(parents=True)
    (nested_repo / "README.md").write_text("# Nested\n", encoding="utf-8")

    direct_repo = artifacts_root / "audoclyphia-evals_DirectRepo"
    direct_repo.mkdir(parents=True)
    (direct_repo / "README.md").write_text("# Direct\n", encoding="utf-8")

    discovered = discover_artifact_repositories(
        artifacts_root,
        include_experiments=False,
    )
    discovered_names = {repo.repo_name for repo in discovered}

    assert "audoclyphia-evals_DirectRepo" in discovered_names
    assert "audoclyphia-evals_NestedRepo" not in discovered_names


def test_load_repo_artifacts_reads_explicit_entities_by_document_type_payload(tmp_path):
    repo_dir = tmp_path / "experiments" / "8" / "ExplicitScopedRepo"
    repo_dir.mkdir(parents=True)
    (repo_dir / "README.md").write_text("# Explicit scoped\n", encoding="utf-8")

    kg_payload = {
        "entities": [{"source": "legacy", "data": "{}", "relevant_sections": []}],
        "entities_by_document_type": {
            "readme": [{"name": "ReadmeEntity"}],
            "api": [{"operationId": "listUsers"}],
            "uml": [{"name": "UserController"}],
        },
    }

    _write_json(repo_dir / "kg_entities.json", kg_payload)
    artifacts = load_repo_artifacts(repo_dir)

    scoped = artifacts.knowledge_graph_entities_by_document_type or {}
    assert "readme" in scoped and "readmeentity" in scoped["readme"]
    assert "api" in scoped and "listusers" in scoped["api"]
    assert "uml" in scoped and "usercontroller" in scoped["uml"]


def test_lifecycle_inference_normalizes_regenerate_and_refix_to_update(tmp_path):
    regen_dir = tmp_path / "experiments" / "9" / "DemoRepo_regenerate"
    regen_dir.mkdir(parents=True)
    _write_json(regen_dir / "orchestrator_output.json", {"task_type": "regenerate"})

    refix_dir = tmp_path / "experiments" / "9" / "DemoRepo_refix"
    refix_dir.mkdir(parents=True)
    _write_json(refix_dir / "orchestrator_output.json", {"task_type": "refix"})

    regen_artifacts = load_repo_artifacts(regen_dir)
    refix_artifacts = load_repo_artifacts(refix_dir)

    assert regen_artifacts.lifecycle_stage == "update"
    assert refix_artifacts.lifecycle_stage == "update"
