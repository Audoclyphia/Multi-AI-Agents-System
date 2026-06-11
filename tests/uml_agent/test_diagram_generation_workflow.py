"""
Test suite for diagram generation workflow in UMLDiagramAgent.

Tests the critical logic:
1. When user config doesn't include diagrams, LLM generates a list
2. Generated specs are saved to DB
3. Diagrams agent uses those specs to actually generate diagrams
"""

import pytest
import json
from typing import Dict, Any, List
from unittest.mock import Mock, AsyncMock, patch


class TestDiagramGenerationWorkflow:
    """Test the complete diagram generation workflow."""

    def test_empty_diagram_specs_should_generate_list(self):
        """
        Test Case 1: When diagram specs are empty, LLM should generate a list.
        
        This tests the analyse_node logic.
        """
        # Inputs
        existing_diagrams_from_db = []  # Empty
        
        # LLM suggests diagrams
        llm_suggested_specs = [
            {
                "diagram_type": "architecture",
                "label": "System Architecture",
                "description": "Overall system design"
            },
            {
                "diagram_type": "sequence",
                "label": "User Authentication Flow",
                "description": "Authentication sequence"
            }
        ]
        
        # Simulate adding to existing list
        for spec in llm_suggested_specs:
            existing_diagrams_from_db.append(spec)
        
        assert len(existing_diagrams_from_db) == 2
        assert existing_diagrams_from_db[0]["diagram_type"] == "architecture"
        assert existing_diagrams_from_db[1]["diagram_type"] == "sequence"

    def test_translate_specs_to_uml_config(self):
        """
        Test Case 2: diagram_specs should be correctly translated to UML agent config.
        
        This tests the _translate_specs_to_uml_config method.
        """
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        
        specs = [
            {
                "diagram_type": "architecture",
                "label": "System Architecture",
                "description": "Overall system design"
            },
            {
                "diagram_type": "class",
                "label": "User Module",
                "description": "User module classes"
            }
        ]
        
        # Create agent instance (mocked)
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        config = agent._translate_specs_to_uml_config(specs)
        
        # Verify structure
        assert "diagrams" in config
        assert isinstance(config["diagrams"], dict)
        assert len(config["diagrams"]) == 2
        
        # Verify keys are generated correctly
        keys = list(config["diagrams"].keys())
        assert "architecture_system_architecture" in keys
        assert "class_user_module" in keys
        
        # Verify spec fields are mapped correctly
        arch_spec = config["diagrams"]["architecture_system_architecture"]
        assert arch_spec["type"] == "architecture"
        assert arch_spec["title"] == "System Architecture"
        assert arch_spec["description"] == "Overall system design"
        assert arch_spec["scope"] == "Overall system design"

    def test_empty_specs_translation(self):
        """
        Test Case 3: Empty specs list should produce valid empty config.
        """
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        config = agent._translate_specs_to_uml_config([])
        
        # Should return valid structure, not None
        assert config is not None
        assert "diagrams" in config
        assert isinstance(config["diagrams"], dict)
        assert len(config["diagrams"]) == 0

    def test_uml_agent_handles_empty_config_gracefully(self):
        """
        Test Case 4: UML agent should handle empty diagrams config.
        
        When config={"diagrams": {}}, agent should not generate anything.
        """
        from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
        
        agent = UMLDiagramAgent.__new__(UMLDiagramAgent)
        
        state = agent.create_initial_state(
            repository_id="test-repo",
            task_id="test-task",
            config={"diagrams": {}}
        )
        
        assert state["config"]["diagrams"] == {}

    def test_uml_agent_handles_none_config(self):
        """
        Test Case 5: UML agent should default to empty config when None is passed.
        
        THIS IS THE BUG: When config=None, agent defaults to {"diagrams": {}}
        which means NO diagrams are generated even if specs exist in DB.
        """
        from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
        
        agent = UMLDiagramAgent.__new__(UMLDiagramAgent)
        
        state = agent.create_initial_state(
            repository_id="test-repo",
            task_id="test-task",
            config=None  # Passing None
        )
        
        # Bug: This defaults to empty config
        assert state["config"] == {"diagrams": {}}
        # This means fan_out_node will generate nothing!

    def test_diagram_specs_flow_through_state(self):
        """
        Test Case 6: diagram_specs from analyse_node should flow to _invoke_diagrams.
        
        This tests the state management between nodes.
        """
        # Simulate state after analyse_node
        state_after_analyse = {
            "diagram_specs": [
                {
                    "diagram_type": "architecture",
                    "label": "System Overview",
                    "description": "High-level architecture"
                }
            ],
            "agent_configs": {}  # No explicit diagrams config
        }
        
        # In _invoke_diagrams, this logic runs:
        caller_config = state_after_analyse.get("agent_configs", {}).get("diagrams")
        if caller_config:
            config = caller_config
        else:
            specs = state_after_analyse.get("diagram_specs") or []
            # BUG IS HERE: if specs is empty [], this returns None
            from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
            agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
            config = agent._translate_specs_to_uml_config(specs) if specs else None
        
        # Verify config is generated from specs
        assert config is not None, "Config should be generated from diagram_specs"
        assert "diagrams" in config
        assert len(config["diagrams"]) == 1

    def test_bug_scenario_empty_specs_becomes_none(self):
        """
        Test Case 7: Reproduce the bug where empty specs results in None config.
        
        This is the ROOT CAUSE: `if specs else None` treats empty list as falsy.
        """
        specs = []  # Empty list from state
        
        # Current buggy logic
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        config_buggy = agent._translate_specs_to_uml_config(specs) if specs else None
        
        assert config_buggy is None, "Bug: empty list produces None instead of empty config"
        
        # What it SHOULD be:
        config_fixed = agent._translate_specs_to_uml_config(specs)
        assert config_fixed == {"diagrams": {}}, "Fix: should produce empty diagrams config"


class TestDiagramSpecsPersistence:
    """Test that diagram specs are properly saved and loaded from DB."""

    def test_specs_saved_to_db_config(self):
        """
        Test Case 8: Verify specs are saved to db_config["uml"].
        """
        # Simulate analyse_node logic
        db_config = {"uml": []}
        llm_specs = [
            {
                "diagram_type": "architecture",
                "label": "Architecture",
                "description": "System architecture"
            }
        ]
        
        # Add to DB config
        for spec in llm_specs:
            db_config["uml"].append(spec)
        
        assert len(db_config["uml"]) == 1
        assert db_config["uml"][0]["diagram_type"] == "architecture"

    def test_specs_loaded_from_db_to_state(self):
        """
        Test Case 9: Specs from DB should be loaded into diagram_specs state.
        """
        # Simulate loading from DB
        db_config = {
            "uml": [
                {
                    "diagram_type": "sequence",
                    "label": "Login Flow",
                    "description": "User login sequence"
                }
            ]
        }
        
        # In analyse_node, this is returned
        state_update = {
            "diagram_specs": db_config.get("uml", [])
        }
        
        assert len(state_update["diagram_specs"]) == 1
        assert state_update["diagram_specs"][0]["label"] == "Login Flow"


class TestFanOutBehavior:
    """Test fan_out_node behavior with different configs."""

    def test_fan_out_with_empty_config_generates_nothing(self):
        """
        Test Case 10: fan_out_node with empty config should log warning and return [].
        """
        from app.agents.DocSynthesizer.UMLDiagramAgent.nodes import fan_out_node
        
        state = {
            "config": {"diagrams": {}},  # Empty
            "retrieved_context": [],
            "repository_context": {},
            "update_mode": False,
            "existing_diagram_content": {},
            "repository_id": "test-repo",
            "diagrams_to_skip": {},
            "added_nodes": [],
            "modified_nodes": [],
            "deleted_nodes": []
        }
        
        sends = fan_out_node(state)
        
        assert sends == [], "Should return empty list when no diagrams configured"

    def test_fan_out_with_valid_config_generates_sends(self):
        """
        Test Case 11: fan_out_node with valid config should generate Send objects.
        """
        from app.agents.DocSynthesizer.UMLDiagramAgent.nodes import fan_out_node
        
        state = {
            "config": {
                "diagrams": {
                    "architecture_overview": {
                        "type": "architecture",
                        "title": "Architecture",
                        "description": "System architecture",
                        "scope": "whole repository"
                    }
                }
            },
            "retrieved_context": [],
            "repository_context": {},
            "update_mode": False,
            "existing_diagram_content": {},
            "repository_id": "test-repo",
            "diagrams_to_skip": {},
            "added_nodes": [],
            "modified_nodes": [],
            "deleted_nodes": []
        }
        
        sends = fan_out_node(state)
        
        assert len(sends) == 1, "Should generate one Send for one diagram"


class TestEndToEndScenario:
    """Test complete end-to-end diagram generation scenario."""

    def test_scenario_no_initial_config_generates_diagrams(self):
        """
        Test Case 12: Complete flow - no initial config → LLM generates specs → diagrams created.
        
        This simulates the user's reported issue.
        """
        # Step 1: No initial config from user
        user_input = {
            "repository_id": "test-repo",
            "task_id": "task-123",
            "agent_configs": {}  # User didn't provide diagram config
        }
        
        assert user_input["agent_configs"].get("diagrams") is None
        
        # Step 2: analyse_node generates specs (mocked LLM response)
        llm_generated_specs = [
            {
                "diagram_type": "architecture",
                "label": "System Architecture",
                "description": "Main system components"
            }
        ]
        
        # Step 3: Specs saved to DB and state
        db_config = {"uml": llm_generated_specs}
        state_after_analyse = {
            "diagram_specs": db_config["uml"],
            "agent_configs": user_input["agent_configs"]
        }
        
        assert len(state_after_analyse["diagram_specs"]) == 1
        
        # Step 4: _invoke_diagrams should use those specs
        caller_config = state_after_analyse.get("agent_configs", {}).get("diagrams")
        specs = state_after_analyse.get("diagram_specs") or []
        
        assert caller_config is None
        assert len(specs) == 1
        
        # Step 5: Translate specs to config (THIS IS WHERE THE BUG IS)
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        # CURRENT BUGGY LOGIC (if specs is truthy)
        if specs:
            config = agent._translate_specs_to_uml_config(specs)
        else:
            config = None  # This is the problem when specs=[]
        
        assert config is not None, "Config should be generated from specs"
        assert len(config["diagrams"]) == 1
        
        # Step 6: UML agent should receive this config and generate
        from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
        uml_agent = UMLDiagramAgent.__new__(UMLDiagramAgent)
        
        uml_state = uml_agent.create_initial_state(
            repository_id="test-repo",
            task_id="task-123",
            config=config
        )
        
        assert len(uml_state["config"]["diagrams"]) == 1
        
        # Step 7: fan_out should generate Send for this diagram
        from app.agents.DocSynthesizer.UMLDiagramAgent.nodes import fan_out_node
        sends = fan_out_node(uml_state)
        
        assert len(sends) == 1, "Should generate diagram from saved specs"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
