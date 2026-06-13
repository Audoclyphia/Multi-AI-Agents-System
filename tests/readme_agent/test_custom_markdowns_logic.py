"""
Unit tests for the custom_markdowns logic in DocSynthesizer.

Tests focus on the core business logic without async/mocking complexity.
"""

import pytest
from typing import Dict, Any, List


class TestCustomMarkdownsLogic:
    """Test the logic for when to add/skip custom markdown files."""

    def test_empty_list_should_add_files(self):
        """
        Test Case 1: When existing_markdown_files_list is empty, files should be added.
        
        This simulates the logic in nodes.py line 1054-1087:
        if markdown_files and not existing_markdown_files_list:
            # Add files
        """
        # Inputs
        existing_markdown_files_list = []  # Empty
        markdown_files = [
            {"file_path": "ARCHITECTURE.md", "title": "Architecture"},
            {"file_path": "CONTRIBUTING.md", "title": "Contributing"}
        ]
        existing_markdowns = []
        existing_markdowns_paths = set()
        
        # Simulate the logic
        should_add = bool(markdown_files and not existing_markdown_files_list)
        
        assert should_add is True, "Should add files when existing list is empty"
        
        # Simulate adding files
        if should_add:
            for mf in markdown_files:
                new_file_path = mf.get("file_path")
                if new_file_path.lower() not in existing_markdowns_paths:
                    existing_markdowns.append({"path": new_file_path})
                    existing_markdowns_paths.add(new_file_path.lower())
        
        assert len(existing_markdowns) == 2, "Should have added 2 files"
        assert existing_markdowns[0]["path"] == "ARCHITECTURE.md"
        assert existing_markdowns[1]["path"] == "CONTRIBUTING.md"

    def test_non_empty_list_should_skip_files(self):
        """
        Test Case 2: When existing_markdown_files_list is NOT empty, files should be skipped.
        
        The elif clause should trigger a warning and not add files.
        """
        # Inputs
        existing_markdown_files_list = ["README.md", "SETUP.md"]  # Not empty
        markdown_files = [
            {"file_path": "ARCHITECTURE.md", "title": "Architecture"},
            {"file_path": "CONTRIBUTING.md", "title": "Contributing"}
        ]
        existing_markdowns = [
            {"path": "README.md"},
            {"path": "SETUP.md"}
        ]
        existing_markdowns_paths = {md["path"].lower() for md in existing_markdowns}
        
        # Simulate the logic
        should_add = bool(markdown_files and not existing_markdown_files_list)
        should_warn = bool(markdown_files and existing_markdown_files_list)
        
        assert should_add is False, "Should NOT add files when existing list is not empty"
        assert should_warn is True, "Should trigger warning condition"
        
        # Simulate NOT adding files
        if should_add:
            for mf in markdown_files:
                new_file_path = mf.get("file_path")
                if new_file_path.lower() not in existing_markdowns_paths:
                    existing_markdowns.append({"path": new_file_path})
        
        # Existing markdowns should remain unchanged
        assert len(existing_markdowns) == 2, "Should still have only 2 files"
        assert existing_markdowns[0]["path"] == "README.md"
        assert existing_markdowns[1]["path"] == "SETUP.md"

    def test_llm_returns_empty_with_existing_files(self):
        """
        Test Case 3: LLM correctly returns empty array when files exist.
        
        No action needed - existing files are preserved.
        """
        # Inputs
        existing_markdown_files_list = ["README.md"]
        markdown_files = []  # LLM correctly returned empty
        existing_markdowns = [{"path": "README.md", "title": "Main"}]
        
        should_add = bool(markdown_files and not existing_markdown_files_list)
        should_warn = bool(markdown_files and existing_markdown_files_list)
        
        assert should_add is False, "Nothing to add"
        assert should_warn is False, "No warning needed - LLM behaved correctly"
        assert len(existing_markdowns) == 1, "Existing files preserved"

    def test_deduplication_logic(self):
        """
        Test Case 4: Files should be deduplicated by path (case-insensitive).
        """
        existing_markdowns = [
            {"path": "README.md"},
            {"path": "setup.md"}
        ]
        existing_markdowns_paths = {md["path"].lower() for md in existing_markdowns}
        
        # Try to add duplicate (different case)
        new_files = [
            {"file_path": "readme.md"},  # duplicate
            {"file_path": "GUIDE.md"}    # unique
        ]
        
        for mf in new_files:
            new_file_path = mf.get("file_path")
            if new_file_path.lower() not in existing_markdowns_paths:
                existing_markdowns.append({"path": new_file_path})
                existing_markdowns_paths.add(new_file_path.lower())
        
        # Should only add GUIDE.md, not readme.md
        assert len(existing_markdowns) == 3
        paths = [md["path"].lower() for md in existing_markdowns]
        assert paths.count("readme.md") == 1, "Should not duplicate readme.md"
        assert "guide.md" in paths, "Should add GUIDE.md"

    def test_none_vs_empty_list(self):
        """
        Test Case 5: Distinguish between None and empty list.
        """
        # Case 1: None should be treated as empty
        existing_1 = None
        markdown_files = [{"file_path": "test.md"}]
        
        # The code converts None to [] before the check
        existing_markdown_files_list_1 = existing_1 or []
        should_add_1 = bool(markdown_files and not existing_markdown_files_list_1)
        assert should_add_1 is True, "None should be treated as empty"
        
        # Case 2: Empty list []
        existing_2 = []
        should_add_2 = bool(markdown_files and not existing_2)
        assert should_add_2 is True, "Empty list should allow adding"
        
        # Case 3: Non-empty list
        existing_3 = ["file.md"]
        should_add_3 = bool(markdown_files and not existing_3)
        assert should_add_3 is False, "Non-empty list should block adding"


class TestPromptInstructions:
    """Test that prompt clearly communicates the rules."""

    def test_prompt_has_clear_empty_instructions(self):
        """Verify prompt mentions behavior when existing files is empty."""
        from app.agents.DocSynthesizer.prompts import build_analyse_requirements_prompt
        
        prompt = build_analyse_requirements_prompt(
            repo_name="test",
            language="Python",
            description="Test",
            tech_stack="FastAPI",
            clusters_info="Module A",
            modules_info="app/",
            task_type="generate",
            added_nodes_info="None",
            modified_nodes_info="None",
            deleted_nodes_info="None",
            files_info="main.py",
            existing_diagram_specs="None",
            existing_markdown_files="None"
        )
        
        # Check for key instructions
        assert "Existing Markdown Files" in prompt
        assert "EMPTY" in prompt, "Prompt should mention EMPTY case"
        assert "MUST" in prompt, "Prompt should have strong directive"

    def test_prompt_has_clear_non_empty_instructions(self):
        """Verify prompt mentions behavior when existing files exist."""
        from app.agents.DocSynthesizer.prompts import build_analyse_requirements_prompt
        
        prompt = build_analyse_requirements_prompt(
            repo_name="test",
            language="Python",
            description="Test",
            tech_stack="FastAPI",
            clusters_info="Module A",
            modules_info="app/",
            task_type="generate",
            added_nodes_info="None",
            modified_nodes_info="None",
            deleted_nodes_info="None",
            files_info="main.py",
            existing_diagram_specs="None",
            existing_markdown_files='["README.md", "ARCHITECTURE.md"]'
        )
        
        assert "Existing Markdown Files" in prompt
        assert "NOT EMPTY" in prompt or "EMPTY array []" in prompt, \
            "Prompt should mention NOT EMPTY case and returning empty array"


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    def test_malformed_markdown_file_entries(self):
        """Test handling of malformed entries in markdown_files."""
        markdown_files = [
            {"file_path": "GOOD.md", "title": "Good"},
            {"title": "Missing file_path"},  # Malformed
            None,  # Completely invalid
            {"file_path": "", "title": "Empty path"},  # Empty string
        ]
        existing_markdowns = []
        existing_markdowns_paths = set()
        
        for mf in markdown_files:
            if not isinstance(mf, dict):
                continue
            new_file_path = mf.get("file_path", "docs/extra.md")
            if not new_file_path or new_file_path.lower() in existing_markdowns_paths:
                continue
            existing_markdowns.append({"path": new_file_path})
            existing_markdowns_paths.add(new_file_path.lower())
        
        # Should only add valid entries
        assert len(existing_markdowns) == 2  # "GOOD.md" and "docs/extra.md" (fallback)

    def test_case_insensitive_deduplication(self):
        """Test that deduplication is case-insensitive."""
        existing_markdowns = []
        existing_markdowns_paths = set()
        
        files_to_add = [
            {"file_path": "README.md"},
            {"file_path": "readme.md"},
            {"file_path": "ReadMe.md"},
            {"file_path": "README.MD"},
        ]
        
        for mf in files_to_add:
            path = mf["file_path"]
            if path.lower() not in existing_markdowns_paths:
                existing_markdowns.append({"path": path})
                existing_markdowns_paths.add(path.lower())
        
        assert len(existing_markdowns) == 1, "All variants should be deduplicated to 1"

    def test_preserving_metadata_when_adding(self):
        """Test that title, description, etc. are preserved when adding files."""
        markdown_files = [
            {
                "file_path": "ARCHITECTURE.md",
                "title": "System Architecture",
                "rationale": "Complex multi-service system",
                "doc_type": "architecture"
            }
        ]
        existing_markdowns = []
        existing_markdowns_paths = set()
        
        for mf in markdown_files:
            new_file_path = mf.get("file_path")
            if new_file_path.lower() not in existing_markdowns_paths:
                existing_markdowns.append({
                    "path": new_file_path,
                    "title": mf.get("title", "Extra Docs"),
                    "description": mf.get("rationale", ""),
                    "sections": ["project_overview", "development", "architecture"]
                })
                existing_markdowns_paths.add(new_file_path.lower())
        
        assert len(existing_markdowns) == 1
        assert existing_markdowns[0]["path"] == "ARCHITECTURE.md"
        assert existing_markdowns[0]["title"] == "System Architecture"
        assert "Complex multi-service system" in existing_markdowns[0]["description"]


class TestReadmeOnlySectionFiltering:
    """Test that README-only sections are filtered from non-README markdown files."""

    def test_filter_readme_only_sections_from_architecture(self):
        """ARCHITECTURE.md should not have README-only sections like installation, usage."""
        readme_only_sections = {
            "title_description", "features", "requirements", 
            "installation", "quickstart", "usage", "getting_started"
        }
        
        # Simulate LLM-suggested sections for ARCHITECTURE.md (before filtering)
        architecture_md = {
            "path": "ARCHITECTURE.md",
            "sections": ["architecture", "project_structure", "installation", "usage", "features"]
        }
        
        # Apply filtering logic
        path = architecture_md["path"].lower()
        sections = architecture_md["sections"]
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
            architecture_md["sections"] = filtered_sections
        
        # Should filter out README-only sections
        assert architecture_md["sections"] == ["architecture", "project_structure"]
        assert "installation" not in architecture_md["sections"]
        assert "usage" not in architecture_md["sections"]
        assert "features" not in architecture_md["sections"]

    def test_filter_readme_only_sections_from_contributing(self):
        """CONTRIBUTING.md should not have README-only sections."""
        readme_only_sections = {
            "title_description", "features", "requirements", 
            "installation", "quickstart", "usage", "getting_started"
        }
        
        contributing_md = {
            "path": "CONTRIBUTING.md",
            "sections": ["development", "testing", "installation", "quickstart"]
        }
        
        # Apply filtering logic
        path = contributing_md["path"].lower()
        sections = contributing_md["sections"]
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
            contributing_md["sections"] = filtered_sections
        
        assert contributing_md["sections"] == ["development", "testing"]
        assert "installation" not in contributing_md["sections"]
        assert "quickstart" not in contributing_md["sections"]

    def test_readme_sections_not_filtered(self):
        """README.md should keep all its sections including README-only ones."""
        readme_only_sections = {
            "title_description", "features", "requirements", 
            "installation", "quickstart", "usage", "getting_started"
        }
        
        readme_md = {
            "path": "README.md",
            "sections": ["title_description", "features", "installation", "usage"]
        }
        
        # Apply filtering logic
        path = readme_md["path"].lower()
        sections = readme_md["sections"]
        if path and not path.endswith("readme.md"):
            filtered_sections = [s for s in sections if s not in readme_only_sections]
            readme_md["sections"] = filtered_sections
        
        # README should keep all sections unchanged
        assert readme_md["sections"] == ["title_description", "features", "installation", "usage"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
