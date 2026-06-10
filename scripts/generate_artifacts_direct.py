#!/usr/bin/env python3
"""Generate documentation artifacts directly without RabbitMQ (for testing)."""

import asyncio
import sys
import os
import json
from pathlib import Path
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv()

from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.infrastructure.llm.provider import get_chat_model
from app.infrastructure.persistence.memory_store import get_store


async def generate_docs(repo_id: str, task_type: str = "initialize", enable_comments: bool = False):
    """
    Generate documentation directly without RabbitMQ.
    
    Args:
        repo_id: Repository ID in format "owner/repo"
        task_type: "initialize" or "update"
        enable_comments: Whether to enable inline comment generation
    """
    print(f"🚀 Generating documentation for: {repo_id}")
    print(f"   Task type: {task_type}")
    print(f"   Comments: {'enabled' if enable_comments else 'disabled'}")
    
    # Initialize components
    print("⚙️  Initializing components...") 
    llm = get_chat_model()
    kg = Neo4jKG(repo_id=repo_id)
    store = await get_store()
    
    # Verify KG has data
    try:
        node_count = kg.query("MATCH (n:KGNode {repo_id: $repo_id}) RETURN count(n) as count", {"repo_id": repo_id})
        if node_count and node_count[0]["count"] > 0:
            print(f"✅ Found {node_count[0]['count']} nodes in KG")
        else:
            print("⚠️  WARNING: No KG nodes found! Indexing may not have run.")
            response = input("Continue anyway? (y/N): ")
            if response.lower() != 'y':
                return 1
    except Exception as e:
        print(f"⚠️  WARNING: Could not verify KG: {e}")
    
    # Create agents
    print("🤖 Creating agents...")
    readme_agent = ReadmeAgent(llm=llm, knowledge_graph=kg)
    uml_agent = UMLDiagramAgent(llm=llm, knowledge_graph=kg)
    api_agent = ApiDocumentationAgent(llm=llm, knowledge_graph=kg)
    
    sub_agents = {
        "readme": readme_agent,
        "diagrams": uml_agent,
        "api": api_agent,
    }
    
    if enable_comments:
        from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
        comment_agent = CommentAgent(llm=llm, knowledge_graph=kg)
        sub_agents["comments"] = comment_agent
    
    doc_synthesizer = DocSynthesizerAgent(
        llm=llm,
        sub_agents=sub_agents
    )
    
    changelog_agent = ChangelogComposerAgent(llm=llm, knowledge_graph=kg)
    
    orchestrator = OrchestratorAgent(
        llm=llm,
        doc_synthesizer=doc_synthesizer,
        changelog_agent=changelog_agent,
        store=store,
    )
    
    # Build task data
    owner, name = repo_id.split("/")
    task_data = {
        "repository": {
            "name": name,
            "owner": owner,
            "full_name": repo_id,
            "description": "",
            "language": "python",
            "default_branch": "main",
            "clone_url": f"https://github.com/{repo_id}.git",
            "html_url": f"https://github.com/{repo_id}",
            "has_api": True,
            "has_cli": False,
            "has_tests": True,
        },
        "commits": [],
        "added": [],
        "modified": [],
        "deleted": [],
        "files": [],
        "agent_configs": {
            "readme": {"enabled": True},
            "api": {"enabled": True},
            "uml": {"enabled": True},
            "comments": {"enabled": enable_comments},
        }
    }
    
    # Run orchestrator
    print("🎯 Running orchestrator...")
    try:
        result = await orchestrator.run(
            task_id=str(uuid4()),
            repository_id=repo_id,
            task_type=task_type,
            task_data=task_data,
        )
        
        print("📦 Saving artifacts...")
        
        # Save artifacts
        artifact_dir = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator" / repo_id.replace("/", "__")
        artifact_dir.mkdir(parents=True, exist_ok=True)
        
        files_saved = []
        
        # Save README
        if result.get("documentation"):
            readme_path = artifact_dir / "README.md"
            readme_path.write_text(result["documentation"], encoding="utf-8")
            files_saved.append("README.md")
            print(f"   ✅ README.md ({len(result['documentation'])} bytes)")
        
        # Save API docs
        agent_results = result.get("agent_results", {})
        doc_result = agent_results.get("doc_synthesizer", {})
        metadata = doc_result.get("metadata", {})
        
        if metadata.get("api_documentation"):
            api_path = artifact_dir / "api_documentation.yaml"
            api_path.write_text(metadata["api_documentation"], encoding="utf-8")
            files_saved.append("api_documentation.yaml")
            print(f"   ✅ api_documentation.yaml ({len(metadata['api_documentation'])} bytes)")
        
        # Save diagrams
        diagrams = metadata.get("generated_diagrams", {})
        sub_results = metadata.get("sub_agent_results", {})
        diagram_result = sub_results.get("diagrams", {})
        
        if diagram_result.get("content"):
            try:
                diagram_content = json.loads(diagram_result["content"])
                for name, file_path in diagrams.items():
                    if name in diagram_content:
                        diagram_path = artifact_dir / file_path
                        diagram_path.write_text(diagram_content[name], encoding="utf-8")
                        files_saved.append(file_path)
                        print(f"   ✅ {file_path} ({len(diagram_content[name])} bytes)")
            except json.JSONDecodeError:
                print("   ⚠️  Could not parse diagram content")
        
        # Save changelog (if update)
        if task_type == "update" and result.get("changelog"):
            changelog_path = artifact_dir / "CHANGELOG.md"
            changelog_path.write_text(result["changelog"], encoding="utf-8")
            files_saved.append("CHANGELOG.md")
            print(f"   ✅ CHANGELOG.md ({len(result['changelog'])} bytes)")
        
        # Save orchestrator result for debugging
        orch_result_path = artifact_dir / "orch_init_full_result.json"
        orch_result_path.write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
        print(f"   ✅ orch_init_full_result.json (debug)")
        
        print(f"\n✅ Generation complete!")
        print(f"   📁 Artifacts: {artifact_dir}")
        print(f"   📄 Files: {', '.join(files_saved)}")
        
        print(f"\n📝 Next steps:")
        print(f"   1. Export KG ground truth:")
        print(f"      python scripts/export_eval_context.py --repo-name \"{repo_id}\" \\")
        print(f"        --artifact-dir \"{artifact_dir}\"")
        print(f"   2. Run evaluation:")
        print(f"      python -m evals.run_evals --repo-filter {name}")
        
        return 0
        
    except Exception as e:
        print(f"❌ Generation failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        kg.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Generate documentation artifacts directly (no RabbitMQ)")
    parser.add_argument("--repo-id", required=True, help="Repository ID (owner/name)")
    parser.add_argument("--type", default="initialize", choices=["initialize", "update"],
                       help="Task type: initialize (full) or update (incremental)")
    parser.add_argument("--enable-comments", action="store_true",
                       help="Enable inline comment generation (slower)")
    
    args = parser.parse_args()
    
    exit_code = asyncio.run(generate_docs(args.repo_id, args.type, args.enable_comments))
    sys.exit(exit_code)
