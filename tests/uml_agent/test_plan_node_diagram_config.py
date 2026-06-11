"""
Test that plan_node correctly populates agent_configs["diagrams"] from diagram_specs.

This is the REAL fix for the diagram generation issue:
- diagram_specs are in state (from DB)
- BUT agent_configs["diagrams"] was never populated
- So _invoke_diagrams found empty config and generated nothing
"""

import pytest
from unittest.mock import Mock
from typing import Dict, Any


class TestPlanNodeDiagramConfig:
    """Test that plan_node converts diagram_specs to agent_configs."""

    @pytest.mark.asyncio
    async def test_plan_node_converts_specs_to_agent_configs(self):
        """
        CRITICAL FIX: plan_node should convert diagram_specs to agent_configs["diagrams"].
        
        Without this, even though specs exist in state, the diagrams agent
        receives empty config because _invoke_diagrams checks agent_configs first.
        """
        from app.agents.DocSynthesizer.nodes import plan_node
        
        state = {
            "diagram_specs": [
                {
                    "diagram_type": "architecture",
                    "label": "System Architecture",
                    "description": "High-level architecture"
                },
                {
                    "diagram_type": "class",
                    "label": "Shapes Module",
                    "description": "Class hierarchy"
                }
            ],
            "agent_configs": {
                "readme": {"sections": ["title_description"]},
                # NOTE: "diagrams" key is missing - this is the problem!
            },
            "repository_context": {},
            "task_type": "initialize"
        }
        
        config = {
            "configurable": {
                "sub_agents": {
                    "readme": Mock(),
                    "diagrams": Mock()
                },
                "canonical_order": ["readme", "diagrams"]
            }
        }
        
        result = await plan_node(state, config)
        
        # Verify diagram_specs were converted to agent_configs["diagrams"]
        agent_configs = result.get("agent_configs", {})
        
        assert "diagrams" in agent_configs, "agent_configs should have 'diagrams' key"
        assert "diagrams" in agent_configs["diagrams"], "diagrams config should have 'diagrams' dict"
        
        diagrams_config = agent_configs["diagrams"]["diagrams"]
        assert len(diagrams_config) == 2, "Should have 2 diagram configs"
        
        # Verify keys are generated correctly
        assert "architecture_system_architecture" in diagrams_config
        assert "class_shapes_module" in diagrams_config
        
        # Verify specs are translated correctly
        arch_spec = diagrams_config["architecture_system_architecture"]
        assert arch_spec["type"] == "architecture"
        assert arch_spec["title"] == "System Architecture"
        assert arch_spec["description"] == "High-level architecture"

    @pytest.mark.asyncio
    async def test_plan_node_preserves_existing_diagrams_config(self):
        """
        If user already provided agent_configs["diagrams"], don't overwrite it.
        """
        from app.agents.DocSynthesizer.nodes import plan_node
        
        user_provided_config = {
            "diagrams": {
                "custom_arch": {
                    "type": "architecture",
                    "title": "Custom",
                    "description": "User-defined"
                }
            }
        }
        
        state = {
            "diagram_specs": [
                {
                    "diagram_type": "sequence",
                    "label": "Login Flow",
                    "description": "Should be ignored"
                }
            ],
            "agent_configs": {
                "diagrams": user_provided_config  # User already provided config
            },
            "repository_context": {},
            "task_type": "initialize"
        }
        
        config = {
            "configurable": {
                "sub_agents": {
                    "diagrams": Mock()
                },
                "canonical_order": ["diagrams"]
            }
        }
        
        result = await plan_node(state, config)
        
        # User config should be preserved
        agent_configs = result.get("agent_configs", {})
        assert agent_configs["diagrams"] == user_provided_config
        assert "custom_arch" in agent_configs["diagrams"]["diagrams"]
        assert "sequence_login_flow" not in agent_configs["diagrams"]["diagrams"]

    @pytest.mark.asyncio
    async def test_plan_node_no_specs_no_diagrams_config(self):
        """
        When there are no diagram_specs, don't add diagrams config.
        """
        from app.agents.DocSynthesizer.nodes import plan_node
        
        state = {
            "diagram_specs": [],  # Empty
            "agent_configs": {},
            "repository_context": {},
            "task_type": "initialize"
        }
        
        config = {
            "configurable": {
                "sub_agents": {
                    "diagrams": Mock()
                },
                "canonical_order": ["diagrams"]
            }
        }
        
        result = await plan_node(state, config)
        
        # Should not add diagrams config when specs are empty
        agent_configs = result.get("agent_configs", {})
        assert "diagrams" not in agent_configs

    @pytest.mark.asyncio
    async def test_plan_node_diagrams_not_planned_no_config(self):
        """
        If diagrams agent is not in planned agents, don't add config.
        """
        from app.agents.DocSynthesizer.nodes import plan_node
        
        state = {
            "diagram_specs": [
                {
                    "diagram_type": "architecture",
                    "label": "System",
                    "description": "Test"
                }
            ],
            "agent_configs": {},
            "repository_context": {},
            "task_type": "initialize"
        }
        
        config = {
            "configurable": {
                "sub_agents": {
                    "readme": Mock()  # Only readme, no diagrams
                },
                "canonical_order": ["readme"]
            }
        }
        
        result = await plan_node(state, config)
        
        # Should not add diagrams config if diagrams agent not planned
        agent_configs = result.get("agent_configs", {})
        assert "diagrams" not in agent_configs


class TestEndToEndWithPlanNode:
    """Test the complete flow including plan_node fix."""

    @pytest.mark.asyncio
    async def test_complete_flow_specs_to_generation(self):
        """
        Complete flow: diagram_specs in state → plan_node converts → _invoke_diagrams uses config.
        
        This verifies the fix end-to-end.
        """
        from app.agents.DocSynthesizer.nodes import plan_node
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        
        # Step 1: Specs exist in state (from analyse_node/DB)
        state_with_specs = {
            "diagram_specs": [
                {
                    "diagram_type": "architecture",
                    "label": "System Architecture",
                    "description": "Main system"
                }
            ],
            "agent_configs": {},  # Initially empty
            "repository_context": {},
            "task_type": "initialize"
        }
        
        # Step 2: plan_node should populate agent_configs["diagrams"]
        config = {
            "configurable": {
                "sub_agents": {
                    "diagrams": Mock()
                },
                "canonical_order": ["diagrams"]
            }
        }
        
        plan_result = await plan_node(state_with_specs, config)
        
        # Verify plan_node added diagrams config
        agent_configs_after_plan = plan_result.get("agent_configs", {})
        assert "diagrams" in agent_configs_after_plan
        assert len(agent_configs_after_plan["diagrams"]["diagrams"]) == 1
        
        # Step 3: Simulate what _invoke_diagrams would see
        state_for_invoke = {
            "diagram_specs": state_with_specs["diagram_specs"],
            "agent_configs": agent_configs_after_plan
        }
        
        # Step 4: _invoke_diagrams logic
        caller_config = state_for_invoke.get("agent_configs", {}).get("diagrams")
        
        # THIS IS THE FIX: caller_config should now exist!
        assert caller_config is not None, "agent_configs['diagrams'] should exist after plan_node"
        assert "diagrams" in caller_config
        assert len(caller_config["diagrams"]) == 1
        
        # Step 5: UML agent would receive this config
        from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
        uml_agent = UMLDiagramAgent.__new__(UMLDiagramAgent)
        
        uml_state = uml_agent.create_initial_state(
            repository_id="test-repo",
            task_id="test-task",
            config=caller_config
        )
        
        assert len(uml_state["config"]["diagrams"]) == 1
        
        # Step 6: fan_out would generate Send objects
        from app.agents.DocSynthesizer.UMLDiagramAgent.nodes import fan_out_node
        sends = fan_out_node(uml_state)
        
        assert len(sends) == 1, "Should generate one Send for the diagram"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
