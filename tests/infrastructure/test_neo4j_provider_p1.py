import asyncio
import time

import pytest

# Mark all tests in this file as integration tests
pytestmark = pytest.mark.integration

import app.infrastructure.knowledge_graph.neo4j as neo4j_module
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG


def _set_neo4j_env(monkeypatch, **overrides):
    defaults = {
        "NEO4J_URI": "bolt://127.0.0.1:7687",
        "NEO4J_USERNAME": "neo4j",
        "NEO4J_PASSWORD": "test",
        "NEO4J_DATABASE": "neo4j",
        "NEO4J_MAX_QUERY_RETRIES": "0",
        "NEO4J_QUERY_RETRY_BACKOFF_SECONDS": "0",
        "NEO4J_QUERY_TIMEOUT_SECONDS": "30",
        "NEO4J_BOOTSTRAP_SCHEMA": "0",
    }
    defaults.update({k: str(v) for k, v in overrides.items()})

    for key, value in defaults.items():
        monkeypatch.setenv(key, value)


class FakeBootstrapGraph:
    def __init__(self, *args, **kwargs):
        self.calls = []

    def query(self, cypher, parameters=None):
        params = parameters or {}
        self.calls.append((cypher, params))

        if "RETURN count(r) > 0 AS exists" in cypher:
            return [{"exists": True}]
        return []


class FakePartiallyFailingBootstrapGraph(FakeBootstrapGraph):
    def query(self, cypher, parameters=None):
        if "CREATE INDEX kgnode_kind_idx" in cypher:
            raise RuntimeError("permission denied")
        return super().query(cypher, parameters)


class FakeRetryGraph(FakeBootstrapGraph):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.retry_marker_calls = 0

    def query(self, cypher, parameters=None):
        if cypher == "RETURN 42 AS value":
            self.retry_marker_calls += 1
            if self.retry_marker_calls == 1:
                raise RuntimeError("service unavailable: temporarily unavailable")
            return [{"value": 42}]
        return super().query(cypher, parameters)


class FakeSlowGraph(FakeBootstrapGraph):
    def query(self, cypher, parameters=None):
        if cypher == "SLOW_QUERY":
            time.sleep(0.05)
            return [{"ok": True}]
        return super().query(cypher, parameters)


def test_bootstrap_schema_runs_all_statements_when_enabled(monkeypatch):
    _set_neo4j_env(monkeypatch, NEO4J_BOOTSTRAP_SCHEMA="1")
    monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeBootstrapGraph)

    kg = Neo4jKG("owner/repo")

    create_calls = [cypher for cypher, _ in kg.kg.calls if cypher.startswith("CREATE ")]
    assert len(create_calls) == len(Neo4jKG._SCHEMA_BOOTSTRAP_STATEMENTS)


def test_bootstrap_schema_failure_is_non_blocking(monkeypatch):
    _set_neo4j_env(monkeypatch, NEO4J_BOOTSTRAP_SCHEMA="1")
    monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakePartiallyFailingBootstrapGraph)

    kg = Neo4jKG("owner/repo")

    assert isinstance(kg, Neo4jKG)


def test_query_retries_transient_errors(monkeypatch):
    _set_neo4j_env(
        monkeypatch,
        NEO4J_MAX_QUERY_RETRIES="2",
        NEO4J_QUERY_RETRY_BACKOFF_SECONDS="0",
    )
    monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeRetryGraph)

    kg = Neo4jKG("owner/repo")
    rows = kg.query("RETURN 42 AS value")

    assert rows == [{"value": 42}]
    assert kg.kg.retry_marker_calls == 2


@pytest.mark.asyncio
async def test_execute_query_honors_timeout(monkeypatch):
    _set_neo4j_env(
        monkeypatch,
        NEO4J_QUERY_TIMEOUT_SECONDS="0.01",
    )
    monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeSlowGraph)

    kg = Neo4jKG("owner/repo")

    with pytest.raises(asyncio.TimeoutError):
        await kg.execute_query("SLOW_QUERY")
