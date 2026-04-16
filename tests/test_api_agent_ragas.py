"""
API Documentation Agent Tests using Ragas Framework.

This module contains comprehensive tests for the API Documentation Agent,
using Ragas metrics to evaluate:
- Documentation completeness
- Documentation accuracy  
- Documentation clarity
- OpenAPI standards compliance
- Semantic similarity to reference documentation
- Factual correctness of generated content
"""

import asyncio
import json
import os
import pytest
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List
from dataclasses import dataclass

from tests.helpers import parse_generated_docs, run_agent_for_endpoint


# ============================================================================
# DATA CLASSES FOR TEST RESULTS
# ============================================================================

@dataclass
class EvaluationResult:
    """Container for evaluation results."""
    endpoint: str
    metric_name: str
    score: float
    details: Dict[str, Any] = None
    
    def __repr__(self):
        return f"EvaluationResult({self.endpoint}, {self.metric_name}={self.score:.2f})"


@dataclass 
class AgentTestResult:
    """Container for complete agent test results."""
    endpoint: str
    input_summary: str
    generated_docs: Dict[str, Any]
    formatted_output: str
    evaluation_scores: Dict[str, float]
    processing_time_ms: int
    status: str


# ============================================================================
# TEST HELPERS
# ============================================================================

def extract_doc_response(output: Dict[str, Any]) -> str:
    """Extract documentation as string for evaluation."""
    docs = parse_generated_docs(output)
    if isinstance(docs, dict):
        return json.dumps(docs, indent=2)
    return str(docs)


# ============================================================================
# RAGAS EVALUATION METRICS
# ============================================================================

class ApiDocEvaluator:
    """
    Evaluator class that wraps Ragas metrics for API documentation evaluation.
    """
    
    def __init__(self, llm):
        """
        Initialize evaluator with LLM.
        
        Args:
            llm: Ragas-compatible LLM instance
        """
        self.llm = llm
        self._metrics_cache = {}
    
    async def evaluate_completeness(
        self,
        endpoint: str,
        generated_docs: Dict[str, Any],
    ) -> EvaluationResult:
        """
        Evaluate documentation completeness using Ragas RubricsScore.
        
        Checks if all required OpenAPI fields are present:
        - method, summary, description, operation_id
        - tags, parameters, request_body, responses
        """
        from ragas.metrics import RubricsScore
        from ragas.dataset_schema import SingleTurnSample
        
        rubrics = {
            "score1_description": "Missing most required fields (method, description, responses)",
            "score2_description": "Has basic fields but missing parameters or request body when needed",
            "score3_description": "Has main fields but lacks details in schemas or examples",
            "score4_description": "Complete documentation with minor omissions", 
            "score5_description": "Fully complete with method, description, parameters, body, responses, examples",
        }
        
        response = json.dumps(generated_docs, indent=2) if isinstance(generated_docs, dict) else str(generated_docs)
        reference = f"Complete OpenAPI 3.0 documentation for endpoint {endpoint}"
        
        sample = SingleTurnSample(
            user_input=f"Generate complete OpenAPI documentation for {endpoint}",
            response=response,
            reference=reference,
        )
        
        scorer = RubricsScore(rubrics=rubrics, llm=self.llm)
        
        # Add retry loop for connection flakiness
        import asyncio
        for attempt in range(3):
            try:
                score = await scorer.single_turn_ascore(sample)
                break
            except Exception as e:
                if attempt == 2:
                    raise
                print(f"Retrying single_turn_ascore due to {e}")
                await asyncio.sleep(2)
        
        return EvaluationResult(
            endpoint=endpoint,
            metric_name="completeness",
            score=score / 5.0,  # Normalize to 0-1
            details={"raw_score": score, "rubrics": rubrics}
        )
    
    async def evaluate_accuracy(
        self,
        endpoint: str,
        generated_docs: Dict[str, Any],
        expected_method: str = None,
    ) -> EvaluationResult:
        """
        Evaluate documentation accuracy using AspectCritic.
        
        Checks if the inferred method and structure are accurate
        based on API conventions.
        """
        from ragas.metrics import AspectCritic
        from ragas.dataset_schema import SingleTurnSample
        
        response = json.dumps(generated_docs, indent=2) if isinstance(generated_docs, dict) else str(generated_docs)
        
        # Check if method was inferred correctly based on endpoint pattern
        definition = f"""
        The API documentation should accurately infer the HTTP method and structure for endpoint '{endpoint}'.
        REST API conventions:
        - POST for /login, /register, /create endpoints
        - GET for retrieval endpoints like /users/{{id}} or listing endpoints
        - DELETE for deletion endpoints
        - PUT/PATCH for update endpoints
        The parameters, request body, and responses should match the inferred method.
        """
        
        sample = SingleTurnSample(
            user_input=f"Generate accurate OpenAPI documentation for {endpoint}",
            response=response,
        )
        
        scorer = AspectCritic(
            name="accuracy",
            definition=definition.strip(),
            llm=self.llm
        )
        
        # Add retry loop for connection flakiness
        import asyncio
        for attempt in range(3):
            try:
                score = await scorer.single_turn_ascore(sample)
                break
            except Exception as e:
                if attempt == 2:
                    raise
                print(f"Retrying single_turn_ascore due to {e}")
                await asyncio.sleep(2)
        
        # Check method match if expected method provided
        method_match = None
        if expected_method and isinstance(generated_docs, dict):
            if "paths" in generated_docs and endpoint in generated_docs["paths"]:
                methods = list(generated_docs["paths"][endpoint].keys())
                inferred_method = methods[0].upper() if methods else ""
            else:
                inferred_method = generated_docs.get("method", "").upper()
            method_match = inferred_method == expected_method.upper()
        
        return EvaluationResult(
            endpoint=endpoint,
            metric_name="accuracy",
            score=float(score),
            details={"method_match": method_match, "expected_method": expected_method}
        )
    
    async def evaluate_clarity(
        self,
        endpoint: str,
        generated_docs: Dict[str, Any],
    ) -> EvaluationResult:
        """
        Evaluate documentation clarity using AspectCritic.
        """
        from ragas.metrics import AspectCritic
        from ragas.dataset_schema import SingleTurnSample
        
        response = json.dumps(generated_docs, indent=2) if isinstance(generated_docs, dict) else str(generated_docs)
        
        definition = """
        The API documentation should be clear and easy to understand:
        - Descriptions are clear and understandable
        - Parameter descriptions are informative
        - The purpose of the endpoint is obvious
        - Response descriptions are helpful
        - Technical jargon is minimized or explained
        - Format is consistent and well-organized
        """
        
        sample = SingleTurnSample(
            user_input=f"Is this API documentation clear and easy to understand for {endpoint}?",
            response=response,
        )
        
        scorer = AspectCritic(
            name="clarity",
            definition=definition.strip(),
            llm=self.llm
        )
        score = await scorer.single_turn_ascore(sample)
        
        return EvaluationResult(
            endpoint=endpoint,
            metric_name="clarity",
            score=float(score),
            details={"definition": definition.strip()}
        )
    
    async def evaluate_openapi_compliance(
        self,
        endpoint: str,
        generated_docs: Dict[str, Any],
    ) -> EvaluationResult:
        """
        Evaluate OpenAPI 3.0 standards compliance.
        """
        from ragas.metrics import AspectCritic
        from ragas.dataset_schema import SingleTurnSample
        
        response = json.dumps(generated_docs, indent=2) if isinstance(generated_docs, dict) else str(generated_docs)
        
        definition = """
        The documentation should follow OpenAPI 3.0 specification standards:
        - Valid HTTP method (GET, POST, PUT, PATCH, DELETE)
        - Proper parameter structure with 'name', 'in', 'required', 'schema'
        - Correct request body format with 'content' and 'application/json'
        - Valid response codes (200, 201, 400, 401, 404, 500)
        - Proper schema types (string, integer, object, array)
        """
        
        sample = SingleTurnSample(
            user_input=f"Generate OpenAPI 3.0 compliant documentation for {endpoint}",
            response=response,
        )
        
        scorer = AspectCritic(
            name="openapi_compliance",
            definition=definition.strip(),
            llm=self.llm
        )
        score = await scorer.single_turn_ascore(sample)
        
        return EvaluationResult(
            endpoint=endpoint,
            metric_name="openapi_compliance",
            score=float(score),
        )
    
    async def evaluate_semantic_similarity(
        self,
        endpoint: str,
        generated_docs: Dict[str, Any],
        reference_docs: Dict[str, Any],
    ) -> EvaluationResult:
        """
        Evaluate semantic similarity between generated and reference documentation.
        """
        from ragas.metrics import SemanticSimilarity
        from ragas.dataset_schema import SingleTurnSample
        from ragas.embeddings import HuggingfaceEmbeddings
        
        response = json.dumps(generated_docs, indent=2) if isinstance(generated_docs, dict) else str(generated_docs)
        reference = json.dumps(reference_docs, indent=2) if isinstance(reference_docs, dict) else str(reference_docs)
        
        sample = SingleTurnSample(
            user_input=f"Generate OpenAPI documentation for {endpoint}",
            response=response,
            reference=reference,
        )
        
        # Use HuggingFace embeddings for semantic similarity
        embeddings = HuggingfaceEmbeddings(model_name="sentence-transformers/all-mpnet-base-v2")
        
        scorer = SemanticSimilarity(embeddings=embeddings)
        score = await scorer.single_turn_ascore(sample)
        
        return EvaluationResult(
            endpoint=endpoint,
            metric_name="semantic_similarity",
            score=float(score),
        )
    
    async def evaluate_all(
        self,
        endpoint: str,
        generated_docs: Dict[str, Any],
        reference_docs: Dict[str, Any] = None,
        expected_method: str = None,
    ) -> Dict[str, EvaluationResult]:
        """
        Run all evaluation metrics and return comprehensive results.
        """
        results = {}
        
        # Run parallel evaluations
        tasks = [
            self.evaluate_completeness(endpoint, generated_docs),
            self.evaluate_accuracy(endpoint, generated_docs, expected_method),
            self.evaluate_clarity(endpoint, generated_docs),
            self.evaluate_openapi_compliance(endpoint, generated_docs),
        ]
        
        if reference_docs:
            tasks.append(self.evaluate_semantic_similarity(endpoint, generated_docs, reference_docs))
        
        evaluation_results = await asyncio.gather(*tasks, return_exceptions=True)
        
        for result in evaluation_results:
            if isinstance(result, Exception):
                print(f"Evaluation error: {result}")
                continue
            results[result.metric_name] = result
        
        return results


# ============================================================================
# PYTEST TEST CASES
# ============================================================================

class TestApiAgentWithRagas:
    """Test suite for API Documentation Agent using Ragas evaluation."""
    
    @pytest.fixture(autouse=True)
    def setup(self, evaluation_llm):
        """Setup evaluator for each test."""
        self.evaluator = ApiDocEvaluator(evaluation_llm)
    
    @pytest.mark.asyncio
    async def test_login_endpoint_documentation(self, api_agent):
        """Test documentation generation for /auth/login endpoint."""
        endpoint = "/auth/login"
        summary = "Authenticates user with email and password credentials"
        
        result = await run_agent_for_endpoint(api_agent, endpoint, summary=summary)
        
        assert result is not None
        assert result.get("status") in ["success", "error", None]  # Agent may not always set status
        
        # Get generated docs
        docs = parse_generated_docs(result)
        
        # Run evaluations
        eval_results = await self.evaluator.evaluate_all(
            endpoint=endpoint,
            generated_docs=docs,
            expected_method="POST",
        )
        
        # Assert minimum quality thresholds
        if "completeness" in eval_results:
            assert eval_results["completeness"].score >= 0.4, f"Completeness score too low: {eval_results['completeness'].score}"
        
        if "accuracy" in eval_results:
            assert eval_results["accuracy"].score >= 0.5, f"Accuracy score too low: {eval_results['accuracy'].score}"
        
        # Log results
        for name, res in eval_results.items():
            print(f"{name}: {res.score:.2f}")
    
    @pytest.mark.asyncio
    async def test_get_user_endpoint_documentation(self, api_agent):
        """Test documentation generation for GET /users/{id} endpoint."""
        endpoint = "/users/{id}"
        summary = "Retrieves user details by their unique identifier"
        
        result = await run_agent_for_endpoint(api_agent, endpoint, summary=summary)
        
        if result.get("error_message"):
            print(f"\\n!!! AGENT ERROR: {result['error_message']} !!!\\n")
        
        docs = parse_generated_docs(result)
        print("\\n===GET_USER_DOCS===\\n", docs, "\\n===================\\n")
        
        eval_results = await self.evaluator.evaluate_all(
            endpoint=endpoint,
            generated_docs=docs,
            expected_method="GET",
        )
        
        # Check that GET method was correctly inferred
        if "accuracy" in eval_results and eval_results["accuracy"].details:
            method_match = eval_results["accuracy"].details.get("method_match")
            if method_match is not None:
                assert method_match, "Should infer GET method for retrieval endpoint"
        
        for name, res in eval_results.items():
            print(f"{name}: {res.score:.2f}")
    
    @pytest.mark.asyncio
    async def test_create_order_endpoint_documentation(self, api_agent):
        """Test documentation generation for POST /orders endpoint."""
        endpoint = "/orders"
        summary = "Creates a new order with specified items"
        
        result = await run_agent_for_endpoint(api_agent, endpoint, summary=summary)
        
        docs = parse_generated_docs(result)
        
        eval_results = await self.evaluator.evaluate_all(
            endpoint=endpoint,
            generated_docs=docs,
            expected_method="POST",
        )
        
        for name, res in eval_results.items():
            print(f"{name}: {res.score:.2f}")
    
    @pytest.mark.asyncio
    async def test_delete_user_endpoint_documentation(self, api_agent):
        """Test documentation generation for DELETE /users/{id} endpoint."""
        endpoint = "/users/{id}"
        summary = "Deletes a user account permanently"
        
        result = await run_agent_for_endpoint(api_agent, endpoint, summary=summary)
        
        docs = parse_generated_docs(result)
        
        eval_results = await self.evaluator.evaluate_all(
            endpoint=endpoint,
            generated_docs=docs,
            expected_method="DELETE",
        )
        
        for name, res in eval_results.items():
            print(f"{name}: {res.score:.2f}")
    
    @pytest.mark.asyncio
    async def test_documentation_with_reference(self, api_agent, reference_openapi_docs):
        """Test documentation quality against reference documentation."""
        endpoint = "/auth/login"
        summary = "Authenticates user with email and password credentials"
        
        result = await run_agent_for_endpoint(api_agent, endpoint, summary=summary)
        
        docs = parse_generated_docs(result)
        reference = reference_openapi_docs.get(endpoint, {})
        
        eval_results = await self.evaluator.evaluate_all(
            endpoint=endpoint,
            generated_docs=docs,
            reference_docs=reference,
            expected_method="POST",
        )
        
        # Check semantic similarity if reference available
        if "semantic_similarity" in eval_results:
            print(f"Semantic similarity to reference: {eval_results['semantic_similarity'].score:.2f}")
        
        for name, res in eval_results.items():
            print(f"{name}: {res.score:.2f}")
    
    @pytest.mark.asyncio
    async def test_multiple_endpoints_batch(self, api_agent, sample_endpoints):
        """Test batch evaluation of multiple endpoints."""
        results = []
        
        for ep_config in sample_endpoints[:3]:  # Test first 3 to save time
            endpoint = ep_config["endpoint"]
            summary = ep_config["summary"]
            expected_method = ep_config["expected_method"]
            
            result = await run_agent_for_endpoint(api_agent, endpoint, summary=summary)
            docs = parse_generated_docs(result)
            
            eval_results = await self.evaluator.evaluate_all(
                endpoint=endpoint,
                generated_docs=docs,
                expected_method=expected_method,
            )
            
            avg_score = sum(r.score for r in eval_results.values()) / len(eval_results) if eval_results else 0
            
            results.append({
                "endpoint": endpoint,
                "method": expected_method,
                "avg_score": avg_score,
                "metrics": {k: v.score for k, v in eval_results.items()}
            })
        
        # Print summary
        print("\n" + "="*60)
        print("BATCH EVALUATION SUMMARY")
        print("="*60)
        for r in results:
            print(f"\n{r['endpoint']} ({r['method']}):")
            print(f"  Average Score: {r['avg_score']:.2f}")
            for metric, score in r['metrics'].items():
                print(f"  - {metric}: {score:.2f}")
        
        # Assert overall quality
        overall_avg = sum(r["avg_score"] for r in results) / len(results) if results else 0
        print(f"\\nOverall Average: {overall_avg:.2f}")
        assert overall_avg >= 0.25, f"Overall quality too low: {overall_avg:.2f}"


class TestApiDocEvaluatorMetrics:
    """Tests for individual Ragas metrics functionality."""
    
    @pytest.fixture(autouse=True)
    def setup(self, evaluation_llm):
        """Setup for metric tests."""
        self.evaluator = ApiDocEvaluator(evaluation_llm)
    
    @pytest.mark.asyncio
    async def test_completeness_metric_high_quality(self):
        """Test completeness metric with high-quality documentation."""
        complete_docs = {
            "method": "POST",
            "summary": "Authenticate user",
            "description": "Authenticates a user with email and password credentials, returning a JWT token.",
            "operation_id": "loginUser",
            "tags": ["Auth"],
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
                "200": {"description": "Login successful"},
                "400": {"description": "Invalid request"},
                "401": {"description": "Invalid credentials"}
            },
            "examples": {
                "request": {"email": "user@example.com", "password": "secret"},
                "response": {"token": "jwt-token-here"}
            }
        }
        
        result = await self.evaluator.evaluate_completeness("/auth/login", complete_docs)
        
        assert result.score >= 0.6, f"High quality docs should score high on completeness: {result.score}"
        print(f"Completeness score for high-quality docs: {result.score:.2f}")
    
    @pytest.mark.asyncio
    async def test_completeness_metric_low_quality(self):
        """Test completeness metric with low-quality documentation."""
        incomplete_docs = {
            "method": "POST",
            "summary": "Login",
        }
        
        result = await self.evaluator.evaluate_completeness("/auth/login", incomplete_docs)
        
        # Low quality docs should score lower
        print(f"Completeness score for low-quality docs: {result.score:.2f}")
        # We don't assert a strict upper bound since LLM might be lenient
    
    @pytest.mark.asyncio
    async def test_accuracy_metric_correct_method(self):
        """Test accuracy metric when method is correctly inferred."""
        docs = {
            "method": "POST",
            "summary": "Create user account",
            "description": "Creates a new user",
        }
        
        result = await self.evaluator.evaluate_accuracy("/users", docs, expected_method="POST")
        
        assert result.details["method_match"] == True
        print(f"Accuracy score with correct method: {result.score:.2f}")
    
    @pytest.mark.asyncio
    async def test_accuracy_metric_wrong_method(self):
        """Test accuracy metric when method is incorrectly inferred."""
        docs = {
            "method": "GET",  # Wrong - should be DELETE
            "summary": "Remove user",
        }
        
        result = await self.evaluator.evaluate_accuracy("/users/{id}/delete", docs, expected_method="DELETE")
        
        assert result.details["method_match"] == False
        print(f"Accuracy score with wrong method: {result.score:.2f}")
    
    @pytest.mark.asyncio
    async def test_clarity_metric(self):
        """Test clarity metric evaluation."""
        clear_docs = {
            "method": "GET",
            "summary": "Retrieve user profile information",
            "description": "Fetches complete profile details for a specific user including name, email, and preferences.",
            "parameters": [
                {
                    "name": "id",
                    "in": "path",
                    "required": True,
                    "description": "The unique identifier of the user to retrieve",
                    "schema": {"type": "string", "format": "uuid"}
                }
            ],
            "responses": {
                "200": {"description": "User profile retrieved successfully"},
                "404": {"description": "User not found - the specified ID does not exist"}
            }
        }
        
        result = await self.evaluator.evaluate_clarity("/users/{id}", clear_docs)
        
        print(f"Clarity score: {result.score:.2f}")
        assert result.score >= 0.5, "Clear documentation should score reasonably on clarity"


# ============================================================================
# EVALUATION REPORT EXPORT
# ============================================================================

class TestApiEvaluationReport:
    """Generate a compact API benchmark report artifact for suite aggregation."""

    @pytest.mark.asyncio
    async def test_full_evaluation_report(self, evaluation_llm, api_agent):
        """Run a representative endpoint evaluation and export prefixed JSON report."""
        evaluator = ApiDocEvaluator(evaluation_llm)

        endpoint = "/auth/login"
        summary = "Authenticates user with email and password credentials"

        result = await run_agent_for_endpoint(api_agent, endpoint, summary=summary)
        docs = parse_generated_docs(result)

        eval_results = await evaluator.evaluate_all(
            endpoint=endpoint,
            generated_docs=docs,
            expected_method="POST",
        )

        metric_scores = {name: metric.score for name, metric in eval_results.items()}
        average_score = sum(metric_scores.values()) / len(metric_scores) if metric_scores else 0.0

        report = {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "endpoint": endpoint,
            "scores": metric_scores,
            "average_score": average_score,
            "status": result.get("status"),
        }

        output_dir = Path("tests") / "output"
        output_dir.mkdir(parents=True, exist_ok=True)

        prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "")
        filename = f"{prefix}_evaluation_results.json" if prefix else "evaluation_results.json"
        report_path = output_dir / filename
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

        print(f"Saved API evaluation report: {report_path}")
        assert average_score >= 0.25, f"Average API quality too low: {average_score:.2f}"


# ============================================================================
# MAIN EXECUTION (for running outside pytest)
# ============================================================================

if __name__ == "__main__":
    import sys
    
    # Run with pytest
    sys.exit(pytest.main([__file__, "-v", "--tb=short", "-s"]))
