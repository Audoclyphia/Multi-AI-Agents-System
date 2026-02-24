"""
Workflow and Agent-Level Evaluation Tests using Ragas.

This module contains tests that evaluate the API Documentation Agent
as a complete workflow/agent, using Ragas agent-specific metrics:
- Agent Goal Accuracy
- Workflow Completion
- Output Quality Assessment

These tests complement the individual metric tests in test_api_agent_ragas.py
"""

import asyncio
import json
import pytest
from typing import Dict, Any, List
from dataclasses import dataclass


@dataclass
class WorkflowEvaluationResult:
    """Container for workflow evaluation results."""
    endpoint: str
    goal_achieved: bool
    output_quality: float
    workflow_steps_completed: List[str]
    errors: List[str]
    total_time_ms: int


class AgentWorkflowEvaluator:
    """
    Evaluates the API Documentation Agent as a complete workflow.
    
    Uses Ragas agent metrics where applicable and custom workflow
    evaluation for documentation generation tasks.
    """
    
    def __init__(self, llm):
        self.llm = llm
    
    async def evaluate_goal_accuracy(
        self,
        endpoint: str,
        agent_output: Dict[str, Any],
        expected_goal: str,
    ) -> float:
        """
        Evaluate if the agent achieved its goal of generating documentation.
        
        Uses Ragas AgentGoalAccuracyWithReference pattern.
        """
        from ragas.metrics import AspectCritic
        from ragas.dataset_schema import SingleTurnSample
        
        # Convert agent output to evaluation format
        response = json.dumps(agent_output, indent=2) if isinstance(agent_output, dict) else str(agent_output)
        
        definition = f"""
        The agent's goal was: {expected_goal}
        
        Evaluate if the agent successfully achieved this goal.
        The output should contain valid API documentation with:
        - HTTP method
        - Summary and description
        - Parameters (if applicable)
        - Request body (if applicable)
        - Response definitions
        
        The documentation should be for endpoint: {endpoint}
        """
        
        sample = SingleTurnSample(
            user_input=f"Generate OpenAPI documentation for {endpoint}",
            response=response,
        )
        
        scorer = AspectCritic(
            name="goal_achieved",
            definition=definition.strip(),
            llm=self.llm
        )
        
        score = await scorer.single_turn_ascore(sample)
        return float(score)
    
    async def evaluate_workflow_completion(
        self,
        agent_output: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Evaluate if all workflow steps completed successfully.
        
        Checks:
        1. KG Query step completed (or skipped if no KG)
        2. LLM Processing step completed
        3. Output formatting step completed
        """
        steps_completed = []
        errors = []
        
        # Check for documented fields indicating steps
        if isinstance(agent_output, dict):
            # Check if documentation was generated
            if "documentation" in agent_output or "method" in agent_output:
                steps_completed.append("llm_processing")
                steps_completed.append("output_formatting")
            
            # Check for error indicators
            if agent_output.get("status") == "error":
                errors.append(agent_output.get("error_message", "Unknown error"))
            elif "error" in str(agent_output).lower():
                errors.append("Possible error in output")
            
            # Infer KG step
            if agent_output.get("kg_query_success") is not None:
                if agent_output.get("kg_query_success"):
                    steps_completed.insert(0, "kg_query")
                else:
                    steps_completed.insert(0, "kg_query_skipped")
            else:
                steps_completed.insert(0, "kg_query_skipped")  # Assume skipped if no KG
        
        return {
            "steps_completed": steps_completed,
            "all_steps_completed": len(steps_completed) >= 2 and not errors,
            "errors": errors,
        }
    
    async def evaluate_output_structure(
        self,
        generated_docs: Dict[str, Any],
    ) -> Dict[str, float]:
        """
        Evaluate the structure of the generated output.
        """
        scores = {}
        
        if not isinstance(generated_docs, dict):
            return {"structure_valid": 0.0}
        
        # Check required fields
        required_fields = ["method", "summary", "responses"]
        optional_fields = ["description", "operation_id", "tags", "parameters", "request_body", "examples"]
        
        # Calculate required field score
        required_present = sum(1 for f in required_fields if f in generated_docs)
        scores["required_fields"] = required_present / len(required_fields)
        
        # Calculate optional field score
        optional_present = sum(1 for f in optional_fields if f in generated_docs and generated_docs[f])
        scores["optional_fields"] = optional_present / len(optional_fields)
        
        # Check method validity
        valid_methods = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"]
        method = generated_docs.get("method", "").upper()
        scores["valid_method"] = 1.0 if method in valid_methods else 0.0
        
        # Check responses structure
        responses = generated_docs.get("responses", {})
        if isinstance(responses, dict) and responses:
            # Check for at least one valid status code
            valid_codes = ["200", "201", "204", "400", "401", "403", "404", "500"]
            has_valid_code = any(code in responses for code in valid_codes)
            scores["valid_responses"] = 1.0 if has_valid_code else 0.5
        else:
            scores["valid_responses"] = 0.0
        
        # Calculate overall structure score
        scores["overall"] = sum(scores.values()) / len(scores)
        
        return scores
    
    async def evaluate_comprehensive(
        self,
        endpoint: str,
        agent_output: Dict[str, Any],
        generated_docs: Dict[str, Any],
    ) -> WorkflowEvaluationResult:
        """
        Run comprehensive workflow evaluation.
        """
        # Define the goal
        expected_goal = f"Generate complete OpenAPI 3.0 documentation for endpoint {endpoint}"
        
        # Run evaluations
        goal_score = await self.evaluate_goal_accuracy(endpoint, agent_output, expected_goal)
        workflow_result = await self.evaluate_workflow_completion(agent_output)
        structure_scores = await self.evaluate_output_structure(generated_docs)
        
        # Calculate overall quality
        output_quality = (goal_score + structure_scores.get("overall", 0)) / 2
        
        return WorkflowEvaluationResult(
            endpoint=endpoint,
            goal_achieved=goal_score >= 0.5,
            output_quality=output_quality,
            workflow_steps_completed=workflow_result["steps_completed"],
            errors=workflow_result["errors"],
            total_time_ms=agent_output.get("processing_time_ms", 0),
        )


def parse_generated_docs(output: Dict[str, Any]) -> Dict[str, Any]:
    """Extract generated documentation from agent output."""
    if isinstance(output, dict):
        if "documentation" in output:
            docs = output["documentation"]
            if isinstance(docs, str):
                try:
                    return json.loads(docs)
                except json.JSONDecodeError:
                    return {"raw_output": docs}
            return docs
        return output
    return {"raw_output": str(output)}


async def run_agent_for_endpoint(api_agent, endpoint: str, summary: str) -> Dict[str, Any]:
    """Run the API agent for a single endpoint."""
    result = await api_agent.document_endpoint(
        endpoint=endpoint,
        repository="test-repo/api-service",
        output_format="openapi_json"
    )
    return result


class TestAgentWorkflowEvaluation:
    """Test suite for workflow-level agent evaluation."""
    
    @pytest.fixture(autouse=True)
    def setup(self, evaluation_llm):
        """Setup evaluator."""
        self.evaluator = AgentWorkflowEvaluator(evaluation_llm)
    
    @pytest.mark.asyncio
    async def test_login_endpoint_workflow(self, api_agent):
        """Test complete workflow for login endpoint."""
        endpoint = "/auth/login"
        summary = "Authenticates user with email and password"
        
        # Run agent
        result = await run_agent_for_endpoint(api_agent, endpoint, summary)
        docs = parse_generated_docs(result)
        
        # Evaluate workflow
        eval_result = await self.evaluator.evaluate_comprehensive(
            endpoint=endpoint,
            agent_output=result,
            generated_docs=docs,
        )
        
        print(f"\nWorkflow Evaluation for {endpoint}:")
        print(f"  Goal Achieved: {eval_result.goal_achieved}")
        print(f"  Output Quality: {eval_result.output_quality:.2f}")
        print(f"  Steps Completed: {eval_result.workflow_steps_completed}")
        print(f"  Errors: {eval_result.errors}")
        
        assert eval_result.goal_achieved, "Agent should achieve documentation goal"
        assert eval_result.output_quality >= 0.3, f"Quality too low: {eval_result.output_quality}"
    
    @pytest.mark.asyncio
    async def test_crud_endpoints_workflow(self, api_agent):
        """Test workflow for CRUD endpoints."""
        crud_endpoints = [
            ("/users", "Lists all users", "GET"),
            ("/users", "Creates a new user", "POST"),
            ("/users/{id}", "Gets user by ID", "GET"),
            ("/users/{id}", "Updates user", "PUT"),
            ("/users/{id}", "Deletes user", "DELETE"),
        ]
        
        results = []
        
        for endpoint, summary, expected_method in crud_endpoints:
            result = await run_agent_for_endpoint(api_agent, endpoint, summary)
            docs = parse_generated_docs(result)
            
            eval_result = await self.evaluator.evaluate_comprehensive(
                endpoint=endpoint,
                agent_output=result,
                generated_docs=docs,
            )
            
            # Check method inference
            inferred_method = docs.get("method", "").upper()
            method_correct = inferred_method == expected_method
            
            results.append({
                "endpoint": endpoint,
                "expected_method": expected_method,
                "inferred_method": inferred_method,
                "method_correct": method_correct,
                "goal_achieved": eval_result.goal_achieved,
                "quality": eval_result.output_quality,
            })
        
        # Print summary
        print("\n" + "="*70)
        print("CRUD ENDPOINTS WORKFLOW EVALUATION")
        print("="*70)
        
        for r in results:
            status = "✓" if r["method_correct"] else "✗"
            print(f"\n{r['endpoint']}:")
            print(f"  Expected: {r['expected_method']}, Got: {r['inferred_method']} {status}")
            print(f"  Goal Achieved: {r['goal_achieved']}")
            print(f"  Quality: {r['quality']:.2f}")
        
        # Calculate success rate
        method_accuracy = sum(1 for r in results if r["method_correct"]) / len(results)
        goal_rate = sum(1 for r in results if r["goal_achieved"]) / len(results)
        avg_quality = sum(r["quality"] for r in results) / len(results)
        
        print(f"\nSummary:")
        print(f"  Method Accuracy: {method_accuracy:.0%}")
        print(f"  Goal Achievement Rate: {goal_rate:.0%}")
        print(f"  Average Quality: {avg_quality:.2f}")
        
        assert method_accuracy >= 0.4, f"Method inference accuracy too low: {method_accuracy:.0%}"
    
    @pytest.mark.asyncio
    async def test_output_structure_validation(self):
        """Test output structure evaluation."""
        # Test with complete structure
        complete_docs = {
            "method": "POST",
            "summary": "Create resource",
            "description": "Creates a new resource",
            "operation_id": "createResource",
            "tags": ["Resources"],
            "parameters": [],
            "request_body": {"required": True},
            "responses": {"201": {"description": "Created"}},
            "examples": {"request": {}, "response": {}},
        }
        
        complete_scores = await self.evaluator.evaluate_output_structure(complete_docs)
        
        print(f"\nComplete Structure Scores:")
        for key, value in complete_scores.items():
            print(f"  {key}: {value:.2f}")
        
        assert complete_scores["required_fields"] == 1.0
        assert complete_scores["overall"] >= 0.8
        
        # Test with minimal structure
        minimal_docs = {
            "method": "GET",
            "summary": "Get data",
            "responses": {"200": {"description": "OK"}},
        }
        
        minimal_scores = await self.evaluator.evaluate_output_structure(minimal_docs)
        
        print(f"\nMinimal Structure Scores:")
        for key, value in minimal_scores.items():
            print(f"  {key}: {value:.2f}")
        
        assert minimal_scores["required_fields"] == 1.0
        assert minimal_scores["overall"] >= 0.4
        
        # Test with invalid structure
        invalid_docs = {"some_field": "value"}
        
        invalid_scores = await self.evaluator.evaluate_output_structure(invalid_docs)
        
        print(f"\nInvalid Structure Scores:")
        for key, value in invalid_scores.items():
            print(f"  {key}: {value:.2f}")
        
        assert invalid_scores["required_fields"] < 1.0


class TestAgentOutputQuality:
    """Tests focused on output quality evaluation."""
    
    @pytest.fixture(autouse=True)
    def setup(self, evaluation_llm):
        """Setup evaluator."""
        self.evaluator = AgentWorkflowEvaluator(evaluation_llm)
    
    @pytest.mark.asyncio
    async def test_goal_accuracy_high_quality(self):
        """Test goal accuracy with high-quality output."""
        high_quality_output = {
            "documentation": {
                "method": "POST",
                "summary": "User authentication",
                "description": "Authenticates a user using email and password credentials.",
                "operation_id": "authenticateUser",
                "tags": ["Authentication"],
                "parameters": [],
                "request_body": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["email", "password"],
                                "properties": {
                                    "email": {"type": "string", "format": "email"},
                                    "password": {"type": "string"}
                                }
                            }
                        }
                    }
                },
                "responses": {
                    "200": {"description": "Authentication successful"},
                    "401": {"description": "Invalid credentials"}
                }
            },
            "status": "success"
        }
        
        score = await self.evaluator.evaluate_goal_accuracy(
            endpoint="/auth/login",
            agent_output=high_quality_output,
            expected_goal="Generate complete OpenAPI documentation for authentication endpoint"
        )
        
        print(f"\nGoal accuracy for high-quality output: {score:.2f}")
        assert score >= 0.5, f"High quality output should achieve goal: {score}"
    
    @pytest.mark.asyncio
    async def test_goal_accuracy_low_quality(self):
        """Test goal accuracy with low-quality output."""
        low_quality_output = {
            "documentation": {
                "method": "GET",  # Wrong method for login
                "summary": "Login",  # Minimal summary
            },
            "status": "success"
        }
        
        score = await self.evaluator.evaluate_goal_accuracy(
            endpoint="/auth/login",
            agent_output=low_quality_output,
            expected_goal="Generate complete OpenAPI documentation for authentication endpoint"
        )
        
        print(f"\nGoal accuracy for low-quality output: {score:.2f}")
        # May still pass basic checks, but score should be lower
    
    @pytest.mark.asyncio
    async def test_workflow_completion_success(self):
        """Test workflow completion detection for successful run."""
        successful_output = {
            "documentation": {"method": "POST"},
            "status": "success",
            "kg_query_success": False,
        }
        
        result = await self.evaluator.evaluate_workflow_completion(successful_output)
        
        print(f"\nWorkflow completion (success): {result}")
        assert result["all_steps_completed"], "Should detect successful completion"
        assert "llm_processing" in result["steps_completed"]
    
    @pytest.mark.asyncio
    async def test_workflow_completion_error(self):
        """Test workflow completion detection for failed run."""
        error_output = {
            "status": "error",
            "error_message": "LLM call failed",
        }
        
        result = await self.evaluator.evaluate_workflow_completion(error_output)
        
        print(f"\nWorkflow completion (error): {result}")
        assert not result["all_steps_completed"], "Should detect failure"
        assert len(result["errors"]) > 0


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-v", "--tb=short", "-s"]))
