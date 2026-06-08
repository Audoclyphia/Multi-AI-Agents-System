import os
import sys
import asyncio
import json
from dotenv import load_dotenv

# Ensure the root path is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Load environment
load_dotenv()

from app.infrastructure.llm.provider import get_chat_model
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent

async def _invoke_changelog(self, agent, state):
    repository_id = state.get("repository_id", "")
    task_id = state.get("task_id", "")
    
    added_nodes = [
        {
            "uri": f"repo://{repository_id}/frontend/ProfilePage.tsx",
            "repo_id": repository_id,
            "name": "ProfilePage",
            "kind": "CLASS",
            "file_path": "frontend/ProfilePage.tsx",
            "summary": {"purpose": "New user profile page component with avatar upload functionality."}
        },
        {
            "uri": f"repo://{repository_id}/frontend/DarkModeToggle.tsx",
            "repo_id": repository_id,
            "name": "DarkModeToggle",
            "kind": "CLASS",
            "file_path": "frontend/DarkModeToggle.tsx",
            "summary": {"purpose": "Dark mode toggle component that persists user preference to localStorage."}
        }
    ]
    modified_nodes = [
        {
            "uri": f"repo://{repository_id}/auth/logout.py#handle_logout",
            "repo_id": repository_id,
            "name": "handle_logout",
            "kind": "FUNCTION",
            "file_path": "auth/logout.py",
            "summary": {"purpose": "Fixed bug where session cookie was not cleared on logout, causing stale sessions."}
        }
    ]
    deleted_nodes = []

    # Simulate orchestrator's task_data
    task_data = {
        "repository": {"full_name": repository_id},
        "commits": [
            {
                "sha": "newfeature99",
                "message": "feat: add user profile page and dark mode support\n\n- Added ProfilePage component with avatar upload.\n- Added dark mode toggle stored in localStorage.\n- Fixed bug where logout did not clear session cookie.",
                "added": [n.get("uri") for n in added_nodes if isinstance(n, dict)],
                "modified": [
                    {
                        "uri": n.get("uri"),
                        "repo_id": n.get("repo_id"),
                        "file_path": n.get("file_path"),
                        "name": n.get("name"),
                        "kind": n.get("kind"),
                        "summary": {"purpose": n.get("summary", {}).get("purpose", "")}
                    }
                    for n in modified_nodes if isinstance(n, dict)
                ],
                "deleted": [
                    {
                        "uri": n.get("uri"),
                        "repo_id": n.get("repo_id"),
                        "file_path": n.get("file_path"),
                        "name": n.get("name"),
                        "kind": n.get("kind"),
                        "summary": {"purpose": n.get("summary", {}).get("purpose", "")}
                    }
                    for n in deleted_nodes if isinstance(n, dict)
                ]
            }
        ]
    }
    
    # Load existing changelog directly for appending — orchestrator state doesn't relay existing_docs
    _existing_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "tests", "artifacts", "changelog", "smoke_test_result.md"
    )
    if not os.path.exists(_existing_path):
        # fallback: same dir as script
        _existing_path = os.path.join(os.path.dirname(__file__), "artifacts", "changelog", "smoke_test_result.md")
    _existing_changelog = ""
    if os.path.exists(_existing_path):
        with open(_existing_path, "r", encoding="utf-8") as _f:
            _existing_changelog = _f.read()
        print(f"  [_invoke_changelog] Loaded existing changelog ({len(_existing_changelog)} chars) for appending.")
    else:
        print("  [_invoke_changelog] No existing changelog found — starting fresh.")

    agent_state = agent.create_initial_state(
        repository_id=repository_id,
        version="1.2.0",
        format_style="keepachangelog",
        existing_changelog=_existing_changelog,
    )
    
    run_config = agent._get_run_config(agent_state)
    run_config.setdefault("configurable", {}).update({
        "task_data": task_data,
    })
    
    # Invoke the changelog graph
    final_state = await agent._compiled_graph.ainvoke(agent_state, config=run_config)
    
    from pprint import pprint
    print("\n--- KG CONTEXT ---")
    pprint(final_state.get('kg_context'))
    print("\n--- CATEGORIZED COMMIT ---")
    pprint(final_state.get('categorized_commit'))
    print("\n--- DESCRIBED COMMIT ---")
    pprint(final_state.get('described_commit'))
    print("\n--- FINAL COMMIT ---")
    pprint(final_state.get('final_commit'))
    
    result = final_state.get('agent_output', {})
    content = result.get('changelog_content', '')
    
    return {"content": content}

async def main():
    print("Initializing LLM...")
    llm = get_chat_model()
    
    print("Initializing Neo4j...")
    
    # Connect directly to find a valid repo or bypass verification
    from langchain_neo4j import Neo4jGraph
    uri = os.getenv("NEO4J_URI")
    username = os.getenv("NEO4J_USERNAME")
    password = os.getenv("NEO4J_PASSWORD")
    database = os.getenv("NEO4J_DATABASE")
    
    if all([uri, username, password, database]):
        g = Neo4jGraph(url=uri, username=username, password=password, database=database)
        rows = g.query("MATCH (r:KGNode {kind: 'REPOSITORY'}) RETURN r.name AS name LIMIT 1")
        if rows:
            repo_id = rows[0]["name"]
            print(f"Found existing repository in Neo4j: {repo_id}")
        else:
            repo_id = "Audoclyphia/Multi-AI-Agents-System"
            print(f"No repository found in Neo4j. Creating dummy repository: {repo_id}")
            g.query("CREATE (r:KGNode {kind: 'REPOSITORY', name: $repo_id, uri: $repo_uri})", {"repo_id": repo_id, "repo_uri": f"repo://{repo_id}"})
    else:
        repo_id = "Audoclyphia/Multi-AI-Agents-System"
        print("Neo4j credentials not fully set, assuming Neo4j is offline or mocked.")

    kg = Neo4jKG(repo_id=repo_id)
    
    docsynth = DocSynthesizerAgent(llm=llm)
    changelog = ChangelogComposerAgent(llm=llm, knowledge_graph=kg)
    
    # Monkey-patch docsynth
    DocSynthesizerAgent._invoke_changelog = _invoke_changelog
    DocSynthesizerAgent._INVOKER_REGISTRY["changelog"] = "_invoke_changelog"
    DocSynthesizerAgent._CANONICAL_ORDER = ["changelog"]
    
    docsynth.register_sub_agent("changelog", changelog)
    
    print("Running docsynth update with only changelog...")
    
    # Load existing changelog to simulate appending a new version on top
    existing_changelog_path = "tests/artifacts/changelog/smoke_test_result.md"
    existing_changelog = ""
    if os.path.exists(existing_changelog_path):
        with open(existing_changelog_path, "r", encoding="utf-8") as f:
            existing_changelog = f.read()
        print(f"Loaded existing changelog ({len(existing_changelog)} chars) — will append v1.2.0 on top.")
    else:
        print("No existing changelog found — starting fresh.")

    result_content = await docsynth.update(
        repository_id=repo_id,
        task_id="task-smoke-2",
        existing_docs={"changelog": existing_changelog},
        agent_configs={"changelog": {}},
    )
    
    os.makedirs("artifacts/changelog", exist_ok=True)
    out_path = "artifacts/changelog/smoke_test_result.md"
    with open(out_path, "w", encoding="utf-8") as f:
        f.write(result_content)
    
    print(f"\nSmoke test complete. Output saved to {out_path}")
    print("\n--- CONTENT PREVIEW ---")
    print(result_content[:500])

if __name__ == "__main__":
    asyncio.run(main())
