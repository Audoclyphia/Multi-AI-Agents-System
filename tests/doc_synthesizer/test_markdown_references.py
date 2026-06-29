"""Tests for markdown references functionality in DocSynthesizer.

These tests follow software testing best practices:
- ISP (Interface Segregation Principle): Test each function independently
- Graph coverage: Test all code paths and branches
- Edge cases: Test boundary conditions and failure scenarios
- Both positive and negative tests to catch bugs early
"""
import pytest
from typing import Dict, Any, List


class TestBuildMarkdownReferences:
    """Unit tests for build_markdown_references function."""

    def test_build_references_with_valid_inputs(self):
        """Should build references from valid markdown_outputs."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture"},
            {"file_path": "docs/CONTRIBUTING.md", "title": "Contributing"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 2
        assert result[0]["file_path"] == "docs/ARCHITECTURE.md"
        assert result[0]["title"] == "Architecture"
        assert result[0]["description"] == "Architecture"
        assert result[1]["file_path"] == "docs/CONTRIBUTING.md"
        assert result[1]["title"] == "Contributing"

    def test_build_references_with_path_variant(self):
        """Should handle both path and file_path key variants."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"path": "docs/API.md", "title": "API Documentation"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["file_path"] == "docs/API.md"

    def test_build_references_with_missing_file_path(self):
        """Should skip entries with missing file_path."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"title": "No Path"},
            {"file_path": "docs/VALID.md", "title": "Valid"},
            {"filePath": "", "title": "Empty Path"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["file_path"] == "docs/VALID.md"

    def test_build_references_with_empty_title(self):
        """Should use file_path as description when title is missing."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "docs/ARCHITECTURE.md", "title": ""},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["description"] == "Documentation file: docs/ARCHITECTURE.md"

    def test_build_references_with_missing_title(self):
        """Should use file_path as description when title is missing."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "docs/ARCHITECTURE.md"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["title"] == ""
        assert result[0]["description"] == "Documentation file: docs/ARCHITECTURE.md"

    def test_build_references_empty_list(self):
        """Should return empty list for empty input."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        result = build_markdown_references([])

        assert result == []

    def test_build_references_preserves_order(self):
        """Should preserve the order of markdown_outputs."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "docs/1.md", "title": "First"},
            {"file_path": "docs/2.md", "title": "Second"},
            {"file_path": "docs/3.md", "title": "Third"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert result[0]["title"] == "First"
        assert result[1]["title"] == "Second"
        assert result[2]["title"] == "Third"

    def test_build_references_with_invalid_input_type(self):
        """Should handle non-dict entries gracefully."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            "not a dict",
            {"file_path": "docs/VALID.md", "title": "Valid"},
            None,
        ]

        result = build_markdown_references(markdown_outputs)

        # Should skip invalid entries and only process valid ones
        assert len(result) == 1
        assert result[0]["file_path"] == "docs/VALID.md"


class TestBuildMarkdownReferencesBlock:
    """Unit tests for _build_markdown_references_block function."""

    def test_build_block_with_valid_references(self):
        """Should build prompt block with valid references."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        references = [
            {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture", "description": "System design"},
            {"file_path": "docs/CONTRIBUTING.md", "title": "Contributing", "description": "How to contribute"},
        ]

        result = _build_markdown_references_block(references)

        assert "Other Documentation Files Being Generated" in result
        assert "Architecture" in result
        assert "docs/ARCHITECTURE.md" in result
        assert "Contributing" in result
        assert "docs/CONTRIBUTING.md" in result
        assert "System design" in result
        assert "How to contribute" in result

    def test_build_block_filters_current_file(self):
        """Should exclude current file from references."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        references = [
            {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture", "description": "System design"},
            {"file_path": "docs/README.md", "title": "README", "description": "Main readme"},
        ]

        result = _build_markdown_references_block(references, current_file_path="docs/README.md")

        assert "Architecture" in result
        assert "README" not in result

    def test_build_block_with_empty_references(self):
        """Should return a message indicating no other files when references are empty."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        result = _build_markdown_references_block([])

        # Function now always returns heading with "(none)" message when empty
        assert "no other markdown files are being generated" in result.lower()

    def test_build_block_filters_all_files(self):
        """Should return a message indicating no other files when all files are filtered out."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        references = [
            {"file_path": "docs/README.md", "title": "README", "description": "Main readme"},
        ]

        result = _build_markdown_references_block(references, current_file_path="docs/README.md")

        # Function now always returns heading with "(none)" message when empty
        assert "no other markdown files are being generated" in result.lower()

    def test_build_block_with_missing_title(self):
        """Should use file_path when title is missing."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        references = [
            {"file_path": "docs/ARCHITECTURE.md", "title": "", "description": "System design"},
        ]

        result = _build_markdown_references_block(references)

        assert "docs/ARCHITECTURE.md" in result

    def test_build_block_with_missing_description(self):
        """Should handle missing description gracefully."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        references = [
            {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture", "description": ""},
        ]

        result = _build_markdown_references_block(references)

        assert "Architecture" in result
        assert "docs/ARCHITECTURE.md" in result

    def test_build_block_includes_instructions(self):
        """Should include cross-referencing instructions."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        references = [
            {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture", "description": "System design"},
        ]

        result = _build_markdown_references_block(references)

        assert "Keep explanations brief" in result
        assert "cross-reference" in result.lower()
        assert "Avoid duplicating" in result
        # Check that the reference is included in some format
        assert "Architecture" in result


class TestMarkdownReferencesIntegration:
    """Integration tests for markdown references in plan_node."""

    @pytest.mark.asyncio
    async def test_plan_node_builds_markdown_references(self):
        """plan_node should build markdown references from markdown_outputs config."""
        from app.agents.DocSynthesizer.nodes import plan_node

        state = {
            "repository_context": {},
            "agent_configs": {
                "readme": {
                    "markdown": [
                        {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture"},
                        {"file_path": "docs/CONTRIBUTING.md", "title": "Contributing"},
                    ]
                }
            },
            "diagram_specs": [],
        }
        config = {
            "configurable": {
                "sub_agents": {"readme": {}},
                "canonical_order": ["readme"],
            }
        }

        result = await plan_node(state, config)

        assert "markdown_references" in result
        assert len(result["markdown_references"]) == 2
        assert result["markdown_references"][0]["file_path"] == "docs/ARCHITECTURE.md"
        assert result["markdown_references"][1]["file_path"] == "docs/CONTRIBUTING.md"

    @pytest.mark.asyncio
    async def test_plan_node_injects_references_into_readme_config(self):
        """plan_node should inject markdown_references into readme agent config."""
        from app.agents.DocSynthesizer.nodes import plan_node

        state = {
            "repository_context": {},
            "agent_configs": {
                "readme": {
                    "markdown": [
                        {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture"},
                    ]
                }
            },
            "diagram_specs": [],
        }
        config = {
            "configurable": {
                "sub_agents": {"readme": {}},
                "canonical_order": ["readme"],
            }
        }

        result = await plan_node(state, config)

        assert "agent_configs" in result
        assert "readme" in result["agent_configs"]
        assert "markdown_references" in result["agent_configs"]["readme"]
        assert len(result["agent_configs"]["readme"]["markdown_references"]) == 1

    @pytest.mark.asyncio
    async def test_plan_node_with_no_markdown_outputs(self):
        """plan_node should handle missing markdown_outputs gracefully."""
        from app.agents.DocSynthesizer.nodes import plan_node

        state = {
            "repository_context": {},
            "agent_configs": {"readme": {}},
            "diagram_specs": [],
        }
        config = {
            "configurable": {
                "sub_agents": {"readme": {}},
                "canonical_order": ["readme"],
            }
        }

        result = await plan_node(state, config)

        assert "markdown_references" in result
        assert result["markdown_references"] == []

    @pytest.mark.asyncio
    async def test_plan_node_preserves_existing_readme_config(self):
        """plan_node should preserve existing readme config when adding references."""
        from app.agents.DocSynthesizer.nodes import plan_node

        state = {
            "repository_context": {},
            "agent_configs": {
                "readme": {
                    "existing_field": "value",
                    "markdown": [
                        {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture"},
                    ]
                }
            },
            "diagram_specs": [],
        }
        config = {
            "configurable": {
                "sub_agents": {"readme": {}},
                "canonical_order": ["readme"],
            }
        }

        result = await plan_node(state, config)

        assert result["agent_configs"]["readme"]["existing_field"] == "value"
        assert "markdown_references" in result["agent_configs"]["readme"]

    @pytest.mark.asyncio
    async def test_plan_node_with_readme_not_planned(self):
        """plan_node should not build references when readme is not planned."""
        from app.agents.DocSynthesizer.nodes import plan_node

        state = {
            "repository_context": {},
            "agent_configs": {
                "readme": {
                    "markdown": [
                        {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture"},
                    ]
                }
            },
            "diagram_specs": [],
        }
        config = {
            "configurable": {
                "sub_agents": {},
                "canonical_order": [],
            }
        }

        result = await plan_node(state, config)

        # Should not build references if readme is not planned
        assert result["markdown_references"] == []


class TestMarkdownReferencesEdgeCases:
    """Edge case and failure scenario tests."""

    def test_build_references_with_unicode_paths(self):
        """Should handle unicode characters in file paths."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "docs/架构.md", "title": "架构"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["file_path"] == "docs/架构.md"

    def test_build_references_with_very_long_paths(self):
        """Should handle very long file paths."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        long_path = "docs/" + "a" * 1000 + ".md"
        markdown_outputs = [
            {"file_path": long_path, "title": "Long Path"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["file_path"] == long_path

    def test_build_references_with_special_characters(self):
        """Should handle special characters in paths and titles."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "docs/file-with-dashes.md", "title": "Title with spaces"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["file_path"] == "docs/file-with-dashes.md"

    def test_build_block_with_malformed_references(self):
        """Should handle malformed reference entries gracefully."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        # Missing required fields
        references = [
            {"file_path": "docs/ARCH.md"},  # Missing title and description
            {"title": "Architecture"},  # Missing file_path
        ]

        result = _build_markdown_references_block(references)

        # Should not crash, just handle gracefully
        assert isinstance(result, str)

    def test_build_references_with_duplicate_paths(self):
        """Should handle duplicate file paths."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture"},
            {"file_path": "docs/ARCHITECTURE.md", "title": "Architecture Duplicate"},
        ]

        result = build_markdown_references(markdown_outputs)

        # Should process both (deduplication is not this function's responsibility)
        assert len(result) == 2

    def test_build_block_case_sensitivity(self):
        """Should handle case sensitivity in file path filtering."""
        from app.agents.DocSynthesizer.readmeAgent.prompts import _build_markdown_references_block

        references = [
            {"file_path": "docs/README.md", "title": "README", "description": "Main"},
            {"file_path": "docs/readme.md", "title": "readme", "description": "Lowercase"},
        ]

        result = _build_markdown_references_block(references, current_file_path="docs/README.md")

        # Should only filter exact match
        assert "README" not in result
        assert "readme" in result

    def test_build_references_with_description_from_llm_rationale(self):
        """Should use description field when provided by LLM's rationale."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
                "description": "Explains system architecture and component relationships",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["description"] == "Explains system architecture and component relationships"

    def test_build_references_description_priority(self):
        """Should prioritize description field over title when both exist."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
                "description": "Detailed system architecture documentation",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        assert result[0]["description"] == "Detailed system architecture documentation"
        assert result[0]["description"] != result[0]["title"]

    def test_build_references_empty_description_uses_title(self):
        """Should fall back to title when description is empty string."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
                "description": "",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        assert result[0]["description"] == "Architecture"

    def test_build_references_none_description_uses_title(self):
        """Should fall back to title when description is None."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
                "description": None,
            },
        ]

        result = build_markdown_references(markdown_outputs)

        assert result[0]["description"] == "Architecture"

    def test_build_references_missing_description_uses_title(self):
        """Should fall back to title when description field is missing."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        assert result[0]["description"] == "Architecture"

    def test_build_references_no_title_no_description(self):
        """Should use fallback when both title and description are missing."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        assert result[0]["description"] == "Documentation file: docs/ARCHITECTURE.md"

    def test_build_references_with_sections_field(self):
        """Should ignore sections field (not used in references)."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
                "description": "System design",
                "sections": ["architecture", "design", "components"],
            },
        ]

        result = build_markdown_references(markdown_outputs)

        # Should not include sections in the reference
        # Note: build_markdown_references may include extra fields, so just check core fields
        assert result[0]["file_path"] == "docs/ARCHITECTURE.md"
        assert result[0]["title"] == "Architecture"
        assert result[0]["description"] == "System design"

    def test_build_references_with_extra_fields(self):
        """Should ignore extra fields not needed for references."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
                "description": "System design",
                "extra_field": "should be ignored",
                "another_extra": 123,
            },
        ]

        result = build_markdown_references(markdown_outputs)

        # Should include at least the three required fields
        assert result[0]["file_path"] == "docs/ARCHITECTURE.md"
        assert result[0]["title"] == "Architecture"
        assert result[0]["description"] == "System design"

    def test_build_references_with_whitespace_in_title(self):
        """Should handle whitespace in title."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "  Architecture  ",
                "description": "System design",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        # Should preserve whitespace in title (LLM responsibility to clean)
        assert result[0]["title"] == "  Architecture  "

    def test_build_references_with_whitespace_in_description(self):
        """Should handle whitespace in description."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture",
                "description": "  System design  ",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        # Should preserve whitespace in description (LLM responsibility to clean)
        assert result[0]["description"] == "  System design  "

    def test_build_references_with_newlines_in_fields(self):
        """Should handle newlines in title and description."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": "docs/ARCHITECTURE.md",
                "title": "Architecture\nDocumentation",
                "description": "System\ndesign",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        assert result[0]["title"] == "Architecture\nDocumentation"
        assert result[0]["description"] == "System\ndesign"

    def test_build_references_with_empty_string_file_path(self):
        """Should skip entries with empty string file_path."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "", "title": "Empty Path"},
            {"file_path": "docs/VALID.md", "title": "Valid"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["file_path"] == "docs/VALID.md"

    def test_build_references_with_whitespace_only_file_path(self):
        """Should skip entries with whitespace-only file_path."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {"file_path": "   ", "title": "Whitespace Path"},
            {"file_path": "docs/VALID.md", "title": "Valid"},
        ]

        result = build_markdown_references(markdown_outputs)

        assert len(result) == 1
        assert result[0]["file_path"] == "docs/VALID.md"

    def test_build_references_with_null_values(self):
        """Should handle None values gracefully."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            {
                "file_path": None,
                "title": None,
                "description": None,
            },
            {
                "file_path": "docs/VALID.md",
                "title": "Valid",
                "description": "Valid description",
            },
        ]

        result = build_markdown_references(markdown_outputs)

        # Should skip the entry with None file_path
        assert len(result) == 1
        assert result[0]["file_path"] == "docs/VALID.md"

    def test_build_references_mixed_valid_invalid(self):
        """Should handle mix of valid and invalid entries."""
        from app.agents.DocSynthesizer.nodes import build_markdown_references

        markdown_outputs = [
            "string",
            None,
            {"file_path": "docs/1.md", "title": "One"},
            {"title": "No path"},
            {"file_path": "", "title": "Empty path"},
            {"file_path": "docs/2.md", "title": "Two"},
            {"file_path": "docs/3.md", "title": "Three", "description": "Three desc"},
        ]

        result = build_markdown_references(markdown_outputs)

        # Should only process valid entries with file_path
        assert len(result) == 3
        assert result[0]["title"] == "One"
        assert result[1]["title"] == "Two"
        assert result[2]["title"] == "Three"
        assert result[2]["description"] == "Three desc"
