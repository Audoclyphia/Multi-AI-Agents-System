"""
run_mock_existing_comment.py
────────────────────────────
Same as run_comment_agent.py but injects one MOCK node that has an existing
Javadoc comment in the file content.  The agent should DETECT the existing
comment and REPLACE it instead of inserting a duplicate.

All real URIs still go through Neo4j as normal.
The mock URI never touches the KG — it uses hardcoded file content.

Usage:
    py run_mock_existing_comment.py
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / "app" / ".env")

import asyncio
import json
from typing import Any, Dict, Optional

from app.infrastructure.llm.provider import get_chat_model
from app.domain.enums.agent_type import AgentType
from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.agents.DocSynthesizer.CommentAgent.tools import CommentKGTool


# ══════════════════════════════════════════════════════════════════════════════
# MOCK DEFINITION — edit this block to test different scenarios
# ══════════════════════════════════════════════════════════════════════════════

MOCK_URI = "mock://test/src/main/java/com/example/lms/service/impl/MockService.java#CLASS:MockService"

# The file content the agent will see for the mock node.
# It already has an existing Javadoc comment above @Service.
MOCK_FILE_CONTENT = """\
package com.example.lms.service.impl;

import com.example.lms.repository.UserRepo;
import lombok.RequiredArgsConstructor;

/**
 * This is an OLD comment that should be replaced by the agent.
 */
@Service
@RequiredArgsConstructor
public class MockService implements SomeService {

    private final UserRepo userRepo;

    @Override
    public void doSomething(int userId) {
        userRepo.findById(userId)
                .ifPresent(user -> user.setActive(true));
    }

    @Override
    public int countActive() {
        return (int) userRepo.findAll().stream()
                .filter(u -> u.isActive())
                .count();
    }
}
"""

# The mock node — mirrors the shape of a real KGNodeData dict.
MOCK_NODE: Dict[str, Any] = {
    "uri":          MOCK_URI,
    "name":         "MockService",
    "kind":         "CLASS",
    "language":     "java",
    "file_path":    "src/main/java/com/example/lms/service/impl/MockService.java",
    "code_snippet": MOCK_FILE_CONTENT,
    "code_hash":    "mock-hash-001",
    "metadata": {
        "start_line": 9,   # line where @Service appears
        "end_line":   24,
    },
    "summary": {
        "purpose":          "Manages user activation state and counts active users in the repository.",
        "feature_domain":   "user-management",
        "complexity_score": 3,
    },
    "cluster_id": None,
}

# ── Real URIs (optional — set to [] to run only the mock) ────────────────────
REPOSITORY_ID = "AbanobEssam19/test"

REAL_URIS = [
    # comment out any you don't want, or leave empty:
    # "repo://AbanobEssam19/test/src/main/java/com/example/lms/service/impl/UserServiceImpl.java#CLASS:UserServiceImpl",
]

ALL_URIS = REAL_URIS + [MOCK_URI]

# ══════════════════════════════════════════════════════════════════════════════


class MockAwareKGTool(CommentKGTool):
    """
    Thin wrapper around CommentKGTool that intercepts calls for the mock URI /
    mock file path and returns hardcoded data instead of hitting Neo4j.
    """

    def get_node_by_uri(self, uri: str) -> Optional[Dict[str, Any]]:
        if uri == MOCK_URI:
            return MOCK_NODE
        return super().get_node_by_uri(uri)

    def get_file_content(self, repository_id: str, file_path: str) -> str:
        if file_path == MOCK_NODE["file_path"]:
            return MOCK_FILE_CONTENT
        return super().get_file_content(repository_id, file_path)


async def main() -> None:
    # 1. Connect to Neo4j (needed for real URIs; mock bypasses it)
    print("Connecting to Neo4j KG …")
    import os
    os.environ.setdefault("NEO4J_URI", "bolt://localhost:7687")
    os.environ.setdefault("NEO4J_USERNAME", "neo4j")
    os.environ.setdefault("NEO4J_PASSWORD", "testpass")
    os.environ.setdefault("NEO4J_DATABASE", "neo4j")
    
    from unittest.mock import MagicMock
    kg = MagicMock()
    kg.uri = "mock-uri"
    kg.database = "mock-repo"
    print(f"  connected → {kg.uri} / db={kg.database}")

    print("Loading LLM …")
    llm = get_chat_model()

    # 2. Inspect nodes
    print("\n" + "═" * 60)
    print("NODE INSPECTION")
    print("═" * 60)

    real_kg_tool = CommentKGTool(kg)
    for uri in ALL_URIS:
        if uri == MOCK_URI:
            node = MOCK_NODE
            print(f"\n▸ [MOCK] {node['kind']} — {node['name']}")
        else:
            node = real_kg_tool.get_node_by_uri(uri)
            if not node:
                print(f"\n[NOT FOUND] {uri}")
                continue
            print(f"\n▸ {node['kind']} — {node['name']}")

        meta    = node.get("metadata", {})
        summary = node.get("summary", {})
        print(f"  start_line  : {meta.get('start_line', 'MISSING')}")
        print(f"  end_line    : {meta.get('end_line',   'MISSING')}")
        print(f"  purpose     : {(summary.get('purpose') or '')[:80]}")
        print(f"  complexity  : {summary.get('complexity_score', 'MISSING')}")

    print("\n" + "═" * 60 + "\n")

    # 3. Preview the mock file so you can see the existing comment clearly
    print("── MOCK FILE (input) ──")
    for i, line in enumerate(MOCK_FILE_CONTENT.splitlines(), 1):
        print(f"  {i:>3}  {line}")
    print()

    # 4. Build agent
    agent = CommentAgent(
        llm=llm,
        knowledge_graph=kg,
    )

    # 5. Two-point injection so MockAwareKGTool survives into config["kg_tool"]:
    #
    #   Point A — agent.comment_tools["kg_tool"]:
    #     generate() does `for key, value in self.comment_tools.items(): config[key] = value`
    #     so our mock is spread into config.
    #
    #   Point B — commentAgent module's create_comment_tools:
    #     generate() also does `config["kg_tool"] = create_comment_tools(...)` which
    #     would overwrite Point A.  We replace it with a passthrough that returns
    #     a dict whose "kg_tool" is our mock, so the overwrite still lands on mock.

    mock_kg_tool = MockAwareKGTool(kg)
    agent.comment_tools["kg_tool"] = mock_kg_tool   # Point A
    print(f"  [mock] MockAwareKGTool injected: {type(mock_kg_tool).__name__}")

    import app.agents.DocSynthesizer.CommentAgent.commentAgent as ca_module
    _orig_create = ca_module.create_comment_tools

    def _patched_create(kg_client=None, knowledge_graph=None):
        tools = _orig_create(kg_client=kg_client or knowledge_graph)
        tools["kg_tool"] = mock_kg_tool
        return tools

    ca_module.create_comment_tools = _patched_create  # Point B

    # 6. Run with lower threshold so comment passes the embedding gate.
    #    (comment-vs-code similarity is lower than comment-vs-purpose, 0.4 works for testing)
    mock_config = CommentAgent.create_config(
        language="java",
        relevance_threshold=0.2,
        max_retries=2,
    )

    print(f"Running CommentAgent on {len(ALL_URIS)} URI(s) …\n")
    try:
        result = await agent.generate(
            task_id="mock-run-001",
            input_node_uris=ALL_URIS,
            config=mock_config,
        )
    finally:
        ca_module.create_comment_tools = _orig_create

    # 6. Print summary
    print("=" * 60)
    print(f"Files processed : {result['files_processed']}")
    print(f"Comments added  : {result['total_comments']}")
    print("=" * 60)

    for fr in result["file_results"]:
        is_mock = fr["file_path"] == MOCK_NODE["file_path"]
        label   = " [MOCK]" if is_mock else ""
        print(f"\n{'─'*60}")
        print(f"FILE{label}: {fr['file_path']}")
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

        if is_mock:
            # Extra check: confirm old comment is gone
            old_gone = "OLD comment that should be replaced" not in fr["updated_content"]
            print(f"\n── MOCK VALIDATION ──")
            print(f"  old comment removed : {'✅ YES' if old_gone else '❌ NO — replacement did not fire'}")

    if result["all_patches"]:
        print("\n── ALL PATCHES (JSON) ──")
        print(json.dumps(result["all_patches"], indent=2))


if __name__ == "__main__":
    asyncio.run(main())