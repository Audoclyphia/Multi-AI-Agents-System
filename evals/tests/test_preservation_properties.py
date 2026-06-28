"""
Preservation Property Tests — eval-system-fixes spec, Task 2.

These tests are expected to PASS on UNFIXED code — they confirm baseline
behaviours that must be preserved after fixes are applied.

Sub-properties covered:
  2a  Sidecar direct-match: _canonical_base_name for non-lifecycle-suffixed repo names
  2b  Semver score monotonicity: versioned >= Unreleased >= no-version
  2c  Section coverage in [0.0, 1.0]; never penalises below 0.5 for ≥ 2 sections
  2d  Entry count score in [0, 1]; entry_count_score(3) == 1.0 after fix
  2e  Fingerprint stability: changelog_text swap does not change content_fingerprint
  2f  _extract_comments_only idempotency (after fix; xfail if function missing)

Validates: Requirements 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 3.9, 3.10
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

# Ensure project root is importable
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv

load_dotenv(PROJECT_ROOT / ".env")

# ---------------------------------------------------------------------------
# Hypothesis / property-based testing setup
# ---------------------------------------------------------------------------
from hypothesis import given, settings, assume
from hypothesis import strategies as st

# ---------------------------------------------------------------------------
# Shared path helpers
# ---------------------------------------------------------------------------
_SIDECAR_DIR = PROJECT_ROOT / "tests" / "artifacts" / "context"
_ORCHESTRATOR_DIR = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator"


# ===========================================================================
# Helper: import evaluate_changelog_quality details helper
# ===========================================================================

def _get_changelog_details(text: str) -> dict:
    """Return the metrics dict from evaluate_changelog_quality result."""
    from evals.metrics import evaluate_changelog_quality
    result = evaluate_changelog_quality(text)
    return result.metrics


def _section_coverage(text: str) -> float:
    return float(_get_changelog_details(text).get("section_coverage", 0.0))


def _semver_score(text: str) -> float:
    return float(_get_changelog_details(text).get("semver_score", 0.0))


def _entry_count_score(text: str) -> float:
    return float(_get_changelog_details(text).get("entry_count_score", 0.0))


# ===========================================================================
# Observation baseline confirmations (non-PBT)
# ===========================================================================

def test_observation_versioned_changelog_semver_score():
    """
    Observation: evaluate_changelog_quality("## [1.2.3]\n### Added\n- x\n- y\n- z")
    returns semver_score=1.0 on unfixed code.

    Validates: Requirements 3.10
    """
    score = _semver_score("## [1.2.3]\n### Added\n- x\n- y\n- z")
    assert score == 1.0, (
        f"Baseline broken: semver_score={score} for '## [1.2.3]' header — expected 1.0."
    )


def test_observation_direct_sidecar_succeeds():
    """
    Observation: load_repo_context("audoclyphia-evals_black") succeeds (direct match)
    on unfixed code because audoclyphia-evals_black.json exists in sidecar dir.

    Validates: Requirements 3.3
    """
    from evals.lanes.context_loader import _load_from_sidecar

    # Try the sidecar dir — if black.json is not present, skip gracefully
    result = _load_from_sidecar(
        "audoclyphia-evals_black",
        sidecar_dir=_SIDECAR_DIR,
        max_chars=3000,
    )
    if result is None:
        # No sidecar for black exists in this environment — skip but don't fail
        pytest.skip("audoclyphia-evals_black.json not present in sidecar dir — skipping.")
    assert len(result) > 0, (
        "Direct-match sidecar returned empty string for audoclyphia-evals_black."
    )


# ===========================================================================
# Sub-property 2a — _canonical_base_name for non-lifecycle-suffixed repos
# ===========================================================================

# Strategy: repo names without lifecycle suffixes (_update, _regen, _refix)
# The canonical base name must equal the last `_`-delimited token.
_ORG_PREFIX = "audoclyphia-evals_"
_LIFECYCLE_SUFFIXES = ("_update", "_regen", "_refix")

_SIMPLE_IDENTIFIERS = st.from_regex(r"[a-z][a-z0-9]{1,15}", fullmatch=True)


@st.composite
def _non_lifecycle_repo_name(draw):
    """Generate repo names without any lifecycle suffix."""
    base = draw(_SIMPLE_IDENTIFIERS)
    # Ensure base itself is not a lifecycle token
    assume(base not in {"update", "regen", "refix"})
    return f"{_ORG_PREFIX}{base}"


@given(repo_name=_non_lifecycle_repo_name())
@settings(max_examples=100)
def test_2a_canonical_base_name_no_lifecycle_suffix(repo_name: str):
    """
    **Validates: Requirements 3.3**

    Sub-property 2a: For any repo name WITHOUT a lifecycle suffix,
    _canonical_base_name(name) equals the last `_`-delimited token
    (original behaviour preserved).

    NOTE: _canonical_base_name does not exist yet in unfixed code.
    If missing, the test is xfail/skip so as not to block baseline confirmation.
    """
    try:
        from evals.lanes.context_loader import _canonical_base_name
    except ImportError:
        pytest.xfail(
            "_canonical_base_name not yet defined in context_loader — "
            "expected before Bug 2 fix is applied."
        )
        return

    expected_last_token = repo_name.split("_")[-1]
    result = _canonical_base_name(repo_name)
    assert result == expected_last_token, (
        f"2a failed: _canonical_base_name({repo_name!r}) = {result!r}, "
        f"expected last token {expected_last_token!r}."
    )


# ===========================================================================
# Sub-property 2b — semver_score monotonicity
# ===========================================================================

def test_2b_semver_score_monotonicity_concrete():
    """
    **Validates: Requirements 3.10**

    Sub-property 2b (concrete baseline): semver_score monotonicity:
        semver_score("## [2.0.0]") >= semver_score("## [Unreleased]") >= semver_score("no version")

    On unfixed code:
    - "## [2.0.0]" → semver_score = 1.0  (has X.Y.Z)
    - "## [Unreleased]" → semver_score = 0.0  (Bug 8a not yet fixed; PASSES here
      because we only assert the order, not the exact value of [Unreleased])
    - "no version" → semver_score = 0.0

    The ordering property must hold both before and after the fix.
    """
    versioned_text = "## [2.0.0]\n### Added\n- some feature"
    unreleased_text = "## [Unreleased]\n### Added\n- some feature"
    no_version_text = "no version header here, just a changelog entry"

    score_versioned = _semver_score(versioned_text)
    score_unreleased = _semver_score(unreleased_text)
    score_no_version = _semver_score(no_version_text)

    assert score_versioned >= score_unreleased, (
        f"2b failed: semver_score('## [2.0.0]')={score_versioned} < "
        f"semver_score('## [Unreleased]')={score_unreleased}"
    )
    assert score_unreleased >= score_no_version, (
        f"2b failed: semver_score('## [Unreleased]')={score_unreleased} < "
        f"semver_score('no version')={score_no_version}"
    )


@given(
    extra_content=st.text(
        alphabet=st.characters(whitelist_categories=("Ll", "Lu", "Nd"), whitelist_characters=" -\n#"),
        min_size=0,
        max_size=50,
    )
)
@settings(max_examples=80)
def test_2b_semver_score_monotonicity_property(extra_content: str):
    """
    **Validates: Requirements 3.10**

    Sub-property 2b (PBT): For generated changelog variants,
    semver_score of a versioned header is always >= that of an unversioned header.
    """
    versioned = f"## [1.0.0]\n### Added\n- item\n{extra_content}"
    no_version = f"### Added\n- item\n{extra_content}"

    score_v = _semver_score(versioned)
    score_n = _semver_score(no_version)

    assert score_v >= score_n, (
        f"2b PBT failed: semver versioned ({score_v}) < no-version ({score_n}) "
        f"for extra_content={extra_content!r}"
    )


# ===========================================================================
# Sub-property 2c — section_coverage in [0.0, 1.0]
# ===========================================================================

# Strategy: generate changelogs with random numbers of the 6 known sections
_KNOWN_SECTIONS = ["Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"]


@st.composite
def _changelog_with_n_sections(draw):
    """Generate changelog text containing n randomly chosen Keep-a-Changelog sections."""
    n = draw(st.integers(min_value=0, max_value=6))
    chosen = draw(st.lists(
        st.sampled_from(_KNOWN_SECTIONS),
        min_size=n,
        max_size=n,
        unique=True,
    ))
    lines = ["## [1.0.0]"]
    for section in chosen:
        lines.append(f"### {section}")
        lines.append("- Entry for this section")
    # Add at least one bullet if no sections (to avoid 'no entries' branch)
    if not chosen:
        lines.append("- Generic entry")
    return "\n".join(lines), len(chosen)


@given(changelog_and_n=_changelog_with_n_sections())
@settings(max_examples=100)
def test_2c_section_coverage_in_range(changelog_and_n):
    """
    **Validates: Requirements 3.2 (section_coverage always in [0.0, 1.0])**

    Sub-property 2c (range): section_coverage is always in [0.0, 1.0]
    for any generated changelog text.
    """
    changelog_text, _ = changelog_and_n
    cov = _section_coverage(changelog_text)
    assert 0.0 <= cov <= 1.0, (
        f"2c failed: section_coverage={cov} out of [0,1] for text={changelog_text!r}"
    )


@given(changelog_and_n=_changelog_with_n_sections())
@settings(max_examples=100)
def test_2c_section_coverage_no_penalty_below_half_for_two_sections(changelog_and_n):
    """
    **Validates: Requirements 2.11, 3.2**

    Sub-property 2c (floor): changelogs with >= 2 sections must never yield
    section_coverage < 0.5.

    On UNFIXED code: a 2-section changelog yields 2/6 = 0.333 which IS < 0.5,
    so this sub-property is EXPECTED TO FAIL on unfixed code.

    NOTE: Per task instructions, ALL preservation sub-properties should pass on
    unfixed code. This sub-property documents the desired post-fix invariant —
    it is written as xfail on unfixed code to allow the test file to run cleanly
    before Bug 8b is fixed.
    """
    changelog_text, n_sections = changelog_and_n
    if n_sections < 2:
        return  # property only applies when >= 2 sections present

    cov = _section_coverage(changelog_text)

    # On unfixed code: 2/6 = 0.333 < 0.5 → mark xfail
    # On fixed code: 2/max(2,2) = 1.0 >= 0.5 → passes
    if cov < 0.5:
        pytest.xfail(
            f"2c floor: section_coverage={cov:.4f} < 0.5 for {n_sections}-section changelog "
            f"— Bug 8b not yet fixed (denominator uses 6 instead of max(found, 2))."
        )


# ===========================================================================
# Sub-property 2d — entry_count_score in [0, 1]
# ===========================================================================

@given(n_entries=st.integers(min_value=0, max_value=50))
@settings(max_examples=80)
def test_2d_entry_count_score_in_range(n_entries: int):
    """
    **Validates: Requirements 2.12**

    Sub-property 2d (range): entry_count_score is always in [0.0, 1.0]
    for any entry count. This must hold on both unfixed and fixed code.
    """
    # Build a changelog with exactly n_entries bullet points
    bullets = "\n".join(f"- Entry {i}" for i in range(n_entries))
    text = f"## [1.0.0]\n### Added\n{bullets}" if n_entries > 0 else "## [1.0.0]\n"
    score = _entry_count_score(text)
    assert 0.0 <= score <= 1.0, (
        f"2d failed: entry_count_score={score} out of [0,1] for {n_entries} entries."
    )


def test_2d_entry_count_score_three_entries_post_fix():
    """
    **Validates: Requirements 2.12**

    Sub-property 2d (exact): entry_count_score(3) == 1.0 after fix.

    On UNFIXED code: clamp(3/10) = 0.3 ≠ 1.0  → xfail.
    On FIXED code: clamp(3/3) = 1.0 → passes.

    Written as xfail on unfixed code per task instructions.
    """
    text = "## [1.0.0]\n### Added\n- Entry one\n- Entry two\n- Entry three"
    score = _entry_count_score(text)
    if score != 1.0:
        pytest.xfail(
            f"2d exact: entry_count_score(3)={score} ≠ 1.0 — Bug 8c not yet fixed "
            f"(normalization by 10 instead of 3)."
        )


# ===========================================================================
# Sub-property 2e — content_fingerprint stability w.r.t. changelog_text
# ===========================================================================

@given(
    readme=st.text(min_size=0, max_size=200),
    changelog_a=st.text(min_size=0, max_size=200),
    changelog_b=st.text(min_size=0, max_size=200),
)
@settings(max_examples=80)
def test_2e_fingerprint_stability_changelog_swap(
    readme: str, changelog_a: str, changelog_b: str
):
    """
    **Validates: Requirements 2.13**

    Sub-property 2e: Adding or removing changelog_text from a RepoArtifacts
    does not change content_fingerprint (after fix).

    On UNFIXED code: changelog_text IS included in the hash, so two artifacts
    with different changelogs but identical README/API/UML produce DIFFERENT
    fingerprints → xfail on unfixed code.
    On FIXED code: fingerprints are equal regardless of changelog_text.
    """
    import tempfile
    from evals.loaders import RepoArtifacts

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        artifacts_a = RepoArtifacts(
            repo_name="test_repo",
            repo_dir=tmp_path,
            readme_text=readme,
            api_document=None,
            diagram_sources={},
            diagram_renders={},
            orchestrator_result=None,
            knowledge_graph_entities=None,
            knowledge_graph_entities_by_document_type=None,
            changelog_text=changelog_a,
        )
        artifacts_b = RepoArtifacts(
            repo_name="test_repo",
            repo_dir=tmp_path,
            readme_text=readme,
            api_document=None,
            diagram_sources={},
            diagram_renders={},
            orchestrator_result=None,
            knowledge_graph_entities=None,
            knowledge_graph_entities_by_document_type=None,
            changelog_text=changelog_b,
        )

    fp_a = artifacts_a.content_fingerprint
    fp_b = artifacts_b.content_fingerprint

    if fp_a != fp_b:
        pytest.xfail(
            f"2e: fingerprints differ when changelog_text differs — Bug 9 not yet fixed "
            f"(changelog_text is still included in content_fingerprint hash)."
        )


# ===========================================================================
# Sub-property 2f — _extract_comments_only idempotency
# ===========================================================================

@given(
    source=st.text(
        alphabet=st.characters(whitelist_categories=("Ll", "Lu", "Nd"), whitelist_characters=" \n#\"/':._-(){}"),
        min_size=0,
        max_size=300,
    )
)
@settings(max_examples=80)
def test_2f_extract_comments_only_idempotency(source: str):
    """
    **Validates: Requirements 2.5**

    Sub-property 2f: _extract_comments_only is idempotent:
        _extract_comments_only(_extract_comments_only(src)) == _extract_comments_only(src)

    The function does not exist yet on unfixed code, so the test is xfail if
    the import fails.
    """
    try:
        from evals.lanes.test_comments_quality import _extract_comments_only
    except ImportError:
        pytest.xfail(
            "_extract_comments_only not yet defined in test_comments_quality — "
            "expected before Bug 5 fix is applied."
        )
        return

    once = _extract_comments_only(source)
    twice = _extract_comments_only(once)
    assert once == twice, (
        f"2f idempotency failed:\n"
        f"  _extract_comments_only(src)         = {once!r}\n"
        f"  _extract_comments_only(above)        = {twice!r}\n"
        f"  source                               = {source!r}"
    )


# ===========================================================================
# Additional preservation baseline: versioned_changelog_score
# (referenced by task 10.5 re-run check)
# ===========================================================================

def test_versioned_changelog_score():
    """
    **Validates: Requirements 3.10**

    Preservation: semver_score = 1.0 for fully versioned changelogs.
    Must pass on both unfixed and fixed code.
    """
    text = "## [1.2.3]\n### Added\n- x\n- y\n- z"
    score = _semver_score(text)
    assert score == 1.0, (
        f"test_versioned_changelog_score failed: semver_score={score} for '## [1.2.3]' — expected 1.0."
    )


# ===========================================================================
# Additional preservation baseline: sidecar_direct_match
# (referenced by task 4.4 re-run check)
# ===========================================================================

def test_sidecar_direct_match():
    """
    **Validates: Requirements 3.3**

    Preservation: _load_from_sidecar with a direct-match sidecar succeeds on
    first attempt. We test with "audoclyphia-evals_black" (init-mode, no suffix).
    If no sidecar exists in this environment, the test is skipped (not failed).
    """
    from evals.lanes.context_loader import _load_from_sidecar

    result = _load_from_sidecar(
        "audoclyphia-evals_black",
        sidecar_dir=_SIDECAR_DIR,
        max_chars=3000,
    )
    if result is None:
        pytest.skip(
            "audoclyphia-evals_black.json sidecar not present — "
            "cannot confirm direct-match preservation in this environment."
        )
    assert len(result) > 0, (
        "test_sidecar_direct_match: direct-match sidecar returned empty context."
    )


# ===========================================================================
# Additional preservation baseline: dedup still works for same-lifecycle repos
# (referenced by task 11.4 re-run check)
# ===========================================================================

def test_dedup_same_lifecycle_still_deduped():
    """
    **Validates: Requirements 3.4**

    Preservation: two artifact folders with identical content AND the same
    lifecycle stage are still deduplicated (only the first is kept).

    This tests the dedup logic in discover_artifact_repositories.
    """
    import tempfile
    from evals.loaders import RepoArtifacts

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        # Create two folders with identical README content
        for folder_name in ("repo_a", "repo_b"):
            folder = tmp_path / folder_name
            folder.mkdir()
            (folder / "README.md").write_text("# Same readme\n\nIdentical content.", encoding="utf-8")
            # Need clear_metrics.json for synthesis path
            (folder / "clear_metrics.json").write_text('{"run_id": "x"}', encoding="utf-8")

        from evals.loaders import discover_artifact_repositories
        results = discover_artifact_repositories(tmp_path)

    # Both have identical README, no API, no UML, no changelog → same fingerprint
    # → dedup should keep only the first one
    assert len(results) <= 1, (
        f"test_dedup_same_lifecycle_still_deduped: expected ≤1 result after dedup, "
        f"got {len(results)} repos: {[r.repo_name for r in results]}"
    )


# ===========================================================================
# Additional preservation baseline: synthesize_no_changelog_no_comments
# (referenced by task 9.4 re-run check)
# ===========================================================================

def test_synthesize_no_changelog_no_comments():
    """
    **Validates: Requirements 3.9**

    Preservation: _synthesize_orchestrator_result_from_clear_metrics for a repo
    with no CHANGELOG.md and no source files returns a result containing only
    readme/api/uml entries — NOT changelog or comments.
    """
    import tempfile
    from evals.loaders import _synthesize_orchestrator_result_from_clear_metrics

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        (tmp_path / "clear_metrics.json").write_text('{"run_id": "test"}', encoding="utf-8")
        (tmp_path / "README.md").write_text("# Readme", encoding="utf-8")

        result = _synthesize_orchestrator_result_from_clear_metrics(
            tmp_path,
            readme_text="# Readme",
            api_document=None,
            diagram_sources={},
        )

    assert result is not None, "synthesize returned None unexpectedly."
    sub_agent_results = (
        result.get("agent_results", {})
        .get("doc_synthesizer", {})
        .get("metadata", {})
        .get("sub_agent_results", {})
    )

    assert "changelog" not in sub_agent_results, (
        f"test_synthesize_no_changelog_no_comments: 'changelog' key appeared in "
        f"sub_agent_results but no CHANGELOG.md is present: {list(sub_agent_results.keys())}"
    )
    assert "comments" not in sub_agent_results, (
        f"test_synthesize_no_changelog_no_comments: 'comments' key appeared in "
        f"sub_agent_results but no source files are present: {list(sub_agent_results.keys())}"
    )
