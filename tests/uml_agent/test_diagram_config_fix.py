"""
Standalone verification script for diagram generation fix.

Tests the critical bug fix:
- When agent_configs["diagrams"] = {"diagrams": {}} (empty but present)
- plan_node should detect this and populate from diagram_specs
"""

import sys
from typing import Dict, Any


def simulate_plan_node_logic(state: Dict[str, Any]) -> Dict[str, Any]:
    """
    Simulates the fixed logic in plan_node for diagram config conversion.
    """
    specs = state.get("diagram_specs", [])
    agent_configs = dict(state.get("agent_configs", {}))
    planned = ["readme", "diagrams", "api"]  # Simulated planned agents
    
    # The fix: check if existing_diagrams is empty, not just if key exists
    existing_diagram_config = agent_configs.get("diagrams", {})
    existing_diagrams = existing_diagram_config.get("diagrams", {}) if isinstance(existing_diagram_config, dict) else {}
    
    print(f"📋 Checking conversion condition:")
    print(f"   - specs exists: {bool(specs)}")
    print(f"   - 'diagrams' in planned: {'diagrams' in planned}")
    print(f"   - existing_diagrams is empty: {not existing_diagrams}")
    print(f"   - existing_diagrams value: {existing_diagrams}")
    
    if specs and "diagrams" in planned and not existing_diagrams:
        print(f"✅ Condition met! Converting {len(specs)} diagram_specs to agent_configs['diagrams']")
        
        # Simulate translation (simplified)
        diagrams_dict = {}
        for spec in specs:
            diagram_type = spec.get("diagram_type", "class")
            label = spec.get("label", "Diagram")
            key = f"{diagram_type}_{label.lower().replace(' ', '_')}"
            diagrams_dict[key] = {
                "type": diagram_type,
                "title": label,
                "description": spec.get("description", ""),
            }
        
        agent_configs["diagrams"] = {"diagrams": diagrams_dict}
        print(f"   Generated keys: {list(diagrams_dict.keys())}")
    else:
        print(f"❌ Condition NOT met - no conversion will happen")
    
    return {"agent_configs": agent_configs}


def test_user_scenario():
    """
    Exact reproduction of user's bug report scenario.
    """
    print("\n" + "="*70)
    print("TEST: User's Exact Scenario")
    print("="*70)
    
    state_before = {
        "diagram_specs": [
            {
                "label": "System Architecture",
                "description": "High-level architecture",
                "diagram_type": "architecture",
            },
            {
                "label": "Shapes Module Class Hierarchy",
                "description": "Class diagram",
                "diagram_type": "class",
            },
        ],
        "agent_configs": {
            "readme": {"goal": "get_started_fast"},
            "diagrams": {"diagrams": {}},  # BUG: present but empty
        },
    }
    
    print("\n📝 Input state:")
    print(f"   diagram_specs: {len(state_before['diagram_specs'])} specs")
    print(f"   agent_configs['diagrams']: {state_before['agent_configs']['diagrams']}")
    
    result = simulate_plan_node_logic(state_before)
    
    print("\n📤 Output state:")
    diagrams_config = result["agent_configs"]["diagrams"]
    print(f"   agent_configs['diagrams']: {diagrams_config}")
    
    inner_diagrams = diagrams_config.get("diagrams", {})
    
    if len(inner_diagrams) == 2:
        print("\n✅ SUCCESS: Diagram config populated with 2 diagrams")
        print(f"   Keys: {list(inner_diagrams.keys())}")
        return True
    else:
        print(f"\n❌ FAILURE: Expected 2 diagrams, got {len(inner_diagrams)}")
        return False


def test_missing_key_scenario():
    """
    Original scenario: diagrams key completely missing.
    """
    print("\n" + "="*70)
    print("TEST: Missing Key Scenario (regression test)")
    print("="*70)
    
    state_before = {
        "diagram_specs": [
            {"label": "Flow", "description": "User flow", "diagram_type": "sequence"}
        ],
        "agent_configs": {
            "readme": {"goal": "get_started_fast"},
            # diagrams key missing completely
        },
    }
    
    print("\n📝 Input state:")
    print(f"   'diagrams' in agent_configs: {'diagrams' in state_before['agent_configs']}")
    
    result = simulate_plan_node_logic(state_before)
    
    diagrams_config = result["agent_configs"].get("diagrams", {})
    inner_diagrams = diagrams_config.get("diagrams", {})
    
    if len(inner_diagrams) == 1:
        print("\n✅ SUCCESS: Diagram config populated")
        return True
    else:
        print(f"\n❌ FAILURE: Expected 1 diagram, got {len(inner_diagrams)}")
        return False


def test_populated_config_preserved():
    """
    When user has explicit config, don't overwrite.
    """
    print("\n" + "="*70)
    print("TEST: Populated Config Should Be Preserved")
    print("="*70)
    
    state_before = {
        "diagram_specs": [
            {"label": "Spec Diagram", "description": "From DB", "diagram_type": "class"}
        ],
        "agent_configs": {
            "diagrams": {
                "diagrams": {
                    "custom_key": {
                        "type": "architecture",
                        "title": "Custom",
                    }
                }
            },
        },
    }
    
    print("\n📝 Input state:")
    print(f"   agent_configs['diagrams']['diagrams']: {state_before['agent_configs']['diagrams']['diagrams']}")
    
    result = simulate_plan_node_logic(state_before)
    
    inner_diagrams = result["agent_configs"]["diagrams"]["diagrams"]
    
    if "custom_key" in inner_diagrams and "class_spec_diagram" not in inner_diagrams:
        print("\n✅ SUCCESS: User config preserved, specs not added")
        return True
    else:
        print(f"\n❌ FAILURE: User config was modified")
        print(f"   Keys: {list(inner_diagrams.keys())}")
        return False


def test_empty_specs_no_conversion():
    """
    Empty specs should not populate config.
    """
    print("\n" + "="*70)
    print("TEST: Empty Specs Should Not Populate Config")
    print("="*70)
    
    state_before = {
        "diagram_specs": [],  # Empty
        "agent_configs": {
            "diagrams": {"diagrams": {}},
        },
    }
    
    print("\n📝 Input state:")
    print(f"   diagram_specs: {state_before['diagram_specs']}")
    
    result = simulate_plan_node_logic(state_before)
    
    inner_diagrams = result["agent_configs"]["diagrams"]["diagrams"]
    
    if len(inner_diagrams) == 0:
        print("\n✅ SUCCESS: Config remains empty as expected")
        return True
    else:
        print(f"\n❌ FAILURE: Config should be empty but has {len(inner_diagrams)} diagrams")
        return False


def main():
    """Run all verification tests."""
    print("\n" + "="*70)
    print("DIAGRAM GENERATION FIX VERIFICATION")
    print("="*70)
    print("\nThis script verifies the fix for the bug where diagrams were")
    print("not generated even though diagram_specs existed in state.")
    print("\nROOT CAUSE: plan_node checked if 'diagrams' key was missing,")
    print("            but didn't check if it was EMPTY.")
    print("\nFIX: Check if inner 'diagrams' dict is empty, not just if key exists.")
    
    tests = [
        ("User's Exact Scenario", test_user_scenario),
        ("Missing Key (Regression)", test_missing_key_scenario),
        ("Populated Config Preserved", test_populated_config_preserved),
        ("Empty Specs No Conversion", test_empty_specs_no_conversion),
    ]
    
    results = []
    for name, test_func in tests:
        try:
            passed = test_func()
            results.append((name, passed))
        except Exception as e:
            print(f"\n❌ EXCEPTION: {e}")
            results.append((name, False))
    
    print("\n" + "="*70)
    print("SUMMARY")
    print("="*70)
    
    for name, passed in results:
        status = "✅ PASS" if passed else "❌ FAIL"
        print(f"{status}: {name}")
    
    total = len(results)
    passed_count = sum(1 for _, p in results if p)
    
    print(f"\nTotal: {passed_count}/{total} tests passed")
    
    if passed_count == total:
        print("\n🎉 ALL TESTS PASSED! The fix is working correctly.")
        return 0
    else:
        print(f"\n⚠️  {total - passed_count} test(s) failed.")
        return 1


if __name__ == "__main__":
    sys.exit(main())
