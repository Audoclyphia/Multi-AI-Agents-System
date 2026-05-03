"""Shared fixtures for utility tests.

These fixtures support testing shared utilities like context processing
and memory management.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict, List

import pytest

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")


@pytest.fixture
def sample_context_chunks() -> List[Dict[str, Any]]:
    """Return sample context chunks for testing context processing."""
    return [
        {
            "source": "get_repository_overview",
            "query": "get_repository_overview(repo_id)",
            "data": '{"name": "test-repo", "description": "A test repo", "languages": ["Python"]}',
            "relevant_sections": ["title_description"],
        },
        {
            "source": "relational",
            "query": "batch:module_hierarchy",
            "data": '[{"module": "src", "children": ["src/main.py"]}]',
            "relevant_sections": ["project_structure"],
        },
    ]


@pytest.fixture
def sample_repository_context() -> Dict[str, Any]:
    """Return sample repository context."""
    return {
        "name": "test-repo",
        "description": "A test repository for unit tests",
        "language": "Python",
        "main_languages": ["Python", "JavaScript"],
        "tech_stack": ["FastAPI", "React"],
        "has_api": True,
        "has_cli": False,
        "has_tests": True,
        "key_features": ["Feature 1", "Feature 2"],
    }


@pytest.fixture
def mock_memory_store():
    """Return a mock memory store for testing memory operations."""
    from unittest.mock import MagicMock
    
    store = MagicMock()
    store.get = MagicMock(return_value=None)
    store.put = MagicMock()
    return store
