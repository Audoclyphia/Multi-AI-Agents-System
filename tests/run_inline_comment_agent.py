"""
run_inline_comment_agent.py
───────────────────────────
Same as run_comment_agent.py but forces CommentStyle.INLINE for all nodes.
Instead of Javadoc /** ... */ blocks, the agent generates trailing // comments.

Usage:
    py run_inline_comment_agent.py
"""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).parent.parent
APP_DIR = ROOT_DIR / "app"
sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
load_dotenv(APP_DIR / ".env")

import asyncio
import json

from app.infrastructure.llm.provider import get_chat_model
from app.domain.enums.agent_type import AgentType
from app.agents.DocSynthesizer.CommentAgent.commentAgent import (
    CommentAgent,
    CommentStyle,
    CommentVerbosity,
)
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG

# ══════════════════════════════════════════════════════════════════════════════
# INPUT — edit these before running
# ══════════════════════════════════════════════════════════════════════════════

REPOSITORY_ID = "AbanobEssam19/Test_LMS"

INPUT_URIS = [
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/service/impl/UserServiceImpl.java#CLASS:UserServiceImpl",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/service/impl/QuestionServiceImpl.java#CLASS:QuestionServiceImpl",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/service/impl/NotificationServiceImpl.java#CLASS:NotificationServiceImpl",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/controller/AssignmentController.java#ENDPOINT:AssignmentController.gradeSubmission",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/controller/AssignmentController.java#ENDPOINT:AssignmentController.getSubmissions",
]

# ══════════════════════════════════════════════════════════════════════════════


async def main() -> None:
    print("Connecting to Neo4j KG …")
    kg = Neo4jKG(REPOSITORY_ID)
    print(f"  connected → {kg.uri} / db={kg.database}")

    print("Loading LLM …")
    llm = get_chat_model()

    print("\n" + "═" * 60)
    print("KG NODE INSPECTION")
    print("═" * 60)
    from app.agents.DocSynthesizer.CommentAgent.tools import CommentKGTool
    kg_tool = CommentKGTool(kg)
    for uri in INPUT_URIS:
        node = kg_tool.get_node_by_uri(uri)
        if not node:
            print(f"\n[NOT FOUND] {uri}")
            continue
        meta    = node.get("metadata", {})
        summary = node.get("summary", {})
        print(f"\n▸ {node['kind']} — {node['name']}")
        print(f"  start_line         : {meta.get('start_line', 'MISSING')}")
        print(f"  end_line           : {meta.get('end_line', 'MISSING')}")
        print(f"  complexity_score   : {summary.get('complexity_score', 'MISSING')}")
        print(f"  purpose            : {(summary.get('purpose') or '')[:80]}")
    print("\n" + "═" * 60 + "\n")

    agent = CommentAgent(
        llm=llm,
        knowledge_graph=kg,
    )

    # Force inline style for all nodes regardless of kind.
    # CommentStyle.INLINE overrides the _KIND_TO_STYLE resolver so CLASS and
    # ENDPOINT nodes get "// ..." instead of "/** ... */".
    inline_config = CommentAgent.create_config(
        language="java",
        comment_style=CommentStyle.INLINE,
        relevance_threshold=0.4,
        max_retries=2,
    )

    mock_input_files = []
    for uri in INPUT_URIS:
        node = kg_tool.get_node_by_uri(uri)
        if node and node.get("file_path"):
            file_path = node["file_path"]
            if not any(f["filename"] == file_path for f in mock_input_files):
                content = kg_tool.get_file_content(REPOSITORY_ID, file_path)
                mock_input_files.append({
                    "filename": file_path,
                    "content": content
                })

    print(f"Running CommentAgent on {len(INPUT_URIS)} URI(s) [style=INLINE] …\n")
    result = await agent.generate(
        task_id="inline-run-001",
        input_node_uris=INPUT_URIS,
        input_files=mock_input_files,
        config=inline_config,
    )

    print("=" * 60)
    print(f"Files processed : {result['files_processed']}")
    print(f"Comments added  : {result['total_comments']}")
    print("=" * 60)

    for fr in result["file_results"]:
        print(f"\n{'─'*60}")
        print(f"FILE: {fr['file_path']}")
        print(f"  nodes processed : {fr.get('nodes_processed', '?')}")
        print(f"  nodes skipped   : {fr.get('nodes_skipped',   '?')}")
        print(f"  applied via     : {fr.get('applied_via',     '?')}")
        if fr.get("errors"):
            print(f"  errors          : {fr['errors']}")

        if fr.get("diff"):
            print("\n── DIFF ──")
            print(fr["diff"])

        print("\n── UPDATED CONTENT ──")
        print(fr["updated_content"])

    if result["all_patches"]:
        print("\n── ALL PATCHES (JSON) ──")
        print(json.dumps(result["all_patches"], indent=2))


if __name__ == "__main__":
    asyncio.run(main())