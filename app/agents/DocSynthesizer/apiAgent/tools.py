"""
Tools for API Documentation Agent.

Simplified - KG only returns endpoint + summary.
"""

from typing import Any, Optional, Dict, List, Tuple
import asyncio
import json
import logging
import random
import yaml
import os

from .state import EndpointData, GeneratedDocumentation, OutputFormat
from app.infrastructure.knowledge_graph.provider import KnowledgeGraphProvider
from app.domain.enums.KG_Schema.node import Node, NodeKind

logger = logging.getLogger(__name__)


class YAMLFileTool:
    """Tool for managing API documentation in YAML files.
    
    Supports three operations:
    - ADD: Add a new endpoint to the YAML file
    - DELETE: Remove an endpoint from the YAML file
    - MODIFY: Delete old endpoint and add new one (handled via delete + add)
    """
    
    def __init__(self, yaml_file_path: str = "api_documentation.yaml"):
        self.yaml_file_path = yaml_file_path
    
    def read_yaml(self) -> Dict[str, Any]:
        """Read and parse the existing YAML file."""
        if not os.path.exists(self.yaml_file_path):
            return {
                "openapi": "3.0.3",
                "info": {
                    "title": "API Documentation",
                    "description": "Auto-generated API documentation",
                    "version": "1.0.0"
                },
                "paths": {}
            }
        
        try:
            with open(self.yaml_file_path, "r", encoding="utf-8") as f:
                content = yaml.safe_load(f)
                return content if content else {"openapi": "3.0.3", "paths": {}}
        except Exception:
            return {"openapi": "3.0.3", "paths": {}}
    
    def write_yaml(self, spec: Dict[str, Any]) -> bool:
        """Write the OpenAPI spec to the YAML file."""
        try:
            with open(self.yaml_file_path, "w", encoding="utf-8") as f:
                yaml.dump(spec, f, default_flow_style=False, sort_keys=False, allow_unicode=True)
            return True
        except Exception:
            return False
    
    def delete_endpoint(self, endpoint_url: str, method: Optional[str] = None) -> Tuple[bool, str]:
        """
        Delete an endpoint from the YAML file.
        
        Args:
            endpoint_url: The endpoint path (e.g., "/auth/login")
            method: Optional HTTP method. If None, removes the entire path.
        
        Returns:
            Tuple of (success, message)
        """
        spec = self.read_yaml()
        paths = spec.get("paths", {})
        
        if endpoint_url not in paths:
            return False, f"Endpoint '{endpoint_url}' not found in YAML file"
        
        if method:
            method_lower = method.lower()
            if method_lower in paths[endpoint_url]:
                del paths[endpoint_url][method_lower]
                # If no methods left, remove the entire path
                if not paths[endpoint_url]:
                    del paths[endpoint_url]
                message = f"Deleted {method.upper()} {endpoint_url}"
            else:
                return False, f"Method '{method}' not found for endpoint '{endpoint_url}'"
        else:
            # Delete entire path with all methods
            del paths[endpoint_url]
            message = f"Deleted all methods for {endpoint_url}"
        
        spec["paths"] = paths
        success = self.write_yaml(spec)
        return success, message if success else "Failed to write YAML file"
    
    def add_endpoint(self, endpoint_url: str, method: str, operation: Dict[str, Any]) -> Tuple[bool, str]:
        """
        Add or update an endpoint in the YAML file.
        
        Args:
            endpoint_url: The endpoint path (e.g., "/auth/login")
            method: HTTP method (GET, POST, etc.)
            operation: OpenAPI operation object with summary, description, etc.
        
        Returns:
            Tuple of (success, message)
        """
        spec = self.read_yaml()
        paths = spec.get("paths", {})
        
        method_lower = method.lower()
        
        if endpoint_url not in paths:
            paths[endpoint_url] = {}
        
        paths[endpoint_url][method_lower] = operation
        
        spec["paths"] = paths
        success = self.write_yaml(spec)
        message = f"Added {method.upper()} {endpoint_url}" if success else "Failed to write YAML file"
        return success, message
    
    def modify_endpoint(
        self, 
        old_endpoint_url: str, 
        new_endpoint_url: str,
        method: str,
        operation: Dict[str, Any],
        old_method: Optional[str] = None
    ) -> Tuple[bool, str]:
        """
        Modify an endpoint: delete old and add new.
        
        Args:
            old_endpoint_url: The old endpoint path to delete
            new_endpoint_url: The new endpoint path to add
            method: HTTP method for the new endpoint
            operation: OpenAPI operation object for the new endpoint
            old_method: HTTP method of old endpoint (if different from new)
        
        Returns:
            Tuple of (success, message)
        """
        # Delete the old endpoint
        delete_method = old_method if old_method else method
        delete_success, delete_msg = self.delete_endpoint(old_endpoint_url, delete_method)
        
        # Even if delete fails (endpoint might not exist), proceed with add
        # Add the new endpoint
        add_success, add_msg = self.add_endpoint(new_endpoint_url, method, operation)
        
        if add_success:
            if delete_success:
                return True, f"Modified: {delete_msg} -> {add_msg}"
            else:
                return True, f"Added {method.upper()} {new_endpoint_url} (old endpoint not found)"
        else:
            return False, f"Failed to add new endpoint: {add_msg}"
    
    def endpoint_exists(self, endpoint_url: str, method: Optional[str] = None) -> bool:
        """Check if an endpoint exists in the YAML file."""
        spec = self.read_yaml()
        paths = spec.get("paths", {})
        
        if endpoint_url not in paths:
            return False
        
        if method:
            return method.lower() in paths[endpoint_url]
        
        return True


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
        limit: int = 25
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
                    uri=result.uri,
                    endpoint=result.metadata.get('url', result.name),
                    summary=result.summary.purpose if result.summary else "",
                    codeSnippets=result.code_snippet or "",
                    method=result.metadata.get('http_method', '')  
                ))
                
            return endpoint_data
            
        except Exception:
            return []

    def get_kg(self) -> KnowledgeGraphProvider:
        """Return the KG client instance."""
        return self.kg_client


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
        method: str = "",
        context_nodes: List[Dict[str, Any]] = None,
        memory_context: str = "",
    ) -> GeneratedDocumentation:
        """
        Generate complete OpenAPI documentation from endpoint + summary + code snippets.
        
        LLM infers: method, parameters, request_body, responses, examples.
        
        Args:
            endpoint: The endpoint path (e.g., "/auth/login")
            summary: Implementation summary from KG
            code_snippets: Optional code snippets from KG for better inference
            method: HTTP method (GET, POST, PUT, DELETE, PATCH)
            context_nodes: Related nodes from KG (siblings/neighbors) for additional context
            memory_context: Optional memory context with prior good/failure patterns
        Returns:
            GeneratedDocumentation with all fields inferred by LLM
        """
        from .prompts import SYSTEM_PROMPT, build_endpoint_prompt
        
        if context_nodes is None:
            context_nodes = []
        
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
        
        prompt = build_endpoint_prompt(
            endpoint,
            summary,
            code_snippets,
            method,
            context_nodes,
            memory_context=memory_context,
        )
        
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        
        max_attempts = 3
        for attempt in range(1, max_attempts + 1):
            try:
                response = await self.llm.ainvoke(messages)
                break
            except (ConnectionError, TimeoutError, asyncio.TimeoutError) as exc:
                if attempt == max_attempts:
                    raise
                retry_delay = min(8.0, 2 ** attempt) + random.uniform(0.0, 0.25)
                logger.warning(
                    "Transient LLM ainvoke error on attempt %s/%s (%s: %s). Retrying in %.2fs.",
                    attempt,
                    max_attempts,
                    type(exc).__name__,
                    str(exc),
                    retry_delay,
                )
                await asyncio.sleep(retry_delay)
            except Exception:
                logger.exception("Non-retryable LLM ainvoke failure.")
                raise
        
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
    yaml_file_path: str = "api_documentation.yaml",
) -> Dict[str, Any]:
    """Create tool instances for the API agent."""
    return {
        "kg_tool": KnowledgeGraphTool(kg_client),
        "doc_generator": DocumentationGeneratorTool(llm),
        "formatter": OutputFormatterTool(),
        "yaml_tool": YAMLFileTool(yaml_file_path),
    }
