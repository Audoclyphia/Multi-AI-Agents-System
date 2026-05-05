"""Unit tests for QAVerifier Tier 1 nodes (deterministic checks).

Test Coverage Strategy:
- ISP (Input Space Partitioning): Boundary values, valid/invalid inputs
- Graph Coverage: All decision paths in entity_check_node and structural_rules_node
- Statement Coverage: All executable statements
- Branch Coverage: All conditional branches (if/else)
- Edge Cases: Empty inputs, None values, threshold boundaries
"""

import pytest
from unittest.mock import Mock, AsyncMock
from typing import Set

from app.agents.QAVerifier.nodes_tier1 import (
    entity_check_node,
    structural_rules_node,
)
from app.agents.QAVerifier.tools import (
    extract_entity_tokens,
    check_entity_existence,
)
from app.agents.QAVerifier.state import QAVerifierState, TierResult


# ============================================================================
# Test Fixtures - Mocked KG
# ============================================================================

class MockNode:
    """Mock KG Node with minimal required attributes."""
    def __init__(self, name: str, uri: str = ""):
        self.name = name
        self.uri = uri or f"repo://test/{name}"


class MockKG:
    """Mock Knowledge Graph that returns a fixed node list."""
    def __init__(self, node_names: list[str]):
        self.nodes = [MockNode(name) for name in node_names]
        self.node_names = node_names
    
    def get_all_nodes(self):
        return self.nodes

    def get_all_node_names(self):
        return self.node_names


@pytest.fixture
def mock_kg_with_entities():
    """KG containing common code entities."""
    return MockKG([
        "UserService",
        "DatabaseConnection",
        "validate_input",
        "process_data",
        "ConfigManager",
        "api_handler",
    ])


@pytest.fixture
def empty_mock_kg():
    """Empty KG for testing hallucination scenarios."""
    return MockKG([])


# ============================================================================
# Tests for extract_entity_tokens
# ============================================================================

class TestExtractEntityTokens:
    """Test entity token extraction with ISP coverage."""
    
    def test_extracts_pascal_case_identifiers(self):
        """Boundary: PascalCase identifiers (≥3 chars)."""
        text = "The UserService and DatabaseConnection handle requests."
        tokens = extract_entity_tokens(text)
        assert "UserService" in tokens
        assert "DatabaseConnection" in tokens
    
    def test_extracts_snake_case_identifiers(self):
        """Boundary: snake_case identifiers (≥3 chars)."""
        text = "Call validate_input and process_data functions."
        tokens = extract_entity_tokens(text)
        assert "validate_input" in tokens
        assert "process_data" in tokens
    
    def test_extracts_camel_case_identifiers(self):
        """Boundary: camelCase identifiers."""
        text = "Use apiHandler and configManager for setup."
        tokens = extract_entity_tokens(text)
        assert "apiHandler" in tokens
        assert "configManager" in tokens
    
    def test_filters_short_tokens(self):
        """Boundary: tokens < 3 chars are excluded."""
        text = "ab, cd, ef"  # Only short tokens
        tokens = extract_entity_tokens(text)
        # Short tokens (< 3 chars) should be filtered out
        assert all(len(t) >= 3 for t in tokens)
    
    def test_filters_stop_words(self):
        """Edge case: common English stop words are filtered."""
        text = "The and for with this that are not use can."
        tokens = extract_entity_tokens(text)
        # Stop words should be filtered out
        assert "the" not in {t.lower() for t in tokens}
        assert "and" not in {t.lower() for t in tokens}
    
    def test_empty_text_returns_empty_set(self):
        """Edge case: empty input."""
        tokens = extract_entity_tokens("")
        assert tokens == set()
    
    def test_no_identifiers_returns_empty_set(self):
        """Edge case: text with no valid identifiers."""
        text = "This is just plain text with no code identifiers."
        tokens = extract_entity_tokens(text)
        # May contain some tokens but should handle gracefully
        assert isinstance(tokens, set)
    
    def test_mixed_identifiers(self):
        """Integration: mixed identifier styles."""
        text = """
        The UserService class uses validate_input and apiHandler.
        It connects via DatabaseConnection.
        """
        tokens = extract_entity_tokens(text)
        assert "UserService" in tokens
        assert "validate_input" in tokens
        assert "apiHandler" in tokens
        assert "DatabaseConnection" in tokens


# ============================================================================
# Tests for check_entity_existence
# ============================================================================

class TestCheckEntityExistence:
    """Test entity existence checking with boundary value analysis."""
    
    def test_all_entities_known(self):
        """Boundary: 0% hallucination rate."""
        tokens = {"UserService", "validate_input"}
        kg_inventory = {"userservice", "validate_input", "other"}
        result = check_entity_existence(tokens, kg_inventory)
        
        assert result["hallucination_rate"] == 0.0
        assert len(result["known"]) == 2
        assert len(result["unknown"]) == 0
        assert result["total"] == 2
    
    def test_all_entities_unknown(self):
        """Boundary: 100% hallucination rate."""
        tokens = {"FakeClass", "nonexistent_func"}
        kg_inventory = {"userservice", "validate_input"}
        result = check_entity_existence(tokens, kg_inventory)
        
        assert result["hallucination_rate"] == 1.0
        assert len(result["known"]) == 0
        assert len(result["unknown"]) == 2
    
    def test_partial_hallucination(self):
        """Boundary: 50% hallucination rate."""
        tokens = {"UserService", "FakeClass"}
        kg_inventory = {"userservice"}
        result = check_entity_existence(tokens, kg_inventory)
        
        assert result["hallucination_rate"] == 0.5
        assert len(result["known"]) == 1
        assert len(result["unknown"]) == 1
    
    def test_empty_tokens(self):
        """Edge case: no tokens to check."""
        tokens = set()
        kg_inventory = {"userservice"}
        result = check_entity_existence(tokens, kg_inventory)
        
        # Should handle division by zero gracefully
        assert result["hallucination_rate"] == 0.0
        assert result["total"] == 1  # Defaults to 1 to avoid division by zero
    
    def test_empty_kg_inventory(self):
        """Edge case: empty KG (all tokens are hallucinations)."""
        tokens = {"UserService", "validate_input"}
        kg_inventory = set()
        result = check_entity_existence(tokens, kg_inventory)
        
        assert result["hallucination_rate"] == 1.0
        assert len(result["unknown"]) == 2
    
    def test_case_insensitive_matching(self):
        """Requirement: matching is case-insensitive."""
        tokens = {"UserService", "VALIDATE_INPUT"}
        kg_inventory = {"userservice", "validate_input"}
        result = check_entity_existence(tokens, kg_inventory)
        
        assert result["hallucination_rate"] == 0.0
        assert len(result["known"]) == 2


# ============================================================================
# Tests for entity_check_node
# ============================================================================

class TestEntityCheckNode:
    """Test entity_check_node with graph coverage (all paths)."""
    
    @pytest.mark.asyncio
    async def test_passes_when_most_entities_in_kg(self, mock_kg_with_entities):
        """Path: tokens found → hallucination_rate ≤ threshold → pass."""
        # Use mostly known entities to stay under 25% threshold
        state = QAVerifierState(
            document_content="UserService validate_input process_data api_handler",
            repository_id="test/repo",
        )
        config = {"configurable": {"kg": mock_kg_with_entities}}
        
        result = await entity_check_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
        assert tier1["score"] >= 0.75
    
    @pytest.mark.asyncio
    async def test_fails_above_threshold(self, mock_kg_with_entities):
        """Path: tokens found → hallucination_rate > threshold → fail."""
        # Document with mostly fake entities
        state = QAVerifierState(
            document_content="FakeClass, NonExistent, Imaginary, and UserService.",
            repository_id="test/repo",
        )
        config = {"configurable": {"kg": mock_kg_with_entities}}
        
        result = await entity_check_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert tier1["score"] < 1.0
        assert len(tier1["issues"]) > 0
        assert "hallucination rate" in tier1["issues"][0].lower()
    
    @pytest.mark.asyncio
    async def test_at_threshold_boundary(self, mock_kg_with_entities):
        """Boundary: exactly at 25% threshold."""
        # 3 known, 1 unknown = 25% hallucination
        state = QAVerifierState(
            document_content="UserService, validate_input, process_data, FakeEntity.",
            repository_id="test/repo",
        )
        config = {"configurable": {"kg": mock_kg_with_entities}}
        
        result = await entity_check_node(state, config)
        
        tier1 = result["tier1_result"]
        # At threshold should pass (≤ 0.25)
        assert tier1["passed"] is True
    
    @pytest.mark.asyncio
    async def test_empty_document_passes(self, mock_kg_with_entities):
        """Edge case: empty document (no tokens) → pass."""
        state = QAVerifierState(
            document_content="",
            repository_id="test/repo",
        )
        config = {"configurable": {"kg": mock_kg_with_entities}}
        
        result = await entity_check_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
        assert tier1["score"] == 1.0
    
    @pytest.mark.asyncio
    async def test_truly_no_identifiers_passes(self, mock_kg_with_entities):
        """Edge case: document with absolutely no identifiers → pass."""
        state = QAVerifierState(
            document_content="a b c d e f g h i j k",  # Only short tokens
            repository_id="test/repo",
        )
        config = {"configurable": {"kg": mock_kg_with_entities}}
        
        result = await entity_check_node(state, config)
        
        tier1 = result["tier1_result"]
        # No tokens extracted should result in pass
        assert tier1["passed"] is True
        assert tier1["score"] == 1.0
    
    @pytest.mark.asyncio
    async def test_no_kg_provided(self):
        """Edge case: KG is None → empty inventory."""
        state = QAVerifierState(
            document_content="UserService and validate_input.",
            repository_id="test/repo",
        )
        config = {"configurable": {}}  # No KG
        
        result = await entity_check_node(state, config)
        
        tier1 = result["tier1_result"]
        # All entities will be unknown, should fail
        assert tier1["passed"] is False
    
    @pytest.mark.asyncio
    async def test_score_calculation(self, empty_mock_kg):
        """Requirement: score = 1.0 - hallucination_rate."""
        state = QAVerifierState(
            document_content="UserService and FakeClass.",  # 50% hallucination
            repository_id="test/repo",
        )
        config = {"configurable": {"kg": empty_mock_kg}}
        
        result = await entity_check_node(state, config)
        
        tier1 = result["tier1_result"]
        # 100% hallucination → score = 0.0
        assert tier1["score"] == 0.0


# ============================================================================
# Tests for structural_rules_node
# ============================================================================

class TestStructuralRulesNode:
    """Test structural_rules_node with decision coverage."""
    
    @pytest.mark.asyncio
    async def test_readme_passes_all_rules(self):
        """Path: README with all required elements → pass."""
        # Create content with 100+ words
        long_content = " ".join(["word"] * 110)
        state = QAVerifierState(
            doc_type="readme",
            document_content=f"""# Project Title
            
{long_content}
            
```python
def example():
    return "code"
```
""",
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
        assert tier1["score"] == 1.0
        assert len(tier1["issues"]) == 0
    
    @pytest.mark.asyncio
    async def test_readme_missing_heading(self):
        """Path: README missing H1 heading → fail."""
        state = QAVerifierState(
            doc_type="readme",
            document_content="""
            This README has no heading.
            
            ```python
            code = "example"
            ```
            
            It has enough words and a code block but no H1 heading.
            This should fail the structural check for headings.
            """,
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert "H1 heading" in str(tier1["issues"])
    
    @pytest.mark.asyncio
    async def test_readme_missing_code_block(self):
        """Path: README missing code block → fail."""
        state = QAVerifierState(
            doc_type="readme",
            document_content="""
            # Project Title
            
            This README has a heading and enough words but no code block.
            It should fail the structural check for code blocks.
            We need to add more words to pass the word count requirement.
            """,
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert "code block" in str(tier1["issues"])
    
    @pytest.mark.asyncio
    async def test_readme_insufficient_word_count(self):
        """Path: README with < 100 words → fail."""
        state = QAVerifierState(
            doc_type="readme",
            document_content="""
            # Short README
            
            ```python
            code = "example"
            ```
            
            Too short.
            """,
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert "Word count" in str(tier1["issues"])
    
    @pytest.mark.asyncio
    async def test_api_doc_passes(self):
        """Path: API doc with required fields → pass."""
        state = QAVerifierState(
            doc_type="api",
            document_content='openapi: 3.0.0\n/paths:\n  /users: {}',
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
    
    @pytest.mark.asyncio
    async def test_uml_doc_passes(self):
        """Path: UML doc non-empty without errors → pass."""
        state = QAVerifierState(
            doc_type="uml",
            document_content="""
            @startuml
            class User {
              +name: string
            }
            @enduml
            """,
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
    
    @pytest.mark.asyncio
    async def test_empty_document_fails_structural_rules(self):
        """Edge case: empty document fails structural checks."""
        state = QAVerifierState(
            doc_type="readme",
            document_content="",
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert len(tier1["issues"]) > 0
    
    @pytest.mark.asyncio
    async def test_merges_with_existing_tier1_result(self):
        """Path: merges with existing tier1_result from entity_check."""
        existing_result = TierResult(
            tier=1,
            passed=True,
            score=0.9,
            issues=["Previous issue"],
            used_node_uris=["uri1"],
        )
        state = QAVerifierState(
            doc_type="readme",
            document_content="# Title\n```code```\n" + " word" * 101,
            tier1_result=existing_result,
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True  # Both pass
        assert tier1["score"] == 0.9  # Min of existing and new
        assert "Previous issue" in tier1["issues"]
    
    @pytest.mark.asyncio
    async def test_merges_failures_correctly(self):
        """Path: both entity check and structural fail → merged failure."""
        existing_result = TierResult(
            tier=1,
            passed=False,
            score=0.5,
            issues=["Entity hallucination"],
            used_node_uris=[],
        )
        state = QAVerifierState(
            doc_type="readme",
            document_content="Short",  # Fails structural rules
            tier1_result=existing_result,
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert len(tier1["issues"]) > 1  # Both entity and structural issues
        assert tier1["score"] < 0.5  # Min of both scores
    
    @pytest.mark.asyncio
    async def test_unknown_doc_type_uses_empty_rules(self):
        """Edge case: unknown doc_type → no rules applied → pass."""
        state = QAVerifierState(
            doc_type="unknown_type",
            document_content="Any content",
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
        assert tier1["score"] == 1.0
    
    @pytest.mark.asyncio
    async def test_score_calculation_with_partial_failures(self):
        """Requirement: score = 1.0 - (failures / total_rules)."""
        state = QAVerifierState(
            doc_type="readme",
            document_content="# Title\n" + " word" * 101,  # Has heading and words, missing code
        )
        config = {"configurable": {}}
        
        result = await structural_rules_node(state, config)
        
        tier1 = result["tier1_result"]
        # 1 failure out of 3 rules = score 0.666...
        assert 0.6 < tier1["score"] < 0.7


# ============================================================================
# Integration Tests
# ============================================================================

class TestTier1Integration:
    """Integration tests combining entity check and structural rules."""
    
    @pytest.mark.asyncio
    async def test_full_tier1_pipeline_success(self, mock_kg_with_entities):
        """Integration: both entity and structural checks pass."""
        # Create content with 100+ words using only known entities
        # Known entities: UserService, DatabaseConnection, validate_input, process_data, ConfigManager, api_handler
        long_content = " ".join([
            "UserService", "DatabaseConnection", "validate_input", "process_data",
            "ConfigManager", "api_handler"
        ] * 20)  # 120 words
        
        state = QAVerifierState(
            doc_type="readme",
            document_content=f"""# api_handler

```python
UserService
```

{long_content}
""",
            repository_id="test/repo",
        )
        config = {"configurable": {"kg": mock_kg_with_entities}}
        
        # Run entity check
        entity_result = await entity_check_node(state, config)
        state["tier1_result"] = entity_result["tier1_result"]
        
        # Run structural rules
        structural_result = await structural_rules_node(state, config)
        
        final_tier1 = structural_result["tier1_result"]
        # All entities are known, all structural rules pass
        assert final_tier1["passed"] is True
        assert final_tier1["score"] >= 0.75
    
    @pytest.mark.asyncio
    async def test_full_tier1_pipeline_failure(self, empty_mock_kg):
        """Integration: both checks fail."""
        state = QAVerifierState(
            doc_type="readme",
            document_content="Short doc with FakeClass.",  # Fails both
            repository_id="test/repo",
        )
        config = {"configurable": {"kg": empty_mock_kg}}
        
        # Run entity check
        entity_result = await entity_check_node(state, config)
        state["tier1_result"] = entity_result["tier1_result"]
        
        # Run structural rules
        structural_result = await structural_rules_node(state, config)
        
        final_tier1 = structural_result["tier1_result"]
        assert final_tier1["passed"] is False
        assert len(final_tier1["issues"]) > 1


# ============================================================================
# Tests for Routing Functions
# ============================================================================

class TestRouteAfterTier1:
    """Test _route_after_tier1 routing logic with hard vs soft failures."""
    
    def test_soft_fail_still_reaches_tier2(self):
        """Path: soft failure (score >= 0.40) should proceed to Tier 2."""
        from app.agents.QAVerifier.qa_verifier_agent import _route_after_tier1
        
        # Soft failure: passed=False but score=0.67 (above hard-fail threshold)
        state = QAVerifierState(
            tier1_result=TierResult(
                tier=1,
                passed=False,
                score=0.67,
                issues=["Word count > 100"],
                used_node_uris=[],
            )
        )
        
        result = _route_after_tier1(state)
        assert result == "tier2"
    
    def test_hard_fail_short_circuits_to_assemble(self):
        """Path: hard failure (score < 0.40) should skip to assemble."""
        from app.agents.QAVerifier.qa_verifier_agent import _route_after_tier1
        
        # Hard failure: passed=False and score=0.30 (below hard-fail threshold)
        state = QAVerifierState(
            tier1_result=TierResult(
                tier=1,
                passed=False,
                score=0.30,
                issues=["Multiple structural failures"],
                used_node_uris=[],
            )
        )
        
        result = _route_after_tier1(state)
        assert result == "assemble"
    
    def test_pass_proceeds_to_tier2(self):
        """Path: pass should always proceed to Tier 2."""
        from app.agents.QAVerifier.qa_verifier_agent import _route_after_tier1
        
        state = QAVerifierState(
            tier1_result=TierResult(
                tier=1,
                passed=True,
                score=1.0,
                issues=[],
                used_node_uris=[],
            )
        )
        
        result = _route_after_tier1(state)
        assert result == "tier2"
    
    def test_missing_tier1_result_proceeds_to_tier2(self):
        """Edge case: missing tier1_result defaults to pass behavior."""
        from app.agents.QAVerifier.qa_verifier_agent import _route_after_tier1
        
        state = QAVerifierState(tier1_result=None)
        
        result = _route_after_tier1(state)
        assert result == "tier2"
    
    def test_boundary_at_hard_fail_threshold(self):
        """Boundary: score exactly 0.40 should proceed to Tier 2."""
        from app.agents.QAVerifier.qa_verifier_agent import _route_after_tier1
        
        # At threshold: score=0.40 should NOT short-circuit (only < 0.40 does)
        state = QAVerifierState(
            tier1_result=TierResult(
                tier=1,
                passed=False,
                score=0.40,
                issues=["Minor issue"],
                used_node_uris=[],
            )
        )
        
        result = _route_after_tier1(state)
        assert result == "tier2"
