import pytest

# Mark all tests in this file as integration tests
pytestmark = pytest.mark.integration

import app.infrastructure.knowledge_graph.neo4j as neo4j_module
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG


class FakeNeo4jGraph:
    def __init__(self, *args, **kwargs):
        self.calls = []

    def query(self, cypher, parameters=None):
        params = parameters or {}
        self.calls.append((cypher, params))

        if "RETURN count(r) > 0 AS exists" in cypher:
            return [{"exists": True}]

        if "MATCH (f)-[:CONTAINS]->(n:KGNode)" in cypher:
            return [
                {
                    "uri": "repo://owner/repo/app/main.py#handler",
                    "name": "handler",
                    "kind": "FUNCTION",
                    "file_path": "app/main.py",
                    "language": "python",
                    "code_snippet": "def handler():\n    return True",
                    "code_hash": "abc",
                    "summary_purpose": "Handle incoming request",
                    "summary_feature_domain": "API",
                    "summary_complexity_score": 3,
                    "metadata_json": "{\"start_line\": 30, \"end_line\": 38}",
                },
                {
                    "uri": "repo://owner/repo/app/main.py#validate",
                    "name": "validate",
                    "kind": "FUNCTION",
                    "file_path": "app/main.py",
                    "language": "python",
                    "code_snippet": "def validate():\n    return True",
                    "code_hash": "def",
                    "summary_purpose": "Validate request",
                    "summary_feature_domain": "Validation",
                    "summary_complexity_score": 2,
                    "metadata_json": "{\"start_line\": 10, \"end_line\": 18}",
                },
            ]

        if "RETURN COALESCE(f.code_snippet, '') AS content" in cypher:
            return [{"content": "def main():\n    return 1\n"}]

        return []


def _set_neo4j_env(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    monkeypatch.setenv("NEO4J_USERNAME", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "test")
    monkeypatch.setenv("NEO4J_DATABASE", "neo4j")


def test_repo_id_is_normalized(monkeypatch):
    _set_neo4j_env(monkeypatch)
    monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

    kg = Neo4jKG("repo://owner/repo")

    assert kg.repo_id == "owner/repo"
    verify_query, verify_params = kg.kg.calls[0]
    assert "RETURN count(r) > 0 AS exists" in verify_query
    assert verify_params["repo_uri"] == "repo://owner/repo"
    assert verify_params["repo_id"] == "owner/repo"


def test_get_modified_files_uses_current_schema_and_sorts(monkeypatch):
    _set_neo4j_env(monkeypatch)
    monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

    kg = Neo4jKG("owner/repo")
    rows = kg.get_modified_files("app/main.py")

    assert len(rows) == 2
    assert [row["metadata"]["start_line"] for row in rows] == [10, 30]
    assert rows[0]["summary"]["purpose"] == "Validate request"

    modified_query, modified_params = kg.kg.calls[-1]
    assert "MATCH (r:KGNode {kind: 'REPOSITORY'})" in modified_query
    assert "n.metadata_json AS metadata_json" in modified_query
    assert modified_params["repo_id"] == "owner/repo"
    assert modified_params["repo_uri"] == "repo://owner/repo"


def test_get_file_content_reads_file_code_snippet(monkeypatch):
    _set_neo4j_env(monkeypatch)
    monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

    kg = Neo4jKG("owner/repo")
    content = kg.get_file_content("app/main.py")

    assert content == "def main():\n    return 1\n"

    content_query, _ = kg.kg.calls[-1]
    assert "COALESCE(f.code_snippet, '') AS content" in content_query
