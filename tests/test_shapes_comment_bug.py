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
    kg = Neo4jKG(REPOSITORY_ID)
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

if __name__ == "__main__":
    asyncio.run(test_shapes_comment_agent_bug_mock())

 
