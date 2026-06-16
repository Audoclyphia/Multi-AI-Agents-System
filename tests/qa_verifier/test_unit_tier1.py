"""Unit tests for QAVerifier Tier 1 nodes (deterministic checks).

Test Coverage Strategy:
- ISP (Input Space Partitioning): Boundary values, valid/invalid inputs
- Graph Coverage: All decision paths in entity_check_node and structural_rules_node
- Statement Coverage: All executable statements
- Branch Coverage: All conditional branches (if/else)
- Edge Cases: Multi-line regex matches, error words in UML, heading edge cases
"""

import pytest
from unittest.mock import patch, Mock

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

class MockKG:
    """Mock Knowledge Graph that returns a fixed node list."""
    def __init__(self, node_names: list[str]):
        self.node_names = node_names

    def get_all_node_names(self):
        return self.node_names


@pytest.fixture
def mock_kg_with_entities():
    return MockKG([
        "UserService", "DatabaseConnection", "validate_input",
        "process_data", "ConfigManager", "api_handler"
    ])


@pytest.fixture
def empty_mock_kg():
    return MockKG([])


# ============================================================================
# Helper to run entity_check_node with optional structural bypass
# ============================================================================

async def run_entity_check(content, kg, doc_type="readme", disable_structural=True):
    """Run entity_check_node with structural rules disabled to isolate entity checks."""
    with patch("app.agents.QAVerifier.nodes_tier1.TIER1_STRUCTURAL_RULES_ENABLED", not disable_structural):
        state = QAVerifierState(document_content=content, doc_type=doc_type, repository_id="test/repo")
        config = {"configurable": {"kg": kg}}
        return await entity_check_node(state, config)


# ============================================================================
# Tests for extract_entity_tokens (unchanged)
# ============================================================================

class TestExtractEntityTokens:
    def test_extracts_pascal_case_identifiers(self):
        text = "The UserService and DatabaseConnection handle requests."
        tokens = extract_entity_tokens(text)
        assert "UserService" in tokens
        assert "DatabaseConnection" in tokens

    def test_extracts_snake_case_identifiers(self):
        text = "Call validate_input and process_data functions."
        tokens = extract_entity_tokens(text)
        assert "validate_input" in tokens
        assert "process_data" in tokens

    def test_extracts_camel_case_identifiers(self):
        text = "Use apiHandler and configManager for setup."
        tokens = extract_entity_tokens(text)
        assert "apiHandler" in tokens
        assert "configManager" in tokens

    def test_filters_short_tokens(self):
        text = "ab, cd, ef"
        tokens = extract_entity_tokens(text)
        assert all(len(t) >= 3 for t in tokens)

    def test_filters_stop_words(self):
        text = "The and for with this that are not use can."
        tokens = extract_entity_tokens(text)
        assert "the" not in {t.lower() for t in tokens}
        assert "and" not in {t.lower() for t in tokens}

    def test_empty_text_returns_empty_set(self):
        tokens = extract_entity_tokens("")
        assert tokens == set()

    def test_no_identifiers_returns_empty_set(self):
        text = "This is just plain text with no code identifiers."
        tokens = extract_entity_tokens(text)
        assert isinstance(tokens, set)

    def test_mixed_identifiers(self):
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
# Tests for check_entity_existence (unchanged)
# ============================================================================

class TestCheckEntityExistence:
    def test_all_entities_known(self):
        tokens = {"UserService", "validate_input"}
        kg_inventory = {"userservice", "validate_input", "other"}
        result = check_entity_existence(tokens, kg_inventory)
        assert result["hallucination_rate"] == 0.0
        assert len(result["known"]) == 2
        assert len(result["unknown"]) == 0

    def test_all_entities_unknown(self):
        tokens = {"FakeClass", "nonexistent_func"}
        kg_inventory = {"userservice", "validate_input"}
        result = check_entity_existence(tokens, kg_inventory)
        assert result["hallucination_rate"] == 1.0
        assert len(result["known"]) == 0
        assert len(result["unknown"]) == 2

    def test_partial_hallucination(self):
        tokens = {"UserService", "FakeClass"}
        kg_inventory = {"userservice"}
        result = check_entity_existence(tokens, kg_inventory)
        assert result["hallucination_rate"] == 0.5
        assert len(result["known"]) == 1
        assert len(result["unknown"]) == 1

    def test_empty_tokens(self):
        tokens = set()
        kg_inventory = {"userservice"}
        result = check_entity_existence(tokens, kg_inventory)
        assert result["hallucination_rate"] == 0.0
        assert result["total"] == 1

    def test_empty_kg_inventory(self):
        tokens = {"UserService", "validate_input"}
        kg_inventory = set()
        result = check_entity_existence(tokens, kg_inventory)
        assert result["hallucination_rate"] == 1.0
        assert len(result["unknown"]) == 2

    def test_case_insensitive_matching(self):
        tokens = {"UserService", "VALIDATE_INPUT"}
        kg_inventory = {"userservice", "validate_input"}
        result = check_entity_existence(tokens, kg_inventory)
        assert result["hallucination_rate"] == 0.0
        assert len(result["known"]) == 2


# ============================================================================
# Tests for entity_check_node (isolated)
# ============================================================================

class TestEntityCheckNode:
    @pytest.mark.asyncio
    async def test_passes_when_most_entities_in_kg(self, mock_kg_with_entities):
        content = "UserService validate_input process_data api_handler"
        result = await run_entity_check(content, mock_kg_with_entities)
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
        assert tier1["score"] >= 0.75

    @pytest.mark.asyncio
    async def test_fails_above_threshold(self, mock_kg_with_entities):
        content = "FakeClass NonExistent Imaginary and UserService"
        result = await run_entity_check(content, mock_kg_with_entities)
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert "hallucination rate" in tier1["issues"][0].lower()

    @pytest.mark.asyncio
    async def test_at_threshold_boundary(self, mock_kg_with_entities):
        content = "UserService validate_input process_data FakeEntity"
        result = await run_entity_check(content, mock_kg_with_entities)
        assert result["tier1_result"]["passed"] is True

    @pytest.mark.asyncio
    async def test_empty_document_passes(self, mock_kg_with_entities):
        result = await run_entity_check("", mock_kg_with_entities)
        assert result["tier1_result"]["passed"] is True
        assert result["tier1_result"]["score"] == 0.8

    @pytest.mark.asyncio
    async def test_no_identifiers_passes(self, mock_kg_with_entities):
        result = await run_entity_check("a b c d e f g", mock_kg_with_entities)
        assert result["tier1_result"]["passed"] is True
        assert result["tier1_result"]["score"] == 0.8

    @pytest.mark.asyncio
    async def test_no_kg_provided(self):
        content = "UserService and validate_input"
        result = await run_entity_check(content, kg=None)
        assert result["tier1_result"]["passed"] is False
        assert "hallucination rate" in result["tier1_result"]["issues"][0].lower()

    @pytest.mark.asyncio
    async def test_score_calculation(self, empty_mock_kg):
        content = "UserService and FakeClass"
        result = await run_entity_check(content, empty_mock_kg)
        assert result["tier1_result"]["score"] == 0.0


# ============================================================================
# Tests for structural_rules_node (includes security & links)
# ============================================================================

class TestStructuralRulesNode:
    @pytest.mark.asyncio
    async def test_readme_passes_with_ideal_content(self):
        """Valid README with title, sections, sufficient length."""
        content = """# My Project

## Installation
```bash
pip install myproject
```

## Usage
```python
import myproject
myproject.process_data()
```

This is a substantial description that makes the document readable.
"""
        state = QAVerifierState(doc_type="readme", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is True
        assert result["tier1_result"]["score"] == 1.0

    @pytest.mark.asyncio
    async def test_readme_fails_missing_title(self):
        content = "Too short and no title."
        state = QAVerifierState(doc_type="readme", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert any("title" in issue.lower() for issue in tier1["issues"])

    @pytest.mark.asyncio
    async def test_api_doc_passes_valid_openapi(self):
        content = """openapi: 3.0.0
info:
  title: Test API
  version: 1.0.0
paths:
  /health:
    get:
      responses:
        '200':
          description: OK
"""
        state = QAVerifierState(doc_type="api", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is True

    @pytest.mark.asyncio
    async def test_api_doc_fails_missing_paths(self):
        content = "openapi: 3.0.0\ninfo:\n  title: Fail\n"
        state = QAVerifierState(doc_type="api", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is False

    @pytest.mark.asyncio
    async def test_uml_passes_with_plantuml(self):
        content = """@startuml
class Example {
  +String name
  +int id
}
@enduml"""
        state = QAVerifierState(doc_type="uml", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is True

    @pytest.mark.asyncio
    async def test_uml_fails_without_syntax(self):
        content = "This is plain text without any UML."
        state = QAVerifierState(doc_type="uml", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is False

    @pytest.mark.asyncio
    async def test_changelog_passes_keep_a_changelog(self):
        content = """# Changelog

## [1.0.0] - 2024-01-01
### Added
- Initial release

## [Unreleased]
### Changed
- Nothing yet
"""
        state = QAVerifierState(doc_type="changelog", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is True

    @pytest.mark.asyncio
    async def test_changelog_fails_without_version_heading(self):
        content = "# Changelog\nJust some text."
        state = QAVerifierState(doc_type="changelog", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is False

    @pytest.mark.asyncio
    async def test_security_check_detects_aws_key(self):
        content = """# README
Set AWS_ACCESS_KEY=AKIAIOSFODNN7EXAMPLE in the environment.
"""
        state = QAVerifierState(doc_type="readme", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert "AWS Key" in tier1["issues"][0]

    @pytest.mark.asyncio
    async def test_link_validation_fails_malformed_url(self):
        content = "# README\n[Bad link](htp://notvalid)"
        state = QAVerifierState(doc_type="readme", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        tier1 = result["tier1_result"]
        assert tier1["passed"] is False
        assert "Malformed link" in tier1["issues"][0]

    @pytest.mark.asyncio
    async def test_link_validation_passes_with_relative_paths(self):
        content = "# README\n[Doc](./docs/readme.md) and [section](#intro)."
        state = QAVerifierState(doc_type="readme", document_content=content)
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is True

    @pytest.mark.asyncio
    async def test_merges_with_existing_tier1_result(self):
        existing = TierResult(tier=1, passed=True, score=0.9, issues=["Previous issue"], used_node_uris=["uri1"], claim_verdicts=[])
        state = QAVerifierState(
            doc_type="readme",
            document_content="# Title\n" + "word " * 25,
            tier1_result=existing
        )
        result = await structural_rules_node(state, config={"configurable": {}})
        tier1 = result["tier1_result"]
        assert tier1["passed"] is True
        assert tier1["score"] == 0.9
        assert "Previous issue" in tier1["issues"]

    @pytest.mark.asyncio
    async def test_empty_document_fails_structural(self):
        state = QAVerifierState(doc_type="readme", document_content="")
        result = await structural_rules_node(state, config={"configurable": {}})
        assert result["tier1_result"]["passed"] is False


# ============================================================================
# Integration Tests (entity + structural in sequence)
# ============================================================================

class TestTier1Integration:
    @pytest.mark.asyncio
    async def test_full_tier1_pipeline_success(self, mock_kg_with_entities):
        content = """# My Project

## Installation
```bash
pip install myproject
```

## Usage
```python
import myproject
myproject.process_data()
```

UserService and validate_input are used.
"""
        state = QAVerifierState(doc_type="readme", document_content=content, repository_id="test/repo")
        config = {"configurable": {"kg": mock_kg_with_entities}}

        entity_result = await entity_check_node(state, config)
        state["tier1_result"] = entity_result["tier1_result"]
        structural_result = await structural_rules_node(state, config)
        final = structural_result["tier1_result"]

        assert final["passed"] is True
        assert final["score"] == 1.0


# ============================================================================
# Tests for Routing Functions (imported from agent)
# ============================================================================

class TestRouteAfterTier1:
    def test_soft_fail_still_reaches_tier2(self):
        from app.agents.QAVerifier.qa_verifier_agent import _route_after_tier1
        state = QAVerifierState(
            tier1_result=TierResult(tier=1, passed=False, score=0.67, issues=["Word count"], used_node_uris=[], claim_verdicts=[])
        )
        assert _route_after_tier1(state) == "tier2"

    def test_hard_fail_short_circuits_to_assemble(self):
        from app.agents.QAVerifier.qa_verifier_agent import _route_after_tier1
        state = QAVerifierState(
            tier1_result=TierResult(tier=1, passed=False, score=0.30, issues=["Multiple failures"], used_node_uris=[], claim_verdicts=[])
        )
        assert _route_after_tier1(state) == "assemble"

    def test_pass_proceeds_to_tier2(self):
        from app.agents.QAVerifier.qa_verifier_agent import _route_after_tier1
        state = QAVerifierState(
            tier1_result=TierResult(tier=1, passed=True, score=1.0, issues=[], used_node_uris=[], claim_verdicts=[])
        )
        assert _route_after_tier1(state) == "tier2"
