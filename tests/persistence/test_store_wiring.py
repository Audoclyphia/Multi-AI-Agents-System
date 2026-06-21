"""Tests for shared memory store propagation across the agent tree."""

import pytest
from unittest.mock import MagicMock

from app.infrastructure.persistence.store_wiring import wire_orchestrator_agents, wire_store_to_agent


class _StubAgent:
    """Minimal agent stand-in with optional nested sub-agents."""

    def __init__(self, *, sub_agents=None, qa_verifier=None):
        self.store = None
        self.sub_agents = sub_agents or {}
        self._qa_verifier = qa_verifier


class _StubDocSynthesizer(_StubAgent):
    def wire_store(self, store):
        self.store = store
        for sub in self.sub_agents.values():
            wire_store_to_agent(sub, store)
        wire_store_to_agent(self._qa_verifier, store)


@pytest.fixture
def shared_store():
    return {"_test_marker": True}


def test_wire_store_to_agent_sets_store_on_leaf(shared_store):
    agent = _StubAgent()
    wire_store_to_agent(agent, shared_store)
    assert agent.store is shared_store


def test_wire_store_to_doc_synthesizer_propagates_to_subagents(shared_store):
    readme = _StubAgent()
    comment = _StubAgent()
    doc = _StubDocSynthesizer(sub_agents={"readme": readme, "comments": comment})

    wire_store_to_agent(doc, shared_store)

    assert doc.store is shared_store
    assert readme.store is shared_store
    assert comment.store is shared_store


def test_wire_orchestrator_agents_wires_all_registered_agents(shared_store):
    readme = _StubAgent()
    comment = _StubAgent()
    doc = _StubDocSynthesizer(sub_agents={"readme": readme, "comments": comment})
    changelog = _StubAgent()

    orchestrator = MagicMock()
    orchestrator._store = shared_store
    orchestrator._doc_synthesizer = doc
    orchestrator._changelog_agent = changelog
    orchestrator._qa_verifier = _StubAgent()

    wire_orchestrator_agents(orchestrator)

    assert doc.store is shared_store
    assert comment.store is shared_store
    assert changelog.store is shared_store
    assert orchestrator._qa_verifier.store is shared_store


def test_orchestrator_constructor_wires_store_to_real_agents(shared_store):
    """Uses production OrchestratorAgent with real sub-agents when deps are available."""
    pytest.importorskip("langchain_neo4j")

    from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
    from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
    from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
    from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
    from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent

    llm = MagicMock()
    readme = ReadmeAgent(llm=llm, knowledge_graph=None)
    comment = CommentAgent(llm=llm, knowledge_graph=None)
    doc = DocSynthesizerAgent(
        llm=llm,
        sub_agents={"readme": readme, "comments": comment},
    )
    changelog = ChangelogComposerAgent(llm=llm, knowledge_graph=None)

    orchestrator = OrchestratorAgent(
        llm=llm,
        doc_synthesizer=doc,
        changelog_agent=changelog,
        store=shared_store,
    )

    assert orchestrator._store is shared_store
    assert doc.store is shared_store
    assert readme.store is shared_store
    assert comment.store is shared_store
    assert changelog.store is shared_store
