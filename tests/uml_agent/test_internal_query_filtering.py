"""Tests for filtering internal system queries from UML diagram context."""
import pytest


class TestInternalSystemQueryFiltering:
    """Tests that internal system queries are filtered from diagram context."""

    def test_filters_get_repository_overview(self):
        """get_repository_overview should be filtered out to prevent LLM from diagramming it."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
            _INTERNAL_SYSTEM_QUERIES,
        )

        assert "get_repository_overview" in _INTERNAL_SYSTEM_QUERIES

    def test_filters_get_cluster_summaries(self):
        """get_cluster_summaries should be filtered out to prevent LLM from diagramming it."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
            _INTERNAL_SYSTEM_QUERIES,
        )

        assert "get_cluster_summaries" in _INTERNAL_SYSTEM_QUERIES

    def test_filters_batch_queries(self):
        """Batch queries (added_nodes, modified_nodes, deleted_nodes) should be filtered out."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
            _INTERNAL_SYSTEM_QUERIES,
        )

        assert "batch:added_nodes" in _INTERNAL_SYSTEM_QUERIES
        assert "batch:modified_nodes" in _INTERNAL_SYSTEM_QUERIES
        assert "batch:deleted_nodes" in _INTERNAL_SYSTEM_QUERIES

    def test_filters_type_specific_queries(self):
        """Type-specific queries like architecture_components should be filtered out."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
            _INTERNAL_SYSTEM_QUERIES,
        )

        assert "type_specific:architecture_components" in _INTERNAL_SYSTEM_QUERIES

    def test_build_context_data_block_filters_internal_queries(self):
        """_build_context_data_block should skip chunks with internal system queries."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
            _build_context_data_block,
        )

        context_data = [
            {
                "source": "relational",
                "query": "get_repository_overview",
                "data": {"name": "test-repo", "uri": "owner/test-repo"},
            },
            {
                "source": "relational",
                "query": "batch:added_nodes",
                "data": [{"name": "Shape", "uri": "test://Shape"}],
            },
            {
                "source": "relational",
                "query": "get_node_code_snippets",
                "data": {"code": "class Shape: pass"},
            },
        ]

        result = _build_context_data_block(context_data)

        # Should not contain the filtered internal queries
        assert "get_repository_overview" not in result
        assert "batch:added_nodes" not in result
        assert "Repository Overview" not in result
        assert "Batch: Added Nodes" not in result

        # Should contain the actual code context (humanized heading)
        assert "class Shape" in result

    def test_build_context_data_block_keeps_valid_queries(self):
        """_build_context_data_block should keep chunks with valid non-internal queries."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
            _build_context_data_block,
        )

        context_data = [
            {
                "source": "relational",
                "query": "get_node_code_snippets",
                "data": {"code": "class Shape: pass"},
            },
            {
                "source": "relational",
                "query": "cypher_query",
                "data": [{"name": "Shape", "file_path": "shape.py"}],
            },
            {
                "source": "relational",
                "query": "get_file_details",
                "data": {"file_path": "shape.py", "content": "..."},
            },
        ]

        result = _build_context_data_block(context_data)

        # Should contain all the valid queries (humanized headings)
        assert "class Shape" in result
        assert "shape.py" in result
        assert result.count("### Context") == 3

    def test_build_context_data_block_handles_empty_after_filtering(self):
        """_build_context_data_block should return empty message if all chunks are filtered."""
        from app.agents.DocSynthesizer.UMLDiagramAgent.prompts.prompts import (
            _build_context_data_block,
        )

        context_data = [
            {
                "source": "relational",
                "query": "get_repository_overview",
                "data": {"name": "test-repo"},
            },
            {
                "source": "relational",
                "query": "get_cluster_summaries",
                "data": [{"cluster": "shapes"}],
            },
            {
                "source": "relational",
                "query": "batch:added_nodes",
                "data": [{"name": "Shape"}],
            },
        ]

        result = _build_context_data_block(context_data)

        # Should return empty message since all chunks are filtered
        assert result == "(No additional context data available.)"
