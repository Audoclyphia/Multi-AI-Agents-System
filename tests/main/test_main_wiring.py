import pytest
from unittest.mock import MagicMock, patch

from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent
from app.domain.enums.agent_type import AgentType


@pytest.mark.asyncio
async def test_workflow_runtime_registers_qa_verifiers(monkeypatch):
    """
    Verify that the main runtime environment (WorkflowRuntime) correctly wires and registers 
    the quality assurance verifier agent (QAVerifierAgent) for both the coordinating orchestrator 
    (OrchestratorAgent) and the documentation synthesis agent (DocSynthesizerAgent).
    
    Specifically, this test confirms:
    1. The orchestrator's verifier is properly registered and configured to verify changelog generation.
    2. The doc synthesizer's verifier is properly registered and configured to verify documentation synthesis.
    3. The shared memory store is correctly passed down to all nested documentation sub-agents 
       (such as comment, readme, and changelog agents) to ensure state consistency across the workflow.
    """
    pytest.importorskip("langchain_neo4j")
    pytest.importorskip("aio_pika")
    from app.main import WorkflowRuntime

    stub_llm = MagicMock()
    monkeypatch.setattr("app.main.get_chat_model", lambda **kw: stub_llm)
    monkeypatch.setattr("app.main.Neo4jKG", MagicMock(side_effect=RuntimeError("no db")))

    runtime = WorkflowRuntime()
    # Pass an empty dict as the store parameter
    test_store = {}
    orchestrator = await runtime._build_orchestrator("owner/repo", store=test_store)
    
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

    # 3. Shared memory store must reach nested sub-agents (CommentAgent, ReadmeAgent, …)
    assert doc_synth.store is test_store
    assert doc_synth.sub_agents["comments"].store is test_store
    assert doc_synth.sub_agents["readme"].store is test_store
    assert orchestrator._changelog_agent.store is test_store
