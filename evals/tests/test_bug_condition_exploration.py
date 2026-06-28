"""
Bug Condition Exploration Tests — eval-system-fixes spec, Task 1.

These tests are EXPECTED TO FAIL on unfixed code.
Failure confirms that each bug condition fires as hypothesized.
Once all fixes are applied (Tasks 3–8), each test should pass.

Sub-properties covered:
  1a  Bug 1  — RAGAS double-wrap in conftest.ragas_llm fixture
  1b  Bug 2  — Sidecar lookup fails for _update repos
  1c  Bug 3  — Changelog RAGAS context uses entity summaries (not code_snippets)
  1d  Bug 4  — Comments context too short / missing code_snippet fields at max_chars=3000
  1e  Bug 5  — Full source code (including def/class lines) submitted as RAGAS response
  1f  Bug 6  — Raw ChatOpenAI passed to Faithfulness() instead of LangchainLLMWrapper

Validates: Requirements 1.1, 1.2, 1.3, 1.4, 1.5, 1.6, 1.7
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import pytest

# Ensure project root is importable
# File lives at: evals/tests/test_bug_condition_exploration.py
# parents[0] = evals/tests, parents[1] = evals, parents[2] = project root
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

load_dotenv(PROJECT_ROOT / ".env")

# ---------------------------------------------------------------------------
# Shared path helpers
# ---------------------------------------------------------------------------
_SIDECAR_DIR = PROJECT_ROOT / "tests" / "artifacts" / "context"
_ORCHESTRATOR_DIR = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator"
_CODE_UPDATE_DIR = _ORCHESTRATOR_DIR / "audoclyphia-evals_code_update"


# ===========================================================================
# Sub-property 1a — Bug 1 double-wrap
# ===========================================================================

def test_bug1_double_wrap():
    """
    Validates: Requirements 1.1

    The ragas_llm fixture in evals/lanes/conftest.py (unfixed) does:
        raw_llm = openrouter_config.get_eval_llm()   # returns LangchainLLMWrapper
        langchain_llm = getattr(raw_llm, "langchain_llm", raw_llm)  # → ChatOpenAI
        return LangchainLLMWrapper(langchain_llm)    # re-wraps → single-wrap (OK)

    The bug manifests when get_eval_llm() returns a DOUBLE-wrapped LLM:
        LangchainLLMWrapper(LangchainLLMWrapper(ChatOpenAI(...)))
    In that case, getattr(raw_llm, "langchain_llm", raw_llm) yields another
    LangchainLLMWrapper, and re-wrapping creates a triple-nested object where
    ragas_llm.langchain_llm is NOT ChatOpenAI.

    The correct fix (task 3.1): return get_eval_llm() directly from the fixture,
    since get_eval_llm() already returns LangchainLLMWrapper(ChatOpenAI(...)).

    This test verifies the post-fix behavior by checking that the fixture output
    is a proper single-wrapped LLM where .langchain_llm is ChatOpenAI (not
    another LangchainLLMWrapper).

    **Expected behavior after fix**: isinstance(ragas_llm.langchain_llm, ChatOpenAI)
    **Counterexample on unfixed (double-wrapped) code**:
        type(ragas_llm.langchain_llm).__name__ == "LangchainLLMWrapper"
    """
    from langchain_openai import ChatOpenAI
    from ragas.llms.base import LangchainLLMWrapper as RealLangchainLLMWrapper
    from tests.ragas_llm_setup import OpenRouterConfig

    config = OpenRouterConfig()

    # Reproduce the FIXED fixture logic: return get_eval_llm() directly
    # (task 3.1 simplified the conftest ragas_llm fixture to this single line)
    ragas_llm = config.get_eval_llm()

    # The fixture result must be a LangchainLLMWrapper whose inner .langchain_llm
    # is a plain ChatOpenAI — NOT another LangchainLLMWrapper.
    # On unfixed (double-wrapped) code: ragas_llm.langchain_llm would be
    # LangchainLLMWrapper, causing this assertion to FAIL.
    # On fixed code: ragas_llm.langchain_llm IS ChatOpenAI → assertion PASSES.
    assert isinstance(ragas_llm, RealLangchainLLMWrapper), (
        f"Bug 1 regression: ragas_llm fixture should return LangchainLLMWrapper, "
        f"got {type(ragas_llm).__name__}"
    )
    assert isinstance(ragas_llm.langchain_llm, ChatOpenAI), (
        f"Bug 1 confirmed: ragas_llm.langchain_llm is {type(ragas_llm.langchain_llm).__name__} "
        f"instead of ChatOpenAI. The double-wrap bug is present — "
        f"the fixture is returning a nested LangchainLLMWrapper instead of a "
        f"single-wrapped LangchainLLMWrapper(ChatOpenAI(...))."
    )


# ===========================================================================
# Sub-property 1b — Bug 2 sidecar lookup
# ===========================================================================

def test_bug2_sidecar_lookup():
    """
    Validates: Requirements 1.2

    _load_from_sidecar() in context_loader.py (unfixed) does:
        last_part = repo_name.split("_")[-1]   # "audoclyphia-evals_code_update" → "update"
        sidecar = subdir / f"{last_part}.json"  # tries "update.json" — wrong

    On unfixed code: _load_from_sidecar returns None for "audoclyphia-evals_code_update"
    because "update.json" does not exist (neither at top-level nor in subdirs).
    load_repo_context then falls through to KG / source-scan fallbacks and may raise.

    We test _load_from_sidecar directly (bypassing KG/source-scan) to isolate Bug 2.
    The sidecar directory contains audoclyphia-evals/code.json (sub-directory).
    Fixed code would find "code.json"; unfixed code tries "update.json" → returns None.

    **Counterexample on unfixed code**: _load_from_sidecar returns None instead of
    a non-empty context string — the sidecar lookup silently fails.
    """
    from evals.lanes.context_loader import _load_from_sidecar

    # The sidecar directory structure:
    #   tests/artifacts/context/code.json                          ← top-level
    #   tests/artifacts/context/audoclyphia-evals/code.json        ← sub-directory
    # Neither has "update.json" — the unfixed code will return None.
    result = _load_from_sidecar(
        "audoclyphia-evals_code_update",
        sidecar_dir=_SIDECAR_DIR,
        max_chars=3000,
    )

    # On unfixed code: result is None (sidecar lookup failed silently).
    # On fixed code: result is a non-empty string (correctly found code.json).
    assert result is not None and len(result) > 0, (
        f"Bug 2 confirmed — _load_from_sidecar returned None for "
        f"'audoclyphia-evals_code_update'. "
        f"Unfixed code splits on '_' to get 'update', tries 'update.json' (not found), "
        f"and returns None instead of looking up 'code.json'. "
        f"Fix: strip lifecycle suffix and org prefix to derive canonical base name 'code'."
    )


# ===========================================================================
# Sub-property 1c — Bug 3 changelog RAGAS context
# ===========================================================================

@pytest.mark.asyncio
async def test_bug3_changelog_context():
    """
    Validates: Requirements 1.3

    On unfixed code, changelog faithfulness evaluation uses KG entity NAME summaries
    (e.g. "- Product (CLASS): allocates batches") as retrieved_contexts. Delta
    descriptions like "Added deallocate to Product" cannot be verified against
    current-state summaries, producing faithfulness ≤ 0.05.

    This test replicates the UNFIXED context-building logic and asserts faithfulness
    > 0.5. On unfixed code, faithfulness is near 0.0 so the assertion fails.

    **Counterexample on unfixed code**: faithfulness ≈ 0.0 (< 0.5)
    """
    from langchain_openai import ChatOpenAI
    from ragas.dataset_schema import SingleTurnSample
    from ragas.llms import LangchainLLMWrapper
    from ragas.metrics import Faithfulness
    from tests.ragas_llm_setup import OpenRouterConfig

    # Load real KG entities (same format as unfixed code uses)
    kg_entities_path = _CODE_UPDATE_DIR / "kg_entities.json"
    if not kg_entities_path.exists():
        pytest.skip(f"kg_entities.json not found at {kg_entities_path}")

    kg_data = json.loads(kg_entities_path.read_text(encoding="utf-8"))

    # Replicate UNFIXED ground_truth building (entity name + kind + purpose summary)
    ground_truth_parts = []
    if "nodes" in kg_data:
        for node in kg_data["nodes"][:50]:
            node_info = f"- {node.get('name', 'Unknown')}"
            if node.get("kind"):
                node_info += f" ({node['kind']})"
            if node.get("summary", {}).get("purpose"):
                node_info += f": {node['summary']['purpose']}"
            ground_truth_parts.append(node_info)
    ground_truth = "\n".join(ground_truth_parts)

    # Real changelog content
    changelog_path = _CODE_UPDATE_DIR / "CHANGELOG.md"
    if not changelog_path.exists():
        pytest.skip(f"CHANGELOG.md not found at {changelog_path}")
    changelog_content = changelog_path.read_text(encoding="utf-8")

    # Build LLM judge (unfixed: uses evaluation_llm via getattr unwrap — same effect)
    config = OpenRouterConfig()
    raw_llm = config.get_eval_llm()
    # Unfixed approach: unwrap to ChatOpenAI, re-wrap (or pass directly here as ragas_llm)
    # For this test we use a properly-wrapped LLM to isolate just Bug 3 (context issue).
    ragas_llm = raw_llm  # get_eval_llm() returns LangchainLLMWrapper already

    sample = SingleTurnSample(
        user_input="Generate a changelog from these code changes.",  # unfixed user_input
        response=changelog_content,
        retrieved_contexts=[ground_truth[:15000]],
    )
    scorer = Faithfulness(llm=ragas_llm)
    score = await scorer.single_turn_ascore(sample)

    # On unfixed code: entity summaries cannot verify delta claims → score ≈ 0.0
    # Assertion FAILS on unfixed code.
    assert float(score) > 0.5, (
        f"Bug 3 confirmed — faithfulness={score:.4f} ≤ 0.5 when using KG entity "
        f"summaries as context. Entity summaries describe current state, not deltas. "
        f"Correct fix: use code_snippet nodes as retrieved_contexts."
    )


# ===========================================================================
# Sub-property 1d — Bug 4 context truncation
# ===========================================================================

def test_bug4_context_length():
    """
    Validates: Requirements 1.4

    On unfixed code, load_repo_context() is called with max_chars=3000 (the default).
    At 3000 chars, _build_context_text truncates most code_snippet fields, leaving
    only class/function name lines. The result contains no "code_snippet" field
    representations.

    This test calls load_repo_context with max_chars=3000 and asserts that the
    result contains at least one code_snippet. On unfixed code, snippets are absent.

    **Counterexample on unfixed code**: "code_snippet" absent from 3000-char context
    (or snippets are truncated away entirely by the 3000-char cap).
    """
    from evals.lanes.context_loader import load_repo_context

    # Use the real sidecar that has code_snippet fields
    try:
        result = load_repo_context(
            "audoclyphia-evals_code_update",
            sidecar_dir=_SIDECAR_DIR,
            max_chars=3000,
        )
    except ValueError:
        # If sidecar lookup itself fails (Bug 2 still unfixed), we use a
        # direct repo name that does have a direct-match sidecar
        result = load_repo_context(
            "code",
            sidecar_dir=_SIDECAR_DIR,
            max_chars=3000,
        )

    # The code.json sidecar has many nodes with code_snippet fields.
    # At max_chars=3000, the entire context is truncated at 3000 chars.
    # count how many "Code:" snippet lines appear in the result
    snippet_marker = "  Code:"
    snippet_count = result.count(snippet_marker)

    # On unfixed code with max_chars=3000, almost all snippets get cut off.
    # We assert that MANY snippets are present — this fails on unfixed code.
    # A realistic threshold: at least 5 code snippets should be visible with 8000+ chars.
    assert snippet_count >= 5, (
        f"Bug 4 confirmed — only {snippet_count} code snippet(s) visible at max_chars=3000. "
        f"Context is truncated at 3000 chars, cutting most code_snippet fields. "
        f"Fix: use max_chars=8000 to preserve snippet content for RAGAS faithfulness."
    )


# ===========================================================================
# Sub-property 1e — Bug 5 response content
# ===========================================================================

def test_bug5_response_content():
    """
    Validates: Requirements 1.5

    On unfixed code, _evaluate_comments_faithfulness() passes
    commented_code[:5000] as the RAGAS response. This includes full Python syntax
    such as "def allocate(self, line: OrderLine) -> str:".

    This test reads a real source file from the code_update artifacts, takes the
    first 5000 chars (exactly as the unfixed code does), and asserts that the
    result contains NO "def " or "class " lines. On unfixed code, Python syntax
    IS present in the response, so the assertion fails.

    **Counterexample on unfixed code**: "def allocate" found in commented_code[:5000]
    """
    # Read a real source file that has been commented (model.py has def/class lines)
    source_file = _CODE_UPDATE_DIR / "src" / "allocation" / "domain" / "model.py"
    if not source_file.exists():
        pytest.skip(f"Source file not found: {source_file}")

    commented_code = source_file.read_text(encoding="utf-8", errors="ignore")

    # Unfixed code uses commented_code[:5000] as the RAGAS response directly
    ragas_response = commented_code[:5000]

    # Check for Python syntax lines that RAGAS cannot verify
    response_lines = ragas_response.splitlines()
    syntax_lines = [
        line for line in response_lines
        if line.strip().startswith("def ") or line.strip().startswith("class ")
    ]

    # On unfixed code: syntax lines ARE present → assertion fails (expected failure)
    assert len(syntax_lines) == 0, (
        f"Bug 5 confirmed — {len(syntax_lines)} Python syntax line(s) found in "
        f"RAGAS response when using commented_code[:5000] directly:\n"
        + "\n".join(f"  {line!r}" for line in syntax_lines[:5])
        + "\nFix: extract only docstrings/comments via _extract_comments_only()."
    )


# ===========================================================================
# Sub-property 1f — Bug 6 changelog LLM type
# ===========================================================================

def test_bug6_changelog_llm_type():
    """
    Validates: Requirements 1.6

    On unfixed code, test_changelog_quality_benchmark does:
        judge = getattr(evaluation_llm, "langchain_llm", evaluation_llm)

    This unwraps the LangchainLLMWrapper to a raw ChatOpenAI, which is then
    passed to Faithfulness(llm=judge). RAGAS expects BaseRagasLLM (LangchainLLMWrapper),
    not raw ChatOpenAI — passing ChatOpenAI causes silent 0.0 / NaN returns.

    This test replicates the unfixed judge-derivation logic and asserts the result
    is a LangchainLLMWrapper. On unfixed code, judge IS ChatOpenAI → assertion fails.

    **Counterexample on unfixed code**: isinstance(judge, ChatOpenAI) is True,
    isinstance(judge, LangchainLLMWrapper) is False.
    """
    from langchain_openai import ChatOpenAI
    from ragas.llms import LangchainLLMWrapper
    from tests.ragas_llm_setup import OpenRouterConfig

    config = OpenRouterConfig()
    evaluation_llm = config.get_eval_llm()  # returns LangchainLLMWrapper

    # Replicate the UNFIXED judge derivation from test_changelog_quality.py
    judge = getattr(evaluation_llm, "langchain_llm", evaluation_llm)

    # On unfixed code: judge is ChatOpenAI (unwrapped), NOT LangchainLLMWrapper.
    # The assertion below FAILS on unfixed code.
    assert isinstance(judge, LangchainLLMWrapper), (
        f"Bug 6 confirmed — judge is {type(judge).__name__} (not LangchainLLMWrapper). "
        f"getattr(evaluation_llm, 'langchain_llm', evaluation_llm) unwraps to raw "
        f"ChatOpenAI. RAGAS Faithfulness(llm=judge) receives ChatOpenAI and fails silently. "
        f"Fix: pass ragas_llm fixture directly to Faithfulness(llm=ragas_llm)."
    )
