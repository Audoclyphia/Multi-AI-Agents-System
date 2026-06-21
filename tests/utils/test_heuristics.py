"""
Unit tests for documentation heuristics based on KG node counts.
"""

import pytest
from unittest.mock import patch
from app.agents.common.heuristics import (
    classify_repo_size,
    get_max_diagrams_for_repo,
    get_max_markdowns_for_repo,
    get_min_diagrams_for_repo,
    get_min_markdowns_for_repo,
    should_generate_docs,
)


class TestClassifyRepoSize:
    """Tests for classify_repo_size function."""

    @patch("app.agents.common.heuristics.get_settings")
    def test_classify_tiny_repo(self, mock_settings):
        """Test classification of tiny repos (≤60 nodes)."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        
        assert classify_repo_size(0) == "tiny"
        assert classify_repo_size(30) == "tiny"
        assert classify_repo_size(60) == "tiny"
        assert classify_repo_size(61) != "tiny"

    @patch("app.agents.common.heuristics.get_settings")
    def test_classify_small_repo(self, mock_settings):
        """Test classification of small repos (60-100 nodes)."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        
        assert classify_repo_size(61) == "small"
        assert classify_repo_size(80) == "small"
        assert classify_repo_size(200) == "small"
        assert classify_repo_size(201) != "small"

    @patch("app.agents.common.heuristics.get_settings")
    def test_classify_medium_repo(self, mock_settings):
        """Test classification of medium repos (200-400 nodes)."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        
        assert classify_repo_size(201) == "medium"
        assert classify_repo_size(300) == "medium"
        assert classify_repo_size(400) == "medium"
        assert classify_repo_size(401) != "medium"

    @patch("app.agents.common.heuristics.get_settings")
    def test_classify_large_repo(self, mock_settings):
        """Test classification of large repos (≥400 nodes)."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        
        assert classify_repo_size(401) == "large"
        assert classify_repo_size(500) == "large"
        assert classify_repo_size(1000) == "large"


class TestGetMaxDiagramsForRepo:
    """Tests for get_max_diagrams_for_repo function."""

    @patch("app.agents.common.heuristics.get_settings")
    def test_no_code_nodes(self, mock_settings):
        """Test that repos with no code nodes get 0 diagrams."""
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_max_diagrams_for_repo(100, 0) == 0
        assert get_max_diagrams_for_repo(100, 2) == 0

    @patch("app.agents.common.heuristics.get_settings")
    def test_insufficient_code_nodes(self, mock_settings):
        """Test that repos with insufficient code nodes get 0 diagrams."""
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_max_diagrams_for_repo(100, 2) == 0

    @patch("app.agents.common.heuristics.get_settings")
    def test_tiny_repo_with_code(self, mock_settings):
        """Test that tiny repos with code get appropriate diagram cap."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_diagrams = 2
        mock_settings.return_value.documentation_heuristics.small_repo_max_diagrams = 3
        mock_settings.return_value.documentation_heuristics.medium_repo_max_diagrams = 5
        mock_settings.return_value.documentation_heuristics.large_repo_max_diagrams = 8
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_max_diagrams_for_repo(30, 5) == 2
        assert get_max_diagrams_for_repo(60, 10) == 2

    @patch("app.agents.common.heuristics.get_settings")
    def test_small_repo_with_code(self, mock_settings):
        """Test that small repos with code get appropriate diagram cap."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_diagrams = 2
        mock_settings.return_value.documentation_heuristics.small_repo_max_diagrams = 3
        mock_settings.return_value.documentation_heuristics.medium_repo_max_diagrams = 5
        mock_settings.return_value.documentation_heuristics.large_repo_max_diagrams = 8
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_max_diagrams_for_repo(80, 10) == 3
        assert get_max_diagrams_for_repo(100, 20) == 3

    @patch("app.agents.common.heuristics.get_settings")
    def test_medium_repo_with_code(self, mock_settings):
        """Test that medium repos with code get appropriate diagram cap."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_diagrams = 2
        mock_settings.return_value.documentation_heuristics.small_repo_max_diagrams = 3
        mock_settings.return_value.documentation_heuristics.medium_repo_max_diagrams = 5
        mock_settings.return_value.documentation_heuristics.large_repo_max_diagrams = 8
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_max_diagrams_for_repo(250, 30) == 5
        assert get_max_diagrams_for_repo(400, 50) == 5

    @patch("app.agents.common.heuristics.get_settings")
    def test_large_repo_with_code(self, mock_settings):
        """Test that large repos with code get appropriate diagram cap."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_diagrams = 2
        mock_settings.return_value.documentation_heuristics.small_repo_max_diagrams = 3
        mock_settings.return_value.documentation_heuristics.medium_repo_max_diagrams = 5
        mock_settings.return_value.documentation_heuristics.large_repo_max_diagrams = 8
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_max_diagrams_for_repo(500, 50) == 8
        assert get_max_diagrams_for_repo(1000, 100) == 8


class TestGetMaxMarkdownsForRepo:
    """Tests for get_max_markdowns_for_repo function."""

    @patch("app.agents.common.heuristics.get_settings")
    def test_tiny_repo(self, mock_settings):
        """Test that tiny repos get appropriate markdown cap."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_markdowns = 1
        mock_settings.return_value.documentation_heuristics.small_repo_max_markdowns = 2
        mock_settings.return_value.documentation_heuristics.medium_repo_max_markdowns = 4
        mock_settings.return_value.documentation_heuristics.large_repo_max_markdowns = 6
        
        assert get_max_markdowns_for_repo(30) == 1
        assert get_max_markdowns_for_repo(60) == 1

    @patch("app.agents.common.heuristics.get_settings")
    def test_small_repo(self, mock_settings):
        """Test that small repos get appropriate markdown cap."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_markdowns = 1
        mock_settings.return_value.documentation_heuristics.small_repo_max_markdowns = 2
        mock_settings.return_value.documentation_heuristics.medium_repo_max_markdowns = 4
        mock_settings.return_value.documentation_heuristics.large_repo_max_markdowns = 6
        
        assert get_max_markdowns_for_repo(80) == 2
        assert get_max_markdowns_for_repo(100) == 2

    @patch("app.agents.common.heuristics.get_settings")
    def test_medium_repo(self, mock_settings):
        """Test that medium repos get appropriate markdown cap."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_markdowns = 1
        mock_settings.return_value.documentation_heuristics.small_repo_max_markdowns = 2
        mock_settings.return_value.documentation_heuristics.medium_repo_max_markdowns = 4
        mock_settings.return_value.documentation_heuristics.large_repo_max_markdowns = 6
        
        assert get_max_markdowns_for_repo(250) == 4
        assert get_max_markdowns_for_repo(400) == 4

    @patch("app.agents.common.heuristics.get_settings")
    def test_large_repo(self, mock_settings):
        """Test that large repos get appropriate markdown cap."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_markdowns = 1
        mock_settings.return_value.documentation_heuristics.small_repo_max_markdowns = 2
        mock_settings.return_value.documentation_heuristics.medium_repo_max_markdowns = 4
        mock_settings.return_value.documentation_heuristics.large_repo_max_markdowns = 6
        
        assert get_max_markdowns_for_repo(500) == 6
        assert get_max_markdowns_for_repo(1000) == 6


class TestShouldGenerateDocs:
    """Tests for should_generate_docs function."""

    def test_empty_repo(self):
        """Test that empty repos (0 nodes) should not generate docs."""
        assert should_generate_docs(0, 0) == False
        assert should_generate_docs(0, 5) == False

    def test_config_only_repo(self):
        """Test that config-only repos (0 code nodes) should generate README."""
        assert should_generate_docs(10, 0) == True
        assert should_generate_docs(50, 0) == True

    def test_repo_with_code(self):
        """Test that repos with code should generate docs."""
        assert should_generate_docs(10, 5) == True
        assert should_generate_docs(100, 50) == True
        assert should_generate_docs(500, 200) == True


class TestGetMinDiagramsForRepo:
    """Tests for get_min_diagrams_for_repo function."""

    @patch("app.agents.common.heuristics.get_settings")
    def test_no_code_nodes(self, mock_settings):
        """Test that repos with no code nodes get 0 minimum diagrams."""
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_min_diagrams_for_repo(100, 0) == 0
        assert get_min_diagrams_for_repo(100, 2) == 0

    @patch("app.agents.common.heuristics.get_settings")
    def test_insufficient_code_nodes(self, mock_settings):
        """Test that repos with insufficient code nodes get 0 minimum diagrams."""
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_min_diagrams_for_repo(100, 2) == 0

    @patch("app.agents.common.heuristics.get_settings")
    def test_tiny_repo_with_code(self, mock_settings):
        """Test that tiny repos with code get appropriate minimum diagram."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_min_diagrams = 1
        mock_settings.return_value.documentation_heuristics.small_repo_min_diagrams = 1
        mock_settings.return_value.documentation_heuristics.medium_repo_min_diagrams = 2
        mock_settings.return_value.documentation_heuristics.large_repo_min_diagrams = 3
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_min_diagrams_for_repo(30, 5) == 1
        assert get_min_diagrams_for_repo(60, 10) == 1

    @patch("app.agents.common.heuristics.get_settings")
    def test_small_repo_with_code(self, mock_settings):
        """Test that small repos with code get appropriate minimum diagram."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_min_diagrams = 1
        mock_settings.return_value.documentation_heuristics.small_repo_min_diagrams = 1
        mock_settings.return_value.documentation_heuristics.medium_repo_min_diagrams = 2
        mock_settings.return_value.documentation_heuristics.large_repo_min_diagrams = 3
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_min_diagrams_for_repo(80, 10) == 1
        assert get_min_diagrams_for_repo(200, 20) == 1

    @patch("app.agents.common.heuristics.get_settings")
    def test_medium_repo_with_code(self, mock_settings):
        """Test that medium repos with code get appropriate minimum diagram."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_min_diagrams = 1
        mock_settings.return_value.documentation_heuristics.small_repo_min_diagrams = 1
        mock_settings.return_value.documentation_heuristics.medium_repo_min_diagrams = 2
        mock_settings.return_value.documentation_heuristics.large_repo_min_diagrams = 3
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_min_diagrams_for_repo(250, 30) == 2
        assert get_min_diagrams_for_repo(400, 50) == 2

    @patch("app.agents.common.heuristics.get_settings")
    def test_large_repo_with_code(self, mock_settings):
        """Test that large repos with code get appropriate minimum diagram."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_min_diagrams = 1
        mock_settings.return_value.documentation_heuristics.small_repo_min_diagrams = 1
        mock_settings.return_value.documentation_heuristics.medium_repo_min_diagrams = 2
        mock_settings.return_value.documentation_heuristics.large_repo_min_diagrams = 3
        mock_settings.return_value.documentation_heuristics.min_code_nodes_for_diagrams = 3
        
        assert get_min_diagrams_for_repo(500, 50) == 3
        assert get_min_diagrams_for_repo(1000, 100) == 3


class TestGetMinMarkdownsForRepo:
    """Tests for get_min_markdowns_for_repo function."""

    @patch("app.agents.common.heuristics.get_settings")
    def test_tiny_repo(self, mock_settings):
        """Test that tiny repos get appropriate minimum markdown."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_min_markdowns = 0
        mock_settings.return_value.documentation_heuristics.small_repo_min_markdowns = 0
        mock_settings.return_value.documentation_heuristics.medium_repo_min_markdowns = 1
        mock_settings.return_value.documentation_heuristics.large_repo_min_markdowns = 2
        
        assert get_min_markdowns_for_repo(30) == 0
        assert get_min_markdowns_for_repo(60) == 0

    @patch("app.agents.common.heuristics.get_settings")
    def test_small_repo(self, mock_settings):
        """Test that small repos get appropriate minimum markdown."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_min_markdowns = 0
        mock_settings.return_value.documentation_heuristics.small_repo_min_markdowns = 0
        mock_settings.return_value.documentation_heuristics.medium_repo_min_markdowns = 1
        mock_settings.return_value.documentation_heuristics.large_repo_min_markdowns = 2
        
        assert get_min_markdowns_for_repo(80) == 0
        assert get_min_markdowns_for_repo(200) == 0

    @patch("app.agents.common.heuristics.get_settings")
    def test_medium_repo(self, mock_settings):
        """Test that medium repos get appropriate minimum markdown."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_min_markdowns = 0
        mock_settings.return_value.documentation_heuristics.small_repo_min_markdowns = 0
        mock_settings.return_value.documentation_heuristics.medium_repo_min_markdowns = 1
        mock_settings.return_value.documentation_heuristics.large_repo_min_markdowns = 2
        
        assert get_min_markdowns_for_repo(250) == 1
        assert get_min_markdowns_for_repo(400) == 1

    @patch("app.agents.common.heuristics.get_settings")
    def test_large_repo(self, mock_settings):
        """Test that large repos get appropriate minimum markdown."""
        mock_settings.return_value.documentation_heuristics.tiny_repo_max_nodes = 60
        mock_settings.return_value.documentation_heuristics.small_repo_max_nodes = 200
        mock_settings.return_value.documentation_heuristics.medium_repo_max_nodes = 400
        mock_settings.return_value.documentation_heuristics.tiny_repo_min_markdowns = 0
        mock_settings.return_value.documentation_heuristics.small_repo_min_markdowns = 0
        mock_settings.return_value.documentation_heuristics.medium_repo_min_markdowns = 1
        mock_settings.return_value.documentation_heuristics.large_repo_min_markdowns = 2
        
        assert get_min_markdowns_for_repo(500) == 2
        assert get_min_markdowns_for_repo(1000) == 2
