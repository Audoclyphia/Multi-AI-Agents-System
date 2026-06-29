from evals.metrics import evaluate_uml_documents
from evals.metric_profile import DEFAULT_METRIC_PROFILE


# UML hard cap is now stored directly in the profile or can be derived from the category
UML_HARD_CAP = 0.69  # Default hard cap from calibration


def test_uml_scoring_penalizes_missing_svg_renders():
    diagrams = {
        "architecture.mmd": "architecture-beta\nservice api(server)[API]\nservice db(database)[DB]\napi:R --> L:db",
        "sequence.mmd": "sequenceDiagram\nparticipant A\nparticipant B\nA->>B: hello",
    }
    renders = {
        "architecture.svg": "<svg xmlns='http://www.w3.org/2000/svg'><g/></svg>",
    }

    result = evaluate_uml_documents(diagrams, diagram_renders=renders)

    assert result.available is True
    assert result.metrics["svg_render_success_ratio"] == 0.5
    assert result.metrics["svg_missing_count"] == 1.0
    # Score should be capped due to missing SVG renders (allow small tolerance)
    assert result.score <= UML_HARD_CAP + 0.01  # Allow small rounding tolerance
    assert any("Missing rendered SVG" in note for note in result.notes)


def test_uml_scoring_detects_svg_error_markers():
    diagrams = {
        "class.mmd": "classDiagram\nclass User\nclass Repo\nUser --> Repo",
    }
    renders = {
        "class.svg": "<svg><text>Syntax error near line 1</text></svg>",
    }

    result = evaluate_uml_documents(diagrams, diagram_renders=renders)

    assert result.available is True
    assert result.metrics["svg_render_success_ratio"] == 0.0
    assert result.metrics["svg_error_marker_count"] == 1.0
    assert result.score <= UML_HARD_CAP
    assert any("error markers" in note.lower() for note in result.notes)


def test_uml_scoring_rewards_successful_svg_renders():
    diagrams = {
        "class.mmd": "classDiagram\nclass A\nclass B\nA --> B",
    }
    renders = {
        "class.svg": "<svg xmlns='http://www.w3.org/2000/svg'><g/></svg>",
    }

    result = evaluate_uml_documents(diagrams, diagram_renders=renders)

    assert result.available is True
    assert result.metrics["svg_render_success_ratio"] == 1.0
    assert result.score >= 0.75
