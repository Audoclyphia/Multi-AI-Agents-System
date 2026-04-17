from evals.metrics import evaluate_retrieval_context_quality


def test_retrieval_metrics_are_derived_from_context_chunks_payload():
    payload = {
        "context_chunks": [
            {
                "source": "get_repository_overview",
                "relevant_sections": ["title_description", "project_structure"],
            },
            {
                "source": "relational",
                "relevant_sections": ["architecture", "features"],
            },
        ]
    }

    result = evaluate_retrieval_context_quality(payload)

    assert result.available is True
    assert result.score > 0.0
    assert result.metrics["file_hit_rate"] > 0.0
    assert any("Estimated retrieval metrics from context chunk records." in note for note in result.notes)
