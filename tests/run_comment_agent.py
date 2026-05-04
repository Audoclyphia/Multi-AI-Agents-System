"""
Standalone runner for CommentAgent with live Neo4j KG.

Usage (from workspace root):
    python run_comment_agent.py

Edit the INPUT section below before running.
"""
import sys
from pathlib import Path

# ── path setup ────────────────────────────────────────────────────────────────
# 'app/' must be on sys.path because infrastructure modules use bare imports
# like `from domain.enums...` (no 'app.' prefix).
APP_DIR = Path(__file__).parent.parent / "app"
sys.path.insert(0, str(APP_DIR.parent))

# Load .env before any settings/Neo4j imports so os.getenv() picks them up.
from dotenv import load_dotenv
load_dotenv(APP_DIR / ".env")

# ── imports ───────────────────────────────────────────────────────────────────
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

REPOSITORY_ID = "AbanobEssam19/Test_LMS"         # matches NEO4J_DATABASE in .env

# List of KG node URIs to generate comments for.
# Format: repo://<repository_id>/<file_path>#<symbol_signature>
INPUT_URIS = [
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/service/impl/UserServiceImpl.java#CLASS:UserServiceImpl",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/service/impl/QuestionServiceImpl.java#CLASS:QuestionServiceImpl",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/service/impl/NotificationServiceImpl.java#CLASS:NotificationServiceImpl",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/controller/AssignmentController.java#ENDPOINT:AssignmentController.gradeSubmission",
    "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/controller/AssignmentController.java#ENDPOINT:AssignmentController.getSubmissions",
    # add more URIs here ...
]

# Optional: override defaults
# CUSTOM_CONFIG = CommentAgent.create_config(
#     language="python",
#     verbosity=CommentVerbosity.STANDARD,
#     comment_style=CommentStyle.AUTO,
#     complexity_threshold=5,
#     comment_public_only=False,
#     max_retries=2,
#     check_grammar=False,
#     relevance_threshold=0.5,
# )

# ══════════════════════════════════════════════════════════════════════════════


async def main() -> None:
    # 1. Connect to Neo4j (reads NEO4J_* vars already loaded from .env)
    print("Connecting to Neo4j KG …")
    kg = Neo4jKG(REPOSITORY_ID)
    print(f"  connected → {kg.uri} / db={kg.database}")

    # 2. Build LLM (reads LLM_* vars from .env / settings)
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
        print(f"  metadata keys      : {list(meta.keys()) or 'EMPTY'}")
        print(f"  complexity_cyclo   : {meta.get('complexity_cyclomatic', 'MISSING')}")
        print(f"  is_public          : {meta.get('is_public', 'MISSING')}")
        print(f"  is_modified        : {meta.get('is_modified', 'MISSING')}")
        print(f"  has_existing_comment: {meta.get('has_existing_comment', 'MISSING')}")
        print(f"  start_line         : {meta.get('start_line', 'MISSING')}")
        print(f"  end_line           : {meta.get('end_line', 'MISSING')}")
        print(f"  summary keys       : {list(summary.keys()) or 'EMPTY'}")
        print(f"  complexity_score   : {summary.get('complexity_score', 'MISSING')}")
        print(f"  purpose            : {(summary.get('purpose') or '')[:80]}")
    print("\n" + "═" * 60 + "\n")
    # 3. Build agent
    # InMemoryStore persists for the lifetime of this process.
    # Replace with a persistent store (e.g. Redis, SQLite) to retain
    # memories across separate runs.
    store = {}  # simple dict store — keys are namespaces, values are lists of memory entries

    agent = CommentAgent(
        llm=llm,
        knowledge_graph=kg,
        store=store,
    )

    # 4. Run
    print(f"Running CommentAgent on {len(INPUT_URIS)} URI(s) …\n")
    # Need to simulate orchestrator file payload
    mock_input_files = []
    seen = set()
    from app.agents.DocSynthesizer.CommentAgent.tools import CommentKGTool
    kg_tool = CommentKGTool(kg)
    for uri in INPUT_URIS:
        node = kg_tool.get_node_by_uri(uri)
        if node and node.get("file_path"):
            fp = node["file_path"]
            if fp not in seen:
                seen.add(fp)
                content = kg_tool.get_file_content(REPOSITORY_ID, fp)
                mock_input_files.append({"filename": fp, "content": content})

    result = await agent.generate(
        task_id="cli-run-001",
        input_node_uris=INPUT_URIS,
        input_files=mock_input_files,
    )

    # 5. Print summary
    print("=" * 60)
    print(f"Files processed : {result['files_processed']}")
    print(f"Comments added  : {result['total_comments']}")
    print("=" * 60)

    for fr in result["file_results"]:
        print(f"\n{'─'*60}")
        print(f"FILE: {fr['file_path']}")
        print(f"  nodes processed : {fr.get('nodes_processed', '?')}")
        print(f"  nodes skipped   : {fr.get('nodes_skipped', '?')}")
        print(f"  applied via     : {fr.get('applied_via', '?')}")
        if fr.get("errors"):
            print(f"  errors          : {fr['errors']}")

        if fr.get("diff"):
            print("\n── DIFF ──")
            print(fr["diff"])

        print("\n── UPDATED CONTENT ──")
        print(fr["updated_content"])

    # Full patch list as JSON for inspection
    if result["all_patches"]:
        print("\n── ALL PATCHES (JSON) ──")
        print(json.dumps(result["all_patches"], indent=2))

    # ── Memory inspection ─────────────────────────────────────────────────────
    print("\n" + "═" * 60)
    print("MEMORY AFTER THIS RUN")
    print("═" * 60)

    namespace = ("comment_agent", REPOSITORY_ID)
    try:
        entries = store.get(namespace, [])
        if not entries:
            print("  (empty — no memories stored yet)")
        else:
            good_entries    = [e for e in entries if e.get("type") == "good_example"]
            failure_entries = [e for e in entries if e.get("type") == "failure_pattern"]

            print(f"  Total entries : {len(entries)}")
            print(f"  Good examples : {len(good_entries)}")
            print(f"  Failures      : {len(failure_entries)}")

            if good_entries:
                print("\n── GOOD EXAMPLES ──")
                for e in good_entries:
                    print(f"\n  [{e.get('kind')}] key={e.get('_key')}")
                    print(f"  language : {e.get('language')}")
                    print(f"  purpose  : {e.get('purpose', '')[:80]}")
                    print(f"  comment  : {e.get('comment', '')[:150]}")

            if failure_entries:
                print("\n── FAILURE PATTERNS ──")
                for e in failure_entries:
                    print(f"\n  [{e.get('kind')}] key={e.get('_key')}")
                    print(f"  language       : {e.get('language')}")
                    print(f"  failure_reason : {e.get('failure_reason', '')}")
                    print(f"  bad_comment    : {e.get('bad_comment', '')[:100]}")
                    print(f"  purpose        : {e.get('purpose', '')[:80]}")

    except Exception as exc:
        print(f"  failed to read memory: {exc}")

    print("═" * 60)


if __name__ == "__main__":
    asyncio.run(main())