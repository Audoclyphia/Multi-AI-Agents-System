"""Test parameter type extraction from code snippets."""

import pytest
from app.agents.DocSynthesizer.apiAgent.tools import DocumentationGeneratorTool


def test_extract_parameter_types_empty_code():
    """Test that empty code snippets return empty dict."""
    tool = DocumentationGeneratorTool(llm=None)
    
    result = tool.extract_parameter_types("")
    assert result == {}
    
    result = tool.extract_parameter_types(None)
    assert result == {}


def test_extract_parameter_types_python_type_hints():
    """Test extraction of parameter types from Python type hints."""
    tool = DocumentationGeneratorTool(llm=None)
    
    code = "def get_user(user_id: str, page: int):"
    result = tool.extract_parameter_types(code)
    assert result == {"user_id": "str", "page": "int"}
