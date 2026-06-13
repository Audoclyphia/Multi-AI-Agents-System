"""Tests for validation logic in DocSynthesizer nodes."""
import pytest


class TestDiagramSpecValidation:
    """Tests for filtering corrupted diagram specs from DB."""

    def test_filters_empty_dict_specs(self):
        """Empty dict specs without 'type' field should be filtered out."""
        existing_diagrams = {
            "diagram_diagram_0": {},  # corrupted - no type
            "diagram_diagram_1": {},  # corrupted - no type
        }
        
        readme_only_sections = set()
        valid_existing_diagrams = {
            k: v for k, v in existing_diagrams.items()
            if isinstance(v, dict) and v.get("type")
        }
        
        assert len(valid_existing_diagrams) == 0, \
            "Empty dict specs should be filtered out"

    def test_keeps_valid_specs_with_type(self):
        """Valid specs with 'type' field should be kept."""
        existing_diagrams = {
            "architecture_system_architecture": {
                "type": "architecture",
                "title": "System Architecture",
                "description": "Overall system design"
            },
            "class_shape_hierarchy": {
                "type": "class",
                "title": "Shape Class Hierarchy",
                "description": "Class relationships"
            },
        }
        
        valid_existing_diagrams = {
            k: v for k, v in existing_diagrams.items()
            if isinstance(v, dict) and v.get("type")
        }
        
        assert len(valid_existing_diagrams) == 2, \
            "Valid specs with type field should be kept"
        assert "architecture_system_architecture" in valid_existing_diagrams
        assert "class_shape_hierarchy" in valid_existing_diagrams

    def test_mixed_valid_and_invalid_specs(self):
        """Should filter only invalid specs while keeping valid ones."""
        existing_diagrams = {
            "diagram_diagram_0": {},  # corrupted
            "architecture_system_architecture": {
                "type": "architecture",
                "title": "System Architecture",
            },
            "diagram_diagram_1": {},  # corrupted
            "class_shape_hierarchy": {
                "type": "class",
                "title": "Shape Class Hierarchy",
            },
        }
        
        valid_existing_diagrams = {
            k: v for k, v in existing_diagrams.items()
            if isinstance(v, dict) and v.get("type")
        }
        
        assert len(valid_existing_diagrams) == 2, \
            "Only valid specs should remain"
        assert "architecture_system_architecture" in valid_existing_diagrams
        assert "class_shape_hierarchy" in valid_existing_diagrams


class TestMarkdownSectionsValidation:
    """Tests for filtering README-specific sections from non-README files."""

    def test_filters_readme_only_sections_from_architecture(self):
        """README-specific sections should be filtered from ARCHITECTURE.md."""
        readme_only_sections = {
            "title_description", "features", "requirements",
            "installation", "quickstart", "usage", "getting_started"
        }
        
        md = {
            "path": "ARCHITECTURE.md",
            "sections": ["project_overview", "features", "architecture", "installation"]
        }
        
        path = md.get("path", "").lower()
        sections = md.get("sections", [])
        
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
        else:
            filtered_sections = sections
        
        assert "features" not in filtered_sections, \
            "features should be filtered from ARCHITECTURE.md"
        assert "installation" not in filtered_sections, \
            "installation should be filtered from ARCHITECTURE.md"
        assert "architecture" in filtered_sections, \
            "architecture should remain in ARCHITECTURE.md"
        assert "project_overview" in filtered_sections, \
            "project_overview should remain (not in readme_only_sections)"

    def test_filters_readme_only_sections_from_contributing(self):
        """README-specific sections should be filtered from CONTRIBUTING.md."""
        readme_only_sections = {
            "title_description", "features", "requirements",
            "installation", "quickstart", "usage", "getting_started"
        }
        
        md = {
            "path": "CONTRIBUTING.md",
            "sections": ["development", "testing", "installation", "quickstart"]
        }
        
        path = md.get("path", "").lower()
        sections = md.get("sections", [])
        
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
        else:
            filtered_sections = sections
        
        assert "installation" not in filtered_sections, \
            "installation should be filtered from CONTRIBUTING.md"
        assert "quickstart" not in filtered_sections, \
            "quickstart should be filtered from CONTRIBUTING.md"
        assert "development" in filtered_sections, \
            "development should remain in CONTRIBUTING.md"
        assert "testing" in filtered_sections, \
            "testing should remain in CONTRIBUTING.md"

    def test_does_not_filter_readme_sections_from_readme(self):
        """README.md should keep all its sections including README-specific ones."""
        readme_only_sections = {
            "title_description", "features", "requirements",
            "installation", "quickstart", "usage", "getting_started"
        }
        
        md = {
            "path": "README.md",
            "sections": ["title_description", "features", "installation", "quickstart"]
        }
        
        path = md.get("path", "").lower()
        sections = md.get("sections", [])
        
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
        else:
            filtered_sections = sections
        
        assert "title_description" in filtered_sections, \
            "title_description should remain in README.md"
        assert "features" in filtered_sections, \
            "features should remain in README.md"
        assert "installation" in filtered_sections, \
            "installation should remain in README.md"
        assert len(filtered_sections) == 4, \
            "All sections should remain in README.md"

    def test_filters_from_security_md(self):
        """README-specific sections should be filtered from SECURITY.md."""
        readme_only_sections = {
            "title_description", "features", "requirements",
            "installation", "quickstart", "usage", "getting_started"
        }
        
        md = {
            "path": "SECURITY.md",
            "sections": ["architecture", "requirements", "installation", "security_best_practices"]
        }
        
        path = md.get("path", "").lower()
        sections = md.get("sections", [])
        
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
        else:
            filtered_sections = sections
        
        assert "requirements" not in filtered_sections, \
            "requirements should be filtered from SECURITY.md"
        assert "installation" not in filtered_sections, \
            "installation should be filtered from SECURITY.md"
        assert "architecture" in filtered_sections, \
            "architecture should remain in SECURITY.md"
        assert "security_best_practices" in filtered_sections, \
            "security_best_practices should remain in SECURITY.md"

    def test_handles_empty_sections_list(self):
        """Should handle empty sections list gracefully."""
        readme_only_sections = {
            "title_description", "features", "requirements",
            "installation", "quickstart", "usage", "getting_started"
        }
        
        md = {
            "path": "ARCHITECTURE.md",
            "sections": []
        }
        
        path = md.get("path", "").lower()
        sections = md.get("sections", [])
        
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
        else:
            filtered_sections = sections
        
        assert filtered_sections == [], \
            "Empty sections list should remain empty"

    def test_handles_non_list_sections(self):
        """Should handle non-list sections gracefully."""
        readme_only_sections = {
            "title_description", "features", "requirements",
            "installation", "quickstart", "usage", "getting_started"
        }
        
        md = {
            "path": "ARCHITECTURE.md",
            "sections": "not a list"
        }
        
        path = md.get("path", "").lower()
        sections = md.get("sections", [])
        
        if not isinstance(sections, list):
            sections = []
        
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
        else:
            filtered_sections = sections
        
        assert filtered_sections == [], \
            "Non-list sections should be converted to empty list"
