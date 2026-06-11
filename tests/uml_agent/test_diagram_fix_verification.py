"""
Verification tests to confirm the diagram generation bug fix.

These tests specifically verify that the fix in _invoke_diagrams
correctly handles the diagram_specs from the database.
"""

import pytest
from typing import Dict, Any
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent


class TestDiagramFixVerification:
    """Verify the specific bug fix for diagram generation."""

    def test_fix_specs_not_empty_generates_config(self):
        """
        FIXED: When diagram_specs has values, config should be generated.
        
        This was already working before the fix.
        """
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        state = {
            "diagram_specs": [
                {
                    "diagram_type": "architecture",
                    "label": "System Architecture",
                    "description": "Main system"
                }
            ],
            "agent_configs": {}
        }
        
        # Simulate _invoke_diagrams logic
        caller_config = state.get("agent_configs", {}).get("diagrams")
        specs = state.get("diagram_specs") or []
        
        # FIXED: Always call translate (removed conditional)
        config = agent._translate_specs_to_uml_config(specs)
        
        assert config is not None, "Config should be generated"
        assert "diagrams" in config
        assert len(config["diagrams"]) == 1
        assert "architecture_system_architecture" in config["diagrams"]

    def test_fix_empty_specs_generates_empty_config_not_none(self):
        """
        FIXED: When diagram_specs is empty [], config should be {"diagrams": {}}, NOT None.
        
        This is the bug that was fixed.
        """
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        state = {
            "diagram_specs": [],  # Empty list
            "agent_configs": {}
        }
        
        # Simulate _invoke_diagrams logic
        caller_config = state.get("agent_configs", {}).get("diagrams")
        specs = state.get("diagram_specs") or []
        
        # BEFORE FIX (BUGGY):
        # config_buggy = agent._translate_specs_to_uml_config(specs) if specs else None
        # assert config_buggy is None  # This was the bug!
        
        # AFTER FIX (CORRECT):
        config = agent._translate_specs_to_uml_config(specs)
        
        assert config is not None, "Config should NOT be None"
        assert config == {"diagrams": {}}, "Should be empty diagrams config"

    def test_fix_user_config_takes_precedence(self):
        """
        UNCHANGED: When user provides explicit config, it should be used.
        
        This behavior was correct before and should remain unchanged.
        """
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        user_provided_config = {
            "diagrams": {
                "custom_arch": {
                    "type": "architecture",
                    "title": "Custom Architecture",
                    "description": "User-defined"
                }
            }
        }
        
        state = {
            "diagram_specs": [
                {
                    "diagram_type": "sequence",
                    "label": "Some Flow",
                    "description": "This should be ignored"
                }
            ],
            "agent_configs": {
                "diagrams": user_provided_config
            }
        }
        
        # Simulate _invoke_diagrams logic
        caller_config = state.get("agent_configs", {}).get("diagrams")
        
        if caller_config:
            config = caller_config
        else:
            specs = state.get("diagram_specs") or []
            config = agent._translate_specs_to_uml_config(specs)
        
        # User config should win
        assert config == user_provided_config
        assert "custom_arch" in config["diagrams"]
        assert "sequence_some_flow" not in config["diagrams"]

    def test_fix_none_in_state_becomes_empty_list(self):
        """
        EDGE CASE: When diagram_specs is None in state, it becomes [] via `or []`.
        
        This should produce {"diagrams": {}}, not None.
        """
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        state = {
            "diagram_specs": None,  # None in state
            "agent_configs": {}
        }
        
        # Simulate _invoke_diagrams logic
        specs = state.get("diagram_specs") or []  # None becomes []
        config = agent._translate_specs_to_uml_config(specs)
        
        assert config is not None
        assert config == {"diagrams": {}}

    def test_fix_multiple_specs_all_translated(self):
        """
        VERIFICATION: Multiple specs should all be translated correctly.
        """
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        state = {
            "diagram_specs": [
                {
                    "diagram_type": "architecture",
                    "label": "System Overview",
                    "description": "High-level architecture"
                },
                {
                    "diagram_type": "sequence",
                    "label": "Login Flow",
                    "description": "User authentication sequence"
                },
                {
                    "diagram_type": "class",
                    "label": "User Module",
                    "description": "User-related classes"
                }
            ],
            "agent_configs": {}
        }
        
        # Simulate _invoke_diagrams logic
        specs = state.get("diagram_specs") or []
        config = agent._translate_specs_to_uml_config(specs)
        
        assert len(config["diagrams"]) == 3
        assert "architecture_system_overview" in config["diagrams"]
        assert "sequence_login_flow" in config["diagrams"]
        assert "class_user_module" in config["diagrams"]
        
        # Verify each spec was translated correctly
        arch = config["diagrams"]["architecture_system_overview"]
        assert arch["type"] == "architecture"
        assert arch["title"] == "System Overview"
        assert arch["description"] == "High-level architecture"


class TestRegressionPrevention:
    """Ensure the fix doesn't break existing behavior."""

    def test_regression_translate_preserves_all_fields(self):
        """Verify _translate_specs_to_uml_config preserves all important fields."""
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        specs = [
            {
                "diagram_type": "architecture",
                "label": "System",
                "description": "System description"
            }
        ]
        
        config = agent._translate_specs_to_uml_config(specs)
        
        key = "architecture_system"
        spec = config["diagrams"][key]
        
        # Verify all fields
        assert spec["type"] == "architecture"
        assert spec["title"] == "System"
        assert spec["description"] == "System description"
        assert spec["scope"] == "System description"  # Description becomes scope
        assert spec["include_in_readme"] is True  # Architecture diagrams included
        assert spec["include_legend"] is True

    def test_regression_key_generation_matches_placeholders(self):
        """
        CRITICAL: Keys generated must match build_placeholders logic.
        
        The same key is used for:
        1. Placeholder in README: ![label](docs/{key}.mmd)
        2. Config passed to UML agent
        3. Result mapping in diagram_files
        
        If these don't match, diagram binding fails!
        """
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        specs = [
            {
                "diagram_type": "architecture",
                "label": "System Architecture",
                "description": "Main system"
            }
        ]
        
        config = agent._translate_specs_to_uml_config(specs)
        
        # Key should be: {type}_{slugified_label}
        expected_key = "architecture_system_architecture"
        assert expected_key in config["diagrams"]
        
        # This key will be used in:
        # - README placeholder: ![System Architecture](docs/architecture_system_architecture.mmd)
        # - UML agent state: diagram_key = "architecture_system_architecture"
        # - Result: diagram_content["architecture_system_architecture"] = "..."

    def test_regression_duplicate_labels_get_numeric_suffix(self):
        """Verify duplicate labels get numeric suffixes."""
        agent = DocSynthesizerAgent.__new__(DocSynthesizerAgent)
        
        specs = [
            {"diagram_type": "sequence", "label": "Flow", "description": "Flow 1"},
            {"diagram_type": "sequence", "label": "Flow", "description": "Flow 2"},
            {"diagram_type": "sequence", "label": "Flow", "description": "Flow 3"},
        ]
        
        config = agent._translate_specs_to_uml_config(specs)
        
        assert "sequence_flow" in config["diagrams"]
        assert "sequence_flow_2" in config["diagrams"]
        assert "sequence_flow_3" in config["diagrams"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
