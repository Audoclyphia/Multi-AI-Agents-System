"""DocSynthesizer -> CommentAgent integration output test."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import List

import pytest

# Ensure repo root is on sys.path for direct execution
ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT_DIR))

from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
from app.agents.DocSynthesizer.CommentAgent.tools import CommentKGTool
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.infrastructure.llm.provider import get_chat_model
from tests.doc_synthesizer.conftest import _base_state, _build_mock_llm


pytestmark = pytest.mark.integration


def _get_repo_id() -> str:
    return os.getenv("COMMENT_AGENT_REPO_ID", "AbanobEssam19/Test_LMS")


def _get_input_uris() -> List[str]:
    raw = os.getenv("COMMENT_AGENT_URIS")
    if raw:
        try:
            parsed = json.loads(raw)
            if isinstance(parsed, list):
                return [str(uri) for uri in parsed if uri]
        except (TypeError, ValueError, json.JSONDecodeError):
            pass
    return [
        "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/service/impl/UserServiceImpl.java#CLASS:UserServiceImpl",
        "repo://AbanobEssam19/Test_LMS/src/main/java/com/example/lms/controller/AssignmentController.java#ENDPOINT:AssignmentController.gradeSubmission",
    ]


@pytest.mark.asyncio
async def test_doc_synthesizer_invokes_comments_and_prints_output():
    if not os.getenv("NEO4J_URI"):
        pytest.skip("NEO4J_URI not set")

    repo_id = _get_repo_id()
    input_uris = _get_input_uris()
    if not input_uris:
        pytest.skip("No COMMENT_AGENT_URIS provided")

    kg = Neo4jKG(repo_id)
    llm = get_chat_model()
    kg_tool = CommentKGTool(kg)

    mock_input_files = []
    
    

    comments_agent = CommentAgent(
        llm=llm,
        knowledge_graph=kg,
        store={},
    )
    doc_synthesizer = DocSynthesizerAgent(
        llm=_build_mock_llm(),
        sub_agents={"comments": comments_agent},
    )

    state = _base_state("update")
    state["added_nodes"] = [
        {
            "uri": input_uris[0],
            "file_path": mock_input_files[0]["filename"] if mock_input_files else "",
        }
    ]
    state["modified_nodes"] = [
        {
            "uri": input_uris[1] if len(input_uris) > 1 else input_uris[0],
            "file_path": mock_input_files[1]["filename"] if len(mock_input_files) > 1 else "",
        }
    ]
    state["files"] = mock_input_files

    result = await doc_synthesizer._invoke_comments(comments_agent, state)

    print("=" * 60)
    print(result.get("content", ""))
    print("=" * 60)

    for fr in result.get("file_results", []):
        print(f"\n{'-' * 60}")
        print(f"FILE: {fr.get('file_path')}")
        print(f"  nodes processed : {fr.get('nodes_processed', '?')}")
        print(f"  nodes skipped   : {fr.get('nodes_skipped', '?')}")
        print(f"  applied via     : {fr.get('applied_via', '?')}")
        if fr.get("diff"):
            print("\n-- DIFF --")
            print(fr["diff"])

    if result.get("patches"):
        print("\n-- ALL PATCHES (JSON) --")
        print(json.dumps(result["patches"], indent=2))

    assert isinstance(result, dict)


if __name__ == "__main__":
    import asyncio

    if not os.getenv("NEO4J_URI"):
        print("NEO4J_URI not set; skipping.")
    else:
        asyncio.run(test_doc_synthesizer_invokes_comments_and_prints_output())
