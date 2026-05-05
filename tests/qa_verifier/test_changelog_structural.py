import pytest
from app.agents.QAVerifier.nodes_tier1 import structural_rules_node
from app.agents.QAVerifier.state import QAVerifierState

@pytest.mark.asyncio
class TestChangelogStructuralRules:
    
    async def test_changelog_passes_all_rules(self):
        """Path: Changelog with all required elements → pass."""
        state = QAVerifierState(
            doc_type="changelog",
            document_content="# Changelog\n\nAll notable changes to this project will be documented in this file.\n\n## [1.0.0] - 2023-10-27\n### Added\n- New feature A\n",
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
        assert tier1["score"] == 1.0
        assert len(tier1["issues"]) == 0

    async def test_changelog_missing_heading(self):
        """Path: Changelog missing H1 heading → fail."""
        state = QAVerifierState(
            doc_type="changelog",
            document_content="All notable changes to this project will be documented in this file.",
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert any("H1 heading" in issue for issue in tier1["issues"])

    async def test_changelog_missing_keyword(self):
        """Path: Changelog missing 'changelog' keyword in heading → fail."""
        state = QAVerifierState(
            doc_type="changelog",
            document_content="# History\n\nAll notable changes to this project will be documented in this file.",
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert any("changelog" in issue.lower() for issue in tier1["issues"])

    async def test_changelog_too_short(self):
        """Path: Changelog too short → fail."""
        state = QAVerifierState(
            doc_type="changelog",
            document_content="# Changelog\nHi",
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert any("non-empty" in issue.lower() or "short" in issue.lower() for issue in tier1["issues"])
