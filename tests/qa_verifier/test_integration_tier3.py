import pytest
import pytest_asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent

@pytest.fixture
def qa_agent():
    mock_llm = AsyncMock()
    return QAVerifierAgent(llm=mock_llm, requesting_agent="DocSynthesizer")

# Shared long content that passes Tier 1 structural checks (>100 words, H1, code block)
long_content = (
    "This is a long readme file that has more than one hundred words in total to satisfy structural checks. " * 5
    + "\n# Main Heading\n"
    + "```python\nprint('hello')\n```\n"
    + "It is designed to pass Tier 1 structural checks. " * 5
)

@pytest.mark.asyncio
async def test_qa_verifier_agent_end_to_end_pass(qa_agent):
    """
    Test End-to-End where Tier 1, 2, 3 all participate.
    Tier 1 passes. Tier 2 strategies pass. Tier 3 LLM returns PASS.
    """
    # Mock the strategy results
    with patch("app.agents.QAVerifier.strategies.chunked_claim.ChunkedClaimStrategy.verify", new_callable=AsyncMock) as mock_strat:
        from app.agents.QAVerifier.state import TierResult
        mock_strat.return_value = {"tier2_result": TierResult(tier=2, passed=True, score=0.85, issues=[])}

        # Setup the mock LLM behavior
        from langchain_core.messages import AIMessage
        mock_llm = qa_agent.llm
        mock_llm.ainvoke.return_value = AIMessage(
            content=json.dumps({
                "claims": [{"claim": "Uses helper.", "verdict": "PASS"}],
                "verdict": "pass",
                "score": 10,
                "issues": []
            })
        )

        # Create a mock KG (sync methods, so use MagicMock)
        mock_kg = MagicMock()
        mock_kg.get_peripheral_nodes.return_value = [{"name": "AuthService", "uri": "node_auth"}]
        mock_kg.get_all_node_names.return_value = []

        # Patch the tools to avoid coroutine issues if they are wrongly accessed or mocked
        with patch("app.agents.QAVerifier.nodes_tier1.extract_entity_tokens") as mock_extract:
            mock_extract.return_value = set()
            with patch("app.agents.QAVerifier.nodes_tier1.check_entity_existence") as mock_check:
                mock_check.return_value = {
                    "hallucination_rate": 0.0,
                    "known": [],
                    "unknown": [],
                    "total": 0
                }

                # We need to set the KG on the agent so it gets into the config
                qa_agent._knowledge_graph = mock_kg

                result = await qa_agent.execute(
                    document_content=long_content,
                    doc_type="readme",
                    repository_id="test_repo",
                    generated_node_uris=["node1", "node2"]
                )
        
        # Verify metadata and overall score
        assert hasattr(result, "metadata")
        metadata = result.metadata
        
        assert metadata["verification_passed"] is True
        # Tier 3 was hit
        assert "tier3_result" in metadata
        assert metadata["overall_score"] == pytest.approx(0.933, abs=0.01)
        assert metadata["tier3_result"]["passed"] is True

@pytest.mark.asyncio
async def test_qa_verifier_agent_tier3_fail_escalates_to_feedback(qa_agent):
    """
    Test End-to-End where Tier 3 detects a hallucination and fails.
    """
    with patch("app.agents.QAVerifier.strategies.chunked_claim.ChunkedClaimStrategy.verify", new_callable=AsyncMock) as mock_strat:
        from app.agents.QAVerifier.state import TierResult
        # Tier 1 and 2 pass cleanly
        mock_strat.return_value = {"tier2_result": TierResult(tier=2, passed=True, score=0.85, issues=[])}

        # Mock LLM to return FAIL for Tier 3
        from langchain_core.messages import AIMessage
        mock_llm = qa_agent.llm
        mock_llm.ainvoke.return_value = AIMessage(
            content=json.dumps({
                "claims": [{"claim": "Uses SuperFastAuth.", "verdict": "FAIL", "explanation": "Not in repo"}],
                "verdict": "fail",
                "score": 2,
                "hallucinated_claims": ["Uses SuperFastAuth."],
                "rationale": "SuperFastAuth does not exist."
            })
        )
        
        # Mock KG (sync methods, so use MagicMock)
        mock_kg = MagicMock()
        mock_kg.get_peripheral_nodes.return_value = [{"name": "AuthService", "uri": "node_auth"}]
        mock_kg.get_all_node_names.return_value = []

        # We need to set the KG on the agent
        qa_agent._knowledge_graph = mock_kg

        # Patch tier1 tools so tier1 passes cleanly
        with patch("app.agents.QAVerifier.nodes_tier1.extract_entity_tokens") as mock_extract:
            mock_extract.return_value = set()
            with patch("app.agents.QAVerifier.nodes_tier1.check_entity_existence") as mock_check:
                mock_check.return_value = {
                    "hallucination_rate": 0.0,
                    "known": [],
                    "unknown": [],
                    "total": 0
                }

                result = await qa_agent.execute(
                    document_content=long_content,
                    doc_type="readme",
                    repository_id="test_repo",
                    generated_node_uris=["node1"]
                )
        
        metadata = result.metadata
        
        # The overall verdict should be False
        assert metadata["verification_passed"] is False
        
        # The score should reflect the lowest tier score or the synthesized one
        assert metadata["overall_score"] < 1.0
        assert metadata["tier3_result"]["passed"] is False
        assert len(metadata["feedback"]["issues"]) > 0
        assert any("SuperFastAuth" in issue for issue in metadata["feedback"]["issues"])
