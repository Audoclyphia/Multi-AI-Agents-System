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
from unittest.mock import patch, MagicMock

# ── path setup ────────────────────────────────────────────────────────────────
ROOT_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(ROOT_DIR))

from dotenv import load_dotenv
load_dotenv(ROOT_DIR / "app" / ".env")

# ── imports ───────────────────────────────────────────────────────────────────
from app.infrastructure.llm.provider import get_chat_model
from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
from app.agents.DocSynthesizer.CommentAgent.tools import CommentKGTool

# ══════════════════════════════════════════════════════════════════════════════
# INPUT MOCK DATA
# ══════════════════════════════════════════════════════════════════════════════

ORIGINAL_CONTENT = '''import math

class Shape:
    def __init__(self, name):
        self.name = name
    
    def area(self):
        raise NotImplementedError
    
    def perimeter(self):
        raise NotImplementedError

class Circle(Shape):
    def __init__(self, radius):
        super().__init__("Circle")
        self.radius = radius
    
    def area(self):
        return math.pi * self.radius ** 2
    
    def perimeter(self):
        return 2 * math.pi * self.radius
'''

MOCK_NODES = {
    "repo://1/shapes.py#Shape.perimeter": {
        "uri": "repo://1/shapes.py#Shape.perimeter",
        "name": "perimeter",
        "kind": "FUNCTION",
        "file_path": "shapes.py",
        "language": "python",
        "code_snippet": "    def perimeter(self):\n        raise NotImplementedError",
        "summary": {"purpose": "Calculates the perimeter of the shape.", "feature_domain": "Math", "complexity_score": 1},
        "metadata": {"start_line": 11, "end_line": 12}
    },
    "repo://1/shapes.py#Circle": {
        "uri": "repo://1/shapes.py#Circle",
        "name": "Circle",
        "kind": "CLASS",
        "file_path": "shapes.py",
        "language": "python",
        "code_snippet": "class Circle(Shape):\n    def __init__(self, radius):\n        ...",
        "summary": {"purpose": "A circle shape defined by a radius.", "feature_domain": "Math", "complexity_score": 1},
        "metadata": {"start_line": 14, "end_line": 23}
    },
    "repo://1/shapes.py#Circle.perimeter": {
        "uri": "repo://1/shapes.py#Circle.perimeter",
        "name": "perimeter",
        "kind": "FUNCTION",
        "file_path": "shapes.py",
        "language": "python",
        "code_snippet": "    def perimeter(self):\n        return 2 * math.pi * self.radius",
        "summary": {"purpose": "Calculates the perimeter of the circle.", "feature_domain": "Math", "complexity_score": 1},
        "metadata": {"start_line": 22, "end_line": 23}
    }
}

# ══════════════════════════════════════════════════════════════════════════════

@pytest.mark.asyncio
async def test_shapes_comment_agent_bug_mock():
    print("Loading LLM …")
    # Wrap in try/except so if you do not have an API KEY during this test, it still fails gracefully.
    llm = get_chat_model()
    
    print("Building CommentAgent …")
    agent = CommentAgent(
        llm=llm,
        knowledge_graph=MagicMock(),
        store={}
    )

    def mock_get_node(self, uri):
        return MOCK_NODES.get(uri)

    with patch.object(CommentKGTool, 'get_node_by_uri', new=mock_get_node):
        print("\\nRunning CommentAgent on shapes.py mock …")
        result = await agent.generate(
            task_id="cli-shapes-bug-test-001",
            input_node_uris=list(MOCK_NODES.keys()),
            input_files=[{"filename": "shapes.py", "content": ORIGINAL_CONTENT}]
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
    
    print("\\n" + "=" * 60)
    print("Test passed successfully! LLM generated the comments and no code was deleted.")
    print("=" * 60)

if __name__ == "__main__":
    asyncio.run(test_shapes_comment_agent_bug_mock())

 
