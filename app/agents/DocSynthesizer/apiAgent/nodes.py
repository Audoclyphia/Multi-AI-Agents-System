"""Node functions for API Documentation Agent workflow.

3-step workflow:
1. QUERY KG - Get endpoint + summary
2. LLM PROCESSING - Infer and generate full documentation
3. FORMAT OUTPUT - Convert to target format
"""

from typing import Dict, Any, Optional
import json
import time

from langchain_core.runnables import RunnableConfig

from .state import (
    ApiAgentState,
    EndpointData,
    GeneratedDocumentation,
    AgentOutput,
    OutputFormat,
)
from .tools import KnowledgeGraphTool, OutputFormatterTool, DocumentationGeneratorTool


# ============================================================================
# STEP 1: QUERY KNOWLEDGE GRAPH
# ============================================================================

async def query_knowledge_graph_node(
    state: ApiAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 1: Query KG for endpoint + summary.
    
    That's all the KG has - LLM will infer the rest.
    """
    config = config or {}
    configurable = config.get("configurable", {})
    kg_tool: KnowledgeGraphTool = configurable.get("kg_tool")
    
    repository_id = state.get("repository_id", "")
    
    
    start_time = time.time()
    
    
    endpoint_data = kg_tool.get_endpoints_data()
    
    return {
        "endpoint_data": endpoint_data,
        "kg_query_success": True,
        "current_step": "llm_processing",
        "start_time": start_time,
    }


# ============================================================================
# STEP 2: LLM PROCESSING
# ============================================================================

async def llm_processing_node(
    state: ApiAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 2: LLM infers and generates full documentation for all endpoints.
    
    Uses DocumentationGeneratorTool to:
    - Take each endpoint + summary from KG
    - Call LLM with prompt
    - Return list of GeneratedDocumentation
    """
    config = config or {}
    configurable = config.get("configurable", {})
    doc_generator: DocumentationGeneratorTool = configurable.get("doc_generator")
    
    endpoint_data_list = state.get("endpoint_data", [])
    
    if doc_generator is None:
        doc_generator = DocumentationGeneratorTool(llm=None)
    
    all_generated_docs = []
    errors = state.get("errors", [])
    
    for endpoint_data in endpoint_data_list:
        endpoint = endpoint_data.get("endpoint", "")
        summary = endpoint_data.get("summary", "")
        code_snippets = endpoint_data.get("codeSnippets", "")
        
        try:
            generated_doc = await doc_generator.generate(endpoint, summary, code_snippets)
            all_generated_docs.append({
                "endpoint": endpoint,
                "documentation": generated_doc
            })
        except Exception as e:
            errors.append(f"Documentation generation failed for {endpoint}: {str(e)}")
    
    return {
        "generated_docs": all_generated_docs,
        "llm_success": len(all_generated_docs) > 0,
        "errors": errors,
        "current_step": "format_output" if all_generated_docs else "output",
    }


# ============================================================================
# STEP 3: FORMAT & OUTPUT
# ============================================================================

async def output_node(
    state: ApiAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 3: Format documentation and build final response for Orchestrator.
    
    - Formats all GeneratedDocumentation to target format (JSON/YAML/Markdown)
    - Wraps in AgentOutput envelope with metadata
    """
    config = config or {}
    configurable = config.get("configurable", {})
    formatter: OutputFormatterTool = configurable.get("formatter")
    
    generated_docs_list = state.get("generated_docs", [])
    output_format = state.get("output_format", OutputFormat.OPENAPI_JSON)
    errors = state.get("errors", [])
    start_time = state.get("start_time", time.time())
    
    if formatter is None:
        formatter = OutputFormatterTool()
    
    # Build combined OpenAPI spec with all endpoints
    all_paths = {}
    all_tags = set()
    
    for doc_item in generated_docs_list:
        endpoint = doc_item.get("endpoint", "/")
        docs = doc_item.get("documentation", {})
        
        # Collect tags from all endpoints
        if docs.get("tags"):
            all_tags.update(docs["tags"])
        
        # Format each endpoint and merge paths
        formatted = formatter.format_output(
            endpoint=endpoint,
            documentation=docs,
            output_format=OutputFormat.OPENAPI_JSON,  # Always build JSON first
        )
        
        try:
            spec = json.loads(formatted)
            paths = spec.get("paths", {})
            all_paths.update(paths)
        except Exception:
            pass
    
    # Build final combined spec - single complete OpenAPI file
    combined_spec = {
        "openapi": "3.0.3",
        "info": {
            "title": "API Documentation",
            "description": f"Auto-generated documentation for {len(generated_docs_list)} endpoints",
            "version": "1.0.0"
        },
        "tags": [{"name": tag} for tag in sorted(all_tags)],
        "paths": all_paths
    }
    
    # Calculate processing time
    processing_time_ms = int((time.time() - start_time) * 1000)
    
    # Convert to requested output format
    if output_format == OutputFormat.OPENAPI_JSON:
        documentation = combined_spec
    elif output_format == OutputFormat.OPENAPI_YAML:
        import yaml
        documentation = {"yaml": yaml.dump(combined_spec, default_flow_style=False, sort_keys=False)}
    elif output_format == OutputFormat.MARKDOWN:
        # Generate markdown for each endpoint
        md_lines = ["# API Documentation\n"]
        for doc_item in generated_docs_list:
            endpoint = doc_item.get("endpoint", "/")
            docs = doc_item.get("documentation", {})
            md_lines.append(formatter._format_markdown(endpoint, docs))
        documentation = {"markdown": "\n".join(md_lines)}
    else:
        documentation = combined_spec
    
    # Build final output
    status = "error" if errors and not generated_docs_list else "success"
    error_message = "; ".join(errors) if errors else None
    
    agent_output = AgentOutput(
        agent="api_agent",
        endpoint=f"{len(generated_docs_list)} endpoints",
        documentation=documentation,
        status=status,
        processing_time_ms=processing_time_ms,
        error_message=error_message,
    )
    
    return {
        "agent_output": agent_output,
        "current_step": "complete",
    }
