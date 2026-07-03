"""Unit tests for deterministic Mermaid sanitization rules."""

import pytest

# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

from app.agents.DocSynthesizer.UMLDiagramAgent.sanitize import sanitize_mermaid, _strip_fences


# ── _strip_fences ────────────────────────────────────────────────────────────

class TestStripFences:
    """Validate that _strip_fences extracts diagram code in all realistic cases."""

    def test_normal_fence_extracts_content(self) -> None:
        """Standard case: LLM wraps the diagram in a ```mermaid fence."""
        raw = "```mermaid\nsequenceDiagram\n    Alice->>Bob: Hi\n```"
        result = _strip_fences(raw)
        assert result == "sequenceDiagram\n    Alice->>Bob: Hi"

    def test_prose_before_fence_extracts_only_diagram(self) -> None:
        """Root-cause regression: prose before the fence must not reach mmdc.

        The old ``^``-anchored regex missed the fence entirely when the LLM
        prepended an explanation, causing ``UnknownDiagramError`` in mmdc.
        """
        raw = (
            "Here is the sequence diagram for the synchronization flow:\n\n"
            "```mermaid\n"
            "sequenceDiagram\n"
            "    Worker->>Queue: dequeue task\n"
            "```"
        )
        result = _strip_fences(raw)
        assert result.startswith("sequenceDiagram")
        assert "Here is" not in result
        assert "Worker->>Queue: dequeue task" in result

    def test_prose_before_fence_real_llm_verbosity(self) -> None:
        """Realistic multi-sentence prose followed by a flowchart."""
        raw = (
            "Based on the repository context provided, I'll create a flowchart "
            "showing the GitHub integration flow.\n\n"
            "```mermaid\n"
            "flowchart TB\n"
            "    github([GitHub]) --> service[Service]\n"
            "```\n"
        )
        result = _strip_fences(raw)
        assert result.startswith("flowchart TB")
        assert "Based on" not in result

    def test_bare_diagram_passthrough(self) -> None:
        """Content already fence-free must be returned unchanged (no-op)."""
        raw = "sequenceDiagram\n    A->>B: test"
        result = _strip_fences(raw)
        assert result == raw

    def test_plain_triple_backtick_fence(self) -> None:
        """Some LLMs emit ``` without 'mermaid' language hint."""
        raw = "```\nflowchart LR\n    A --> B\n```"
        result = _strip_fences(raw)
        assert result == "flowchart LR\n    A --> B"

    def test_yaml_frontmatter_preserved_when_no_fence(self) -> None:
        """ELK frontmatter (--- ... ---) must not be stripped — only fences are."""
        raw = "---\nconfig:\n  layout: elk\n---\nclassDiagram\n    A <|-- B"
        result = _strip_fences(raw)
        assert result.startswith("---")
        assert "layout: elk" in result
        assert "classDiagram" in result


# ── sanitize_mermaid end-to-end with prose-before-fence ──────────────────────

class TestSanitizeMermaidProseFence:
    """End-to-end: sanitize_mermaid must return clean diagram code even when
    the LLM wraps the diagram in explanation text."""

    def test_sequence_diagram_with_prose_prefix(self) -> None:
        """Real scenario: LLM adds a title sentence before the code fence."""
        raw = (
            "Here is the sequence diagram for the repository synchronization "
            "queue processing flow:\n\n"
            "```mermaid\n"
            "sequenceDiagram\n"
            "    participant Worker\n"
            "    participant Queue\n"
            "    Worker->>Queue: dequeue(task)\n"
            "    Queue-->>Worker: task payload\n"
            "```"
        )
        result = sanitize_mermaid(raw, "sequence")
        lines = [ln.strip() for ln in result.splitlines() if ln.strip()]
        # First non-empty line must be the declaration, not prose
        assert lines[0].lower() == "sequencediagram", (
            f"Expected 'sequenceDiagram' as first line, got: {lines[0]!r}"
        )
        assert "Here is" not in result

    def test_flowchart_diagram_with_prose_prefix(self) -> None:
        """Same scenario for a flowchart (architecture) diagram."""
        raw = (
            "Below is the architecture flowchart:\n"
            "```mermaid\n"
            "flowchart TB\n"
            "    client([Client]) --> api[API Gateway]\n"
            "```"
        )
        result = sanitize_mermaid(raw, "architecture")
        lines = [ln.strip() for ln in result.splitlines() if ln.strip()]
        assert lines[0].lower().startswith("flowchart"), (
            f"Expected flowchart declaration, got: {lines[0]!r}"
        )
        assert "Below is" not in result


# ── existing tests ───────────────────────────────────────────────────────────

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


def test_flowchart_sanitizer_strips_hash_from_comments() -> None:
    raw = (
        "flowchart TB\n"
        "    github([GitHub]) %% source: context #1, #2\n"
        "    express[Express Server]\n"
        "    github --> express\n"
    )
    cleaned = sanitize_mermaid(raw, "architecture")
    assert "#" not in cleaned
    assert "context 1, 2" in cleaned or "context 1" in cleaned


def test_sequence_sanitizer_converts_opt_else_to_alt() -> None:
    raw = (
        "sequenceDiagram\n"
        "    Alice->>Bob: Hello\n"
        "    opt shouldRetry == true\n"
        "        Bob->>Alice: Yay\n"
        "    else shouldRetry == false\n"
        "        Bob->>Alice: Nay\n"
        "    end\n"
    )
    cleaned = sanitize_mermaid(raw, "sequence")
    assert "opt " not in cleaned
    assert "alt shouldRetry == true" in cleaned
    assert "else shouldRetry == false" in cleaned
