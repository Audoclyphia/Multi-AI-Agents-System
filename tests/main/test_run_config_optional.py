import pytest
from unittest.mock import MagicMock
from langchain_core.language_models import BaseChatModel

from app.domain.enums.agent_type import AgentType
from app.agents.base.agent import BaseAgent
from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent
from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent


def test_base_agent_get_run_config_optional():
    """
    Verify that the base agent foundation class (BaseAgent) can safely build its runtime 
    execution configuration when the agent workflow state is omitted or set to None.
    
    This ensures that fallback defaults are correctly populated (e.g. setting up the 
    underlying language model and workspace settings) without requiring an active 
    or initialized state.
    """
    llm = MagicMock(spec=BaseChatModel)
    
    # We can instantiate a minimal concrete subclass of BaseAgent for testing
    class TestAgent(BaseAgent):
        def _initialize_tools(self):
            return []
        def _get_system_prompt(self):
            return ""
        def create_initial_state(self, **kwargs):
            return {}
        def _build_workflow(self):
            from langgraph.graph import StateGraph, START, END
            g = StateGraph(dict)
            g.add_node("dummy", lambda x: x)
            g.add_edge(START, "dummy")
            g.add_edge("dummy", END)
            return g

    agent = TestAgent(agent_type=AgentType.README, llm=llm)
    
    # Call with no arguments
    config1 = agent._get_run_config()
    assert isinstance(config1, dict)

    # Call with None
    config2 = agent._get_run_config(None)
    assert isinstance(config2, dict)


def test_all_subclass_agents_get_run_config_optional():
    """
    Verify that all specialized documentation sub-agent implementations (ReadmeAgent, 
    DocSynthesizerAgent, ChangelogComposerAgent, QAVerifierAgent, UMLDiagramAgent, 
    CommentAgent, and ApiDocumentationAgent) successfully handle an omitted or None state 
    when building their execution configurations.
    
    This guarantees that every specialized agent in the multi-agent system can be safely 
    called or configured independently without requiring a pre-populated state.
    """
    llm = MagicMock(spec=BaseChatModel)
    mock_kg = MagicMock()
    
    # 1. ReadmeAgent (takes llm, knowledge_graph)
    readme = ReadmeAgent(llm=llm, knowledge_graph=mock_kg)
    readme._tools_list = []
    cfg = readme._get_run_config()
    assert isinstance(cfg, dict)
    assert cfg["configurable"]["llm"] == llm

    # 2. DocSynthesizerAgent (takes llm, sub_agents)
    synthesizer = DocSynthesizerAgent(llm=llm, sub_agents={})
    cfg = synthesizer._get_run_config()
    assert isinstance(cfg, dict)

    # 3. ChangelogComposerAgent (takes llm, knowledge_graph)
    changelog = ChangelogComposerAgent(llm=llm, knowledge_graph=mock_kg)
    cfg = changelog._get_run_config()
    assert isinstance(cfg, dict)

    # 4. QAVerifierAgent (takes llm, requesting_agent, knowledge_graph)
    qa = QAVerifierAgent(llm=llm, requesting_agent=AgentType.README, knowledge_graph=mock_kg)
    cfg = qa._get_run_config()
    assert isinstance(cfg, dict)
    assert cfg["configurable"]["llm"] == llm

    # 5. UMLDiagramAgent (takes llm, knowledge_graph)
    uml = UMLDiagramAgent(llm=llm, knowledge_graph=mock_kg)
    uml._tools_list = []
    cfg = uml._get_run_config()
    assert isinstance(cfg, dict)
    assert cfg["configurable"]["llm"] == llm

    # 6. CommentAgent (takes llm, knowledge_graph)
    comment = CommentAgent(llm=llm, knowledge_graph=mock_kg)
    cfg = comment._get_run_config()
    assert isinstance(cfg, dict)

    # 7. ApiDocumentationAgent (takes llm, knowledge_graph=knowledge_graph)
    api = ApiDocumentationAgent(llm=llm, knowledge_graph=mock_kg)
    cfg = api._get_run_config()
    assert isinstance(cfg, dict)
