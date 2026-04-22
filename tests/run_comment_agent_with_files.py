"""
Standalone runner for CommentAgent simulating the Orchestrator file payload.

Usage (from workspace root):
    python tests/run_comment_agent_with_files.py
"""
import sys
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
import os

# Try loading .env from current directory first, then app directory
load_dotenv(ROOT_DIR / "app" / ".env")

# ── imports ───────────────────────────────────────────────────────────────────
import asyncio
import json

from app.infrastructure.llm.provider import get_chat_model
from app.domain.enums.agent_type import AgentType
from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG

# ══════════════════════════════════════════════════════════════════════════════
# INPUT
# ══════════════════════════════════════════════════════════════════════════════

REPOSITORY_ID = "AbanobEssam19/Test_LMS"

INPUT_URIS = [
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/service/impl/UserServiceImpl.java#CLASS:UserServiceImpl",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/controller/AssignmentController.java#ENDPOINT:AssignmentController.gradeSubmission",
]

# ══════════════════════════════════════════════════════════════════════════════

async def main() -> None:
    print("Connecting to Neo4j KG …")
    kg = Neo4jKG(REPOSITORY_ID)
    print(f"  connected → {kg.uri} / db={kg.database}")

    print("Loading LLM …")
    llm = get_chat_model()

    from app.agents.DocSynthesizer.CommentAgent.tools import CommentKGTool
    kg_tool = CommentKGTool(kg)
    
    # ── MOCK ORCHESTRATOR FILE PAYLOAD ───────────────────────────────────────
    # Since the CommentAgent no longer fetches file content directly from the KG,
    # we simulate the orchestrator passing down the 'input_files' payload.
    # We will use the kg_tool just to build this mock payload for the test.
    
    print("\nBuilding mock orchestrator file payload...")
    mock_input_files = []
    seen_files = set()
    
    for uri in INPUT_URIS:
        node = kg_tool.get_node_by_uri(uri)
        if node and node.get("file_path"):
            file_path = node["file_path"]
            if file_path not in seen_files:
                seen_files.add(file_path)
                # Fetch content from KG to serve as the simulated payload
                content = kg_tool.get_file_content(REPOSITORY_ID, file_path)
                mock_input_files.append({
                    "filename": file_path,
                    "content": content
                })
                print(f"  Added mock payload for: {file_path}")

    # 3. Build agent
    store = {} 

    agent = CommentAgent(
        llm=llm,
        knowledge_graph=kg,
        store=store,
    )

    # 4. Run
    print(f"\nRunning CommentAgent on {len(INPUT_URIS)} URI(s) …\n")
    result = await agent.generate(
        task_id="cli-run-mock-files-001",
        input_node_uris=INPUT_URIS,
        input_files=mock_input_files  # Passing the payload!
    )

    # 5. Print summary
    print("=" * 60)
    print(f"Files processed : {result.get('files_processed', 0)}")
    print(f"Comments added  : {result.get('total_comments', 0)}")
    print("=" * 60)

    for fr in result.get("file_results", []):
        print(f"\n{'─'*60}")
        print(f"FILE: {fr.get('file_path')}")
        print(f"  nodes processed : {fr.get('nodes_processed', '?')}")
        print(f"  nodes skipped   : {fr.get('nodes_skipped', '?')}")
        print(f"  applied via     : {fr.get('applied_via', '?')}")

        if fr.get("diff"):
            print("\n── DIFF ──")
            print(fr["diff"])

    if result.get("all_patches"):
        print("\n── ALL PATCHES (JSON) ──")
        print(json.dumps(result["all_patches"], indent=2))


if __name__ == "__main__":
    asyncio.run(main())
