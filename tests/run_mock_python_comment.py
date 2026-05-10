"""
run_mock_python_comment.py
────────────────────────────
Tests that Python docstrings are inserted INSIDE the function/class body,
not floating above it.

Usage:
    py run_mock_python_comment.py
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
# MOCK DEFINITION
# ══════════════════════════════════════════════════════════════════════════════

MOCK_URI = "mock://test/src/shapes.py#CLASS:ShapeManager"

# Code demonstrating the bug (docstrings outside classes/functions)
# The agent should insert new comments inside the defs.
MOCK_FILE_CONTENT = """\
from typing import List, Optional, Union, Dict, Any
from shapes import Circle, Rectangle, Triangle
import asyncio
import functools

def logger_decorator(verbosity: int = 1):
    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            if verbosity > 0:
                print(f"Calling {func.__name__}")
            return func(*args, **kwargs)
        return wrapper
    return decorator

class ShapeManager:
    def __init__(self, initial_shapes: Optional[List[Any]] = None) -> None:
        self.shapes: List[Any] = initial_shapes or []
        
    def add_shape(self, shape: Union[Circle, Rectangle, Triangle], check_exists: bool = False) -> bool:
        if check_exists and shape in self.shapes:
            return False
        self.shapes.append(shape)
        return True
        
    @property
    @logger_decorator(verbosity=2)
    def get_total_area(self) -> float:
        def _compute_area(s: Any) -> float:
            return float(s.area())
            
        return sum(_compute_area(shape) for shape in self.shapes)
        
    @classmethod
    async def create_and_initialize(cls, remote_url: str) -> "ShapeManager":
        manager = cls()
        await manager.fetch_remote_shapes(remote_url)
        return manager

    async def fetch_remote_shapes(self, url: str) -> None:
        await asyncio.sleep(0.1)
        self.shapes.append(Circle(radius=5))

    def clear_shapes(self) -> Dict[str, Any]:
        count = len(self.shapes)
        self.shapes.clear()
        return {"cleared_count": count, "status": "success"}
"""

MOCK_NODE_CLASS: Dict[str, Any] = {
    "uri":          MOCK_URI,
    "name":         "ShapeManager",
    "kind":         "CLASS",
    "language":     "python",
    "file_path":    "src/shapes.py",
    "code_snippet": MOCK_FILE_CONTENT,
    "code_hash":    "mock-hash-002",
    "metadata": {
        "start_line": 16,
        "end_line":   47,
        "is_public": True,
        "complexity_cyclomatic": 1,
    },
    "summary": {
        "purpose":          "Central manager class for aggregations.",
        "feature_domain":   "shapes",
        "complexity_score": 1,
    },
    "cluster_id": None,
}

MOCK_NODE_ADD: Dict[str, Any] = {
    "uri":          MOCK_URI + "_add",
    "name":         "add_shape",
    "kind":         "FUNCTION",
    "language":     "python",
    "file_path":    "src/shapes.py",
    "code_snippet": MOCK_FILE_CONTENT,
    "code_hash":    "mock-hash-003",
    "metadata": {
        "start_line": 20,
        "end_line":   24,
        "is_public": True,
        "complexity_cyclomatic": 2,
    },
    "summary": {
        "purpose":          "Adds a given shape to the manager's list.",
        "feature_domain":   "shapes",
        "complexity_score": 1,
    },
    "cluster_id": None,
}

MOCK_NODE_AREA: Dict[str, Any] = {
    "uri":          MOCK_URI + "_area",
    "name":         "get_total_area",
    "kind":         "FUNCTION",
    "language":     "python",
    "file_path":    "src/shapes.py",
    "code_snippet": MOCK_FILE_CONTENT,
    "code_hash":    "mock-hash-004",
    "metadata": {
        "start_line": 26,  # points to @property
        "end_line":   32,
        "is_public": True,
        "complexity_cyclomatic": 2,
    },
    "summary": {
        "purpose":          "Calculates sum of areas via property.",
        "feature_domain":   "shapes",
        "complexity_score": 1,
    },
    "cluster_id": None,
}

MOCK_NODE_CREATE: Dict[str, Any] = {
    "uri":          MOCK_URI + "_create",
    "name":         "create_and_initialize",
    "kind":         "FUNCTION",
    "language":     "python",
    "file_path":    "src/shapes.py",
    "code_snippet": MOCK_FILE_CONTENT,
    "code_hash":    "mock-hash-006",
    "metadata": {
        "start_line": 34,
        "end_line":   38,
        "is_public": True,
        "complexity_cyclomatic": 1,
    },
    "summary": {
        "purpose":          "Factory async method to initialize data.",
        "feature_domain":   "shapes",
        "complexity_score": 1,
    },
    "cluster_id": None,
}

MOCK_NODE_CLEAR: Dict[str, Any] = {
    "uri":          MOCK_URI + "_clear",
    "name":         "clear_shapes",
    "kind":         "FUNCTION",
    "language":     "python",
    "file_path":    "src/shapes.py",
    "code_snippet": MOCK_FILE_CONTENT,
    "code_hash":    "mock-hash-005",
    "metadata": {
        "start_line": 44,
        "end_line":   47,
        "is_public": True,
        "complexity_cyclomatic": 2,
    },
    "summary": {
        "purpose":          "Empties the shapes collection.",
        "feature_domain":   "shapes",
        "complexity_score": 1,
    },
    "cluster_id": None,
}

ALL_URIS = [MOCK_URI, MOCK_URI + "_add", MOCK_URI + "_area", MOCK_URI + "_create", MOCK_URI + "_clear"]

# ══════════════════════════════════════════════════════════════════════════════


class MockAwareKGTool(CommentKGTool):
    def get_node_by_uri(self, uri: str) -> Optional[Dict[str, Any]]:
        if uri == MOCK_URI:
            return MOCK_NODE_CLASS
        elif uri == MOCK_URI + "_add":
            return MOCK_NODE_ADD
        elif uri == MOCK_URI + "_area":
            return MOCK_NODE_AREA
        elif uri == MOCK_URI + "_create":
            return MOCK_NODE_CREATE
        elif uri == MOCK_URI + "_clear":
            return MOCK_NODE_CLEAR
        return super().get_node_by_uri(uri)

    def get_file_content(self, repository_id: str, file_path: str) -> str:
        if file_path == MOCK_NODE_CLASS["file_path"]:
            return MOCK_FILE_CONTENT
        return super().get_file_content(repository_id, file_path)


async def main() -> None:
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

    from unittest.mock import MagicMock
    kg = MagicMock()
    kg.uri = "mock-uri"
    kg.database = "mock-repo"

    llm = get_chat_model()

    print("\n── MOCK FILE (input) ──")
    for i, line in enumerate(MOCK_FILE_CONTENT.splitlines(), 1):
        print(f"  {i:>3}  {line}")
    print()

    agent = CommentAgent(
        llm=llm,
        knowledge_graph=kg,
    )

    mock_kg_tool = MockAwareKGTool(kg)
    agent.comment_tools["kg_tool"] = mock_kg_tool

    import app.agents.DocSynthesizer.CommentAgent.commentAgent as ca_module
    _orig_create = ca_module.create_comment_tools

    def _patched_create(kg_client=None, knowledge_graph=None):
        tools = _orig_create(kg_client=kg_client or knowledge_graph)
        tools["kg_tool"] = mock_kg_tool
        return tools

    ca_module.create_comment_tools = _patched_create

    from app.agents.DocSynthesizer.CommentAgent.state import CommentStyle
    mock_config = CommentAgent.create_config(
        language="python",
        comment_style=CommentStyle.DOCSTRING,
        relevance_threshold=0.2, # low threshold for test
        max_retries=2,
    )

    try:
        # Build mock input files
        mock_input_files = [{
            "filename": "src/shapes.py",
            "content": MOCK_FILE_CONTENT
        }]

        result = await agent.generate(
            task_id="mock-run-py",
            input_node_uris=ALL_URIS,
            input_files=mock_input_files,
            config=mock_config,
        )
    finally:
        ca_module.create_comment_tools = _orig_create

    print("\n" + "=" * 60)
    for fr in result["file_results"]:
        print(f"\n── UPDATED CONTENT ──\n{fr['updated_content']}")
        print(f"\n── DIFF ──\n{fr.get('diff', 'No diff output')}")

        lines = fr['updated_content'].splitlines()
        
        # Test class docstring placement
        class_line = next(i for i, l in enumerate(lines) if l.startswith("class ShapeManager:"))
        class_doc_loc = lines[class_line + 1].strip()
        print("\n── PYTHON VALIDATION ──")
        print(f"Class docstring inside body: {'✅ YES' if class_doc_loc.startswith('\"\"\"') else '❌ NO'}")

        # Test add_shape placement
        def_add = next(i for i, l in enumerate(lines) if l.strip().startswith("def add_shape"))
        add_doc_loc = lines[def_add + 1].strip()
        print(f"add_shape docstring inside body: {'✅ YES' if add_doc_loc.startswith('\"\"\"') else '❌ NO'}")

        # Test func docstring placement (bypassing decorators)
        def_area = next(i for i, l in enumerate(lines) if l.strip().startswith("def get_total_area"))
        area_doc_loc = lines[def_area + 1].strip()
        print(f"get_total_area docstring inside body (passed decorators): {'✅ YES' if area_doc_loc.startswith('\"\"\"') else '❌ NO'}")

        # Test async class method
        def_create = next(i for i, l in enumerate(lines) if l.strip().startswith("async def create_and_initialize"))
        create_doc_loc = lines[def_create + 1].strip()
        print(f"create_and_initialize docstring inside body: {'✅ YES' if create_doc_loc.startswith('\"\"\"') else '❌ NO'}")

        # Test clear_shapes placement
        def_clear = next(i for i, l in enumerate(lines) if l.strip().startswith("def clear_shapes"))
        clear_doc_loc = lines[def_clear + 1].strip()
        print(f"clear_shapes docstring inside body: {'✅ YES' if clear_doc_loc.startswith('\"\"\"') else '❌ NO'}")

if __name__ == "__main__":
    asyncio.run(main())
