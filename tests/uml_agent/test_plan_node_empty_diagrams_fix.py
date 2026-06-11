"""
Test for the critical bug fix in plan_node diagram config conversion.

BUG: When agent_configs["diagrams"] = {"diagrams": {}} (empty but present),
     the condition `"diagrams" not in agent_configs` is False,
     so the conversion from diagram_specs never happens.

FIX: Check if existing_diagrams dict is empty, not just if key is missing.
"""

import pytest
from typing import Dict, Any
from app.agents.DocSynthesizer.nodes import plan_node


class TestPlanNodeEmptyDiagramsFix:
    """
    Test that plan_node correctly converts diagram_specs to agent_configs["diagrams"]
    even when agent_configs["diagrams"] is present but empty.
    """

    @pytest.fixture
    def state_with_empty_diagrams_config(self):
        """
        Simulates the exact scenario from user's bug report:
        - diagram_specs populated from DB (has 2 diagrams)
        - agent_configs["diagrams"] = {"diagrams": {}} (present but empty)
        - "diagrams" is in planned agents
        
        Expected: plan_node should detect empty config and convert specs.
        """
        return {
            "repository_id": "test-repo",
            "task_id": "test-task",
            "task_type": "initialize",
            "repository_context": {
                "name": "test-repo",
                "main_languages": ["Python"],
                "has_api": True,
            },
            "diagram_specs": [
                {
                    "label": "System Architecture",
                    "description": "High-level architecture",
                    "diagram_type": "architecture",
                },
                {
                    "label": "Class Hierarchy",
                    "description": "Class diagram of shapes module",
                    "diagram_type": "class",
                },
            ],
            "agent_configs": {
                "readme": {"goal": "get_started_fast"},
                # THIS IS THE BUG: diagrams key exists but inner diagrams dict is empty
                "diagrams": {"diagrams": {}},
            },
        }

    @pytest.fixture
    def mock_config(self):
        """Mock LangGraph config with agents and canonical order."""
        return {
            "configurable": {
                "sub_agents": {
                    "readme": "mock_readme_agent",
                    "diagrams": "mock_diagrams_agent",
                    "api": "mock_api_agent",
                },
                "canonical_order": ["readme", "diagrams", "api"],
            }
        }

    async def test_empty_diagrams_config_gets_populated(
        self, state_with_empty_diagrams_config, mock_config
    ):
        """
        Core bug fix test: When diagrams config is empty but present,
        plan_node should still convert diagram_specs.
        
        This is the exact scenario the user reported.
        """
        result = await plan_node(state_with_empty_diagrams_config, mock_config)

        # Verify planned agents includes diagrams
        assert "diagrams" in result["planned_agents"]

        # CRITICAL: agent_configs["diagrams"]["diagrams"] should now be populated
        assert "agent_configs" in result
        assert "diagrams" in result["agent_configs"]
        diagrams_config = result["agent_configs"]["diagrams"]
        
        # The inner "diagrams" dict should now have entries
        assert "diagrams" in diagrams_config
        inner_diagrams = diagrams_config["diagrams"]
        assert len(inner_diagrams) == 2, "Should have converted both diagram_specs"
        
        # Verify the keys match expected format
        expected_keys = ["architecture_system_architecture", "class_class_hierarchy"]
        for key in expected_keys:
            assert key in inner_diagrams, f"Missing diagram key: {key}"

    async def test_missing_diagrams_config_gets_populated(self, mock_config):
        """
        Original scenario: diagrams not in agent_configs at all.
        This should still work (regression test).
        """
        state = {
            "repository_id": "test-repo",
            "task_id": "test-task",
            "task_type": "initialize",
            "repository_context": {"name": "test-repo", "main_languages": ["Python"]},
            "diagram_specs": [
                {
                    "label": "Flow Diagram",
                    "description": "User flow",
                    "diagram_type": "sequence",
                }
            ],
            "agent_configs": {
                "readme": {"goal": "get_started_fast"},
                # diagrams key completely missing
            },
        }

        result = await plan_node(state, mock_config)

        assert "diagrams" in result["planned_agents"]
        assert "diagrams" in result["agent_configs"]
        diagrams_config = result["agent_configs"]["diagrams"]["diagrams"]
        assert len(diagrams_config) == 1
        assert "sequence_flow_diagram" in diagrams_config

    async def test_populated_diagrams_config_not_overwritten(self, mock_config):
        """
        When user explicitly provides diagram config, don't overwrite it.
        """
        state = {
            "repository_id": "test-repo",
            "task_id": "test-task",
            "task_type": "initialize",
            "repository_context": {"name": "test-repo", "main_languages": ["Python"]},
            "diagram_specs": [
                {"label": "Spec Diagram", "description": "From DB", "diagram_type": "class"}
            ],
            "agent_configs": {
                "readme": {"goal": "get_started_fast"},
                # User explicitly configured diagrams - should NOT be overwritten
                "diagrams": {
                    "diagrams": {
                        "custom_key": {
                            "type": "architecture",
                            "title": "Custom",
                            "description": "User's custom diagram",
                        }
                    }
                },
            },
        }

        result = await plan_node(state, mock_config)

        # Original config should be preserved
        diagrams_config = result["agent_configs"]["diagrams"]["diagrams"]
        assert "custom_key" in diagrams_config
        assert diagrams_config["custom_key"]["title"] == "Custom"
        
        # Should NOT have added the spec diagram
        assert "class_spec_diagram" not in diagrams_config

    async def test_no_specs_no_conversion(self, mock_config):
        """
        When diagram_specs is empty or None, don't populate config.
        """
        state = {
            "repository_id": "test-repo",
            "task_id": "test-task",
            "task_type": "initialize",
            "repository_context": {"name": "test-repo", "main_languages": ["Python"]},
            "diagram_specs": [],  # Empty specs
            "agent_configs": {
                "readme": {"goal": "get_started_fast"},
                "diagrams": {"diagrams": {}},
            },
        }

        result = await plan_node(state, mock_config)

        # Should remain empty since no specs to convert
        diagrams_config = result["agent_configs"]["diagrams"]["diagrams"]
        assert len(diagrams_config) == 0

    async def test_diagrams_not_planned_no_conversion(self, mock_config):
        """
        When diagrams agent is not in planned agents, don't populate config.
        """
        # Mock config that excludes diagrams from canonical order
        config_no_diagrams = {
            "configurable": {
                "sub_agents": {
                    "readme": "mock_readme_agent",
                    # diagrams intentionally missing
                },
                "canonical_order": ["readme"],  # Only readme
            }
        }
        
        state = {
            "repository_id": "test-repo",
            "task_id": "test-task",
            "task_type": "initialize",
            "repository_context": {"name": "test-repo", "main_languages": ["Python"]},
            "diagram_specs": [
                {"label": "Test", "description": "Test diagram", "diagram_type": "class"}
            ],
            "agent_configs": {
                "readme": {"goal": "get_started_fast"},
                "diagrams": {"diagrams": {}},
            },
        }

        result = await plan_node(state, config_no_diagrams)

        # diagrams should not be in planned
        assert "diagrams" not in result["planned_agents"]
        
        # Config should remain empty since diagrams not planned
        diagrams_config = result["agent_configs"]["diagrams"]["diagrams"]
        assert len(diagrams_config) == 0

    async def test_user_scenario_exact_reproduction(self, mock_config):
        """
        Exact reproduction of user's reported scenario:
        
        Before: {"uml": [2 specs...], "diagrams": {"diagrams": {}}}
        After: plan_node should convert uml specs to diagrams.diagrams
        
        User reported seeing warning: "fan_out_node: no diagrams configured"
        This was because agent_configs["diagrams"]["diagrams"] was empty.
        """
        # This is the exact state structure from user's log
        user_state = {
            "repository_id": "shape-manager-repo",
            "task_id": "doc-generation-task",
            "task_type": "initialize",
            "repository_context": {
                "name": "Shape Manager",
                "main_languages": ["Python"],
                "has_api": True,
            },
            # From user's log: config AFTER analyse_node has uml populated
            "diagram_specs": [
                {
                    "label": "System Architecture",
                    "description": "High-level architecture of the Shape Manager application showing the FastAPI server, API routes, shape classes, ShapeManager, and main entry point, along with their relationships.",
                    "diagram_type": "architecture",
                },
                {
                    "label": "Shapes Module Class Hierarchy",
                    "description": "Class diagram of the shapes module (shapes.py) and ShapeManager, showing the inheritance of Shape, Circle, Rectangle, Triangle, and their methods.",
                    "diagram_type": "class",
                },
            ],
            # From user's log: "diagrams": {"diagrams": {}} (present but empty)
            "agent_configs": {
                "readme": {
                    "goal": "get_started_fast",
                    "tone": "formal",
                    "audience": "users",
                    "sections": ["title_description", "project_overview", "features"],
                    "custom_markdowns": [
                        {"path": "shapes/SHAPES.md", "title": "Shapes Guide"},
                        {"path": "api/API.md", "title": "APIs"},
                    ],
                },
                "diagrams": {"diagrams": {}},  # BUG: present but empty
            },
        }

        result = await plan_node(user_state, mock_config)

        # After plan_node, diagrams config should be populated
        assert "agent_configs" in result
        assert "diagrams" in result["agent_configs"]
        
        diagrams_config = result["agent_configs"]["diagrams"]
        assert "diagrams" in diagrams_config
        
        inner_diagrams = diagrams_config["diagrams"]
        
        # Should have converted both specs
        assert len(inner_diagrams) == 2, (
            f"Expected 2 diagrams after conversion, got {len(inner_diagrams)}. "
            f"Keys: {list(inner_diagrams.keys())}"
        )
        
        # Verify correct keys generated
        assert "architecture_system_architecture" in inner_diagrams
        assert "class_shapes_module_class_hierarchy" in inner_diagrams
        
        # Verify structure of converted config
        arch_config = inner_diagrams["architecture_system_architecture"]
        assert arch_config["type"] == "architecture"
        assert arch_config["title"] == "System Architecture"
        assert "FastAPI" in arch_config["description"]
        
        # This state would now flow to _invoke_diagrams correctly
        # and fan_out_node would see the populated config instead of empty


class TestPlanNodeDiagramPlaceholders:
    """
    Test that diagram placeholders are correctly built for README.
    These should work independently of the config conversion.
    """

    @pytest.fixture
    def mock_config(self):
        return {
            "configurable": {
                "sub_agents": {
                    "readme": "mock_readme_agent",
                    "diagrams": "mock_diagrams_agent",
                },
                "canonical_order": ["readme", "diagrams"],
            }
        }

    async def test_diagram_placeholders_built_for_readme(self, mock_config):
        """
        When both readme and diagrams are planned, build placeholders.
        """
        state = {
            "repository_id": "test-repo",
            "task_id": "test-task",
            "task_type": "initialize",
            "repository_context": {"name": "test-repo", "main_languages": ["Python"]},
            "diagram_specs": [
                {"label": "Architecture", "description": "Arch diagram", "diagram_type": "architecture"}
            ],
            "agent_configs": {},
        }

        result = await plan_node(state, mock_config)

        # Should have diagram_placeholders
        assert "diagram_placeholders" in result
        assert len(result["diagram_placeholders"]) == 1
        
        placeholder = result["diagram_placeholders"][0]
        assert "key" in placeholder
        assert "markdown" in placeholder
        assert "path" in placeholder
        
        # README config should include placeholders
        readme_config = result["agent_configs"]["readme"]
        assert "diagram_placeholders" in readme_config
        assert len(readme_config["diagram_placeholders"]) == 1
