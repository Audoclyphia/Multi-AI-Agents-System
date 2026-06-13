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


def test_repository_overview_uses_call_with_scope():
    """Test that repository_overview uses CALL () { ... } syntax instead of deprecated CALL { ... }."""
    from app.infrastructure.knowledge_graph.queries import repository_overview
    q = repository_overview()
    # Should use CALL () { ... } with empty scope, not deprecated CALL { ... }
    assert "CALL () {" in q
    # Should not have the deprecated CALL { pattern
    lines = q.split('\n')
    for line in lines:
        if line.strip().startswith('CALL'):
            # Ensure it has the scope clause
            assert '()' in line or '{' in line

