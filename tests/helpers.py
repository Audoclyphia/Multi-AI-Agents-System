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


async def run_agent_for_endpoint(api_agent, endpoint: str, summary: str = None) -> Dict[str, Any]:
    """Run the API agent for a single endpoint."""
    from app.agents.DocSynthesizer.apiAgent.state import EndpointOperation, OperationType
    
    # Create mock operations so the agent has some code context to document!
    method = "POST" if "login" in endpoint or "order" in endpoint else "GET"
    if "delete" in endpoint or "DELETE" in str(summary or "").upper(): method = "DELETE"
    
    mock_code = f"""
    @app.route('{endpoint}', methods=['{method}'])
    def handle_api_request():
        \"\"\"{summary}\"\"\"
        try:
    """
    if method == "POST":
        mock_code += """            data = request.get_json()
            return jsonify({"status": "success", "id": 123}), 201"""
    elif method == "GET":
        mock_code += """            # fetch records
            return jsonify({"data": {"id": 1, "name": "example", "active": True}}), 200"""
    elif method == "DELETE":
        mock_code += """            # remove specific record
            return jsonify({"status": "deleted"}), 204"""
            
    mock_code += """
        except Exception as e:
            return jsonify({"error": "Internal server error"}), 500
    """
    
    op: EndpointOperation = {
        "operation": "add",
        "endpoint": endpoint,
        "method": method,
        "summary": summary,
        "code_snippets": mock_code
    }
    
    result = await api_agent.document_endpoint(
        endpoint=endpoint,
        repository="test-repo/api-service",
        output_format="openapi_json",
        endpoint_operations=[op]
    )
    return result
