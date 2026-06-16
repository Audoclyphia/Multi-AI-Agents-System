import pytest

from app.agents.QAVerifier.nodes import assemble_verdict_node
from app.agents.QAVerifier.nodes_tier3 import _format_peripheral_nodes, llm_judge_node
from app.agents.QAVerifier.state import QAVerifierState


class _Summary:
    def __init__(self, purpose: str):
        self.purpose = purpose


class _Node:
    def __init__(self, name: str, uri: str, kind: str = "CLASS", file_path: str = "src/x.py", purpose: str = "purpose"):
        self.name = name
        self.uri = uri
        self.kind = kind
        self.file_path = file_path
        self.summary = _Summary(purpose)


class _JudgeResponse:
    def __init__(self, content: str):
        self.content = content


class _JudgeLLM:
    def __init__(self, content: str):
        self.content = content
        self.calls = 0

    async def ainvoke(self, messages):
        self.calls += 1
        return _JudgeResponse(self.content)


class _MockKG:
    def __init__(self, nodes):
        self.nodes = nodes
        self.calls = []

    def get_peripheral_nodes(self, used_uris, hop=2, limit=15):
        self.calls.append({"used_uris": list(used_uris), "hop": hop, "limit": limit})
        return self.nodes


def test_format_peripheral_nodes_handles_objects():
    text = _format_peripheral_nodes([_Node("Service", "repo://r/Service", purpose="handles requests")])
    assert "Service" in text
    assert "handles requests" in text
    assert "repo://r/Service" in text


@pytest.mark.asyncio
async def test_llm_judge_node_parses_valid_json():
    kg = _MockKG([_Node("Service", "repo://r/Service")])
    llm = _JudgeLLM(
        '{"score": 8, "verdict": "pass", "hallucinated_claims": ["x"], "missing_entities": [], "contradicted_facts": [], "rationale": "ok"}'
    )
    state = QAVerifierState(document_content="doc", generated_node_uris=["repo://r/used"])
    result = await llm_judge_node(state, {"configurable": {"llm": llm, "kg": kg}})
    tier3 = result["tier3_result"]
    assert tier3["passed"] is True
    assert tier3["score"] == 0.8
    assert tier3["used_node_uris"] == ["repo://r/Service"]
    assert any("Hallucinated claims" in issue for issue in tier3["issues"])


@pytest.mark.asyncio
async def test_llm_judge_node_falls_back_on_malformed_json():
    kg = _MockKG([])
    llm = _JudgeLLM("not json")
    state = QAVerifierState(document_content="doc", generated_node_uris=[])
    result = await llm_judge_node(state, {"configurable": {"llm": llm, "kg": kg}})
    tier3 = result["tier3_result"]
    assert tier3["passed"] is True
    assert tier3["score"] == 0.6
    assert any("malformed" in issue.lower() for issue in tier3["issues"])


@pytest.mark.asyncio
async def test_llm_judge_node_fails_below_threshold():
    kg = _MockKG([_Node("Service", "repo://r/Service")])
    llm = _JudgeLLM('{"score": 4, "verdict": "fail", "hallucinated_claims": [], "missing_entities": [], "contradicted_facts": [], "rationale": "no"}')
    state = QAVerifierState(document_content="doc", generated_node_uris=[])
    result = await llm_judge_node(state, {"configurable": {"llm": llm, "kg": kg}})
    tier3 = result["tier3_result"]
    assert tier3["passed"] is False
    assert tier3["score"] == 0.4


def test_assemble_verdict_node_uses_dict_tier_results():
    state = QAVerifierState(
        tier1_result={"passed": True, "score": 1.0, "issues": []},
        tier2_result={"passed": True, "score": 0.8, "issues": ["tier2"]},
        tier3_result={"passed": True, "score": 0.9, "issues": ["tier3"]},
    )
    result = assemble_verdict_node(state)
    assert result["verification_passed"] is True
    assert result["overall_score"] > 0.8
    assert result["feedback"]["tier_scores"] == {"tier1": 1.0, "tier2": 0.8, "tier3": 0.9}


def test_assemble_verdict_node_tier3_does_not_override_tier1_tier2_failures():
    """When tier3 passes but tier1/tier2 fail, overall should fail (not pass).
    
    This tests the fix for the bug where tier3 passing with score >= 0.7
    would override all other tiers, preventing the retry mechanism from
    re-invoking failing agents.
    """
    state = QAVerifierState(
        tier1_result={"passed": False, "score": 0.3, "issues": ["hallucinations detected"]},
        tier2_result={"passed": False, "score": 0.4, "issues": ["structural issues"]},
        tier3_result={"passed": True, "score": 0.8, "issues": ["minor issues"]},
    )
    result = assemble_verdict_node(state)
    # Overall should FAIL because tier1 and tier2 failed
    assert result["verification_passed"] is False
    assert result["overall_score"] < 0.6  # Should be low due to tier1/tier2 failures
    assert "hallucinations detected" in result["feedback"]["issues"]
    assert "structural issues" in result["feedback"]["issues"]


@pytest.mark.asyncio
async def test_llm_judge_node_parses_out_of_scope_content():
    kg = _MockKG([_Node("Service", "repo://r/Service")])
    llm = _JudgeLLM(
        '{"score": 7, "verdict": "partial", "hallucinated_claims": [], "missing_entities": [], "contradicted_facts": [], "out_of_scope_content": ["Detailed architecture found in README"], "rationale": "mostly fine but some out of scope details"}'
    )
    state = QAVerifierState(document_content="doc", doc_type="readme", generated_node_uris=[])
    result = await llm_judge_node(state, {"configurable": {"llm": llm, "kg": kg}})
    tier3 = result["tier3_result"]
    assert tier3["passed"] is True
    assert tier3["score"] == 0.7
    assert any("Out of scope content" in issue for issue in tier3["issues"])
    assert any("Detailed architecture found in README" in issue for issue in tier3["issues"])