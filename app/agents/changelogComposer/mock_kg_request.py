import asyncio
import os
from pprint import pprint

# Set up environment to run agent
import sys
# Add project root to sys.path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../..')))

from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent
from langchain_core.messages import AIMessage

# Mock LLM to avoid real API calls and make it predictable, or use a real LLM if configured
class MockLLM:
    async def ainvoke(self, messages):
        # We can just return a heuristic response or let the heuristic categorization handle it
        # The agent falls back to heuristic if LLM is None or fails to parse
        pass

async def main():
    agent = ChangelogComposerAgent(llm=None)  # Using None uses heuristics
    
    task_data = {
        "commits": [{
            "sha": "abcdef1234567890",
            "message": "feat: implement new auth flow, update user model, and remove legacy login"
        }],
        "added": [
            "repo://my-repo/auth/new_flow.py#NewAuth"
        ],
        "modified": [
            {
                "uri": "repo://my-repo/models/user.py#UserModel",
                "repo_id": "my-repo",
                "name": "UserModel",
                "kind": "CLASS",
                "file_path": "models/user.py",
                "summary": {"purpose": "Handles user data and authentication state", "feature_domain": "Auth"}
            }
        ],
        "deleted": [
            {
                "uri": "repo://my-repo/auth/legacy_login.py#LegacyLogin",
                "repo_id": "my-repo",
                "name": "LegacyLogin",
                "kind": "CLASS",
                "file_path": "auth/legacy_login.py",
                "summary": {"purpose": "Old login system", "feature_domain": "Auth"}
            }
        ]
    }
    
    print("Sending mock request with ADDED, MODIFIED, and DELETED nodes...")
    
    initial_state = agent.create_initial_state(
        repository_id="my-repo",
        version="1.1.0",
        format_style="keepachangelog",
        existing_changelog="",
    )
    
    run_config = agent._get_run_config(initial_state)
    run_config.setdefault("configurable", {}).update({
        "task_data": task_data,
    })
    
    final_state = await agent._compiled_graph.ainvoke(initial_state, config=run_config)
    
    print("\n--- KG CONTEXT ---")
    pprint(final_state.get('kg_context'))
    print("\n--- CATEGORIZED COMMIT ---")
    pprint(final_state.get('categorized_commit'))
    print("\n--- DESCRIBED COMMIT ---")
    pprint(final_state.get('described_commit'))
    print("\n--- FINAL COMMIT ---")
    pprint(final_state.get('final_commit'))
    
    result = final_state.get('agent_output', {})
    
    print("\n--- OUTPUT ---")
    print(f"Status: {result.get('status')}")
    print(f"Entries Added: {result.get('entries_added')}")
    print(f"Error Message: {result.get('error_message')}")
    print("\n--- CHANGELOG CONTENT ---")
    print(result.get('changelog_content'))

if __name__ == "__main__":
    asyncio.run(main())
