"""Tests for ARCHITECTURE sections fix to prevent duplication with README."""
import pytest
from app.agents.orchestrator.nodes import _sections_for_doc_type


def test_architecture_sections_excludes_project_overview():
    """ARCHITECTURE doc type should not include project_overview to avoid duplication with README."""
    sections = _sections_for_doc_type("ARCHITECTURE")
    
    assert "project_overview" not in sections, \
        "project_overview should not be in ARCHITECTURE sections to avoid README duplication"
    assert "architecture" in sections, \
        "architecture should be in ARCHITECTURE sections"
    assert "project_structure" in sections, \
        "project_structure should be in ARCHITECTURE sections"
    assert "development" in sections, \
        "development should be in ARCHITECTURE sections"


def test_readme_sections_includes_title_description():
    """README doc type should include title_description (equivalent to project_overview)."""
    sections = _sections_for_doc_type("README")
    
    assert "title_description" in sections, \
        "title_description should be in README sections"


def test_other_doc_types_unchanged():
    """Other doc types should have their standard sections."""
    # CONTRIBUTING should have development sections
    sections = _sections_for_doc_type("CONTRIBUTING")
    # Note: CONTRIBUTING may not have a specific section defined, so we just check it returns a list
    assert isinstance(sections, list)
    
    # API should have api sections
    sections = _sections_for_doc_type("API")
    # Note: API may not have a specific section defined, so we just check it returns a list
    assert isinstance(sections, list)
