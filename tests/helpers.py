"""
Shared test helper utilities for Ragas evaluation tests.

This module provides common helper functions used across multiple test modules
to avoid code duplication.
"""

import json
from typing import Dict, Any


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


async def run_agent_for_endpoint(api_agent, endpoint: str) -> Dict[str, Any]:
    """Run the API agent for a single endpoint."""
    result = await api_agent.document_endpoint(
        endpoint=endpoint,
        repository="test-repo/api-service",
        output_format="openapi_json"
    )
    return result
