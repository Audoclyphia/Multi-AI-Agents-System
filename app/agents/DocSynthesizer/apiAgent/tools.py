"""
Tools for API Documentation Agent.

Simplified - KG only returns endpoint + summary.
"""

from typing import Any, Optional, Dict, List
import json
import yaml

from .state import EndpointData, GeneratedDocumentation, OutputFormat
from app.infrastructure.knowledge_graph.provider import KnowledgeGraphProvider
from app.domain.enums.KG_Schema.node import Node, NodeKind


class KnowledgeGraphTool:
    """Query Knowledge Graph for endpoint data using Neo4jKG."""
    
    def __init__(self, kg_client: KnowledgeGraphProvider):
        """
        Args:
            kg_client: Neo4jKG instance with query() method
            repository_id: ID of the user's repository
        """
        self.kg_client = kg_client
        
    def get_endpoints_data(
        self, 
        limit: int = 5
    ) -> List[EndpointData]:
        """
        Query KG for endpoint info.
        
        Returns:
        - endpoint path
        - implementation summary (from summary_purpose)
        - code snippets (from code_snippet property)
        """
        
        # Query KGNode - matches Neo4jKG schema
        # Nodes have: uri, name, kind, file_path, code_snippet, summary_purpose, etc.
        
        try:
            results: List[Node] = self.kg_client.get_all_nodes(NodeKind.ENDPOINT.value,limit=limit)
            endpoint_data = []
            for result in results:
                endpoint_data.append(EndpointData(
                    endpoint=result.name,
                    summary=result.summary.purpose if result.summary else "",
                    codeSnippets=result.code_snippet or ""
                ))
                
            return endpoint_data
            
        except Exception:
            return []


class OutputFormatterTool:
    """Format generated documentation to target format."""
    
    def format_output(
        self,
        endpoint: str,
        documentation: GeneratedDocumentation,
        output_format: OutputFormat,
    ) -> str:
        """Format documentation to OpenAPI JSON, YAML, or Markdown."""
        
        if output_format == OutputFormat.OPENAPI_JSON:
            return self._format_openapi_json(endpoint, documentation)
        elif output_format == OutputFormat.OPENAPI_YAML:
            return self._format_openapi_yaml(endpoint, documentation)
        elif output_format == OutputFormat.MARKDOWN:
            return self._format_markdown(endpoint, documentation)
        else:
            return self._format_openapi_json(endpoint, documentation)
    
    def _format_openapi_json(
        self, 
        endpoint: str, 
        docs: GeneratedDocumentation
    ) -> str:
        """Format as OpenAPI 3.0 JSON."""
        method = docs.get("method", "get").lower()
        
        operation = {
            "summary": docs.get("summary", ""),
            "description": docs.get("description", ""),
            "operationId": docs.get("operation_id", ""),
            "tags": docs.get("tags", []),
            "responses": docs.get("responses", {"200": {"description": "Success"}}),
        }
        
        if docs.get("parameters"):
            operation["parameters"] = docs["parameters"]
        
        if docs.get("request_body"):
            operation["requestBody"] = docs["request_body"]
        
        if docs.get("examples"):
            operation["x-examples"] = docs["examples"]
        
        openapi_spec = {
            "openapi": "3.0.3",
            "paths": {
                endpoint: {
                    method: operation
                }
            }
        }
        
        return json.dumps(openapi_spec, indent=2)
    
    def _format_openapi_yaml(
        self, 
        endpoint: str, 
        docs: GeneratedDocumentation
    ) -> str:
        """Format as OpenAPI 3.0 YAML."""
        json_str = self._format_openapi_json(endpoint, docs)
        spec = json.loads(json_str)
        return yaml.dump(spec, default_flow_style=False, sort_keys=False)
    
    def _format_markdown(
        self, 
        endpoint: str, 
        docs: GeneratedDocumentation
    ) -> str:
        """Format as Markdown documentation."""
        method = docs.get("method", "GET").upper()
        lines = [
            f"## {method} {endpoint}",
            "",
            f"**{docs.get('summary', '')}**",
            "",
            docs.get("description", ""),
            "",
        ]
        
        # Parameters
        params = docs.get("parameters", [])
        if params:
            lines.append("### Parameters")
            lines.append("")
            lines.append("| Name | In | Type | Required | Description |")
            lines.append("|------|-----|------|----------|-------------|")
            for p in params:
                name = p.get("name", "")
                location = p.get("in", "query")
                ptype = p.get("schema", {}).get("type", "string")
                required = "Yes" if p.get("required") else "No"
                desc = p.get("description", "")
                lines.append(f"| {name} | {location} | {ptype} | {required} | {desc} |")
            lines.append("")
        
        # Request Body
        body = docs.get("request_body")
        if body:
            lines.append("### Request Body")
            lines.append("")
            lines.append("```json")
            lines.append(json.dumps(body, indent=2))
            lines.append("```")
            lines.append("")
        
        # Responses
        responses = docs.get("responses", {})
        if responses:
            lines.append("### Responses")
            lines.append("")
            for code, resp in responses.items():
                desc = resp.get("description", "") if isinstance(resp, dict) else resp
                lines.append(f"- **{code}**: {desc}")
            lines.append("")
        
        return "\n".join(lines)


class DocumentationGeneratorTool:
    """Generate OpenAPI documentation from endpoint + summary using LLM."""
    
    def __init__(self, llm: Optional[Any] = None):
        self.llm = llm
    
    async def generate(
        self,
        endpoint: str,
        summary: str,
        code_snippets: str = "",
    ) -> GeneratedDocumentation:
        """
        Generate complete OpenAPI documentation from endpoint + summary + code snippets.
        
        LLM infers: method, parameters, request_body, responses, examples.
        
        Args:
            endpoint: The endpoint path (e.g., "/auth/login")
            summary: Implementation summary from KG
            code_snippets: Optional code snippets from KG for better inference
            
        Returns:
            GeneratedDocumentation with all fields inferred by LLM
        """
        from .prompts import SYSTEM_PROMPT, build_endpoint_prompt
        
        if self.llm is None:
            # Mock response for testing
            return GeneratedDocumentation(
                method="GET",
                summary=summary or f"Endpoint {endpoint}",
                description=f"Auto-generated documentation for {endpoint}",
                operation_id="mockOperation",
                tags=["API"],
                parameters=[],
                request_body=None,
                responses={"200": {"description": "Success"}},
                examples=None,
            )
        
        prompt = build_endpoint_prompt(endpoint, summary, code_snippets)
        
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        
        response = await self.llm.ainvoke(messages)
        content = response.content
        
        # Parse JSON response (handle markdown code blocks)
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0]
        elif "```" in content:
            content = content.split("```")[1].split("```")[0]
        
        docs_dict = json.loads(content.strip())
        
        # Extract operation from OpenAPI paths structure
        # LLM returns full OpenAPI spec: {"openapi": "3.0.3", "paths": {"/endpoint": {"post": {...}}}}
        paths = docs_dict.get("paths", {})
        
        method = "GET"
        operation = {}
        
        # Find the first path and method
        for path_key, path_obj in paths.items():
            if isinstance(path_obj, dict):
                for http_method in ["get", "post", "put", "delete", "patch"]:
                    if http_method in path_obj:
                        method = http_method.upper()
                        operation = path_obj[http_method]
                        break
            if operation:
                break
        
        return GeneratedDocumentation(
            method=method,
            summary=operation.get("summary", ""),
            description=operation.get("description", ""),
            operation_id=operation.get("operationId", ""),
            tags=operation.get("tags", []),
            parameters=operation.get("parameters", []),
            request_body=operation.get("requestBody"),
            responses=operation.get("responses", {}),
            examples=None,
        )


def create_api_agent_tools(
    kg_client: Optional[Any] = None,
    llm: Optional[Any] = None,
) -> Dict[str, Any]:
    """Create tool instances for the API agent."""
    return {
        "kg_tool": KnowledgeGraphTool(kg_client),
        "doc_generator": DocumentationGeneratorTool(llm),
        "formatter": OutputFormatterTool(),
    }
