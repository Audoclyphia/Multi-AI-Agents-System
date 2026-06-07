import pytest
from unittest.mock import AsyncMock, MagicMock
from app.agents.orchestrator.nodes import _run_qa_verifier, _fallback_plan
from app.agents.orchestrator.state import OrchestratorState
from app.agents.DocSynthesizer.nodes import qa_verify_node
from app.agents.DocSynthesizer.state import DocSynthesizerState

@pytest.mark.asyncio
class TestOrchestratorQAIntegration:
    
    async def test_run_qa_verifier_targets_changelog(self):
        """Orchestrator should pass changelog content to the QA verifier."""
        state = OrchestratorState(
            agent_results={
                "changelog": {
                    "status": "success",
                    "changelog_content": "## v1.0\n- Test change"
                }
            },
            repository_id="repo1",
            task_id="task1"
        )
        
        mock_qa = AsyncMock()
        from app.agents.base.agent import AgentResult
        mock_qa.execute.return_value = AgentResult(
            content="## v1.0\n- Test change",
            status="success",
            metadata={
                "verification_passed": True,
                "overall_score": 0.95,
                "feedback": "Good job"
            }
        )
        
        result = await _run_qa_verifier(mock_qa, state)
        
        # Check call arguments
        mock_qa.execute.assert_called_once()
        args = mock_qa.execute.call_args.kwargs
        assert args["document_content"] == "## v1.0\n- Test change"
        assert args["doc_type"] == "changelog"
        assert args["repository_id"] == "repo1"
        
        # Check result mapping
        assert result["verification_passed"] is True
        assert result["overall_score"] == 0.95

    async def test_fallback_plan_qa_verifier_depends_on_changelog(self):
        """In update tasks, qa_verifier should depend on changelog."""
        task_data = {"commits": [{"sha": "abc"}]}
        plan = _fallback_plan("update", task_data)
        
        steps = plan["steps"]
        qa_step = next(s for s in steps if s["agent_name"] == "qa_verifier")
        
        # Expecting dependency on changelog, not doc_synthesizer (or both, but changelog is key)
        assert "changelog" in qa_step["dependencies"]

    async def test_fallback_plan_no_qa_if_no_changelog(self):
        """If there is no changelog, qa_verifier should not run in the orchestrator (it's in doc_synthesizer)."""
        # User said: "only verify Changelog composer agent in the orchestrator"
        # So if no changelog agent is scheduled, qa_verifier shouldn't be either.
        task_data = {} # No commits
        plan = _fallback_plan("initialize", task_data)
        
        steps = plan["steps"]
        agent_names = [s["agent_name"] for s in steps]
        
        # qa_verifier should NOT be here if only doc_synthesizer is running 
        # (because doc_synthesizer has its own internal QA)
        assert "qa_verifier" not in agent_names

    async def test_qa_does_not_retry_already_maxed_agents(self):
        """Agents at qa_attempts >= 1 must not be re-added to failed_agents."""
        state = DocSynthesizerState(
            completed_agents=["readme", "diagrams"],
            qa_results={
                "readme": {"verification_passed": False, "overall_score": 0.4},
                "diagrams": {"verification_passed": True, "overall_score": 0.9},
            },
            qa_attempts=1,  # Already used our one retry
            documentation_sections={"readme": "# Test", "diagrams": "{}"},
            repository_id="test_repo",
            task_id="test_task",
        )
        
        # Mock verifier that won't be called since agents are already in qa_results
        mock_verifier = AsyncMock()
        mock_config = {"configurable": {"qa_verifier": mock_verifier}}
        result = await qa_verify_node(state, mock_config)
        
        # Should NOT schedule another retry since qa_attempts >= 1
        assert result.get("planned_agents") == []
