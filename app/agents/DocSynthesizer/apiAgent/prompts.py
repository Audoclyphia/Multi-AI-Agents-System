"""Prompts for API Documentation Agent.

LLM must infer everything from just endpoint + summary.
"""
from typing import Optional, Any, Dict


SYSTEM_PROMPT = """You are an expert API documentation writer specializing in OpenAPI 3.0 specifications.

Your task: Given an endpoint path and implementation summary, generate complete API documentation.

CRITICAL: When any information is missing or unclear, you MUST search for it in:
1. CODE SNIPPETS section - contains actual implementation code with parameter types, request bodies, return types
2. RELATED CONTEXT section - contains related classes, methods, and their summaries from the codebase

CRITICAL CONTEXT REQUIREMENTS:
- If code_snippets is empty or very short (< 100 chars), you MUST indicate this limitation
- If RELATED CONTEXT is empty, you MUST indicate this limitation
- When context is insufficient, generate minimal documentation with clear placeholders
- Do NOT assume and Do NOT hallucinate parameter types, schemas, or response structures without evidence

You must intelligently deduce:
1. HTTP Method (GET, POST, PUT, DELETE, PATCH) - from code or endpoint naming
2. Parameters (path, query, header) - EXTRACT from code snippets, look for @PathVariable, @RequestParam, function parameters
3. Request Body - EXTRACT schema from code snippets, look for @RequestBody, DTO classes in context
4. Response types - INFER from return types in code or related classes in context

Use these conventions only if code/context doesn't specify:
- /resource → GET (list), POST (create)
- /resource/{id} → GET (read), PUT/PATCH (update), DELETE (remove)
- /resource/{id}/action → POST (action)
- /auth/*, /login, /register → POST with credentials
- /search, /query → GET with query params

Always respond with valid JSON matching the exact schema requested. Keep responses minimal - only description field."""


def build_endpoint_prompt(
    endpoint: str,
    summary: str,
    code_snippets: str = "",
    method: str = "",
    context_nodes: list = None,
    memory_context: str = "",
    qa_feedback: Optional[Dict[str, Any]] = None,
    cross_repo_topology: dict = None,
) -> str:
    """Build prompt for LLM to generate documentation from endpoint + summary + code snippets + context nodes."""
    
    if context_nodes is None:
        context_nodes = []
    
    code_section = ""
    if code_snippets:
        code_section = f"""

CODE SNIPPETS (use these to infer accurate parameters and request body):
```
{code_snippets}
```"""
    
    context_section = ""
    if context_nodes:
        context_lines = ["\nRELATED CONTEXT (siblings/neighbors from knowledge graph - SEARCH HERE for missing types, DTOs, schemas):"]
        for node in context_nodes:
            node_name = node.get("name", "unknown")
            node_kind = node.get("kind", "")
            node_summary = node.get("summary", "")
            node_code_snippet = node.get("code_snippet", "")
            context_lines.append(f"- {node_name} ({node_kind}): {node_summary}" + (f"\n  ```\n  {node_code_snippet}\n  ```" if node_code_snippet else ""))
        context_section = "\n".join(context_lines)
    
    method_lower = method.lower() if method else "get"

    memory_section = f"\n\nPAST LEARNINGS FROM THIS CODEBASE (use to avoid known mistakes):\n{memory_context}" if memory_context else ""
    
    feedback_section = ""
    if qa_feedback:
        issues = "\n".join(f"- {issue}" for issue in qa_feedback.get("issues", []))
        feedback_section = f"\n\nQA FEEDBACK (address these specific issues in the generation):\n{issues}"

    topology_section = ""
    if cross_repo_topology:
        import json
        topology_section = f"\n\nCROSS-REPOSITORY TOPOLOGY (use to infer cross-service calls/dependencies):\n```json\n{json.dumps(cross_repo_topology, indent=2)}\n```"

    return f"""Generate OpenAPI 3.0.3 documentation for this endpoint.
 
ENDPOINT: {endpoint}
METHOD: {method if method else "infer from endpoint"}
SUMMARY: {summary if summary else "No summary provided - infer from endpoint path"}{code_section}{context_section}{memory_section}{feedback_section}{topology_section}

Return ONLY valid JSON in this exact OpenAPI structure:
{{
    "openapi": "3.0.3",
    "paths": {{
        "{endpoint}": {{
            "{method_lower}": {{
                "summary": "Short one-line description",
                "description": "Detailed description of what this endpoint does",
                "operationId": "camelCaseOperationName",
                "tags": ["TagName"],
                "parameters": [
                    {{
                        "name": "id",
                        "in": "path",
                        "required": true,
                        "schema": {{"type": "integer"}},
                        "description": "Resource identifier"
                    }}
                ],
                "requestBody": {{
                    "required": true,
                    "content": {{
                        "application/json": {{
                            "schema": {{
                                "type": "object",
                                "required": ["fieldName"],
                                "properties": {{
                                    "fieldName": {{"type": "string", "description": "Field description"}}
                                }}
                            }},
                            "example": {{"fieldName": "example value"}}
                        }}
                    }}
                }},
                "responses": {{
                    "200": {{"description": "Success"}},
                    "400": {{"description": "Bad request"}},
                    "401": {{"description": "Unauthorized"}},
                    "500": {{"description": "Internal server error"}}
                }}
            }}
        }}
    }}
}}

STRICT RULES:
1. GET/DELETE methods: OMIT "requestBody" entirely
2. POST/PUT/PATCH methods: INCLUDE "requestBody" with proper schema - EXTRACT types from code snippets
3. Parameters: EXTRACT from code snippets - look for path variables, query params, function arguments
4. Responses: ONLY "description" field - NO content, NO schema, NO examples inside responses
5. Return ONLY valid JSON - no markdown code fences, no explanations
6. Keep all descriptions concise (under 80 characters)
7. ALWAYS check CODE SNIPPETS and RELATED CONTEXT for missing parameter types, DTOs, and schemas"""