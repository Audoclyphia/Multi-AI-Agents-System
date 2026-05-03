import pytest
from unittest.mock import Mock, patch, MagicMock

import app.infrastructure.knowledge_graph.neo4j as neo4j_module
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG


def _set_neo4j_env(monkeypatch):
    monkeypatch.setenv("NEO4J_URI", "bolt://127.0.0.1:7687")
    monkeypatch.setenv("NEO4J_USERNAME", "neo4j")
    monkeypatch.setenv("NEO4J_PASSWORD", "test")
    monkeypatch.setenv("NEO4J_DATABASE", "neo4j")
    # Clear embedding model env vars to ensure clean test environment
    monkeypatch.delenv("EMBEDDING_MODEL_NAME", raising=False)
    monkeypatch.delenv("KNOWLEDGEGRAPH_EMBEDDING_MODEL", raising=False)
    monkeypatch.delenv("LLM_EMBEDDING_MODEL_NAME", raising=False)


class FakeNeo4jGraph:
    def __init__(self, *args, **kwargs):
        self.calls = []

    def query(self, cypher, parameters=None):
        params = parameters or {}
        self.calls.append((cypher, params))
        if "RETURN count(r) > 0 AS exists" in cypher:
            return [{"exists": True}]
        return []


class TestKgVectorSearch:
    """Unit tests for Neo4jKG.kg_vector_search() with mocked self.query"""

    @patch("sentence_transformers.SentenceTransformer")
    def test_kg_vector_search_returns_nodes_from_query_results(self, mock_transformer, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        mock_model = Mock()
        mock_model.encode.return_value = Mock(tolist=Mock(return_value=[0.1, 0.2, 0.3]))
        mock_transformer.return_value = mock_model

        kg = Neo4jKG("owner/repo")
        
        mock_query_results = [
            {
                "props": {
                    "uri": "repo://owner/repo/app/main.py#handler",
                    "name": "handler",
                    "kind": "FUNCTION",
                    "file_path": "app/main.py",
                    "language": "python",
                    "code_snippet": "def handler(): pass",
                },
                "score": 0.95,
            },
            {
                "props": {
                    "uri": "repo://owner/repo/app/utils.py#helper",
                    "name": "helper",
                    "kind": "FUNCTION",
                    "file_path": "app/utils.py",
                    "language": "python",
                    "code_snippet": "def helper(): pass",
                },
                "score": 0.87,
            },
        ]
        
        kg.query = Mock(return_value=mock_query_results)
        
        results = kg.kg_vector_search("find handler functions", top_k=5)
        
        assert len(results) == 2
        assert results[0].name == "handler"
        assert results[1].name == "helper"
        
        kg.query.assert_called_once()
        call_args = kg.query.call_args
        cypher_query = call_args.args[0]
        params = call_args.args[1]
        assert "db.index.vector.queryNodes" in cypher_query
        assert params["top_k"] == 5
        assert params["embedding"] == [0.1, 0.2, 0.3]
        assert params["repo_prefix"] == "repo://owner/repo"

    @patch("sentence_transformers.SentenceTransformer")
    def test_kg_vector_search_returns_empty_list_on_exception(self, mock_transformer, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        mock_model = Mock()
        mock_model.encode.return_value = Mock(tolist=Mock(return_value=[0.1, 0.2]))
        mock_transformer.return_value = mock_model

        kg = Neo4jKG("owner/repo")
        kg.query = Mock(side_effect=Exception("Index not found"))
        
        results = kg.kg_vector_search("test query")
        
        assert results == []
        kg.query.assert_called_once()

    @patch("sentence_transformers.SentenceTransformer")
    def test_kg_vector_search_uses_correct_embedding_model(self, mock_transformer, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        mock_model = Mock()
        mock_model.encode.return_value = Mock(tolist=Mock(return_value=[0.5]))
        mock_transformer.return_value = mock_model

        kg = Neo4jKG("owner/repo")
        kg.query = Mock(return_value=[])
        
        kg.kg_vector_search("semantic search", top_k=3)
        
        mock_transformer.assert_called_once_with("all-MiniLM-L6-v2")
        mock_model.encode.assert_called_once_with("semantic search")

    @patch("sentence_transformers.SentenceTransformer")
    def test_kg_vector_search_uses_custom_embedding_model_from_env(self, mock_transformer, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setenv("EMBEDDING_MODEL_NAME", "custom-model-v1")
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        mock_model = Mock()
        mock_model.encode.return_value = Mock(tolist=Mock(return_value=[0.5]))
        mock_transformer.return_value = mock_model

        kg = Neo4jKG("owner/repo")
        kg.query = Mock(return_value=[])
        
        kg.kg_vector_search("test query")
        
        mock_transformer.assert_called_once_with("custom-model-v1")
        assert kg.embedding_model == "custom-model-v1"

    @patch("sentence_transformers.SentenceTransformer")
    def test_kg_vector_search_filters_by_repo_prefix(self, mock_transformer, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        mock_model = Mock()
        mock_model.encode.return_value = Mock(tolist=Mock(return_value=[0.1]))
        mock_transformer.return_value = mock_model

        kg = Neo4jKG("myorg/myrepo")
        kg.query = Mock(return_value=[])
        
        kg.kg_vector_search("query")
        
        call_args = kg.query.call_args
        cypher_query = call_args.args[0]
        params = call_args.args[1]
        assert "WHERE node.uri STARTS WITH $repo_prefix" in cypher_query
        assert params["repo_prefix"] == "repo://myorg/myrepo"


class TestGetPeripheralNodes:
    """Unit tests for Neo4jKG.get_peripheral_nodes() with mocked self.query"""

    def test_get_peripheral_nodes_returns_nodes_excluding_used_uris(self, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        kg = Neo4jKG("owner/repo")
        
        mock_query_results = [
            {
                "props": {
                    "uri": "repo://owner/repo/app/peripheral1.py#func",
                    "name": "peripheral_func",
                    "kind": "FUNCTION",
                    "file_path": "app/peripheral1.py",
                }
            },
            {
                "props": {
                    "uri": "repo://owner/repo/app/peripheral2.py#class",
                    "name": "PeripheralClass",
                    "kind": "CLASS",
                    "file_path": "app/peripheral2.py",
                }
            },
        ]
        
        kg.query = Mock(return_value=mock_query_results)
        
        used_uris = ["repo://owner/repo/app/main.py#handler"]
        results = kg.get_peripheral_nodes(used_uris, hop=2, limit=20)
        
        assert len(results) == 2
        assert results[0].name == "peripheral_func"
        assert results[1].name == "PeripheralClass"
        
        kg.query.assert_called_once()
        call_args = kg.query.call_args
        cypher_query = call_args.args[0]
        params = call_args.args[1]
        assert "MATCH (src:KGNode)-[*1..2]->(dst:KGNode)" in cypher_query
        assert "WHERE src.uri IN $used_uris" in cypher_query
        assert "AND NOT dst.uri IN $used_uris" in cypher_query
        assert params["used_uris"] == used_uris
        assert params["limit"] == 20

    def test_get_peripheral_nodes_with_custom_hop_count(self, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        kg = Neo4jKG("owner/repo")
        kg.query = Mock(return_value=[])
        
        kg.get_peripheral_nodes(["uri1"], hop=3, limit=10)
        
        call_args = kg.query.call_args
        cypher_query = call_args.args[0]
        params = call_args.args[1]
        assert "MATCH (src:KGNode)-[*1..3]->(dst:KGNode)" in cypher_query
        assert params["limit"] == 10

    def test_get_peripheral_nodes_returns_all_nodes_when_used_uris_empty(self, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        kg = Neo4jKG("owner/repo")
        
        mock_all_nodes = [
            {
                "props": {
                    "uri": "repo://owner/repo/app/file1.py#func",
                    "name": "func1",
                    "kind": "FUNCTION",
                }
            }
        ]
        
        kg.query = Mock(return_value=mock_all_nodes)
        kg.get_all_nodes = Mock(return_value=[kg._props_to_node(mock_all_nodes[0]["props"])])
        
        results = kg.get_peripheral_nodes([], limit=15)
        
        kg.get_all_nodes.assert_called_once_with(limit=15)
        kg.query.assert_not_called()

    def test_get_peripheral_nodes_filters_by_repo_prefix(self, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        kg = Neo4jKG("testorg/testrepo")
        kg.query = Mock(return_value=[])
        
        kg.get_peripheral_nodes(["uri1", "uri2"], hop=2, limit=20)
        
        call_args = kg.query.call_args
        cypher_query = call_args.args[0]
        params = call_args.args[1]
        assert "AND dst.uri STARTS WITH $repo_prefix" in cypher_query
        assert params["repo_prefix"] == "repo://testorg/testrepo"

    def test_get_peripheral_nodes_returns_empty_list_when_query_returns_none(self, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        kg = Neo4jKG("owner/repo")
        kg.query = Mock(return_value=None)
        
        results = kg.get_peripheral_nodes(["uri1"])
        
        assert results == []

    def test_get_peripheral_nodes_returns_distinct_nodes(self, monkeypatch):
        _set_neo4j_env(monkeypatch)
        monkeypatch.setattr(neo4j_module, "Neo4jGraph", FakeNeo4jGraph)

        kg = Neo4jKG("owner/repo")
        kg.query = Mock(return_value=[])
        
        kg.get_peripheral_nodes(["uri1", "uri2"])
        
        call_args = kg.query.call_args
        assert "RETURN DISTINCT properties(dst) AS props" in call_args[0][0]
