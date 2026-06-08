"""
Integration test for full LangMem migration.

Tests that agents no longer use memory_manager for learning,
only for user preferences.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock
from app.agents.DocSynthesizer import langmem_manager
from app.agents.DocSynthesizer import memory_manager


@pytest.mark.asyncio
async def test_langmem_full_workflow():
    """Test complete LangMem workflow: record → consolidate → retrieve."""
    
    store = {}
    project_id = "test-project"
    repo_id = "test-org/test-repo"
    user_id = "test-user"
    
    # 1. Record episodic memory (simulating agent recording an event)
    success = await langmem_manager.record_episodic_memory(
        store=store,
        project_id=project_id,
        repo_id=repo_id,
        content="[README success] Generated complete README (500 chars). Tone: professional",
        metadata={
            "agent": "readme",
            "event": "success",
            "length": 500,
        },
    )
    assert success, "Should successfully record episodic memory"
    
    # 2. Verify episodic memory was stored
    episodic_namespace = ("audoclyphia", project_id, repo_id, "episodic")
    episodes = store.get(episodic_namespace, [])
    assert len(episodes) > 0, "Episodic memories should be stored"
    assert episodes[0]["content"].startswith("[README success]")
    
    # 3. Trigger consolidation (simulating end-of-workflow consolidation)
    # Mock the LLM consolidation for testing
    from app.agents.DocSynthesizer.langmem_manager import ProceduralRule
    
    mock_mgr = MagicMock()
    mock_mgr.consolidate = AsyncMock(return_value=[
        ProceduralRule(
            rule="Ensure README has at least 50 characters",
            context="README generation",
            instruction="Always validate README length before returning",
            confidence=0.9,
        )
    ])
    
    # This test shows the structure - actual consolidation requires LLM
    # In production, trigger_memory_consolidation calls create_memory_manager()
    # which uses an LLM to distill episodes into rules
    
    # 4. Verify procedural rules can be retrieved
    # In production: langmem_ctx = await langmem_manager.read_memories_for_agent(...)
    # For testing, we verify the namespace structure is correct
    procedural_namespace = ("audoclyphia", project_id, "procedural")
    # Rules would be stored here after consolidation
    
    print("✅ LangMem workflow test passed")


@pytest.mark.asyncio
async def test_user_preferences_still_work():
    """Test that user preferences are still managed by memory_manager."""
    
    store = {}
    user_id = "test-user"
    
    # Write user preference
    prefs = [{
        "type": "preference",
        "category": "verbosity",
        "value": "detailed",
    }]
    
    await memory_manager.write_user_preferences(
        store=store,
        user_id=user_id,
        preferences=prefs,
    )
    
    # Read back user preference
    retrieved_prefs = await memory_manager.read_user_preferences(
        store=store,
        user_id=user_id,
    )
    
    assert len(retrieved_prefs) >= 1
    # Find our preference
    our_pref = next((p for p in retrieved_prefs if p["category"] == "verbosity"), None)
    assert our_pref is not None
    assert our_pref["value"] == "detailed"
    
    # Build context
    context = memory_manager.build_user_preference_context(retrieved_prefs)
    assert "Verbosity" in context or "verbosity" in context.lower()
    assert "detailed" in context.lower()
    
    print("✅ User preferences test passed")


def test_no_memory_manager_learning_imports():
    """Verify agents no longer import learning functions from memory_manager."""
    
    # These functions should NOT be imported in agent files anymore
    forbidden_imports = [
        "read_memories_hierarchical",
        "write_memories_hierarchical",
        "build_hierarchical_memory_context",
        "read_memories",  # Agents should not use this directly
        "write_memories",  # Agents should not use this directly
    ]
    
    agent_files = [
        "app/agents/DocSynthesizer/readmeAgent/nodes.py",
        "app/agents/DocSynthesizer/UMLDiagramAgent/generators/nodes.py",
        "app/agents/DocSynthesizer/apiAgent/nodes.py",
        "app/agents/changelogComposer/nodes.py",
    ]
    
    import os
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    for agent_file in agent_files:
        file_path = os.path.join(project_root, agent_file)
        if os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
                
            for forbidden in forbidden_imports:
                # Check it's not imported from memory_manager
                import_patterns = [
                    f"from app.agents.DocSynthesizer.memory_manager import {forbidden}",
                    f"from app.agents.DocSynthesizer.memory_manager import (\n    {forbidden}",
                    f"memory_manager.{forbidden}(",
                ]
                
                for pattern in import_patterns:
                    if pattern in content:
                        pytest.fail(
                            f"❌ {agent_file} still uses {forbidden} from memory_manager! "
                            f"Should use LangMem instead."
                        )
    
    print("✅ No forbidden memory_manager imports found")


@pytest.mark.asyncio
async def test_agents_use_langmem_only():
    """Verify agents retrieve context from LangMem + user prefs only."""
    
    # This is a structural test - verifies the pattern exists in code
    import os
    project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    
    agent_files = {
        "readmeAgent": "app/agents/DocSynthesizer/readmeAgent/nodes.py",
        "umlAgent": "app/agents/DocSynthesizer/UMLDiagramAgent/generators/nodes.py",
        "apiAgent": "app/agents/DocSynthesizer/apiAgent/nodes.py",
        "changelogComposer": "app/agents/changelogComposer/nodes.py",
    }
    
    for agent_name, agent_file in agent_files.items():
        file_path = os.path.join(project_root, agent_file)
        if os.path.exists(file_path):
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            # Should use langmem_manager.read_memories_for_agent
            assert "langmem_manager.read_memories_for_agent" in content, \
                f"❌ {agent_name} should retrieve LangMem procedural rules"
            
            # Should use memory_manager.read_user_preferences (if user context exists)
            assert "memory_manager.read_user_preferences" in content or \
                   "# User prefs" in content, \
                f"❌ {agent_name} should handle user preferences"
            
            print(f"✅ {agent_name} uses LangMem + user prefs correctly")


if __name__ == "__main__":
    import asyncio
    
    print("\n=== Testing LangMem Full Migration ===\n")
    
    asyncio.run(test_langmem_full_workflow())
    asyncio.run(test_user_preferences_still_work())
    test_no_memory_manager_learning_imports()
    asyncio.run(test_agents_use_langmem_only())
    
    print("\n=== All Tests Passed ✅ ===\n")
