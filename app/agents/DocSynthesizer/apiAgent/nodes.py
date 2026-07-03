"""Node functions for API Documentation Agent workflow.

4-step workflow:
1. PROCESS DELETES - Handle DELETE operations first
2. QUERY KG - Get endpoint + summary for ADD/MODIFY
3. LLM PROCESSING - Infer and generate full documentation
4. FORMAT OUTPUT - Convert to target format and apply to YAML
"""

from typing import Dict, Any, Optional
import asyncio
import json
import logging
import time

from langchain_core.runnables import RunnableConfig
from app.infrastructure.knowledge_graph.provider import KnowledgeGraphProvider

from .state import (
    ApiAgentState,
    EndpointData,
    GeneratedDocumentation,
    AgentOutput,
    OutputFormat,
    OperationType,
    EndpointOperation,
    ReflectionResult,
    ReflectionIssue,
)
from .tools import KnowledgeGraphTool, OutputFormatterTool, DocumentationGeneratorTool, YAMLFileTool
from app.agents.DocSynthesizer import memory_manager
from app.agents.DocSynthesizer import langmem_manager

logger = logging.getLogger(__name__)


def _resolve_yaml_spec(
    state: ApiAgentState,
    configurable: Dict[str, Any],
    yaml_tool: YAMLFileTool,
) -> Dict[str, Any]:
    """Resolve in-memory OpenAPI spec from state/input document or create a new one."""
    existing_spec = state.get("api_yaml_spec")
    if isinstance(existing_spec, dict) and existing_spec:
        return existing_spec

    external_doc = state.get("existing_api_document") or configurable.get("existing_api_document") or ""
    return yaml_tool.parse_yaml_document(external_doc)


def _build_operation_from_docs(docs: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize generated docs into an OpenAPI operation object."""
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
    return operation


# ============================================================================
# STEP 0: PROCESS DELETE OPERATIONS
# ============================================================================

async def process_deletes_node(
    state: ApiAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 0: Process DELETE and MODIFY (delete part) operations.
    
    - DELETE: Remove endpoint from in-memory YAML spec
    - MODIFY: Remove old endpoint from in-memory YAML spec (new one added later)
    """
    logger.info("ApiDocumentationAgent: process_deletes_node started")
    config = config or {}
    configurable = config.get("configurable", {})
    yaml_tool: YAMLFileTool = configurable.get("yaml_tool")
    
    start_time = time.time()
    operations = state.get("endpoint_operations", [])
    operations_completed = state.get("operations_completed", [])
    errors = state.get("errors", [])
    
    logger.info("ApiDocumentationAgent: process_deletes_node processing %d operation(s)", len(operations))
    
    if yaml_tool is None:
        yaml_tool = YAMLFileTool()

    current_spec = _resolve_yaml_spec(state, configurable, yaml_tool)
    
    for op in operations:
        op_type = op.get("operation", "").lower()
        
        if op_type == OperationType.DELETE.value:
            # DELETE operation: remove endpoint from YAML
            endpoint = op.get("endpoint", "")
            method = op.get("method")
            
            if endpoint:
                success, message = yaml_tool.delete_endpoint_in_spec(current_spec, endpoint, method)
                if success:
                    operations_completed.append(f"DELETE: {message}")
                else:
                    errors.append(f"DELETE failed: {message}")
        
        elif op_type == OperationType.MODIFY.value:
            # MODIFY operation: delete old endpoint first
            old_endpoint = op.get("old_endpoint", "")
            old_method = op.get("old_method") or op.get("method")
            
            if old_endpoint:
                success, message = yaml_tool.delete_endpoint_in_spec(current_spec, old_endpoint, old_method)
                if success:
                    operations_completed.append(f"MODIFY (delete old): {message}")
                # Don't add error - old endpoint might not exist yet

    updated_yaml_document = yaml_tool.dump_yaml_document(current_spec)
    
    logger.info("ApiDocumentationAgent: process_deletes_node completed %d operations in %.2fs", len(operations_completed), time.time() - start_time)
    
    return {
        "api_yaml_spec": current_spec,
        "existing_api_document": updated_yaml_document,
        "operations_completed": operations_completed,
        "errors": errors,
        "start_time": start_time,
        "current_step": "query_kg",
    }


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
    Also retrieves related nodes (siblings/neighbors) for additional context.
    """
    logger.info("ApiDocumentationAgent: query_knowledge_graph_node started")
    config = config or {}
    configurable = config.get("configurable", {})
    kg_tool: KnowledgeGraphTool = configurable.get("kg_tool")
    
    repository_id = state.get("repository_id", "")
    
    start_time = time.time()
    
    ops = state.get("endpoint_operations", [])
    changed_node_uris = [op.get("uri") for op in ops if op.get("uri")]

    logger.info("ApiDocumentationAgent: query_knowledge_graph_node fetching endpoints from KG (changed_node_uris=%d)", len(changed_node_uris))
    endpoint_data = kg_tool.get_endpoints_data(
        changed_node_uris=changed_node_uris,
        repository_id=repository_id,
        limit=500  # Increase limit to capture all endpoints in large repos
    )
    logger.info("ApiDocumentationAgent: query_knowledge_graph_node fetched %d endpoints from KG", len(endpoint_data))
    
    # Filter out deleted endpoints (KG might be stale)
    endpoints_to_delete = set()
    for op in ops:
        op_val = str(getattr(op.get("operation"), "value", op.get("operation"))).lower()
        if op_val == "delete":
            endpoints_to_delete.add(op.get("endpoint"))
        elif op_val == "modify":
            # Only remove the old endpoint if the URL is actually changing
            old_ep = op.get("old_endpoint") or op.get("endpoint")
            new_ep = op.get("endpoint") or op.get("new_endpoint")
            if old_ep and old_ep != new_ep:
                endpoints_to_delete.add(old_ep)
                
    endpoint_data = [ep for ep in endpoint_data if ep.get("endpoint") not in endpoints_to_delete]
    logger.info("ApiDocumentationAgent: query_knowledge_graph_node after delete filtering: %d endpoints", len(endpoint_data))

    # Always include endpoint_operations (especially newly ADDed ones not in KG yet or for testing mocks)
    kg_endpoints = {ep.get("endpoint"): i for i, ep in enumerate(endpoint_data)}
    
    for op in ops:
        raw_op = op.get("operation")
        op_val = getattr(raw_op, "value", raw_op)
        if str(op_val).lower() in ["add", "modify"]:
            ep_path = op.get("endpoint") or op.get("new_endpoint") or ""
            if not ep_path:
                continue
                
            if ep_path in kg_endpoints:
                # Update existing KG data with any specific data from the operation
                idx = kg_endpoints[ep_path]
                if op.get("summary"):
                    endpoint_data[idx]["summary"] = op.get("summary")
                if op.get("code_snippets") or op.get("codeSnippets"):
                    endpoint_data[idx]["codeSnippets"] = op.get("code_snippets") or op.get("codeSnippets")
                if op.get("method"):
                    endpoint_data[idx]["method"] = op.get("method")
            else:
                # Add new endpoint not yet in KG
                endpoint_data.append({
                    "uri": op.get("uri") or f"mock_uri_{ep_path}",
                    "endpoint": ep_path,
                    "summary": op.get("summary") or "",
                    "codeSnippets": op.get("code_snippets") or op.get("codeSnippets") or "",
                    "method": op.get("method") or ""
                })
                # Update mapping for subsequent ops
                kg_endpoints[ep_path] = len(endpoint_data) - 1

    # Query KG for related context nodes for all endpoints
    kg = kg_tool.get_kg()
    kg_context_nodes = {}  # Dict mapping uri -> list of context nodes
    for ep in endpoint_data:
        uri = ep["uri"]
        kg_context_nodes[uri] = []  # Initialize list for this endpoint
        if kg:
            try:
                context_nodes = kg.get_api_context(uri)
                # Convert Node objects to dicts for the prompt
                for node in context_nodes:
                    kg_context_nodes[uri].append({
                        "name": node.name,
                        "kind": node.kind.value if hasattr(node.kind, 'value') else str(node.kind),
                        "summary": node.summary.purpose if node.summary else "",
                        "code_snippet": node.code_snippet or "",
                    })
            except Exception as exc:
                logger.warning("ApiDocumentationAgent: Failed to get API context for uri %s: %s", uri, exc)
    
    logger.info("ApiDocumentationAgent: query_knowledge_graph_node completed in %.2fs with %d endpoints and context for %d URIs", time.time() - start_time, len(endpoint_data), len(kg_context_nodes))
    
    return {
        "endpoint_data": endpoint_data,
        "kg_context_nodes": kg_context_nodes,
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
    - Include context nodes (siblings/neighbors) for better understanding
    - Call LLM with prompt
    - Return list of GeneratedDocumentation
    
    For regeneration: Only regenerates endpoints in `endpoints_to_regenerate`,
    keeping previously generated docs that passed validation.
    """
    logger.info("ApiDocumentationAgent: llm_processing_node started")
    start_time = time.time()
    config = config or {}
    configurable = config.get("configurable", {})
    doc_generator: DocumentationGeneratorTool = configurable.get("doc_generator")
    
    endpoint_data_list = state.get("endpoint_data", [])
    kg_context_nodes = state.get("kg_context_nodes", {})  # Dict: uri -> list of context nodes
    endpoints_to_regenerate = state.get("endpoints_to_regenerate", [])
    existing_generated_docs = state.get("generated_docs", [])
    regeneration_count = state.get("regeneration_count", 0)
    
    logger.info("ApiDocumentationAgent: llm_processing_node processing %d endpoints (regeneration_count=%d, endpoints_to_regenerate=%d)", len(endpoint_data_list), regeneration_count, len(endpoints_to_regenerate))
    
    if doc_generator is None:
        doc_generator = DocumentationGeneratorTool(llm=None)
    
    errors = state.get("errors", [])
    
    # If this is a regeneration pass, keep docs that passed validation
    if endpoints_to_regenerate:
        # Keep docs that are NOT being regenerated
        all_generated_docs = [
            doc for doc in existing_generated_docs
            if doc.get("endpoint") not in endpoints_to_regenerate
        ]
        # Only process endpoints that need regeneration
        endpoints_to_process = [
            ep for ep in endpoint_data_list
            if ep.get("endpoint") in endpoints_to_regenerate
        ]
        errors.append(f"Regeneration attempt {regeneration_count + 1}: Regenerating {len(endpoints_to_process)} endpoint(s)")
    else:
        all_generated_docs = []
        endpoints_to_process = endpoint_data_list

    # ── BUG-2a FIX: Deduplicate endpoints by (endpoint, method) before processing ──
    # The KG may return duplicate records; processing the same endpoint twice
    # wastes LLM budget and produces duplicate YAML entries.
    seen_ep_keys: set = set()
    deduplicated_to_process = []
    for ep in endpoints_to_process:
        ep_key = (ep.get("endpoint", ""), (ep.get("method") or "").upper())
        if ep_key in seen_ep_keys:
            logger.warning(
                "ApiDocumentationAgent: llm_processing_node duplicate endpoint detected and skipped: %s %s",
                ep_key[1], ep_key[0],
            )
            continue
        seen_ep_keys.add(ep_key)
        deduplicated_to_process.append(ep)
    if len(deduplicated_to_process) < len(endpoints_to_process):
        logger.info(
            "ApiDocumentationAgent: llm_processing_node deduplication removed %d duplicate endpoint(s)",
            len(endpoints_to_process) - len(deduplicated_to_process),
        )
    endpoints_to_process = deduplicated_to_process

    # ── Memory: load past good endpoint docs and reflector failures ──────
    store = configurable.get("store")
    repo_id = state.get("repository_id", "")
    user_id = state.get("user_id")

    # ── Memory: Read user preferences only (LangMem handles learning) ────
    user_prefs = []
    if user_id and store:
        user_prefs = await memory_manager.read_user_preferences(store, user_id)

    user_pref_ctx = memory_manager.build_user_preference_context(user_prefs)
    api_memory_ctx = user_pref_ctx if user_pref_ctx else ""

    # ── LangMem: append consolidated procedural rules ───────────────────
    project_id = state.get("project_id") or repo_id
    try:
        langmem_ctx = await langmem_manager.read_memories_for_agent(
            store=configurable.get("store"),
            project_id=project_id,
            repo_id=repo_id,
            agent_name="api",
            doc_type="api",
            language="openapi",
            user_id=user_id,
        )
        procedural_rules = (
            langmem_ctx.get("procedural_project", [])
            + langmem_ctx.get("procedural_global", [])
        )
        if procedural_rules:
            rules_text = "\n".join(
                f"- [{r.get('context', '')}] {r.get('instruction', r.get('rule', ''))}"
                for r in procedural_rules
                if isinstance(r, dict)
            )
            api_memory_ctx = (api_memory_ctx or "") + (
                f"\n\nLearned procedural rules (must follow):\n{rules_text}"
            )
            logger.info("ApiDocumentationAgent: injected %d LangMem procedural rules", len(procedural_rules))
    except Exception as _lm_exc:
        logger.warning("ApiDocumentationAgent: failed to retrieve LangMem procedural rules: %s", _lm_exc)

    # ── BUG-2b FIX: Track timeout failures separately so errors counter is accurate ──
    timeout_count = 0

    for idx, endpoint_data in enumerate(endpoints_to_process):
        uri = endpoint_data.get("uri", "")
        endpoint = endpoint_data.get("endpoint", "")
        summary = endpoint_data.get("summary", "")
        code_snippets = endpoint_data.get("codeSnippets", "")
        method = endpoint_data.get("method", "")
        # Get context nodes specific to this endpoint
        endpoint_context = kg_context_nodes.get(uri, [])
        
        logger.info("ApiDocumentationAgent: llm_processing_node processing endpoint %d/%d: %s (method=%s, context_nodes=%d)", idx + 1, len(endpoints_to_process), endpoint, method, len(endpoint_context))
        
        # Check if context is sufficient for generation
        context_sufficient = (
            len(code_snippets) > 100 or  # Has meaningful code snippets
            len(endpoint_context) > 0 or  # Has related context nodes
            len(summary) > 50  # Has meaningful summary
        )
        
        # Add hint for regeneration to help LLM correct errors
        enhanced_summary = summary
        if endpoints_to_regenerate and endpoint in endpoints_to_regenerate:
            enhanced_summary = f"{summary}\n\nIMPORTANT: Previous generation had errors. HTTP method MUST be {method}. Generate accurate documentation matching this method."
        
        qa_feedback = state.get("qa_feedback")

        try:
            if not context_sufficient:
                logger.warning("ApiDocumentationAgent: llm_processing_node insufficient context for %s, generating minimal docs", endpoint)
                # Generate minimal documentation with placeholders when context insufficient
                generated_doc = {
                    "method": method or "GET",
                    "summary": summary or f"Insufficient context for {endpoint}",
                    "description": "Documentation generation skipped due to insufficient context (code_snippets < 100 chars, no related context, summary < 50 chars)",
                    "operation_id": "",
                    "tags": [],
                    "parameters": [],
                    "requestBody": None,
                    "responses": {"200": {"description": "Success"}},
                    "examples": None,
                    "_generation_skipped": True,
                    "_skip_reason": "insufficient_context",
                }
            else:
                logger.info("ApiDocumentationAgent: llm_processing_node calling LLM for %s", endpoint)
                try:
                    generated_doc = await asyncio.wait_for(
                        doc_generator.generate(
                            endpoint,
                            enhanced_summary,
                            code_snippets,
                            method,
                            context_nodes=endpoint_context,
                            memory_context=api_memory_ctx,
                            qa_feedback=qa_feedback,
                            cross_repo_topology=state.get("cross_repo_topology"),
                        ),
                        timeout=120.0  # 2 minute timeout per endpoint
                    )
                    logger.info("ApiDocumentationAgent: llm_processing_node LLM completed for %s", endpoint)
                except asyncio.TimeoutError:
                    # BUG-2b FIX: count timeout as an error, not a silent success
                    timeout_count += 1
                    error_msg = f"LLM timeout for {endpoint} after 120s"
                    logger.error("ApiDocumentationAgent: llm_processing_node %s", error_msg)
                    errors.append(error_msg)
                    generated_doc = {
                        "method": method or "GET",
                        "summary": summary or f"LLM timeout for {endpoint}",
                        "description": "Documentation generation skipped due to LLM timeout (120s limit exceeded)",
                        "operation_id": "",
                        "tags": [],
                        "parameters": [],
                        "requestBody": None,
                        "responses": {"200": {"description": "Success"}},
                        "examples": None,
                        "_generation_skipped": True,
                        "_skip_reason": "llm_timeout",
                    }
            all_generated_docs.append({
                "endpoint": endpoint,
                "documentation": generated_doc
            })
        except Exception as e:
            logger.error("ApiDocumentationAgent: llm_processing_node failed for %s: %s", endpoint, e, exc_info=True)
            errors.append(f"Documentation generation failed for {endpoint}: {str(e)}")
    
    # Count only genuinely generated docs (not timeout/context stubs) for the success metric
    successfully_generated = sum(
        1 for d in all_generated_docs
        if not d.get("documentation", {}).get("_generation_skipped")
    )
    logger.info(
        "ApiDocumentationAgent: llm_processing_node completed %d doc(s) in %.2fs "
        "(generated=%d, timeouts=%d, errors=%d)",
        len(all_generated_docs),
        time.time() - start_time,
        successfully_generated,
        timeout_count,
        len(errors),
    )
    
    return {
        "generated_docs": all_generated_docs,
        "llm_success": successfully_generated > 0,
        "errors": errors,
        "endpoints_to_regenerate": [],  # Clear after processing
        "regeneration_count": regeneration_count + 1 if endpoints_to_regenerate else regeneration_count,
        "current_step": "reflector" if all_generated_docs else "output",
    }


# ============================================================================
# STEP 3: REFLECTOR - VALIDATE LLM OUTPUT AGAINST KG DATA
# ============================================================================

async def reflector_node(
    state: ApiAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 3: Validate LLM-generated documentation against original KG data.
    
    Checks for:
    - Endpoint URL mismatches
    - HTTP method mismatches (if KG provided method)
    - Missing required fields
    - Hallucinated endpoints (generated endpoints not in KG data)
    - Summary/description relevance
    """
    logger.info("ApiDocumentationAgent: reflector_node started")
    generated_docs_list = state.get("generated_docs", [])
    endpoint_data_list = state.get("endpoint_data", [])
    errors = state.get("errors", [])
    
    logger.info("ApiDocumentationAgent: reflector_node validating %d generated docs against %d KG endpoints", len(generated_docs_list), len(endpoint_data_list))
    
    # Build lookup for KG endpoint data
    kg_endpoints = {}
    for ep_data in endpoint_data_list:
        endpoint = ep_data.get("endpoint", "")
        method = (ep_data.get("method") or "").upper()
        kg_endpoints[(endpoint, method)] = ep_data
    
    issues: list[ReflectionIssue] = []
    endpoints_passed = 0
    needs_regeneration: list[str] = []
    
    for doc_item in generated_docs_list:
        endpoint = doc_item.get("endpoint", "")
        docs = doc_item.get("documentation", {})
        has_critical_issue = False

        # BUG-2c FIX: reject stub docs produced by timeout or insufficient context —
        # a doc that was never generated cannot be considered valid.
        skip_reason = docs.get("_generation_skipped")
        if skip_reason:
            issues.append({
                "endpoint": endpoint,
                "issue_type": "generation_failed",
                "severity": "error",
                "field": "documentation",
                "expected": "Fully generated documentation",
                "actual": f"Stub doc (reason: {docs.get('_skip_reason', 'unknown')})",
                "message": f"Endpoint '{endpoint}' documentation was not generated: {docs.get('_skip_reason', 'unknown')}",
            })
            has_critical_issue = True
            needs_regeneration.append(endpoint)
            continue
        
        # Check 1: Is this endpoint in our KG data?
        generated_method = docs.get("method", "").upper()
        
        kg_data = kg_endpoints.get((endpoint, generated_method))
        
        if not kg_data:
            matches = [v for k, v in kg_endpoints.items() if k[0] == endpoint]
            if len(matches) == 1:
                kg_data = matches[0]
            elif len(matches) > 1:
                # Same path, multiple methods. Use the first one to trigger the method mismatch logic.
                kg_data = matches[0]
        
        if not kg_data:
            valid_endpoints = list(set([k[0] for k in kg_endpoints.keys()]))
            issues.append({
                "endpoint": endpoint,
                "issue_type": "hallucination",
                "severity": "error",
                "field": "endpoint",
                "expected": f"One of: {valid_endpoints}",
                "actual": endpoint,
                "message": f"Endpoint '{endpoint}' was generated but not found in KG data"
            })
            has_critical_issue = True
            needs_regeneration.append(endpoint)
            continue
        
        # Check 2: HTTP method match (if KG provided method)
        kg_method = kg_data.get("method", "").upper()
        generated_method = docs.get("method", "").upper()
        
        if kg_method and generated_method and kg_method != generated_method:
            issues.append({
                "endpoint": endpoint,
                "issue_type": "mismatch",
                "severity": "error",
                "field": "method",
                "expected": kg_method,
                "actual": generated_method,
                "message": f"HTTP method mismatch: KG says '{kg_method}' but LLM generated '{generated_method}'"
            })
            has_critical_issue = True
            needs_regeneration.append(endpoint)
        
        # Check 3: Required fields present
        required_fields = ["summary", "description", "responses"]
        for field in required_fields:
            if not docs.get(field):
                issues.append({
                    "endpoint": endpoint,
                    "issue_type": "missing_field",
                    "severity": "warning",
                    "field": field,
                    "expected": "Non-empty value",
                    "actual": "Empty or missing",
                    "message": f"Generated documentation missing required field: '{field}'"
                })
        
        # Check 4: Summary relevance (simple check - summary should contain key words from KG summary)
        kg_summary = (kg_data.get("summary") or "").lower()
        gen_summary = docs.get("summary", "").lower()
        gen_description = docs.get("description", "").lower()
        
        # Extract key words from KG summary (words > 3 chars)
        kg_keywords = set(word for word in kg_summary.split() if len(word) > 3)
        gen_text = gen_summary + " " + gen_description
        
        if kg_keywords:
            # Check if at least 20% of KG keywords appear in generated text
            matching_keywords = sum(1 for kw in kg_keywords if kw in gen_text)
            match_ratio = matching_keywords / len(kg_keywords) if kg_keywords else 1
            
            if match_ratio < 0.2 and len(kg_keywords) >= 2:
                issues.append({
                    "endpoint": endpoint,
                    "issue_type": "inconsistency",
                    "severity": "warning",
                    "field": "summary",
                    "expected": f"Should relate to: {kg_summary}",
                    "actual": gen_summary,
                    "message": f"Generated summary may not be relevant to original KG summary"
                })
        
        # Check 5: Validate parameters based on endpoint pattern
        if "/{" in endpoint:  # Path parameter expected
            params = docs.get("parameters", [])
            path_params = [p for p in params if p.get("in") == "path"]
            
            # Extract expected path params from endpoint
            import re
            expected_path_params = re.findall(r'\{(\w+)\}', endpoint)
            actual_path_params = [p.get("name") for p in path_params]
            
            for expected_param in expected_path_params:
                if expected_param not in actual_path_params:
                    issues.append({
                        "endpoint": endpoint,
                        "issue_type": "missing_field",
                        "severity": "warning",
                        "field": "parameters",
                        "expected": f"Path parameter: {expected_param}",
                        "actual": str(actual_path_params),
                        "message": f"Missing path parameter '{expected_param}' in generated documentation"
                    })
        
        if not has_critical_issue:
            endpoints_passed += 1
    
    # Build reflection result
    reflection_result: ReflectionResult = {
        "is_valid": len(needs_regeneration) == 0,
        "issues": issues,
        "endpoints_validated": len(generated_docs_list),
        "endpoints_passed": endpoints_passed,
        "needs_regeneration": needs_regeneration
    }
    
    # ── Memory: collect reflection outcomes ──────────────────────────────
    store = (config or {}).get("configurable", {}).get("store")
    repo_id = state.get("repository_id", "")
    import re as _re
    memory_entries = []
    for doc_item in generated_docs_list:
        ep = doc_item.get("endpoint", "")
        doc = doc_item.get("documentation", {})
        ep_issues = [i for i in issues if i.get("endpoint") == ep and i.get("severity") == "error"]
        pattern = _re.sub(r"/[0-9]+", "/{id}", ep)
        if not ep_issues:
            memory_entries.append({
                "type": "good_endpoint",
                "endpoint_pattern": pattern,
                "method": doc.get("method", ""),
                "doc_preview": f"{doc.get('method','')} {ep} — {doc.get('summary','')}  params:{[p.get('name') for p in doc.get('parameters',[])]}",
            })
        else:
            for issue in ep_issues:
                memory_entries.append({
                    "type": "reflection_fix",
                    "endpoint_pattern": pattern,
                    "issue_type": issue.get("issue_type", ""),
                    "field": issue.get("field", ""),
                    "error": issue.get("message", "")[:200],
                    "fix_applied": f"expected={issue.get('expected','')}",
                })
    if memory_entries:
        await memory_manager.write_memories_hierarchical(
            store,
            "api",
            repo_id,
            memory_entries,
            scope="repo",
            user_id=state.get("user_id"),
        )

    # Log reflection results
    if issues:
        error_count = sum(1 for i in issues if i.get("severity") == "error")
        warning_count = sum(1 for i in issues if i.get("severity") == "warning")
        if error_count > 0:
            errors.append(f"Reflection found {error_count} error(s) and {warning_count} warning(s)")
            # Log specific issues for debugging regeneration loops
            for issue in issues:
                if issue.get("severity") == "error":
                    logger.error(
                        "ApiDocumentationAgent: validation error for %s: %s (field=%s, expected=%s, actual=%s)",
                        issue.get("endpoint"),
                        issue.get("message"),
                        issue.get("field"),
                        issue.get("expected"),
                        issue.get("actual")
                    )

    # Check if we should trigger regeneration
    regeneration_count = state.get("regeneration_count", 0)
    max_regenerations = state.get("max_regenerations", 2)  # Reduced from 3 to 2 to avoid excessive retries

    should_regenerate = (
        len(needs_regeneration) > 0 and
        regeneration_count < max_regenerations
    )

    if should_regenerate:
        logger.warning("ApiDocumentationAgent: reflector_node triggering regeneration %d/%d for endpoints: %s", regeneration_count + 1, max_regenerations, needs_regeneration)
        errors.append(f"Triggering regeneration for {len(needs_regeneration)} endpoint(s): {needs_regeneration}")
    elif len(needs_regeneration) > 0:
        logger.error("ApiDocumentationAgent: reflector_node max regenerations (%d) reached, proceeding with %d failed endpoints", max_regenerations, len(needs_regeneration))
        errors.append(f"Max regenerations ({max_regenerations}) reached. Proceeding with {len(needs_regeneration)} failed endpoint(s).")
    
    logger.info("ApiDocumentationAgent: reflector_node completed (passed=%d, needs_regen=%d, should_regen=%s)", endpoints_passed, len(needs_regeneration), should_regenerate)
    
    return {
        "reflection_result": reflection_result,
        "reflection_passed": reflection_result["is_valid"],
        "endpoints_to_regenerate": needs_regeneration if should_regenerate else [],
        "errors": errors,
        "current_step": "llm_processing" if should_regenerate else "output",
    }


# ============================================================================
# STEP 4: FORMAT & OUTPUT
# ============================================================================

async def output_node(
    state: ApiAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 4: Build YAML output in state and return final response.

    - Adds generated endpoints to in-memory YAML spec
    - Serializes YAML and stores in state
    - Wraps in AgentOutput envelope with metadata
    """
    logger.info("ApiDocumentationAgent: output_node started")
    config = config or {}
    configurable = config.get("configurable", {})
    yaml_tool: YAMLFileTool = configurable.get("yaml_tool")
    
    generated_docs_list = state.get("generated_docs", [])
    output_format = OutputFormat.OPENAPI_YAML
    errors = state.get("errors", [])
    operations_completed = state.get("operations_completed", [])
    start_time = state.get("start_time", time.time())
    
    logger.info("ApiDocumentationAgent: output_node building YAML for %d endpoints", len(generated_docs_list))
    
    if yaml_tool is None:
        yaml_tool = YAMLFileTool()

    current_spec = _resolve_yaml_spec(state, configurable, yaml_tool)
    current_spec.setdefault("paths", {})
    all_tags = set()
    
    for doc_item in generated_docs_list:
        endpoint = doc_item.get("endpoint", "/")
        docs = doc_item.get("documentation", {})
        
        if docs.get("tags"):
            all_tags.update(docs["tags"])

        try:
            method = str(docs.get("method") or "GET").upper()
            operation = _build_operation_from_docs(docs)
            success, message = yaml_tool.add_endpoint_in_spec(current_spec, endpoint, method, operation)
            if success:
                operations_completed.append(f"ADD: {message}")
            else:
                errors.append(f"ADD failed: {message}")
        except Exception as e:
            errors.append(f"Failed to process {endpoint}: {str(e)}")

    if all_tags:
        current_spec["tags"] = [{"name": tag} for tag in sorted(all_tags)]

    updated_yaml_document = yaml_tool.dump_yaml_document(current_spec)
    

    # Calculate processing time
    processing_time_ms = int((time.time() - start_time) * 1000)
    
    documentation = updated_yaml_document
    
    # BUG-2d FIX: status reflects actual generation success, not just doc list presence.
    # A doc list full of timeout stubs should still be reported as an error.
    fully_generated_count = sum(
        1 for d in generated_docs_list
        if not d.get("documentation", {}).get("_generation_skipped")
    )
    status = "error" if (errors and fully_generated_count == 0) else (
        "partial" if errors else "success"
    )
    error_message = "; ".join(errors) if errors else None
    
    agent_output = AgentOutput(
        agent="api_agent",
        endpoint=f"{len(generated_docs_list)} endpoints",
        documentation=documentation,
        status=status,
        processing_time_ms=processing_time_ms,
        error_message=error_message,
        operations_completed=operations_completed if operations_completed else None,
    )
    
    logger.info("ApiDocumentationAgent: output_node completed in %.2fs (status=%s, errors=%d)", processing_time_ms / 1000, status, len(errors))
    
    return {
        "api_yaml_spec": current_spec,
        "existing_api_document": updated_yaml_document,
        "formatted_output": updated_yaml_document,
        "output_format": output_format,
        "agent_output": agent_output,
        "operations_completed": operations_completed,
        "current_step": "complete",
    }