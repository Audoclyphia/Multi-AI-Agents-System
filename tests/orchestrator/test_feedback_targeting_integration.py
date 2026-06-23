"""Integration test for end-to-end feedback targeting flow.

Tests the complete flow from PR review feedback through intent classification,
orchestrator targeting, to DocSynthesizer sub-agent selection.
"""

import pytest
from unittest.mock import Mock, AsyncMock, patch
from app.agents.orchestrator.intent_classifier import classify_intent, IntentType
from app.agents.orchestrator.nodes import feedback_prep_node, _run_doc_synthesizer
from app.agents.DocSynthesizer.nodes import plan_node
from app.agents.DocSynthesizer.state import DocSynthesizerState


class TestFeedbackTargetingIntegration:
    """Integration tests for feedback targeting through the full stack."""

    @pytest.mark.asyncio
    async def test_readme_feedback_targets_only_readme_sub_agent(self):
        """Feedback on README.md should target only readme sub-agent in DocSynthesizer."""
        # Simulate state with PR review feedback on README.md
        state = {
            "repository_id": "test-org/test-repo",
            "task_id": "test-task-123",
            "user_id": "test-user",
            "task_type": "regenerate",
            "targeted_agents": ["doc_synthesizer"],
            "agent_feedback": {
                "feedback": "[File: README.md, Line: 502]: Fix the badge formatting"
            },
            "pr_review_comments": None,
            "task_data": {
                "project_id": "test-project",
                "added": [],
                "modified": [],
                "deleted": [],
                "files": []
            },
            "documentation_config": {},
            "intent_metadata": {}
        }

        # Step 1: Classify intent (should extract affected files and map to sub-agents)
        intent_result = classify_intent(state)
        
        assert intent_result["intent_type"] == IntentType.FEEDBACK
        assert intent_result["targeted_agents"] == ["doc_synthesizer"]
        assert "readme" in intent_result["intent_metadata"]["targeted_sub_agents"]
        assert "readme.md" in intent_result["intent_metadata"]["affected_files"]

        # Step 2: Update state with intent metadata
        state["intent_metadata"] = intent_result["intent_metadata"]

        # Step 3: Simulate feedback_prep_node passing targeting to DocSynthesizer
        # (In real flow, this happens via _run_doc_synthesizer)
        targeted_sub_agents = state["intent_metadata"]["targeted_sub_agents"]
        affected_files = state["intent_metadata"]["affected_files"]
        
        assert targeted_sub_agents == ["readme"]
        assert affected_files == ["readme.md"]

        # Step 4: Simulate DocSynthesizer plan_node with targeting
        doc_state = DocSynthesizerState(
            task_type="update",
            repository_context={},
            agent_configs={},
            diagram_specs=[],
            targeted_sub_agents=targeted_sub_agents,
            affected_files=affected_files
        )
        
        config = {
            "configurable": {
                "sub_agents": {
                    "readme": Mock(),
                    "diagrams": Mock(),
                    "api": Mock(),
                    "comments": Mock()
                },
                "canonical_order": ["readme", "diagrams", "api", "comments"]
            }
        }

        # Mock _should_run_agent to return True for all agents
        with patch('app.agents.DocSynthesizer.nodes._should_run_agent', return_value=True):
            plan_result = await plan_node(doc_state, config)
        
        # Verify only readme is planned
        planned = plan_result["planned_agents"]
        assert planned == ["readme"]
        assert "diagrams" not in planned
        assert "api" not in planned
        assert "comments" not in planned

    @pytest.mark.asyncio
    async def test_api_feedback_targets_only_api_sub_agent(self):
        """Feedback on api_documentation.yaml should target only api agent."""
        state = {
            "repository_id": "test-org/test-repo",
            "task_id": "test-task-123",
            "user_id": "test-user",
            "task_type": "regenerate",
            "targeted_agents": ["doc_synthesizer"],
            "agent_feedback": {
                "feedback": "[File: api_documentation.yaml, Line: 10]: Missing endpoint documentation"
            },
            "pr_review_comments": None,
            "task_data": {
                "project_id": "test-project",
                "added": [],
                "modified": [],
                "deleted": [],
                "files": []
            },
            "documentation_config": {},
            "intent_metadata": {}
        }

        intent_result = classify_intent(state)
        state["intent_metadata"] = intent_result["intent_metadata"]
        
        assert "api" in intent_result["intent_metadata"]["targeted_sub_agents"]
        assert "api_documentation.yaml" in intent_result["intent_metadata"]["affected_files"]

        doc_state = DocSynthesizerState(
            task_type="update",
            repository_context={},
            agent_configs={},
            diagram_specs=[],
            targeted_sub_agents=state["intent_metadata"]["targeted_sub_agents"],
            affected_files=state["intent_metadata"]["affected_files"]
        )
        
        config = {
            "configurable": {
                "sub_agents": {
                    "readme": Mock(),
                    "diagrams": Mock(),
                    "api": Mock(),
                    "comments": Mock()
                },
                "canonical_order": ["readme", "diagrams", "api", "comments"]
            }
        }

        with patch('app.agents.DocSynthesizer.nodes._should_run_agent', return_value=True):
            plan_result = await plan_node(doc_state, config)
        
        planned = plan_result["planned_agents"]
        assert planned == ["api"]
        assert "readme" not in planned
        assert "diagrams" not in planned

    @pytest.mark.asyncio
    async def test_multiple_files_target_multiple_sub_agents(self):
        """Feedback on multiple files should target multiple sub-agents."""
        state = {
            "repository_id": "test-org/test-repo",
            "task_id": "test-task-123",
            "user_id": "test-user",
            "task_type": "regenerate",
            "targeted_agents": ["doc_synthesizer"],
            "agent_feedback": {
                "feedback": """
                [File: README.md, Line: 502]: Fix readme
                [File: architecture.mmd, Line: 5]: Fix diagram
                """
            },
            "pr_review_comments": None,
            "task_data": {
                "project_id": "test-project",
                "added": [],
                "modified": [],
                "deleted": [],
                "files": []
            },
            "documentation_config": {},
            "intent_metadata": {}
        }

        intent_result = classify_intent(state)
        state["intent_metadata"] = intent_result["intent_metadata"]
        
        targeted_sub_agents = set(intent_result["intent_metadata"]["targeted_sub_agents"])
        assert targeted_sub_agents == {"readme", "diagrams"}

        doc_state = DocSynthesizerState(
            task_type="update",
            repository_context={},
            agent_configs={},
            diagram_specs=[],
            targeted_sub_agents=intent_result["intent_metadata"]["targeted_sub_agents"],
            affected_files=intent_result["intent_metadata"]["affected_files"]
        )
        
        config = {
            "configurable": {
                "sub_agents": {
                    "readme": Mock(),
                    "diagrams": Mock(),
                    "api": Mock(),
                    "comments": Mock()
                },
                "canonical_order": ["readme", "diagrams", "api", "comments"]
            }
        }

        with patch('app.agents.DocSynthesizer.nodes._should_run_agent', return_value=True):
            plan_result = await plan_node(doc_state, config)
        
        planned = plan_result["planned_agents"]
        assert set(planned) == {"readme", "diagrams"}
        assert "api" not in planned
        assert "comments" not in planned

    @pytest.mark.asyncio
    async def test_no_file_mentions_targets_all_agents(self):
        """Feedback without file mentions should target all agents (normal behavior)."""
        state = {
            "repository_id": "test-org/test-repo",
            "task_id": "test-task-123",
            "user_id": "test-user",
            "task_type": "regenerate",
            "targeted_agents": ["doc_synthesizer"],
            "agent_feedback": {
                "feedback": "The documentation is too verbose overall."
            },
            "pr_review_comments": None,
            "task_data": {
                "project_id": "test-project",
                "added": [],
                "modified": [],
                "deleted": [],
                "files": []
            },
            "documentation_config": {},
            "intent_metadata": {}
        }

        intent_result = classify_intent(state)
        state["intent_metadata"] = intent_result["intent_metadata"]
        
        # No specific sub-agents targeted
        assert intent_result["intent_metadata"]["targeted_sub_agents"] == []
        assert intent_result["intent_metadata"]["affected_files"] == []

        doc_state = DocSynthesizerState(
            task_type="update",
            repository_context={},
            agent_configs={},
            diagram_specs=[],
            targeted_sub_agents=[],
            affected_files=[]
        )
        
        config = {
            "configurable": {
                "sub_agents": {
                    "readme": Mock(),
                    "diagrams": Mock(),
                    "api": Mock(),
                    "comments": Mock()
                },
                "canonical_order": ["readme", "diagrams", "api", "comments"]
            }
        }

        with patch('app.agents.DocSynthesizer.nodes._should_run_agent', return_value=True):
            plan_result = await plan_node(doc_state, config)
        
        # All agents should be planned (normal behavior)
        planned = plan_result["planned_agents"]
        assert set(planned) == {"readme", "diagrams", "api", "comments"}

    @pytest.mark.asyncio
    async def test_targeted_agent_filtered_by_should_run_agent(self):
        """Targeted sub-agent should be filtered if _should_run_agent returns False."""
        state = {
            "repository_id": "test-org/test-repo",
            "task_id": "test-task-123",
            "user_id": "test-user",
            "task_type": "regenerate",
            "targeted_agents": ["doc_synthesizer"],
            "agent_feedback": {
                "feedback": "[File: README.md, Line: 502]: Fix readme"
            },
            "pr_review_comments": None,
            "task_data": {
                "project_id": "test-project",
                "added": [],
                "modified": [],
                "deleted": [],
                "files": []
            },
            "documentation_config": {},
            "intent_metadata": {}
        }

        intent_result = classify_intent(state)
        state["intent_metadata"] = intent_result["intent_metadata"]

        doc_state = DocSynthesizerState(
            task_type="update",
            repository_context={"has_api": False},  # Simulate repo without API
            agent_configs={},
            diagram_specs=[],
            targeted_sub_agents=intent_result["intent_metadata"]["targeted_sub_agents"],
            affected_files=intent_result["intent_metadata"]["affected_files"]
        )
        
        config = {
            "configurable": {
                "sub_agents": {
                    "readme": Mock(),
                    "diagrams": Mock(),
                    "api": Mock(),
                    "comments": Mock()
                },
                "canonical_order": ["readme", "diagrams", "api", "comments"]
            }
        }

        # Mock _should_run_agent to filter out readme (edge case)
        def mock_should_run_agent(name, repo_ctx, state):
            return name != "readme"  # Filter out readme

        with patch('app.agents.DocSynthesizer.nodes._should_run_agent', side_effect=mock_should_run_agent):
            plan_result = await plan_node(doc_state, config)
        
        # readme should be filtered out even though targeted
        planned = plan_result["planned_agents"]
        assert "readme" not in planned

    @pytest.mark.asyncio
    async def test_unregistered_targeted_agent_skipped_with_warning(self):
        """Targeted sub-agent not registered should be skipped with warning."""
        state = {
            "repository_id": "test-org/test-repo",
            "task_id": "test-task-123",
            "user_id": "test-user",
            "task_type": "regenerate",
            "targeted_agents": ["doc_synthesizer"],
            "agent_feedback": {
                "feedback": "[File: README.md, Line: 502]: Fix readme"
            },
            "pr_review_comments": None,
            "task_data": {
                "project_id": "test-project",
                "added": [],
                "modified": [],
                "deleted": [],
                "files": []
            },
            "documentation_config": {},
            "intent_metadata": {}
        }

        intent_result = classify_intent(state)
        state["intent_metadata"] = intent_result["intent_metadata"]

        doc_state = DocSynthesizerState(
            task_type="update",
            repository_context={},
            agent_configs={},
            diagram_specs=[],
            targeted_sub_agents=intent_result["intent_metadata"]["targeted_sub_agents"],
            affected_files=intent_result["intent_metadata"]["affected_files"]
        )
        
        # Don't register readme agent
        config = {
            "configurable": {
                "sub_agents": {
                    "diagrams": Mock(),
                    "api": Mock(),
                    "comments": Mock()
                },
                "canonical_order": ["readme", "diagrams", "api", "comments"]
            }
        }

        with patch('app.agents.DocSynthesizer.nodes._should_run_agent', return_value=True):
            plan_result = await plan_node(doc_state, config)
        
        # readme should be skipped (not registered)
        planned = plan_result["planned_agents"]
        assert "readme" not in planned
