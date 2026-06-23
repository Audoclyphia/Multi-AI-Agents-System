"""Unit tests for intent_classifier feedback extraction and targeting functions.

Tests cover:
- _extract_affected_files: parsing PR review feedback for file names
- _map_files_to_sub_agents: mapping files to sub-agent names
- classify_intent: end-to-end intent classification with targeting
"""

import pytest
from app.agents.orchestrator.intent_classifier import (
    _extract_affected_files,
    _map_files_to_sub_agents,
    classify_intent,
    IntentType,
)


class TestExtractAffectedFiles:
    """Test extraction of file names from PR review feedback."""

    def test_empty_feedback_returns_empty_set(self):
        """Empty feedback should return empty set."""
        result = _extract_affected_files("")
        assert result == set()

    def test_none_feedback_returns_empty_set(self):
        """None feedback should return empty set."""
        result = _extract_affected_files(None)
        assert result == set()

    def test_extract_file_with_bracket_pattern(self):
        """Extract file name from [File: filename, Line: X] pattern."""
        feedback = "[File: README.md, Line: 502]: First issue with this is..."
        result = _extract_affected_files(feedback)
        assert result == {"readme.md"}

    def test_extract_multiple_files_with_bracket_pattern(self):
        """Extract multiple file names from bracket patterns."""
        feedback = """
        [File: README.md, Line: 502]: First issue
        [File: api_documentation.yaml, Line: 10]: Second issue
        """
        result = _extract_affected_files(feedback)
        assert result == {"readme.md", "api_documentation.yaml"}

    def test_file_mentioned_as_reference_not_extracted(self):
        """Files mentioned as references should NOT be extracted (only [File:...] pattern)."""
        feedback = "[File: README.md, Line: 502]: You should reference api_documentation.yaml"
        result = _extract_affected_files(feedback)
        # Only README.md should be extracted, not api_documentation.yaml (which is just a reference)
        assert result == {"readme.md"}

    def test_direct_file_mention_without_bracket_not_extracted(self):
        """Direct file mentions without [File:...] pattern should NOT be extracted."""
        feedback = "The README.md file has formatting issues."
        result = _extract_affected_files(feedback)
        assert result == set()

    def test_yaml_file_mentioned_without_bracket_not_extracted(self):
        """YAML file mentioned without [File:...] pattern should NOT be extracted."""
        feedback = "The api_documentation.yaml is missing endpoints."
        result = _extract_affected_files(feedback)
        assert result == set()

    def test_case_insensitive_file_extraction(self):
        """File extraction should be case-insensitive."""
        feedback = "[File: README.MD, Line: 502]: Issue here"
        result = _extract_affected_files(feedback)
        assert result == {"readme.md"}

    def test_no_files_in_feedback_returns_empty_set(self):
        """Feedback without file mentions should return empty set."""
        feedback = "This code has bugs and needs refactoring."
        result = _extract_affected_files(feedback)
        assert result == set()

    def test_only_bracket_pattern_files_extracted(self):
        """Only files from [File:...] pattern should be extracted, not direct mentions."""
        feedback = """
        [File: README.md, Line: 502]: Issue here
        Also check ARCHITECTURE.md for details
        """
        result = _extract_affected_files(feedback)
        # Only README.md extracted, ARCHITECTURE.md is just a reference
        assert result == {"readme.md"}

    def test_file_with_path_in_bracket_pattern(self):
        """Extract file name with path from bracket pattern."""
        feedback = "[File: docs/api_documentation.yaml, Line: 10]: Issue here"
        result = _extract_affected_files(feedback)
        assert result == {"docs/api_documentation.yaml"}

    def test_duplicate_files_deduplicated(self):
        """Duplicate file mentions should be deduplicated."""
        feedback = """
        [File: README.md, Line: 502]: Issue 1
        [File: README.md, Line: 600]: Issue 2
        """
        result = _extract_affected_files(feedback)
        assert result == {"readme.md"}

    def test_file_with_hyphen_and_underscore_in_bracket(self):
        """Extract files with hyphens and underscores from bracket pattern."""
        feedback = "[File: api-documentation.yaml, Line: 10]: Issue here"
        result = _extract_affected_files(feedback)
        assert result == {"api-documentation.yaml"}


class TestMapFilesToSubAgents:
    """Test mapping of file names to sub-agent names."""

    def test_empty_files_returns_empty_set(self):
        """Empty file set should return empty sub-agent set."""
        result = _map_files_to_sub_agents(set())
        assert result == set()

    def test_readme_md_maps_to_readme_agent(self):
        """README.md should map to readme agent."""
        result = _map_files_to_sub_agents({"readme.md"})
        assert result == {"readme"}

    def test_readme_uppercase_maps_to_readme_agent(self):
        """README (uppercase) should map to readme agent."""
        result = _map_files_to_sub_agents({"README.md"})
        assert result == {"readme"}

    def test_api_documentation_yaml_maps_to_api_agent(self):
        """api_documentation.yaml should map to api agent."""
        result = _map_files_to_sub_agents({"api_documentation.yaml"})
        assert result == {"api"}

    def test_openapi_yaml_maps_to_api_agent(self):
        """openapi.yaml should map to api agent."""
        result = _map_files_to_sub_agents({"openapi.yaml"})
        assert result == {"api"}

    def test_swagger_yaml_maps_to_api_agent(self):
        """swagger.yaml should map to api agent."""
        result = _map_files_to_sub_agents({"swagger.yaml"})
        assert result == {"api"}

    def test_mmd_file_maps_to_diagrams_agent(self):
        """.mmd file should map to diagrams agent."""
        result = _map_files_to_sub_agents({"architecture.mmd"})
        assert result == {"diagrams"}

    def test_puml_file_maps_to_diagrams_agent(self):
        """.puml file should map to diagrams agent."""
        result = _map_files_to_sub_agents({"sequence.puml"})
        assert result == {"diagrams"}

    def test_plantuml_file_maps_to_diagrams_agent(self):
        """.plantuml file should map to diagrams agent."""
        result = _map_files_to_sub_agents({"class.plantuml"})
        assert result == {"diagrams"}

    def test_generic_md_file_maps_to_readme_agent(self):
        """Generic .md file should map to readme agent."""
        result = _map_files_to_sub_agents({"architecture.md"})
        assert result == {"readme"}

    def test_multiple_files_map_to_multiple_agents(self):
        """Multiple files should map to appropriate agents."""
        result = _map_files_to_sub_agents({
            "readme.md",
            "api_documentation.yaml",
            "architecture.mmd"
        })
        assert result == {"readme", "api", "diagrams"}

    def test_unknown_file_extension_returns_empty(self):
        """Unknown file extensions should not map to any agent."""
        result = _map_files_to_sub_agents({"unknown.xyz"})
        assert result == set()

    def test_duplicate_agents_deduplicated(self):
        """Multiple files mapping to same agent should deduplicate."""
        result = _map_files_to_sub_agents({
            "readme.md",
            "architecture.md",
            "contributing.md"
        })
        assert result == {"readme"}


class TestClassifyIntentWithTargeting:
    """Test classify_intent with file-based sub-agent targeting."""

    def test_feedback_with_readme_file_targets_readme_sub_agent(self):
        """Feedback mentioning README.md should target readme sub-agent."""
        state = {
            "task_type": "feedback",
            "agent_feedback": {"feedback": "[File: README.md, Line: 502]: Fix this"},
            "pr_review_comments": None
        }
        result = classify_intent(state)
        
        assert result["intent_type"] == IntentType.FEEDBACK
        assert result["targeted_agents"] == ["doc_synthesizer"]
        assert "readme" in result["intent_metadata"]["targeted_sub_agents"]
        assert "readme.md" in result["intent_metadata"]["affected_files"]

    def test_feedback_with_api_file_targets_api_sub_agent(self):
        """Feedback mentioning api_documentation.yaml should target api agent."""
        state = {
            "task_type": "feedback",
            "agent_feedback": {"feedback": "[File: api_documentation.yaml, Line: 10]: Missing endpoint"},
            "pr_review_comments": None
        }
        result = classify_intent(state)
        
        assert result["intent_type"] == IntentType.FEEDBACK
        assert result["targeted_agents"] == ["doc_synthesizer"]
        assert "api" in result["intent_metadata"]["targeted_sub_agents"]
        assert "api_documentation.yaml" in result["intent_metadata"]["affected_files"]

    def test_feedback_with_diagram_file_targets_diagrams_sub_agent(self):
        """Feedback mentioning .mmd file should target diagrams agent."""
        state = {
            "task_type": "feedback",
            "agent_feedback": {"feedback": "[File: architecture.mmd, Line: 5]: Fix syntax"},
            "pr_review_comments": None
        }
        result = classify_intent(state)
        
        assert result["intent_type"] == IntentType.FEEDBACK
        assert result["targeted_agents"] == ["doc_synthesizer"]
        assert "diagrams" in result["intent_metadata"]["targeted_sub_agents"]
        assert "architecture.mmd" in result["intent_metadata"]["affected_files"]

    def test_feedback_with_multiple_files_targets_multiple_sub_agents(self):
        """Feedback with multiple files should target multiple sub-agents."""
        state = {
            "task_type": "feedback",
            "agent_feedback": {
                "feedback": """
                [File: README.md, Line: 502]: Fix readme
                [File: api_documentation.yaml, Line: 10]: Fix api
                """
            },
            "pr_review_comments": None
        }
        result = classify_intent(state)
        
        assert result["intent_type"] == IntentType.FEEDBACK
        assert result["targeted_agents"] == ["doc_synthesizer"]
        assert set(result["intent_metadata"]["targeted_sub_agents"]) == {"readme", "api"}
        assert set(result["intent_metadata"]["affected_files"]) == {"readme.md", "api_documentation.yaml"}

    def test_feedback_without_file_mentions_targets_no_sub_agents(self):
        """Feedback without file mentions should not target specific sub-agents."""
        state = {
            "task_type": "feedback",
            "agent_feedback": {"feedback": "The documentation is too verbose."},
            "pr_review_comments": None
        }
        result = classify_intent(state)
        
        assert result["intent_type"] == IntentType.FEEDBACK
        assert result["targeted_agents"] == ["doc_synthesizer"]
        assert result["intent_metadata"]["targeted_sub_agents"] == []
        assert result["intent_metadata"]["affected_files"] == []

    def test_pr_comments_with_file_mentions_extracted_correctly(self):
        """File mentions in PR comments should be extracted correctly."""
        state = {
            "task_type": "feedback",
            "agent_feedback": None,
            "pr_review_comments": [{"body": "[File: README.md, Line: 502]: Fix this"}]
        }
        result = classify_intent(state)
        
        assert result["intent_type"] == IntentType.FEEDBACK
        assert "readme" in result["intent_metadata"]["targeted_sub_agents"]
        assert "readme.md" in result["intent_metadata"]["affected_files"]

    def test_non_feedback_intent_has_empty_targeting(self):
        """Non-feedback intents should have empty targeting metadata."""
        state = {
            "task_type": "initialize",
            "agent_feedback": None,
            "pr_review_comments": None
        }
        result = classify_intent(state)
        
        assert result["intent_type"] == IntentType.DATA_QUERY
        assert result["targeted_agents"] == []
        assert result["intent_metadata"]["targeted_sub_agents"] == []
        assert result["intent_metadata"]["affected_files"] == []

    def test_system_query_intent_has_empty_targeting(self):
        """System query intents should have empty targeting metadata."""
        state = {
            "task_type": "status",
            "agent_feedback": None,
            "pr_review_comments": None
        }
        result = classify_intent(state)
        
        assert result["intent_type"] == IntentType.SYSTEM_QUERY
        assert result["targeted_agents"] == []
        assert result["intent_metadata"]["targeted_sub_agents"] == []
        assert result["intent_metadata"]["affected_files"] == []
