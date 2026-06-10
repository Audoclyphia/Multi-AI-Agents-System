def test_cross_repo_calls_query_is_valid_cypher():
    """The query must be non-empty and reference required placeholders."""
    from app.infrastructure.knowledge_graph.queries import cross_repo_calls
    q = cross_repo_calls()
    assert "$repo_id" in q
    assert "EXTERNAL_REPO_CALL" in q
    assert "outbound" in q.lower()
    assert "inbound" in q.lower()


def test_repository_node_counts_query_is_valid_cypher():
    """The query must be non-empty and reference required placeholders."""
    from app.infrastructure.knowledge_graph.queries import repository_node_counts
    q = repository_node_counts()
    assert "$repo_id" in q
    assert "kind" in q.lower()
    assert "count" in q.lower()
    assert "total_count" in q.lower()
    assert "CONTAINS" in q
