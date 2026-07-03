"""
LLM health check utilities for evaluation lanes.

Provides health check functions for:
- Ragas LLM availability and responsiveness
- Evaluation LLM availability and responsiveness
- NLI model availability
- Context loading capability
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class HealthCheckResult:
    """Result of a health check."""
    check_name: str
    is_healthy: bool
    details: str
    latency_ms: float | None = None
    error: str | None = None


async def check_ragas_llm_health(ragas_llm: Any) -> HealthCheckResult:
    """Check if Ragas LLM is available and responsive."""
    import time
    from ragas.dataset_schema import SingleTurnSample
    from ragas.metrics.collections import Faithfulness
    
    start = time.time()
    
    try:
        # Validate LLM is not None
        if ragas_llm is None:
            return HealthCheckResult(
                check_name="ragas_llm",
                is_healthy=False,
                details="Ragas LLM is None",
                latency_ms=None,
                error="Ragas LLM is None"
            )
        
        # Test with a simple faithfulness evaluation
        test_sample = SingleTurnSample(
            user_input="Test query",
            response="Test response",
            retrieved_contexts=["Test context"]
        )
        
        scorer = Faithfulness(llm=ragas_llm)
        score = await scorer.single_turn_ascore(test_sample)
        
        latency_ms = (time.time() - start) * 1000
        
        if score is not None and isinstance(score, (int, float)):
            return HealthCheckResult(
                check_name="ragas_llm",
                is_healthy=True,
                details=f"Ragas LLM responsive (test score: {score:.4f})",
                latency_ms=latency_ms
            )
        else:
            return HealthCheckResult(
                check_name="ragas_llm",
                is_healthy=False,
                details="Ragas LLM returned invalid score",
                latency_ms=latency_ms,
                error=f"Invalid score type: {type(score)}"
            )
    
    except Exception as exc:
        latency_ms = (time.time() - start) * 1000
        return HealthCheckResult(
            check_name="ragas_llm",
            is_healthy=False,
            details=f"Ragas LLM health check failed",
            latency_ms=latency_ms,
            error=str(exc)
        )


async def check_evaluation_llm_health(evaluation_llm: Any) -> HealthCheckResult:
    """Check if evaluation LLM is available and responsive."""
    import time
    from langchain_core.messages import HumanMessage
    
    start = time.time()
    
    try:
        # Validate LLM is not None
        if evaluation_llm is None:
            return HealthCheckResult(
                check_name="evaluation_llm",
                is_healthy=False,
                details="Evaluation LLM is None",
                latency_ms=None,
                error="Evaluation LLM is None"
            )
        
        # Get the underlying langchain LLM if wrapped
        llm = getattr(evaluation_llm, "langchain_llm", evaluation_llm)
        
        # Test with a simple invocation
        response = await llm.ainvoke([HumanMessage(content="Respond with 'OK'")])
        response_text = getattr(response, "content", "")
        
        latency_ms = (time.time() - start) * 1000
        
        if response_text and "OK" in response_text:
            return HealthCheckResult(
                check_name="evaluation_llm",
                is_healthy=True,
                details=f"Evaluation LLM responsive (response: {response_text[:50]})",
                latency_ms=latency_ms
            )
        else:
            return HealthCheckResult(
                check_name="evaluation_llm",
                is_healthy=False,
                details="Evaluation LLM returned unexpected response",
                latency_ms=latency_ms,
                error=f"Unexpected response: {response_text[:100]}"
            )
    
    except Exception as exc:
        latency_ms = (time.time() - start) * 1000
        return HealthCheckResult(
            check_name="evaluation_llm",
            is_healthy=False,
            details="Evaluation LLM health check failed",
            latency_ms=latency_ms,
            error=str(exc)
        )


def check_nli_model_health() -> HealthCheckResult:
    """Check if NLI model is available and working."""
    import time
    
    start = time.time()
    
    try:
        from app.agents.QAVerifier.strategies._nli import get_nli_model
        
        model = get_nli_model()
        
        if model is None:
            return HealthCheckResult(
                check_name="nli_model",
                is_healthy=False,
                details="NLI model is None after loading",
                latency_ms=None,
                error="NLI model is None"
            )
        
        # Test with a simple prediction
        test_pairs = [("The sky is blue.", "The sky is green.")]
        result = model.predict(test_pairs)
        
        latency_ms = (time.time() - start) * 1000
        
        if result is not None and len(result) > 0:
            return HealthCheckResult(
                check_name="nli_model",
                is_healthy=True,
                details=f"NLI model responsive (prediction shape: {len(result)})",
                latency_ms=latency_ms
            )
        else:
            return HealthCheckResult(
                check_name="nli_model",
                is_healthy=False,
                details="NLI model predict() returned invalid result",
                latency_ms=latency_ms,
                error="Invalid prediction result"
            )
    
    except Exception as exc:
        latency_ms = (time.time() - start) * 1000
        return HealthCheckResult(
            check_name="nli_model",
            is_healthy=False,
            details="NLI model health check failed",
            latency_ms=latency_ms,
            error=str(exc)
        )


def check_context_loading_health(repo_name: str) -> HealthCheckResult:
    """Check if context can be loaded for a repo."""
    import time
    
    start = time.time()
    
    try:
        from evals.lanes.context_loader import load_repo_context
        
        context = load_repo_context(repo_name)
        
        latency_ms = (time.time() - start) * 1000
        
        if context and context.strip() and context != "(no source context available)":
            return HealthCheckResult(
                check_name="context_loading",
                is_healthy=True,
                details=f"Context loaded successfully (length: {len(context)} chars)",
                latency_ms=latency_ms
            )
        else:
            return HealthCheckResult(
                check_name="context_loading",
                is_healthy=False,
                details="Context loading returned empty or placeholder",
                latency_ms=latency_ms,
                error="Empty context loaded"
            )
    
    except Exception as exc:
        latency_ms = (time.time() - start) * 1000
        return HealthCheckResult(
            check_name="context_loading",
            is_healthy=False,
            details="Context loading failed",
            latency_ms=latency_ms,
            error=str(exc)
        )


async def run_all_health_checks(
    ragas_llm: Any,
    evaluation_llm: Any,
    repo_name: str | None = None
) -> dict[str, HealthCheckResult]:
    """Run all health checks and return results."""
    results = {}
    
    # Run async checks
    results["ragas_llm"] = await check_ragas_llm_health(ragas_llm)
    results["evaluation_llm"] = await check_evaluation_llm_health(evaluation_llm)
    
    # Run sync checks
    results["nli_model"] = check_nli_model_health()
    
    if repo_name:
        results["context_loading"] = check_context_loading_health(repo_name)
    
    return results


def log_health_check_results(results: dict[str, HealthCheckResult]):
    """Log health check results."""
    logger.info("=" * 60)
    logger.info("EVALUATION SYSTEM HEALTH CHECK RESULTS")
    logger.info("=" * 60)
    
    all_healthy = True
    for check_name, result in results.items():
        status = "✓ HEALTHY" if result.is_healthy else "✗ UNHEALTHY"
        latency_str = f" ({result.latency_ms:.0f}ms)" if result.latency_ms else ""
        logger.info(f"{check_name:20s}: {status:15s}{latency_str} - {result.details}")
        if not result.is_healthy:
            all_healthy = False
            if result.error:
                logger.error(f"  Error: {result.error}")
    
    logger.info("=" * 60)
    if all_healthy:
        logger.info("All health checks passed ✓")
    else:
        logger.warning("Some health checks failed ✗")
    logger.info("=" * 60)
    
    return all_healthy
