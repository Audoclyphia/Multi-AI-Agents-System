"""Deterministic tests for CommentAgent patching — no LLM or Neo4j required."""

import pytest

from app.agents.DocSynthesizer.CommentAgent.nodes import (
    _code_lines_preserved,
    _extract_preserved_code_lines,
    generate_batch_diff_node,
)
from app.agents.DocSynthesizer.CommentAgent.tools import (
    PatchApplicator,
    _find_trailing_inline_comment,
    create_comment_tools,
)


SHAPES_PY = """import math

class Shape:
    def area(self):
        raise NotImplementedError

class Circle(Shape):
    def __init__(self, radius):
        self.radius = radius

    def area(self):
        return math.pi * self.radius ** 2

    def perimeter(self):
        raise NotImplementedError
"""


def _make_batch_state(file_content: str, pending_edits: list, file_path: str = "shapes.py"):
    tools = create_comment_tools(kg_client=None)
    return {
        "current_file_content": file_content,
        "current_file_path": file_path,
        "pending_edits": pending_edits,
        "file_results": [],
        "all_patches": [],
        "current_file_index": 0,
        "config": {
            "patch_applicator": tools["patch_applicator"],
            "diff_applicator": tools["diff_applicator"],
            "language": "python",
        },
    }


@pytest.mark.asyncio
async def test_generate_batch_diff_preserves_method_bodies():
    """Comment insertion must not delete raise NotImplementedError or return statements."""
    state = _make_batch_state(
        SHAPES_PY,
        [
            {
                "node_uri": "repo://test/shapes.py#Circle.area",
                "start_line": 12,
                "end_line": 13,
                "language": "python",
                "formatted_comment": '"""Returns the area of the circle."""',
                "style": "docstring",
                "replaced_existing": False,
                "existing_start": None,
                "existing_end": None,
            },
            {
                "node_uri": "repo://test/shapes.py#Circle.perimeter",
                "start_line": 15,
                "end_line": 16,
                "language": "python",
                "formatted_comment": '"""Returns the perimeter of the circle."""',
                "style": "docstring",
                "replaced_existing": False,
                "existing_start": None,
                "existing_end": None,
            },
        ],
    )

    result = await generate_batch_diff_node(state)
    fr = result["file_results"][0]
    updated = fr["updated_content"]

    assert "raise NotImplementedError" in updated
    assert "return math.pi * self.radius ** 2" in updated
    assert "class Circle(Shape):" in updated
    assert _code_lines_preserved(SHAPES_PY, updated)


@pytest.mark.asyncio
async def test_generate_batch_diff_replaces_existing_docstring_only():
    source = '''class Widget:
    """Old docstring."""

    def run(self):
        return 42
'''
    state = _make_batch_state(
        source,
        [
            {
                "node_uri": "repo://test/widget.py#Widget",
                "start_line": 1,
                "end_line": 4,
                "language": "python",
                "formatted_comment": '"""New docstring."""',
                "style": "docstring",
                "replaced_existing": False,
                "existing_start": None,
                "existing_end": None,
            },
        ],
    )

    result = await generate_batch_diff_node(state)
    updated = result["file_results"][0]["updated_content"]

    assert '"""New docstring."""' in updated
    assert "Old docstring" not in updated
    assert "return 42" in updated
    assert _code_lines_preserved(source, updated)


@pytest.mark.asyncio
async def test_generate_batch_diff_multiple_edits_preserves_code():
    source = """class A:
    def one(self):
        return 1

class B:
    def two(self):
        return 2
"""
    state = _make_batch_state(
        source,
        [
            {
                "node_uri": "uri#a.one",
                "start_line": 2,
                "end_line": 3,
                "language": "python",
                "formatted_comment": '"""Method one."""',
                "style": "docstring",
                "replaced_existing": False,
                "existing_start": None,
                "existing_end": None,
            },
            {
                "node_uri": "uri#b.two",
                "start_line": 6,
                "end_line": 7,
                "language": "python",
                "formatted_comment": '"""Method two."""',
                "style": "docstring",
                "replaced_existing": False,
                "existing_start": None,
                "existing_end": None,
            },
        ],
    )

    result = await generate_batch_diff_node(state)
    updated = result["file_results"][0]["updated_content"]

    assert "return 1" in updated
    assert "return 2" in updated
    assert _code_lines_preserved(source, updated)


@pytest.mark.asyncio
async def test_generate_batch_diff_inline_comment_appends_without_deleting_code():
    source = "def add(a, b):\n    return a + b\n"
    state = _make_batch_state(
        source,
        [
            {
                "node_uri": "uri#add",
                "start_line": 1,
                "end_line": 2,
                "language": "python",
                "formatted_comment": "# Adds two numbers",
                "style": "inline",
                "replaced_existing": False,
                "existing_start": None,
                "existing_end": None,
            },
        ],
    )

    result = await generate_batch_diff_node(state)
    updated = result["file_results"][0]["updated_content"]

    assert "return a + b" in updated
    assert "# Adds two numbers" in updated
    assert _code_lines_preserved(source, updated)


def test_find_trailing_inline_comment_ignores_hash_inside_strings():
    line = 'msg = "value # not a comment"'
    assert _find_trailing_inline_comment(line, ("#", "//", "--")) is None

    line2 = "x = 1  # real comment"
    assert _find_trailing_inline_comment(line2, ("#", "//", "--")) == 7


def test_extract_preserved_code_lines_skips_comments():
    source = "# header\n\ndef foo():\n    return 1\n"
    lines = _extract_preserved_code_lines(source)
    assert "def foo():" in lines
    assert "return 1" in lines
    assert "# header" not in lines


def test_patch_applicator_replace_range_swaps_comment_block():
    applicator = PatchApplicator()
    source = "/** old */\nclass X:\n    pass\n"
    result = applicator.replace_range(source, 1, 1, "/** new */")
    assert "/** new */" in result
    assert "/** old */" not in result
    assert "class X:" in result
