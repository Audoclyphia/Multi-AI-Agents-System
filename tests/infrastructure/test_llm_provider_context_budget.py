"""Unit tests for token-based context budget enforcement in provider.py."""

from unittest.mock import patch

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage

from app.infrastructure.llm.provider import (
    _enforce_context_budget,
    _estimate_tokens,
)


class TestEstimateTokens:
    def test_empty_string_returns_zero_or_one(self):
        # tiktoken encodes "" as []; fallback uses max(1, 0)
        assert _estimate_tokens("") in (0, 1)

    def test_multibyte_text_not_underestimated_vs_char_heuristic(self):
        """Arabic/Chinese should not be treated as ~len/4 tokens when tiktoken is available."""
        arabic = "مرحبا بالعالم" * 20
        try:
            import tiktoken

            enc = tiktoken.get_encoding("cl100k_base")
            expected = len(enc.encode(arabic))
        except ImportError:
            pytest.skip("tiktoken not installed")

        assert _estimate_tokens(arabic) == expected
        assert _estimate_tokens(arabic) > len(arabic) / 4

    def test_fallback_when_tiktoken_unavailable(self):
        text = "hello world"
        with patch.dict("sys.modules", {"tiktoken": None}):
            with patch(
                "builtins.__import__",
                side_effect=lambda name, *args, **kwargs: (_ for _ in ()).throw(
                    ImportError("no tiktoken")
                )
                if name == "tiktoken"
                else __import__(name, *args, **kwargs),
            ):
                assert _estimate_tokens(text) == max(1, int(len(text) / 3.5))


class TestEnforceContextBudget:
    def test_under_budget_unchanged(self):
        messages = [
            SystemMessage(content="sys"),
            HumanMessage(content="hi"),
        ]
        result = _enforce_context_budget(messages, max_tokens=10_000)
        assert result == messages

    def test_system_messages_never_dropped(self):
        system = SystemMessage(content="keep me")
        history = [HumanMessage(content="old"), HumanMessage(content="new")]
        messages = [system] + history

        budget = _estimate_tokens(system.content) + _estimate_tokens("new")
        result = _enforce_context_budget(messages, max_tokens=budget)

        assert result[0] is system
        assert len(result) == 2
        assert result[1].content == "new"

    def test_drops_oldest_history_first(self):
        messages = [
            HumanMessage(content="first"),
            HumanMessage(content="second"),
            HumanMessage(content="third"),
        ]
        two_msg_budget = _estimate_tokens("second") + _estimate_tokens("third")
        result = _enforce_context_budget(messages, max_tokens=two_msg_budget)

        assert len(result) == 2
        assert result[0].content == "second"
        assert result[1].content == "third"

    def test_mixed_roles_truncated_in_order(self):
        messages = [
            SystemMessage(content="sys"),
            HumanMessage(content="h1"),
            AIMessage(content="a1"),
            HumanMessage(content="h2"),
        ]
        budget = (
            _estimate_tokens("sys")
            + _estimate_tokens("a1")
            + _estimate_tokens("h2")
        )
        result = _enforce_context_budget(messages, max_tokens=budget)

        assert isinstance(result[0], SystemMessage)
        assert [m.content for m in result[1:]] == ["a1", "h2"]
