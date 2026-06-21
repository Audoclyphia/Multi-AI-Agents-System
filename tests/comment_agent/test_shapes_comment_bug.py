"""
Standalone test runner for the shapes.py comment agent bug mock using the full Agent LLM workflow.

Usage (from workspace root):
    python tests/test_shapes_comment_bug.py
    or
    pytest tests/test_shapes_comment_bug.py
"""
import sys
import os
import asyncio
import pytest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

from langchain_core.messages import AIMessage

# ── path setup ────────────────────────────────────────────────────────────────
ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
load_dotenv(ROOT_DIR / "app" / ".env")

# ── imports ───────────────────────────────────────────────────────────────────
from app.infrastructure.llm.provider import get_chat_model
from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
from app.agents.DocSynthesizer.CommentAgent.tools import CommentKGTool
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG



REPOSITORY_ID = "AbanobEssam19/Test_Shape_Manager"
FILE_PATH_CANDIDATES = ["shapes.py"]
LOCAL_SHAPES_PATH = ROOT_DIR / "Test_Shape_Manager" / "shapes.py"

# ══════════════════════════════════════════════════════════════════════════════


@pytest.fixture
def mock_llm():
    llm = MagicMock()
    llm.bind = MagicMock(return_value=llm)
    llm.ainvoke = AsyncMock(return_value=AIMessage(content='{"uri1": "A comment"}'))
    return llm


@pytest.fixture
def kg_with_nodes():
    kg = MagicMock()
    kg.repo_id = "test/repo"

    def _query(_query, params):
        uri = params.get("uri")
        node_map = {
            "uri1": {
                "uri": "uri1",
                "name": "Circle",
                "kind": "CLASS",
                "file_path": "shapes.py",
                "language": "python",
                "code_snippet": "class Circle:\n    pass",
                "code_hash": "hash-1",
                "summary_purpose": "Represents a circle shape",
                "summary_feature_domain": "Shapes",
                "summary_complexity_score": 3,
                "metadata": {
                    "has_existing_comment": False,
                    "is_public": True,
                    "complexity_cyclomatic": 2,
                    "is_modified": True,
                    "start_line": 1,
                    "end_line": 2,
                },
            },
            "uri2": {
                "uri": "uri2",
                "name": "Rectangle",
                "kind": "CLASS",
                "file_path": "shapes.py",
                "language": "python",
                "code_snippet": "class Rectangle:\n    pass",
                "code_hash": "hash-2",
                "summary_purpose": "Represents a rectangle shape",
                "summary_feature_domain": "Shapes",
                "summary_complexity_score": 3,
                "metadata": {
                    "has_existing_comment": False,
                    "is_public": True,
                    "complexity_cyclomatic": 2,
                    "is_modified": True,
                    "start_line": 3,
                    "end_line": 4,
                },
            },
        }
        return [node_map[uri]] if uri in node_map else []

    kg.query = MagicMock(side_effect=_query)
    return kg


@pytest.fixture
def comment_agent(mock_llm, kg_with_nodes):
    return CommentAgent(llm=mock_llm, knowledge_graph=kg_with_nodes, store={})

@pytest.mark.asyncio
async def test_shapes_comment_agent_bug_mock():
    def _skip_or_return(reason: str) -> None:
        if os.getenv("PYTEST_CURRENT_TEST"):
            pytest.skip(reason)
        print(f"SKIPPED: {reason}")
        return

    if not os.getenv("NEO4J_URI"):
        return _skip_or_return("NEO4J_URI not set")

    print("Loading LLM …")
    # Wrap in try/except so if you do not have an API KEY during this test, it still fails gracefully.
    llm = get_chat_model()
    
    print("Building CommentAgent …")
    try:
        kg = Neo4jKG(REPOSITORY_ID)
    except ValueError as e:
        return _skip_or_return(f"Neo4j repo not found: {e}")
    
    kg_tool = CommentKGTool(kg)

    file_path = None
    nodes = []
    for candidate in FILE_PATH_CANDIDATES:
        nodes = kg_tool.get_nodes_for_file(REPOSITORY_ID, candidate)
        if nodes:
            file_path = candidate
            break

    if not nodes:
        return _skip_or_return("No KG nodes found for shapes.py")

    print("KG nodes for shapes.py:")
    for node in nodes:
        uri = node.get("uri")
        name = node.get("name")
        kind = node.get("kind")
        meta = node.get("metadata", {}) or {}
        start_line = meta.get("start_line")
        end_line = meta.get("end_line")
        print(f"- {kind} {name} uri={uri} start={start_line} end={end_line}")

    input_node_uris = [n["uri"] for n in nodes if n.get("uri")]
    if not input_node_uris:
        return _skip_or_return("KG nodes missing URIs for shapes.py")

    content = LOCAL_SHAPES_PATH.read_text(encoding="utf-8")

    agent = CommentAgent(
        llm=llm,
        knowledge_graph=kg,
        store={}
    )

    print("\\nRunning CommentAgent on shapes.py KG nodes …")
    result = await agent.generate(
        task_id="cli-shapes-bug-test-001",
        input_node_uris=input_node_uris,
        input_files=[{"path": file_path, "content": content}],
    )

    print("=" * 60)
    print(f"Files processed : {result.get('files_processed', 0)}")
    print(f"Comments added  : {result.get('total_comments', 0)}")
    print("=" * 60)

    for fr_dict in result.get("file_results", []):
        # Handle dict or generic Object mapping depending on Pydantic/dataclass serialization 
        fr = fr_dict if isinstance(fr_dict, dict) else fr_dict.__dict__
        
        file_path = fr.get('file_path', 'unknown')
        diff_str = fr.get('diff', '')
        
        print(f"\nFILE: {file_path}")
        if diff_str:
            print("\n── DIFF ──")
            print(diff_str)

    assert result.get("files_processed", 0) == 1, "File was not processed"
    
    file_result = result["file_results"][0]
    file_result_dict = file_result if isinstance(file_result, dict) else file_result.__dict__
    final_output = file_result_dict.get('updated_content', '')

    assert "raise NotImplementedError" in final_output, "The body of perimeter was deleted!"
    assert "class Circle(Shape):" in final_output, "The Circle class declaration was deleted!"
    assert "return 2 * math.pi * self.radius" in final_output, "The perimeter return statement was deleted!"
    assert "return self.width * self.height" in final_output, "Rectangle area body was deleted!"
    assert "return math.sqrt" in final_output, "Triangle area body was deleted!"
    
    print("\\n" + "=" * 60)
    print("Test passed successfully! LLM generated the comments and no code was deleted.")
    print("=" * 60)


@pytest.mark.asyncio
async def test_batch_generation_is_invoked(comment_agent, mock_llm):
    """Batch comment generation must run, not be silently skipped."""
    call_log = []

    async def _record_calls(msgs):
        call_log.append(msgs)
        return AIMessage(content='{"uri1": "A comment", "uri2": "Another comment"}')

    mock_llm.ainvoke = AsyncMock(side_effect=_record_calls)

    always_relevant = MagicMock()
    always_relevant.is_relevant = MagicMock(return_value=(True, 1.0))

    result = await comment_agent.generate(
        task_id="t1",
        input_node_uris=["uri1", "uri2"],
        input_files=[
            {
                "path": "shapes.py",
                "content": "class Circle:\n    pass\n\nclass Rectangle:\n    pass\n",
            }
        ],
        config={"embedding_checker": always_relevant},
    )

    # At least one batch LLM call must have happened
    assert len(call_log) >= 1, "Batch generation was silently skipped"
    assert result.get("total_comments", 0) > 0, "Batch generation ran but produced no comments"

if __name__ == "__main__":
    asyncio.run(test_shapes_comment_agent_bug_mock())

 
