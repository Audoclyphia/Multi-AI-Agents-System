"""Tests for comment metrics evaluation."""

from __future__ import annotations

import pytest

from evals.metrics import (
    evaluate_comments_quality,
    _has_documentation_standard,
    _extract_function_names,
)
from evals.kg_coverage import EntityRecord


def test_comment_evaluation_unavailable_when_no_results():
    """Test that evaluation returns unavailable when comment results are missing."""
    result = evaluate_comments_quality(
        comment_results=None,
        knowledge_graph_entities=None,
    )
    
    assert result.available is False
    assert result.score == 0.0
    assert any("missing" in note.lower() for note in result.notes)


def test_comment_evaluation_unavailable_when_no_file_results():
    """Test that evaluation returns unavailable when file_results are empty."""
    result = evaluate_comments_quality(
        comment_results={"status": "success", "file_results": []},
        knowledge_graph_entities=None,
    )
    
    assert result.available is False
    assert any("no file results" in note.lower() for note in result.notes)


def test_comment_evaluation_basic_metrics():
    """Test basic comment evaluation metrics calculation."""
    comment_results = {
        "status": "success",
        "file_results": [
            {
                "file_path": "file1.py",
                "patches": [
                    {
                        "new_content": '"""This is a docstring."""\ndef foo():\n    pass'
                    },
                    {
                        "new_content": '"""Another docstring."""\ndef bar():\n    pass'
                    },
                ],
            },
            {
                "file_path": "file2.py",
                "patches": [
                    {
                        "new_content": '"""Class docstring."""\nclass MyClass:\n    pass'
                    },
                ],
            },
            {
                "file_path": "file3.py",
                "patches": [],  # No patches
            },
        ],
    }
    
    result = evaluate_comments_quality(
        comment_results=comment_results,
        knowledge_graph_entities=None,
    )
    
    assert result.available is True
    assert result.score > 0.0
    assert result.metrics["total_files"] == 3.0
    assert result.metrics["files_with_comments"] == 2.0
    assert result.metrics["total_patches"] == 3.0
    assert result.metrics["file_coverage_ratio"] > 0.5


def test_comment_standard_compliance():
    """Test documentation standard compliance detection."""
    # Python docstrings
    assert _has_documentation_standard('"""Docstring"""')
    assert _has_documentation_standard("'''Docstring'''")
    
    # JSDoc
    assert _has_documentation_standard("/**\n * JSDoc comment\n * @param x\n */")
    
    # Structured comments
    assert _has_documentation_standard("Args:\n    x: parameter")
    assert _has_documentation_standard("Returns:\n    result")
    
    # Not standard
    assert not _has_documentation_standard("// Simple comment")
    assert not _has_documentation_standard("# Just a comment")


def test_extract_function_names():
    """Test function name extraction from code."""
    code = '''
def my_function():
    pass

class MyClass:
    def my_method(self):
        pass

function myJsFunc() {
    return true;
}

const arrowFunc = () => {};
'''
    
    names = _extract_function_names(code)
    
    assert "my_function" in names
    assert "MyClass" in names
    assert "my_method" in names
    assert "myJsFunc" in names
    assert "arrowFunc" in names


def test_comment_kg_entity_coverage():
    """Test KG entity coverage calculation for comments."""
    kg_entities = {"myfunction", "myclass", "helpermethod"}
    
    comment_results = {
        "status": "success",
        "file_results": [
            {
                "file_path": "file1.py",
                "patches": [
                    {
                        "new_content": '"""Docstring for MyFunction."""\ndef MyFunction():\n    pass'
                    },
                    {
                        "new_content": '"""Docstring for MyClass."""\nclass MyClass:\n    pass'
                    },
                ],
            },
        ],
    }
    
    entity_records = [
        EntityRecord(name="MyFunction", kind="FUNCTION"),
        EntityRecord(name="MyClass", kind="CLASS"),
        EntityRecord(name="HelperMethod", kind="METHOD"),
    ]
    
    result = evaluate_comments_quality(
        comment_results=comment_results,
        knowledge_graph_entities=kg_entities,
        entity_records=entity_records,
        profile=None,
    )
    
    assert result.available is True
    assert result.metrics["truthfulness_validated"] > 0.5
    assert result.metrics["entity_recall"] > 0.0
    # Should find MyFunction and MyClass (2 out of 3)
    assert result.metrics["entity_recall"] >= 0.6


def test_comment_evaluation_with_non_compliant_comments():
    """Test evaluation when comments don't follow standards."""
    comment_results = {
        "status": "success",
        "file_results": [
            {
                "file_path": "file1.py",
                "patches": [
                    {
                        "new_content": "# Just a simple comment\ndef foo():\n    pass"
                    },
                    {
                        "new_content": "// Another simple comment\nfunction bar() {}"
                    },
                ],
            },
        ],
    }
    
    result = evaluate_comments_quality(
        comment_results=comment_results,
        knowledge_graph_entities=None,
    )
    
    assert result.available is True
    assert result.metrics["standard_compliance"] == 0.0
    assert result.metrics["standard_compliant_patches"] == 0.0
    assert any("low standard compliance" in note.lower() for note in result.notes)


def test_comment_evaluation_failed_agent_status():
    """Test that failed agent status returns unavailable."""
    comment_results = {
        "status": "failed",
        "file_results": [{"file_path": "file1.py", "patches": []}],
    }
    
    result = evaluate_comments_quality(
        comment_results=comment_results,
        knowledge_graph_entities=None,
    )
    
    assert result.available is False
    assert any("did not complete successfully" in note.lower() for note in result.notes)


def test_comment_density_calculation():
    """Test comment density normalization."""
    # High density (many patches per file)
    comment_results_high = {
        "status": "success",
        "file_results": [
            {
                "file_path": "file1.py",
                "patches": [{"new_content": '"""Doc"""'} for _ in range(5)],
            },
        ],
    }
    
    result_high = evaluate_comments_quality(
        comment_results=comment_results_high,
        knowledge_graph_entities=None,
    )
    
    # Low density (few patches per file)
    comment_results_low = {
        "status": "success",
        "file_results": [
            {
                "file_path": "file1.py",
                "patches": [{"new_content": '"""Doc"""'}],
            },
        ],
    }
    
    result_low = evaluate_comments_quality(
        comment_results=comment_results_low,
        knowledge_graph_entities=None,
    )
    
    assert result_high.metrics["comment_density"] > result_low.metrics["comment_density"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
