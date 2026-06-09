import pytest
from unittest.mock import MagicMock, patch
from app.main import WorkflowRuntime
from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent
from app.domain.enums.agent_type import AgentType


def test_workflow_runtime_propagates_store_to_comment_agent(monkeypatch):
    """Shared memory store must reach DocSynthesizer sub-agents including CommentAgent."""
    stub_llm = MagicMock()
    shared_store = {"_test": True}
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))

    runtime = WorkflowRuntime()
    orchestrator = runtime._build_orchestrator("owner/repo", store=shared_store)

    doc_synth = orchestrator._doc_synthesizer
    assert doc_synth.store is shared_store

    comment_agent = doc_synth.sub_agents.get("comments")
    assert comment_agent is not None
    assert comment_agent.store is shared_store


@pytest.mark.asyncio
async def test_workflow_runtime_registers_qa_verifiers(monkeypatch):
    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))

    runtime = WorkflowRuntime()
    store = await runtime._get_store()
    orchestrator = runtime._build_orchestrator("owner/repo", store=store)
    
    # 1. Check Orchestrator Verifier
    assert orchestrator._qa_verifier is not None, "QA Verifier should be registered in Orchestrator"
    assert isinstance(orchestrator._qa_verifier, QAVerifierAgent)
    assert orchestrator._qa_verifier.requesting_agent_type == AgentType.CHANGELOG_GENERATOR, \
        "Orchestrator QA Verifier should have CHANGELOG_GENERATOR as requesting agent"
    
    # 2. Check DocSynthesizer Verifier
    doc_synth = orchestrator._doc_synthesizer
    assert doc_synth._qa_verifier is not None, "QA Verifier should be registered in DocSynthesizer"
    assert isinstance(doc_synth._qa_verifier, QAVerifierAgent)
    assert doc_synth._qa_verifier.requesting_agent_type == AgentType.DOC_SYNTHESIZER, \
        "DocSynthesizer QA Verifier should have DOC_SYNTHESIZER as requesting agent"
