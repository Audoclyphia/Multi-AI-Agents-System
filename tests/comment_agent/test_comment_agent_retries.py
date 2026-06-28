"""Unit tests for the Comment Agent retry / quality-gate nodes (nodes.py).

Targets the previously-untested retry path:
  - handle_retries_node (222 lines) — the biggest single gap
  - the pure helper functions it depends on (_strip_comment_markers,
    _has_comment_markers, _contains_placeholder, _basic_grammar_ok,
    _find_insert_line, _find_declaration_line)

Uses a FakeLLM and mocked config tools so no live LLM or KG is required.
"""

from __future__ import annotations

from typing import Any, Dict, List

import pytest

from app.agents.DocSynthesizer.CommentAgent.state import (
    CommentConfig,
    CommentStyle,
    KGNodeData,
)


def _comment_nodes():
    """Lazy import so the module is only parsed when the test runs."""
    from app.agents.DocSynthesizer.CommentAgent import nodes as comment_nodes
    return comment_nodes


# ============================================================================
# Fake LLM — returns canned comment text, records calls
# ============================================================================

class FakeLLM:
    """Mimics langchain ChatModel.ainvoke() returning a response with .content."""

    def __init__(self, responses: List[str]):
        self._responses = list(responses)
        self.calls: List[Any] = []

    async def ainvoke(self, messages, **kwargs):
        self.calls.append(messages)
        text = self._responses.pop(0) if self._responses else "Fallback comment text."
        resp = type("R", (), {"content": text})()
        return resp


class FakeEmbeddingChecker:
    """Stub for EmbeddingRelevanceChecker — always relevant unless overridden."""

    def __init__(self, relevant: bool = True, score: float = 0.9):
        self._relevant = relevant
        self._score = score

    def is_relevant(self, comment, reference, threshold=0.5):
        return self._relevant, self._score


def _config(llm: Any, embedding_checker: Any = None, **overrides) -> CommentConfig:
    from app.agents.DocSynthesizer.CommentAgent.tools import (
        CommentStyleResolver, PatchApplicator, CommentKGTool,
    )
    base: CommentConfig = {
        "comment_style": CommentStyle.DOCSTRING,
        "verbosity": "standard",
        "complexity_threshold": 5,
        "max_retries": 2,
        "language": "python",
        "llm": llm,
        "style_resolver": CommentStyleResolver(),
        "patch_applicator": PatchApplicator(),
        "kg_tool": CommentKGTool(kg_client=None),
    }
    if embedding_checker is not None:
        base["embedding_checker"] = embedding_checker  # type: ignore[assignment]
        base["relevance_threshold"] = 0.5  # type: ignore[assignment]
    base.update(overrides)  # type: ignore[arg-type]
    return base


def _node(**overrides) -> KGNodeData:
    base: KGNodeData = {
        "uri": "repo://x/a.py#foo",
        "name": "foo",
        "kind": "FUNCTION",
        "file_path": "a.py",
        "language": "python",
        "code_snippet": "def foo():\n    return 42\n",
        "summary": {"purpose": "Returns the answer to everything", "feature_domain": "Math"},
        "metadata": {"start_line": 1, "end_line": 2, "has_existing_comment": False},
    }
    base.update(overrides)  # type: ignore[arg-type]
    return base


# ============================================================================
# Pure helper functions
# ============================================================================

class TestStripCommentMarkers:
    def test_strips_javadoc_block(self):
        n = _comment_nodes()
        assert n._strip_comment_markers("/** Hello */") == "Hello"

    def test_strips_python_docstring(self):
        n = _comment_nodes()
        assert n._strip_comment_markers('"""Hello"""') == "Hello"

    def test_strips_line_comment_prefixes(self):
        n = _comment_nodes()
        assert n._strip_comment_markers("// a\n// b") == "a\nb"

    def test_strips_markdown_fence(self):
        n = _comment_nodes()
        out = n._strip_comment_markers("```python\nhello\n```")
        assert out == "hello"

    def test_passthrough_when_no_markers(self):
        n = _comment_nodes()
        assert n._strip_comment_markers("plain text") == "plain text"


class TestHasCommentMarkers:
    def test_detects_python_docstring(self):
        n = _comment_nodes()
        assert n._has_comment_markers('"""x"""', "python") is True

    def test_detects_python_hash(self):
        n = _comment_nodes()
        assert n._has_comment_markers("# comment", "python") is True

    def test_detects_js_slash(self):
        n = _comment_nodes()
        assert n._has_comment_markers("// c", "javascript") is True

    def test_no_markers_in_plain_prose(self):
        n = _comment_nodes()
        assert n._has_comment_markers("Just a sentence.", "python") is False

    def test_empty_returns_false(self):
        n = _comment_nodes()
        assert n._has_comment_markers("", "python") is False


class TestContainsPlaceholder:
    def test_detects_todo(self):
        n = _comment_nodes()
        assert n._contains_placeholder("TODO: fill this in") is True

    def test_detects_fixme(self):
        n = _comment_nodes()
        assert n._contains_placeholder("FIXME later") is True

    def test_no_placeholder_in_real_text(self):
        n = _comment_nodes()
        assert n._contains_placeholder("Returns the sum of two numbers.") is False


class TestBasicGrammar:
    def test_valid_sentence(self):
        n = _comment_nodes()
        assert n._basic_grammar_ok("This is valid.") is True

    def test_missing_capital(self):
        n = _comment_nodes()
        assert n._basic_grammar_ok("no capital here.") is False

    def test_missing_terminal_punctuation(self):
        n = _comment_nodes()
        assert n._basic_grammar_ok("No period here") is False

    def test_empty_is_invalid(self):
        n = _comment_nodes()
        assert n._basic_grammar_ok("") is False


class TestFindInsertLine:
    def test_non_annotation_language_returns_start(self):
        n = _comment_nodes()
        content = "first\nsecond\nthird\n"
        assert n._find_insert_line(content, 2, "go") == 2

    def test_walks_backward_past_python_decorator(self):
        n = _comment_nodes()
        content = "@decorator\ndef foo():\n    pass\n"
        # start_line points at def (line 2); walk back past @decorator -> insert at 1
        assert n._find_insert_line(content, 2, "python") == 1

    def test_empty_content_returns_start(self):
        n = _comment_nodes()
        assert n._find_insert_line("", 5, "python") == 5


class TestFindDeclarationLine:
    def test_start_on_def_returns_same(self):
        n = _comment_nodes()
        content = "def foo():\n    pass\n"
        assert n._find_declaration_line(content, 1, "python") == 1

    def test_walks_forward_from_decorator_to_def(self):
        n = _comment_nodes()
        content = "@deco\ndef foo():\n    pass\n"
        assert n._find_declaration_line(content, 1, "python") == 2

    def test_non_annotation_language_returns_start(self):
        n = _comment_nodes()
        content = "x\ny\n"
        assert n._find_declaration_line(content, 1, "go") == 1


# ============================================================================
# handle_retries_node
# ============================================================================

class TestHandleRetriesNode:
    @pytest.mark.asyncio
    async def test_no_nodes_to_retry_short_circuits(self):
        n = _comment_nodes()
        state: Dict[str, Any] = {
            "config": _config(llm=FakeLLM([])),
            "nodes_to_retry": [],
            "file_results": [],
        }
        result = await n.handle_retries_node(state)
        assert result == {"current_step": "update_memories"}

    @pytest.mark.asyncio
    async def test_good_comment_passes_on_first_attempt(self):
        """LLM returns valid prose -> comment applied, nodes_to_retry cleared."""
        n = _comment_nodes()
        llm = FakeLLM(["Returns the answer to everything."])
        state = {
            "repository_id": "x",
            "config": _config(llm=llm),
            "nodes_to_retry": [_node()],
            "file_results": [
                {"file_path": "a.py", "updated_content": "def foo():\n    return 42\n",
                 "nodes_processed": 0, "nodes_skipped": 0, "errors": [],
                 "original_content": "def foo():\n    return 42\n", "patches": [],
                 "diff": "", "applied_via": "diff"},
            ],
            "all_patches": [],
        }
        result = await n.handle_retries_node(state)
        # Comment was applied
        assert len(result["all_patches"]) == 1
        assert result["nodes_to_retry"] == []
        assert result["current_step"] == "update_memories"
        # file_results updated with retry info
        assert result["file_results"][0]["applied_via"] == "retry"
        assert result["file_results"][0]["nodes_processed"] == 1
        # Only one LLM call (passed first try)
        assert len(llm.calls) == 1

    @pytest.mark.asyncio
    async def test_placeholder_then_good_comment_retries_then_passes(self):
        """First attempt = placeholder (rejected), second = valid (accepted)."""
        n = _comment_nodes()
        llm = FakeLLM(["TODO write something", "Returns the answer to everything."])
        state = {
            "repository_id": "x",
            "config": _config(llm=llm),
            "nodes_to_retry": [_node()],
            "file_results": [
                {"file_path": "a.py", "updated_content": "def foo():\n    return 42\n",
                 "nodes_processed": 0, "nodes_skipped": 0, "errors": [],
                 "original_content": "def foo():\n    return 42\n", "patches": [],
                 "diff": "", "applied_via": "diff"},
            ],
            "all_patches": [],
        }
        result = await n.handle_retries_node(state)
        # Retried once then succeeded
        assert len(result["all_patches"]) == 1
        assert len(llm.calls) == 2

    @pytest.mark.asyncio
    async def test_gives_up_after_max_retries(self):
        """All attempts fail -> no patch added, node skipped."""
        n = _comment_nodes()
        llm = FakeLLM(["TODO", "FIXME"])  # both placeholders
        state = {
            "repository_id": "x",
            "config": _config(llm=llm, max_retries=2),
            "nodes_to_retry": [_node()],
            "file_results": [
                {"file_path": "a.py", "updated_content": "def foo():\n    return 42\n",
                 "nodes_processed": 0, "nodes_skipped": 0, "errors": [],
                 "original_content": "def foo():\n    return 42\n", "patches": [],
                 "diff": "", "applied_via": "diff"},
            ],
            "all_patches": [],
        }
        result = await n.handle_retries_node(state)
        assert result["all_patches"] == []           # nothing applied
        assert result["nodes_to_retry"] == []        # cleared either way
        assert len(llm.calls) == 2                    # exhausted retries

    @pytest.mark.asyncio
    async def test_embedding_relevance_rejects_then_accepts(self):
        """With embedding_checker: irrelevant first, relevant second."""
        n = _comment_nodes()
        llm = FakeLLM(["A comment about authentication.", "A comment about the answer."])

        # Mutable relevance: fail first call, pass second
        class FlipChecker:
            def __init__(self):
                self.n = 0
            def is_relevant(self, comment, reference, threshold=0.5):
                self.n += 1
                return (self.n >= 2), 0.4 if self.n < 2 else 0.9

        state = {
            "repository_id": "x",
            "config": _config(llm=llm, embedding_checker=FlipChecker()),
            "nodes_to_retry": [_node()],
            "file_results": [
                {"file_path": "a.py", "updated_content": "def foo():\n    return 42\n",
                 "nodes_processed": 0, "nodes_skipped": 0, "errors": [],
                 "original_content": "def foo():\n    return 42\n", "patches": [],
                 "diff": "", "applied_via": "diff"},
            ],
            "all_patches": [],
        }
        result = await n.handle_retries_node(state)
        assert len(result["all_patches"]) == 1
        assert len(llm.calls) == 2

    @pytest.mark.asyncio
    async def test_fatal_api_error_aborts(self):
        """A 400/BadRequest from the LLM aborts with an error state."""
        n = _comment_nodes()

        class BoomLLM:
            async def ainvoke(self, messages, **kwargs):
                raise Exception("400 Provider returned error: bad request")

        state = {
            "repository_id": "x",
            "config": _config(llm=BoomLLM()),  # type: ignore[arg-type]
            "nodes_to_retry": [_node()],
            "file_results": [],
            "all_patches": [],
        }
        result = await n.handle_retries_node(state)
        assert "error" in result
        assert result["current_step"] == "update_memories"

    @pytest.mark.asyncio
    async def test_inline_style_appends_to_declaration_line(self):
        """Inline style -> insert_at_line resolved to the declaration line."""
        n = _comment_nodes()
        llm = FakeLLM(["Returns the answer."])
        state = {
            "repository_id": "x",
            "config": _config(llm=llm, comment_style=CommentStyle.INLINE),
            "nodes_to_retry": [_node(language="python")],
            "file_results": [
                {"file_path": "a.py", "updated_content": "def foo():\n    return 42\n",
                 "nodes_processed": 0, "nodes_skipped": 0, "errors": [],
                 "original_content": "def foo():\n    return 42\n", "patches": [],
                 "diff": "", "applied_via": "diff"},
            ],
            "all_patches": [],
        }
        result = await n.handle_retries_node(state)
        assert len(result["all_patches"]) == 1
        assert result["all_patches"][0]["comment_style"] == "inline"

    @pytest.mark.asyncio
    async def test_creates_new_file_result_when_file_not_in_state(self):
        """If the retried file wasn't in file_results, a new FileResult is created."""
        n = _comment_nodes()
        llm = FakeLLM(["Returns the answer to everything."])
        state = {
            "repository_id": "x",
            "config": _config(llm=llm),
            "nodes_to_retry": [_node(file_path="newfile.py")],
            "file_results": [],   # newfile.py absent
            "all_patches": [],
        }
        result = await n.handle_retries_node(state)
        # A new file_result entry for newfile.py is created
        new_entries = [fr for fr in result["file_results"] if fr["file_path"] == "newfile.py"]
        assert len(new_entries) == 1
        assert new_entries[0]["applied_via"] == "retry"

    @pytest.mark.asyncio
    async def test_comment_markers_stripped_before_pass(self):
        """LLM returns text wrapped in markers -> stripped then accepted."""
        n = _comment_nodes()
        llm = FakeLLM(['"""Returns the answer."""'])
        state = {
            "repository_id": "x",
            "config": _config(llm=llm),
            "nodes_to_retry": [_node()],
            "file_results": [
                {"file_path": "a.py", "updated_content": "def foo():\n    return 42\n",
                 "nodes_processed": 0, "nodes_skipped": 0, "errors": [],
                 "original_content": "def foo():\n    return 42\n", "patches": [],
                 "diff": "", "applied_via": "diff"},
            ],
            "all_patches": [],
        }
        result = await n.handle_retries_node(state)
        assert len(result["all_patches"]) == 1   # stripped -> accepted
