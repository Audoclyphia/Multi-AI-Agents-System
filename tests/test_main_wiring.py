import pytest
from app.main import WorkflowRuntime
from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent
from app.domain.enums.agent_type import AgentType

def test_workflow_runtime_registers_qa_verifiers():
    """Verify that WorkflowRuntime correctly wires up QA Verifiers for both Orchestrator and DocSynthesizer."""
    runtime = WorkflowRuntime()
    # Mocking get_chat_model might be needed if it's expensive, but WorkflowRuntime.__init__ calls it.
    # We can rely on the environment variables for local testing if they are set.
    
    orchestrator = runtime._build_orchestrator("owner/repo")
    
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
