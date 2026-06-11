"""
Test suite for custom_markdowns workflow in readmeAgent.

Tests the critical logic:
1. When custom_markdowns is empty, new files should be generated
2. When custom_markdowns is not empty, no new files should be added
3. Proper handling of various edge cases
"""

import pytest
import json
from unittest.mock import AsyncMock, Mock, patch
from typing import Dict, Any, List

from app.agents.DocSynthesizer.nodes import analyse_node
from app.agents.DocSynthesizer.state import DocSynthesizerState


@pytest.fixture
def base_state() -> Dict[str, Any]:
    """Base state with minimal required fields."""
    return {
        "repository_id": "test-repo-123",
        "task_id": "task-456",
        "user_id": "user-789",
        "agent_configs": {
            "readme": {},
            "uml": [],
            "artifact_plan": []
        },
        "retrieved_context": [],
        "messages": [],
        "repository_context": {
            "total_nodes": 100,
            "code_nodes": 50,
            "name": "test-repo",
            "language": "Python",
            "description": "Test repository",
            "tech_stack": ["FastAPI", "PostgreSQL"]
        },
        "task_type": "initialize",
        "added_nodes": [],
        "modified_nodes": [],
        "deleted_nodes": [],
        "files": []
    }


@pytest.fixture
def mock_config() -> Dict[str, Any]:
    """Mock LangGraph config."""
    return {
        "configurable": {
            "llm": AsyncMock(),
            "tools": []
        }
    }


class TestCustomMarkdownsWorkflow:
    """Test suite for custom_markdowns workflow logic."""

    @pytest.fixture
    def mock_llm_response_with_markdown(self) -> Mock:
        """Mock LLM response suggesting markdown files."""
        response = Mock()
        response.content = json.dumps({
            "diagram_specs": [],
            "markdown_files": [
                {
                    "doc_type": "architecture",
                    "file_path": "ARCHITECTURE.md",
                    "title": "Architecture Guide",
                    "rationale": "Repository has complex structure"
                },
                {
                    "doc_type": "contributing",
                    "file_path": "CONTRIBUTING.md",
                    "title": "Contributing Guidelines",
                    "rationale": "Open source project needs contribution guide"
                }
            ]
        })
        return response

    @pytest.fixture
    def mock_llm_response_empty_markdown(self) -> Mock:
        """Mock LLM response with empty markdown_files array."""
        response = Mock()
        response.content = json.dumps({
            "diagram_specs": [],
            "markdown_files": []
        })
        return response

    @pytest.fixture
    def mock_config(self) -> Dict[str, Any]:
        """Mock LangGraph config."""
        return {
            "configurable": {
                "llm": AsyncMock(),
                "tools": []
            }
        }

    @pytest.mark.asyncio
    async def test_empty_custom_markdowns_generates_files(
        self,
        base_state: Dict[str, Any],
        mock_llm_response_with_markdown: Mock,
        mock_config: Dict[str, Any]
    ):
        """
        Test Case 1: When custom_markdowns is empty, system should generate new files.
        
        Expected behavior:
        - LLM is prompted with "Existing Markdown Files: None"
        - LLM suggests 2 markdown files
        - Both files are added to custom_markdowns
        - Files are persisted to DB config
        """
        # Setup: empty custom_markdowns
        base_state["agent_configs"]["readme"]["custom_markdowns"] = []
        
        # Mock LLM to return suggested files
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(
            return_value=mock_llm_response_with_markdown
        )

        # Execute
        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore') as mock_store:
            mock_store.upsert_repository_config = Mock()
            result = await analyse_node(base_state, mock_config)

        # Assertions
        readme_config = result.get("agent_configs", {}).get("readme", {})
        custom_markdowns = readme_config.get("custom_markdowns", [])

        assert len(custom_markdowns) == 2, "Should have 2 markdown files added"
        
        paths = [md.get("path") for md in custom_markdowns]
        assert "ARCHITECTURE.md" in paths, "ARCHITECTURE.md should be added"
        assert "CONTRIBUTING.md" in paths, "CONTRIBUTING.md should be added"
        
        # Verify titles and descriptions are preserved
        arch_md = next(md for md in custom_markdowns if md.get("path") == "ARCHITECTURE.md")
        assert arch_md.get("title") == "Architecture Guide"
        assert "complex structure" in arch_md.get("description", "").lower()

    @pytest.mark.asyncio
    async def test_non_empty_custom_markdowns_ignores_new_files(
        self,
        base_state: Dict[str, Any],
        mock_llm_response_with_markdown: Mock,
        mock_config: Dict[str, Any]
    ):
        """
        Test Case 2: When custom_markdowns is NOT empty, system should NOT add new files.
        
        Expected behavior:
        - LLM is prompted with existing files
        - Even if LLM incorrectly suggests files, they are ignored
        - custom_markdowns remains unchanged
        - Warning is logged
        """
        # Setup: non-empty custom_markdowns
        base_state["agent_configs"]["readme"]["custom_markdowns"] = [
            {"path": "README.md"},
            {"path": "SETUP.md"}
        ]
        base_state["agent_configs"]["artifact_plan"] = [
            {"file_path": "README.md", "type": "readme"},
            {"file_path": "SETUP.md", "type": "setup"}
        ]
        
        # Mock LLM incorrectly returns files even though existing list is not empty
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(
            return_value=mock_llm_response_with_markdown
        )

        # Execute
        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore') as mock_store:
            mock_store.upsert_repository_config = Mock()
            
            # Capture log warnings
            with patch('app.agents.DocSynthesizer.nodes.logger') as mock_logger:
                result = await analyse_node(base_state, mock_config)

        # Assertions
        readme_config = result.get("agent_configs", {}).get("readme", {})
        custom_markdowns = readme_config.get("custom_markdowns", [])

        # Should still have only the original 2 files
        assert len(custom_markdowns) == 2, "Should keep only existing files"
        
        paths = [md.get("path") for md in custom_markdowns]
        assert "README.md" in paths, "Original README.md should be preserved"
        assert "SETUP.md" in paths, "Original SETUP.md should be preserved"
        assert "ARCHITECTURE.md" not in paths, "New files should NOT be added"
        assert "CONTRIBUTING.md" not in paths, "New files should NOT be added"
        
        # Verify warning was logged
        mock_logger.warning.assert_called()
        warning_call = str(mock_logger.warning.call_args)
        assert "Ignoring" in warning_call
        assert "markdown files" in warning_call.lower()

    @pytest.mark.asyncio
    async def test_llm_correctly_returns_empty_when_files_exist(
        self,
        base_state: Dict[str, Any],
        mock_llm_response_empty_markdown: Mock,
        mock_config: Dict[str, Any]
    ):
        """
        Test Case 3: LLM correctly returns empty array when custom_markdowns exists.
        
        Expected behavior:
        - LLM sees existing files in prompt
        - LLM returns empty markdown_files array
        - custom_markdowns remains unchanged
        - No warnings logged
        """
        # Setup: non-empty custom_markdowns
        base_state["agent_configs"]["readme"]["custom_markdowns"] = [
            {"path": "README.md", "title": "Main README"}
        ]
        
        # Mock LLM correctly returns empty array
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(
            return_value=mock_llm_response_empty_markdown
        )

        # Execute
        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore') as mock_store:
            mock_store.upsert_repository_config = Mock()
            
            with patch('app.agents.DocSynthesizer.nodes.logger') as mock_logger:
                result = await analyse_node(base_state, mock_config)

        # Assertions
        readme_config = result.get("agent_configs", {}).get("readme", {})
        custom_markdowns = readme_config.get("custom_markdowns", [])

        assert len(custom_markdowns) == 1, "Should keep only existing file"
        assert custom_markdowns[0]["path"] == "README.md"
        
        # No warning should be logged since LLM behaved correctly
        mock_logger.warning.assert_not_called()

    @pytest.mark.asyncio
    async def test_deduplication_of_paths(
        self,
        base_state: Dict[str, Any],
        mock_config: Dict[str, Any]
    ):
        """
        Test Case 4: System should deduplicate markdown file paths.
        
        Expected behavior:
        - Files from artifact_plan and readme.custom_markdowns are merged
        - Duplicates (case-insensitive) are removed
        - Final list has unique paths
        """
        # Setup: files in both artifact_plan and custom_markdowns
        base_state["agent_configs"]["artifact_plan"] = [
            {"file_path": "README.md", "type": "readme"},
            {"file_path": "setup.md", "type": "setup"}  # lowercase
        ]
        base_state["agent_configs"]["readme"]["custom_markdowns"] = [
            {"path": "readme.md"},  # duplicate, different case
            {"path": "SETUP.MD"},   # duplicate, different case
            {"path": "GUIDE.md"}    # unique
        ]
        
        # Mock LLM returns empty (correct behavior)
        mock_response = Mock()
        mock_response.content = json.dumps({"diagram_specs": [], "markdown_files": []})
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(return_value=mock_response)

        # Execute
        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore'):
            result = await analyse_node(base_state, mock_config)

        # Assertions
        readme_config = result.get("agent_configs", {}).get("readme", {})
        custom_markdowns = readme_config.get("custom_markdowns", [])

        # Should have deduplicated list
        paths = [md.get("path").lower() for md in custom_markdowns]
        assert len(paths) == len(set(paths)), "Paths should be deduplicated"
        
        # All unique files should be present
        assert "readme.md" in paths
        assert "setup.md" in paths
        assert "guide.md" in paths

    @pytest.mark.asyncio
    async def test_none_vs_empty_list_handling(
        self,
        base_state: Dict[str, Any],
        mock_llm_response_with_markdown: Mock,
        mock_config: Dict[str, Any]
    ):
        """
        Test Case 5: Distinguish between None and empty list.
        
        Expected behavior:
        - custom_markdowns: None -> treated as empty, files should be generated
        - custom_markdowns: [] -> treated as empty, files should be generated
        """
        # Test with None
        base_state["agent_configs"]["readme"]["custom_markdowns"] = None
        
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(
            return_value=mock_llm_response_with_markdown
        )

        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore'):
            result = await analyse_node(base_state, mock_config)

        readme_config = result.get("agent_configs", {}).get("readme", {})
        custom_markdowns = readme_config.get("custom_markdowns", [])
        
        assert len(custom_markdowns) == 2, "Should generate files when custom_markdowns is None"

    @pytest.mark.asyncio
    async def test_malformed_llm_response_handling(
        self,
        base_state: Dict[str, Any],
        mock_config: Dict[str, Any]
    ):
        """
        Test Case 6: Handle malformed LLM responses gracefully.
        
        Expected behavior:
        - Invalid JSON is caught
        - System doesn't crash
        - custom_markdowns remains unchanged or empty
        """
        # Setup: empty custom_markdowns
        base_state["agent_configs"]["readme"]["custom_markdowns"] = []
        
        # Mock LLM returns invalid JSON
        mock_response = Mock()
        mock_response.content = "This is not valid JSON {broken}"
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(return_value=mock_response)

        # Execute - should not raise exception
        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore'):
            with patch('app.agents.DocSynthesizer.nodes.logger') as mock_logger:
                result = await analyse_node(base_state, mock_config)

        # Should log warning
        mock_logger.warning.assert_called()
        
        # Should return valid state
        assert "agent_configs" in result

    @pytest.mark.asyncio
    async def test_persistence_to_database(
        self,
        base_state: Dict[str, Any],
        mock_llm_response_with_markdown: Mock,
        mock_config: Dict[str, Any]
    ):
        """
        Test Case 7: Verify files are persisted to database.
        
        Expected behavior:
        - When new files are added, DB is updated
        - artifact_plan is updated
        - readme.custom_markdowns is updated
        """
        base_state["agent_configs"]["readme"]["custom_markdowns"] = []
        
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(
            return_value=mock_llm_response_with_markdown
        )

        # Execute
        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore') as mock_store:
            mock_store.upsert_repository_config = Mock()
            result = await analyse_node(base_state, mock_config)

        # Verify DB update was called
        mock_store.upsert_repository_config.assert_called_once()
        
        # Verify the config passed to DB includes custom_markdowns
        call_args = mock_store.upsert_repository_config.call_args
        updated_config = call_args[0][1]  # Second argument is the config
        
        assert "readme" in updated_config
        assert "custom_markdowns" in updated_config["readme"]
        assert len(updated_config["readme"]["custom_markdowns"]) == 2

    @pytest.mark.asyncio
    async def test_update_mode_with_existing_files(
        self,
        base_state: Dict[str, Any],
        mock_llm_response_empty_markdown: Mock,
        mock_config: Dict[str, Any]
    ):
        """
        Test Case 8: Update mode should respect existing custom_markdowns.
        
        Expected behavior:
        - In update mode with existing files, no new files added
        - LLM should return empty array
        - Existing files preserved
        """
        base_state["agent_configs"]["readme"]["custom_markdowns"] = [
            {"path": "ARCHITECTURE.md", "title": "Architecture"}
        ]
        base_state["task_type"] = "update"
        base_state["files"] = [{"path": "src/main.py", "status": "modified"}]
        
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(
            return_value=mock_llm_response_empty_markdown
        )

        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore'):
            result = await analyse_node(base_state, mock_config)

        readme_config = result.get("agent_configs", {}).get("readme", {})
        custom_markdowns = readme_config.get("custom_markdowns", [])
        
        assert len(custom_markdowns) == 1
        assert custom_markdowns[0]["path"] == "ARCHITECTURE.md"


class TestPromptGeneration:
    """Test that the prompt correctly communicates the rules to the LLM."""

    def test_prompt_mentions_empty_existing_files(self):
        """Verify prompt clearly states behavior when existing files is empty."""
        from app.agents.DocSynthesizer.prompts import build_analyse_requirements_prompt
        
        prompt = build_analyse_requirements_prompt(
            repo_name="test-repo",
            language="Python",
            description="Test repo",
            tech_stack="FastAPI, PostgreSQL",
            clusters_info="Module A, Module B",
            modules_info="app/, tests/",
            task_type="generate",
            added_nodes_info="None",
            modified_nodes_info="None",
            deleted_nodes_info="None",
            files_info="src/main.py",
            existing_diagram_specs="None",
            existing_markdown_files="None"
        )
        
        # Verify key instructions are present
        assert "Existing Markdown Files" in prompt
        assert "EMPTY" in prompt or "None" in prompt
        assert "MUST suggest" in prompt or "should suggest" in prompt.lower()

    def test_prompt_mentions_non_empty_existing_files(self):
        """Verify prompt clearly states behavior when existing files exist."""
        from app.agents.DocSynthesizer.prompts import build_analyse_requirements_prompt
        
        existing_files = json.dumps(["README.md", "ARCHITECTURE.md"])
        
        prompt = build_analyse_requirements_prompt(
            repo_name="test-repo",
            language="Python",
            description="Test repo",
            tech_stack="FastAPI, PostgreSQL",
            clusters_info="Module A, Module B",
            modules_info="app/, tests/",
            task_type="generate",
            added_nodes_info="None",
            modified_nodes_info="None",
            deleted_nodes_info="None",
            files_info="src/main.py",
            existing_diagram_specs="None",
            existing_markdown_files=existing_files
        )
        
        # Verify key instructions are present
        assert "Existing Markdown Files" in prompt
        assert "NOT EMPTY" in prompt or existing_files in prompt
        assert "EMPTY array []" in prompt or "return an EMPTY" in prompt.lower()


class TestEdgeCases:
    """Test edge cases and boundary conditions."""

    @pytest.mark.asyncio
    async def test_very_large_markdown_file_list(
        self,
        base_state: Dict[str, Any],
        mock_config: Dict[str, Any]
    ):
        """Test handling of repos with many existing markdown files."""
        # Setup: 50 existing markdown files
        base_state["agent_configs"]["readme"]["custom_markdowns"] = [
            {"path": f"docs/MODULE_{i}.md"} for i in range(50)
        ]
        
        mock_response = Mock()
        mock_response.content = json.dumps({"diagram_specs": [], "markdown_files": []})
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(return_value=mock_response)

        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore'):
            result = await analyse_node(base_state, mock_config)

        readme_config = result.get("agent_configs", {}).get("readme", {})
        custom_markdowns = readme_config.get("custom_markdowns", [])
        
        assert len(custom_markdowns) == 50, "All existing files should be preserved"

    @pytest.mark.asyncio
    async def test_special_characters_in_paths(
        self,
        base_state: Dict[str, Any],
        mock_config: Dict[str, Any]
    ):
        """Test handling of markdown paths with special characters."""
        base_state["agent_configs"]["readme"]["custom_markdowns"] = []
        
        mock_response = Mock()
        mock_response.content = json.dumps({
            "diagram_specs": [],
            "markdown_files": [
                {"file_path": "docs/README-zh_CN.md", "title": "Chinese README", "rationale": "i18n"},
                {"file_path": "docs/GUIDE (v2).md", "title": "Guide v2", "rationale": "versioned"}
            ]
        })
        mock_config["configurable"]["llm"].ainvoke = AsyncMock(return_value=mock_response)

        with patch('app.infrastructure.persistence.relational_db.repository_store.RepositoryStore'):
            result = await analyse_node(base_state, mock_config)

        readme_config = result.get("agent_configs", {}).get("readme", {})
        custom_markdowns = readme_config.get("custom_markdowns", [])
        
        assert len(custom_markdowns) == 2
        paths = [md.get("path") for md in custom_markdowns]
        assert "docs/README-zh_CN.md" in paths
        assert "docs/GUIDE (v2).md" in paths


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s"])
