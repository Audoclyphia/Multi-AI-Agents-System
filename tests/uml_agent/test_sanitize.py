"""Unit tests for deterministic Mermaid sanitization rules."""

import pytest

# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

from app.agents.DocSynthesizer.UMLDiagramAgent.sanitize import sanitize_mermaid


def test_sequence_sanitizer_splits_inline_title_and_message() -> None:
    raw = (
        "sequenceDiagram\n"
        "  title \"Login and Authentication Flow\"        "
        "User->>AuthController: submit credentials\n"
    )

    cleaned = sanitize_mermaid(raw, "sequence")

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    assert lines[0].lower() == "sequencediagram"

    title_line = next(line for line in lines if line.lower().startswith("title "))
    assert "User->>" not in title_line
    assert any("User->>AuthController" in line for line in lines)


def test_sequence_sanitizer_escapes_semicolons_in_labels() -> None:
    raw = "sequenceDiagram\n  A->>B: step one; step two"
    cleaned = sanitize_mermaid(raw, "sequence")
    assert "step one#59; step two" in cleaned


def test_sequence_sanitizer_does_not_split_title_text_words() -> None:
    raw = "sequenceDiagram\n  title Login  and Authentication"
    cleaned = sanitize_mermaid(raw, "sequence")

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    assert lines == ["sequenceDiagram", "title Login  and Authentication"]
