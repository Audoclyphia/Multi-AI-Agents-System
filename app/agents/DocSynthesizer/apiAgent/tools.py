"""
Tools for API Documentation Agent.

Simplified - KG only returns endpoint + summary.
"""

from typing import Any, Optional, Dict, List, Tuple
import asyncio
import copy
import json
import logging
import random
import yaml

from .state import EndpointData, GeneratedDocumentation, OutputFormat
from app.infrastructure.knowledge_graph.provider import KnowledgeGraphProvider
from app.domain.enums.KG_Schema.node import Node, NodeKind

logger = logging.getLogger(__name__)


class YAMLFileTool:
    """Tool for managing API documentation in memory via workflow state."""

    def __init__(self, yaml_file_path: str = "api_documentation.yaml"):
        # Kept for backward compatibility; file-system persistence is intentionally disabled.
        self.yaml_file_path = yaml_file_path

    @staticmethod
    def default_spec() -> Dict[str, Any]:
        return {
            "openapi": "3.0.3",
            "info": {
                "title": "API Documentation",
                "description": "Auto-generated API documentation",
                "version": "1.0.0",
            },
            "paths": {},
        }

    def parse_yaml_document(self, yaml_document: str) -> Dict[str, Any]:
        """Parse external YAML text into a normalized OpenAPI dict."""
        if not yaml_document or not str(yaml_document).strip():
            return copy.deepcopy(self.default_spec())

        try:
            parsed = yaml.safe_load(yaml_document)
            if not isinstance(parsed, dict):
                logger.warning("YAMLFileTool: Parsed YAML is not a dict, using default spec")
                return copy.deepcopy(self.default_spec())
        except Exception as exc:
            logger.warning("YAMLFileTool: Failed to parse YAML document: %s", exc)
            return copy.deepcopy(self.default_spec())

        parsed.setdefault("openapi", "3.0.3")
        parsed.setdefault("info", copy.deepcopy(self.default_spec()["info"]))
        parsed.setdefault("paths", {})
        if not isinstance(parsed.get("paths"), dict):
            parsed["paths"] = {}
        return parsed

    def dump_yaml_document(self, spec: Dict[str, Any]) -> str:
        """Serialize OpenAPI dict into YAML text."""
        normalized = spec if isinstance(spec, dict) else copy.deepcopy(self.default_spec())
        normalized.setdefault("openapi", "3.0.3")
        normalized.setdefault("info", copy.deepcopy(self.default_spec()["info"]))
        normalized.setdefault("paths", {})
        return yaml.dump(normalized, default_flow_style=False, sort_keys=False, allow_unicode=True)

    def delete_endpoint_in_spec(
        self,
        spec: Dict[str, Any],
        endpoint_url: str,
        method: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """Delete endpoint in an in-memory OpenAPI spec."""
        if not isinstance(spec, dict):
            return False, "Invalid OpenAPI spec"

        paths = spec.get("paths", {})
        if endpoint_url not in paths:
            return False, f"Endpoint '{endpoint_url}' not found in YAML document"

        if method:
            method_lower = method.lower()
            if method_lower in paths[endpoint_url]:
                del paths[endpoint_url][method_lower]
                if not paths[endpoint_url]:
                    del paths[endpoint_url]
                return True, f"Deleted {method.upper()} {endpoint_url}"
            return False, f"Method '{method}' not found for endpoint '{endpoint_url}'"

        del paths[endpoint_url]
        return True, f"Deleted all methods for {endpoint_url}"

    def add_endpoint_in_spec(
        self,
        spec: Dict[str, Any],
        endpoint_url: str,
        method: str,
        operation: Dict[str, Any],
    ) -> Tuple[bool, str]:
        """Add/update endpoint in an in-memory OpenAPI spec."""
        if not isinstance(spec, dict):
            return False, "Invalid OpenAPI spec"

        spec.setdefault("paths", {})
        paths = spec["paths"]
        if endpoint_url not in paths:
            paths[endpoint_url] = {}
        paths[endpoint_url][method.lower()] = operation
        return True, f"Added {method.upper()} {endpoint_url}"
    
   


class KnowledgeGraphTool:
    """Query Knowledge Graph for endpoint data using Neo4jKG."""

    def __init__(self, kg_client: KnowledgeGraphProvider, repository_id: Optional[str] = None):
        """
        Args:
            kg_client: Neo4jKG instance with query() method
            repository_id: ID of the user's repository (for validation)
        """
        self.kg_client = kg_client
        self.repository_id = repository_id
        
    def get_endpoints_data(
        self, 
        limit: int = 25,
        changed_node_uris: Optional[List[str]] = None,
        repository_id: Optional[str] = None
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
            logger.info("KnowledgeGraphTool: get_endpoints_data called with limit=%d, changed_node_uris=%s, repository_id=%s",
                        limit, len(changed_node_uris) if changed_node_uris else 0, repository_id)

            # Validate repository_id matches Neo4jKG's internal repo_id
            # Normalize both to handle repo:// prefix differences
            if repository_id and hasattr(self.kg_client, 'repo_id'):
                kg_repo_id = self.kg_client.repo_id
                # Normalize: remove repo:// prefix if present for comparison
                normalized_repo_id = repository_id.replace("repo://", "")
                normalized_kg_repo_id = kg_repo_id.replace("repo://", "")
                if normalized_kg_repo_id != normalized_repo_id:
                    logger.warning(
                        "KnowledgeGraphTool: repository_id mismatch! "
                        "Passed repository_id='%s' but Neo4jKG is configured for repo_id='%s'. "
                        "Query will return endpoints from the wrong repository.",
                        repository_id, kg_repo_id
                    )
                    # Use the passed repository_id to reconfigure KG client if possible
                    if hasattr(self.kg_client, 'set_repo_id'):
                        self.kg_client.set_repo_id(repository_id)
                        logger.info("KnowledgeGraphTool: Updated KG client repo_id to '%s'", repository_id)

            results: List[Node] = self.kg_client.get_all_nodes(NodeKind.ENDPOINT.value, limit=limit)
            logger.info("KnowledgeGraphTool: get_all_nodes returned %d ENDPOINT nodes from KG", len(results))
            endpoint_data = []
            seen_uris = set()
            for result in results:
                seen_uris.add(result.uri)
                http_method = result.metadata.get('http_method', '')
                endpoint_path = result.metadata.get('url', result.name)

                # BUG-1 FIX: Warn when a read-like endpoint name is paired with a
                # mutating HTTP verb — this indicates a KG ingestion error.
                _read_prefixes = ('get_', 'list_', 'fetch_', 'read_', 'show_',
                                  'retrieve_', 'search_', 'find_', 'query_')
                _mutating_methods = {'PATCH', 'POST', 'PUT', 'DELETE'}
                endpoint_lower = endpoint_path.lower()
                method_upper = http_method.upper() if http_method else ''
                if (method_upper in _mutating_methods
                        and any(endpoint_lower.startswith(p) or ('/' + p) in endpoint_lower
                                for p in _read_prefixes)):
                    logger.warning(
                        "KnowledgeGraphTool: possible wrong HTTP method for endpoint '%s': "
                        "method=%s looks incorrect for a read-like endpoint. "
                        "Check KG ingestion for this endpoint.",
                        endpoint_path, method_upper,
                    )

                endpoint_data.append(EndpointData(
                    uri=result.uri,
                    endpoint=endpoint_path,
                    summary=result.summary.purpose if result.summary else "",
                    codeSnippets=result.code_snippet or "",
                    method=http_method
                ))
            
            if changed_node_uris and repository_id:
                logger.info("KnowledgeGraphTool: fetching details for %d changed_node_uris", len(changed_node_uris))
                details = self.kg_client.get_nodes_details(changed_node_uris, repository_id)
                logger.info("KnowledgeGraphTool: get_nodes_details returned %d nodes", len(details))
                for uri, node in details.items():
                    if uri not in seen_uris:
                        kind_str = node.kind.value if hasattr(node.kind, 'value') else str(node.kind)
                        if kind_str == NodeKind.ENDPOINT.value:
                            seen_uris.add(uri)
                            endpoint_data.append(EndpointData(
                                uri=node.uri,
                                endpoint=node.metadata.get('url', node.name),
                                summary=node.summary.purpose if node.summary else "",
                                codeSnippets=node.code_snippet or "",
                                method=node.metadata.get('http_method', '')
                            ))

            logger.info("KnowledgeGraphTool: returning %d total endpoints (from KG: %d, from changed_nodes: %d)",
                        len(endpoint_data), len(results), len(endpoint_data) - len(results))
            return endpoint_data
            
        except Exception as e:
            logger.error("get_endpoints_data error: %s", e)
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
    
    def extract_parameter_types(self, code_snippets: str) -> Dict[str, str]:
        """Extract parameter types from code snippets using regex.
        
        Matches common annotation patterns:
        - @RequestParam, @PathVariable, @RequestBody (Spring/Java)
        - @PathParam, @QueryParam (JAX-RS)
        - function parameters with type hints (Python/TypeScript)
        
        Returns:
            Dict mapping parameter names to their types
        """
        import re
        param_types = {}
        
        if not code_snippets:
            return param_types
        
        # Match Spring/Java annotations: @RequestParam("name") Type name
        patterns = [
            r'@RequestParam\(["\'](\w+)["\']\s+(\w+)\s+(\w+)',  # @RequestParam("name") Type param
            r'@PathVariable\(["\'](\w+)["\']\s+(\w+)\s+(\w+)',  # @PathVariable("id") Type param
            r'@RequestBody\s+(\w+)\s+(\w+)',  # @RequestBody Type body
            r'@PathParam\(["\'](\w+)["\']\s+(\w+)\s+(\w+)',  # @PathParam("id") Type param
            r'@QueryParam\(["\'](\w+)["\']\s+(\w+)\s+(\w+)',  # @QueryParam("name") Type param
        ]
        
        for pattern in patterns:
            matches = re.findall(pattern, code_snippets, re.IGNORECASE)
            for match in matches:
                if len(match) == 3:
                    param_name = match[0]
                    param_type = match[1]
                    param_types[param_name] = param_type
                elif len(match) == 2:
                    param_type = match[0]
                    param_name = match[1]
                    param_types[param_name] = param_type
        
        # Match Python type hints
        python_pattern = r'(\w+):\s*(\w+)'
        python_matches = re.findall(python_pattern, code_snippets, re.IGNORECASE)
        for param_name, param_type in python_matches:
            param_types[param_name] = param_type
        
        return param_types
    
    async def generate(
        self,
        endpoint: str,
        summary: str,
        code_snippets: str = "",
        method: str = "",
        context_nodes: List[Dict[str, Any]] = None,
        memory_context: str = "",
        qa_feedback: Optional[str] = None,
        cross_repo_topology: Optional[Dict] = None,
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
            qa_feedback: Optional QA feedback to address in the generation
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
            qa_feedback=qa_feedback,
            cross_repo_topology=cross_repo_topology,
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
        
        content = content.strip()
        
        # Handle empty or malformed JSON responses from LLM
        if not content:
            logger.error("DocumentationGeneratorTool: LLM returned empty response")
            raise ValueError("LLM returned empty response - cannot parse JSON")
        
        try:
            docs_dict = json.loads(content)
        except json.JSONDecodeError as e:
            logger.error(
                "DocumentationGeneratorTool: Failed to parse JSON from LLM response: %s. "
                "Content preview: %s",
                str(e),
                content[:500] if len(content) > 500 else content
            )
            raise ValueError(f"LLM returned malformed JSON: {str(e)}") from e
        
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
    repository_id: Optional[str] = None,
) -> Dict[str, Any]:
    """Create tool instances for the API agent."""
    return {
        "kg_tool": KnowledgeGraphTool(kg_client, repository_id=repository_id),
        "doc_generator": DocumentationGeneratorTool(llm),
        "formatter": OutputFormatterTool(),
        "yaml_tool": YAMLFileTool(yaml_file_path),
    }
