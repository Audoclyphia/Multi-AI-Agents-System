# Neo4j Provider P1 Implementation

Date: 2026-04-03
Scope: Reliability and operability hardening for Neo4j access paths used by the orchestrator and DocSynth sub-agents.

## 1. Why this batch was implemented

After the P0 correctness pass, the next practical risks were runtime and operational:

1. Transient Neo4j outages could fail requests immediately without retries.
2. Async KG calls had no timeout guard, allowing long-running queries to stall workflows.
3. Index and constraint setup depended on manual external setup with no optional in-code bootstrap path.
4. Query calls in helper methods were not consistently routed through one resilient execution path.

This batch addresses those risks without changing caller contracts.

## 2. Files changed

1. app/infrastructure/knowledge_graph/neo4j.py
2. app/config/settings.py
3. tests/test_neo4j_provider_p1.py

## 3. Detailed implementation changes

## 3.1 Added provider-level runtime controls

File: app/infrastructure/knowledge_graph/neo4j.py

New runtime options are loaded at provider initialization:

1. max_query_retries
2. retry_backoff_seconds
3. query_timeout_seconds
4. bootstrap_schema

Accepted environment aliases include both direct and prefixed forms:

1. NEO4J_MAX_QUERY_RETRIES and KNOWLEDGEGRAPH_NEO4J_MAX_QUERY_RETRIES
2. NEO4J_QUERY_RETRY_BACKOFF_SECONDS and KNOWLEDGEGRAPH_NEO4J_QUERY_RETRY_BACKOFF_SECONDS
3. NEO4J_QUERY_TIMEOUT_SECONDS and KNOWLEDGEGRAPH_NEO4J_QUERY_TIMEOUT_SECONDS
4. NEO4J_BOOTSTRAP_SCHEMA and KNOWLEDGEGRAPH_NEO4J_BOOTSTRAP_SCHEMA

Reason:
- Gives operators explicit control over resilience and startup behavior without code edits.

## 3.2 Added robust env parsing helpers

File: app/infrastructure/knowledge_graph/neo4j.py

New helpers:

1. _get_env_value
2. _parse_bool_env
3. _parse_int_env
4. _parse_float_env

Behavior:

1. Empty values are ignored.
2. Invalid values are logged and fall back to safe defaults.
3. Numeric values are clamped to minimums where relevant.

Reason:
- Prevents startup instability from malformed environment values.

## 3.3 Optional schema bootstrap on startup

File: app/infrastructure/knowledge_graph/neo4j.py

Added _SCHEMA_BOOTSTRAP_STATEMENTS with idempotent DDL:

1. Unique constraint on KGNode.uri
2. Index on KGNode.kind
3. Composite index on KGNode(kind, file_path)
4. Composite index on KGNode(kind, name)

Added _bootstrap_schema method and startup invocation when bootstrap_schema is true.

Behavior:

1. Statements are attempted one by one.
2. Failures are logged and do not block provider startup.

Reason:
- Supports safer bring-up in environments where schema bootstrap is desired.
- Avoids crashing runtime when startup role lacks DDL permissions.

## 3.4 Centralized resilient query execution

File: app/infrastructure/knowledge_graph/neo4j.py

The query method now provides:

1. Retry loop with exponential backoff.
2. Retry only for transient/connectivity-like errors.
3. Immediate raise for non-retryable classes of errors.

Added _is_retryable_query_error heuristics that classify by exception name and message markers.

Reason:
- Improves reliability during temporary service/network instability.
- Avoids masking deterministic query errors.

## 3.5 Routed all key read paths through the resilient query wrapper

File: app/infrastructure/knowledge_graph/neo4j.py

The following methods now call self.query rather than self.kg.query directly:

1. _verify_repo
2. get_all_nodes
3. get_related_nodes
4. get_modified_files
5. get_file_content
6. get_api_context

Reason:
- Ensures retry logic is applied consistently across all important reads.

## 3.6 Added async timeout guard for execute_query

File: app/infrastructure/knowledge_graph/neo4j.py

execute_query now:

1. Uses asyncio.wait_for around to_thread query execution.
2. Enforces query_timeout_seconds when > 0.
3. Logs timeout and re-raises asyncio.TimeoutError.
4. Allows disabling timeout by setting value to 0.

Reason:
- Prevents long-running KG calls from hanging async workflow nodes.

## 3.7 Added typed config fields for P1 controls

File: app/config/settings.py

KnowledgeGraphSettings now includes:

1. neo4j_query_timeout_seconds
2. neo4j_max_query_retries
3. neo4j_query_retry_backoff_seconds
4. neo4j_bootstrap_schema

Reason:
- Keeps KG operational knobs discoverable and documented in a typed settings surface.

## 4. Regression tests added

File: tests/test_neo4j_provider_p1.py

Added focused tests for P1 behavior:

1. test_bootstrap_schema_runs_all_statements_when_enabled
2. test_bootstrap_schema_failure_is_non_blocking
3. test_query_retries_transient_errors
4. test_execute_query_honors_timeout

Test strategy:

1. Monkeypatch Neo4jGraph with controlled fake classes.
2. Assert behavior through call tracking and expected exceptions.
3. Avoid dependence on live Neo4j for provider-unit behavior.

## 5. Validation result

Executed command:

pytest tests/test_neo4j_provider_p0.py tests/test_neo4j_provider_p1.py -q

Result:

7 passed

## 6. Operational notes

1. Keep NEO4J_BOOTSTRAP_SCHEMA disabled in production unless startup roles are allowed to run CREATE INDEX/CONSTRAINT.
2. For high-latency environments, increase NEO4J_QUERY_TIMEOUT_SECONDS and NEO4J_MAX_QUERY_RETRIES conservatively.
3. For deterministic syntax/schema errors, retries are intentionally bypassed.

## 7. Follow-up ideas for the next batch

1. Add query-level telemetry counters (retry count, timeout count, bootstrap failures).
2. Add bounded per-method defaults for LIMIT where retrieval volume can spike.
3. Add optional preflight health-check endpoint that validates graph access and repository scope.
