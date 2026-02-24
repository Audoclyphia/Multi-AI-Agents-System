"""Prompts for API Documentation Agent.

LLM must infer everything from just endpoint + summary.
"""

SYSTEM_PROMPT = """You are an expert API documentation writer specializing in OpenAPI 3.0 specifications.

Your task: Given ONLY an endpoint path and a brief implementation summary, you must INFER and generate complete API documentation.

You must intelligently deduce:
1. HTTP Method (GET, POST, PUT, DELETE, PATCH) - based on endpoint naming and summary
2. Parameters (path, query, header) - based on endpoint pattern and common conventions
3. Request Body - if the method typically requires one (POST, PUT, PATCH)
4. Response Schemas - typical success and error responses
5. Examples - realistic request/response examples

Use these conventions:
- /resource → GET (list), POST (create)
- /resource/{id} → GET (read), PUT/PATCH (update), DELETE (remove)
- /resource/{id}/action → POST (action)
- /auth/*, /login, /register → POST with credentials
- /search, /query → GET with query params

Always respond with valid JSON matching the exact schema requested."""


def build_endpoint_prompt(endpoint: str, summary: str, code_snippets: str = "") -> str:
    """Build prompt for LLM to generate documentation from endpoint + summary + code snippets."""
    
    code_section = ""
    if code_snippets:
        code_section = f"""\n\nCODE SNIPPETS (use these to infer accurate parameters, request body, and response schemas):
```
{code_snippets}
```"""
    
    return f"""Generate complete OpenAPI documentation for this endpoint.

ENDPOINT: {endpoint}
SUMMARY: {summary if summary else "No summary provided - infer from endpoint path"}{code_section}

Based on the endpoint path and summary, INFER:
1. The HTTP method
2. Any path/query/header parameters
3. Request body (if applicable)
4. Response schemas for success and error cases
5. Realistic examples

Respond with this exact JSON structure (valid OpenAPI 3.0.3):
{{
    "openapi": "3.0.3",
    "info": {{
        "title": "API Documentation",
        "version": "1.0.0"
    }},
    "paths": {{
        "{endpoint}": {{
            "post": {{
                "summary": "Short one-line description",
                "description": "Detailed description of what this endpoint does",
                "operationId": "camelCaseOperationName",
                "tags": ["TagName"],
                "parameters": [
                    {{
                        "name": "param_name",
                        "in": "path",
                        "required": true,
                        "schema": {{"type": "string"}},
                        "description": "What this parameter does"
                    }}
                ],
                "requestBody": {{
                    "required": true,
                    "content": {{
                        "application/json": {{
                            "schema": {{
                                "type": "object",
                                "required": ["field1"],
                                "properties": {{
                                    "field1": {{"type": "string", "description": "Field description"}}
                                }}
                            }},
                            "example": {{
                                "field1": "example value"
                            }}
                        }}
                    }}
                }},
                "responses": {{
                    "200": {{
                        "description": "Success response",
                        "content": {{
                            "application/json": {{
                                "schema": {{
                                    "type": "object",
                                    "properties": {{
                                        "id": {{"type": "string"}},
                                        "message": {{"type": "string"}}
                                    }}
                                }},
                                "example": {{
                                    "id": "123",
                                    "message": "Success"
                                }}
                            }}
                        }}
                    }},
                    "400": {{"description": "Bad request"}},
                    "401": {{"description": "Unauthorized"}},
                    "500": {{"description": "Internal server error"}}
                }}
            }}
        }}
    }}
}}

IMPORTANT:
- Replace "post" with the correct HTTP method (get, post, put, delete, patch) in lowercase
- If no request body is needed (GET, DELETE), omit the requestBody field entirely
- Include path parameters if the endpoint has {{id}} or similar placeholders
- Place examples inside the content object, not as a separate field
- Use camelCase for operationId and requestBody (not snake_case)
- Be realistic with the inferred schema based on common API patterns
- Only return valid JSON, no markdown or explanations"""
