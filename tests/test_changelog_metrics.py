"""Tests for changelog metrics evaluation."""

from __future__ import annotations

import pytest

from evals.metrics import (
    evaluate_changelog_quality,
    _extract_changelog_entities,
)
from evals.kg_coverage import EntityRecord


def test_changelog_evaluation_unavailable_when_empty():
    """Test that evaluation returns unavailable when changelog is empty."""
    result = evaluate_changelog_quality(
        changelog_text="",
        commits=None,
    )
    
    assert result.available is False
    assert result.score == 0.0
    assert any("empty" in note.lower() for note in result.notes)


def test_changelog_section_structure():
    """Test Keep a Changelog section structure detection."""
    changelog = """
# Changelog

## [1.0.0] - 2024-01-01

### Added
- New feature A
- New feature B

### Changed
- Updated component X

### Fixed
- Bug fix for issue #123
"""
    
    result = evaluate_changelog_quality(
        changelog_text=changelog,
        commits=None,
    )
    
    assert result.available is True
    assert result.metrics["sections_found"] >= 3
    assert result.metrics["section_coverage"] > 0.0


def test_changelog_semantic_versioning():
    """Test semantic versioning detection."""
    # With semver
    changelog_with_semver = """
## [1.2.3] - 2024-01-01
### Added
- Feature
"""
    
    result_with = evaluate_changelog_quality(
        changelog_text=changelog_with_semver,
        commits=None,
    )
    
    assert result_with.metrics["has_semver"] == 1.0  # Changed from is True
    assert result_with.metrics["semver_score"] == 1.0
    
    # Without semver
    changelog_without_semver = """
## Latest Changes
### Added
- Feature
"""
    
    result_without = evaluate_changelog_quality(
        changelog_text=changelog_without_semver,
        commits=None,
    )
    
    assert result_without.metrics["has_semver"] == 0.0  # Changed from is False
    assert result_without.metrics["semver_score"] == 0.0
    assert any("no semantic version" in note.lower() for note in result_without.notes)


def test_changelog_entry_count():
    """Test changelog entry counting."""
    changelog = """
## Version 1.0.0

### Added
- Feature A
- Feature B
- Feature C

### Fixed
- Bug 1
- Bug 2
"""
    
    result = evaluate_changelog_quality(
        changelog_text=changelog,
        commits=None,
    )
    
    assert result.metrics["entry_count"] == 5
    assert result.metrics["entry_count_score"] > 0.0


def test_changelog_breaking_changes():
    """Test breaking changes detection."""
    # With breaking change marker
    changelog_with_breaking = """
## [2.0.0] - 2024-01-01

### Changed
- ⚠️ BREAKING CHANGE: API endpoints restructured
"""
    
    result_with = evaluate_changelog_quality(
        changelog_text=changelog_with_breaking,
        commits=None,
    )
    
    assert result_with.metrics["has_breaking_marker"] == 1.0  # Changed from is True
    
    # Without breaking change marker
    changelog_without = """
## [1.1.0] - 2024-01-01

### Added
- New feature
"""
    
    result_without = evaluate_changelog_quality(
        changelog_text=changelog_without,
        commits=None,
    )
    
    assert result_without.metrics["has_breaking_marker"] == 0.0  # Changed from is False


def test_changelog_commit_coverage():
    """Test commit coverage calculation."""
    commits = [
        "Added authentication feature",
        "Fixed database connection issue",
        "Updated documentation",
    ]
    
    changelog = """
## [1.0.0] - 2024-01-01

### Added
- Authentication feature with JWT tokens

### Fixed
- Database connection stability issues
"""
    
    result = evaluate_changelog_quality(
        changelog_text=changelog,
        commits=commits,
    )
    
    # Should find "authentication" and "database" from commits
    assert result.metrics["commit_coverage"] > 0.5


def test_changelog_kg_entity_coverage():
    """Test KG entity mention detection in changelog."""
    kg_entities = {"authservice", "usercontroller", "databasehelper"}
    
    changelog = """
## [1.0.0] - 2024-01-01

### Added
- `AuthService` for handling authentication
- New `UserController` endpoints

### Changed
- Refactored database connection logic
"""
    
    entity_records = [
        EntityRecord(name="AuthService", kind="CLASS"),
        EntityRecord(name="UserController", kind="CLASS"),
        EntityRecord(name="DatabaseHelper", kind="CLASS"),
    ]
    
    result = evaluate_changelog_quality(
        changelog_text=changelog,
        commits=None,
        knowledge_graph_entities=kg_entities,
        entity_records=entity_records,
    )
    
    assert result.available is True
    assert result.metrics["truthfulness_validated"] > 0.5
    # Should find AuthService and UserController
    assert result.metrics["entity_mentions"] >= 2


def test_extract_changelog_entities():
    """Test entity extraction from changelog text."""
    changelog = """
- Updated `MyClass` implementation
- Fixed bug in `helper_function`
- Refactored UserService module
"""
    
    entities = _extract_changelog_entities(changelog)
    
    assert "myclass" in entities
    assert "helper_function" in entities
    assert "userservice" in entities
    # Stopwords should be filtered
    assert "updated" not in entities
    assert "fixed" not in entities


def test_changelog_entry_richness():
    """Test entry richness calculation."""
    # Rich entries (detailed descriptions)
    rich_changelog = """
### Added
- Implemented comprehensive authentication system with JWT token support and refresh token mechanism
- Added user profile management with avatar upload and bio editing capabilities
"""
    
    result_rich = evaluate_changelog_quality(
        changelog_text=rich_changelog,
        commits=None,
    )
    
    # Sparse entries (brief descriptions)
    sparse_changelog = """
### Added
- Auth
- Profiles
"""
    
    result_sparse = evaluate_changelog_quality(
        changelog_text=sparse_changelog,
        commits=None,
    )
    
    assert result_rich.metrics["entry_richness"] > result_sparse.metrics["entry_richness"]


def test_changelog_no_entries():
    """Test evaluation when changelog has no bullet points."""
    changelog = """
# Changelog

Some text but no actual entries.
"""
    
    result = evaluate_changelog_quality(
        changelog_text=changelog,
        commits=None,
    )
    
    assert result.available is True  # Still available, just low quality
    assert result.metrics["entry_count"] == 0
    assert any("no changelog entries" in note.lower() for note in result.notes)


def test_changelog_missing_sections():
    """Test notes generation for missing sections."""
    changelog = """
## [1.0.0] - 2024-01-01

### Added
- Feature A
"""
    
    result = evaluate_changelog_quality(
        changelog_text=changelog,
        commits=None,
    )
    
    # Should have note about missing sections
    assert result.metrics["sections_found"] < 6
    assert any("missing changelog sections" in note.lower() for note in result.notes)


def test_changelog_with_no_commits():
    """Test that evaluation works without commit data."""
    changelog = """
## [1.0.0] - 2024-01-01

### Added
- Feature A
"""
    
    result = evaluate_changelog_quality(
        changelog_text=changelog,
        commits=None,
    )
    
    assert result.available is True
    # Commit coverage should be neutral (0.5) when no commits provided
    assert result.metrics["commit_coverage"] == 0.5


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
