# Neo4j Provider P0 Implementation

Date: 2026-04-03  
Scope: Production-safe correctness fixes in the Neo4j knowledge-graph provider used by orchestrator and DocSynth sub-agents.

## 1. Why this implementation started

The Neo4j provider had correctness risks in critical read paths:

1. Schema mismatch in file-level helper queries:
- Queries used `:REPOSITORY` and `:FILE` labels with `id`/`content` fields.
- Real graph schema uses `:KGNode` with `kind` and stores file content in `code_snippet`.

2. Duplicate helper method definitions:
- `_validate_rel_type` appeared twice with inconsistent validation behavior.

3. Repo-id format drift:
- Some callers pass `owner/repo`, others pass `repo://owner/repo`.
- Verification and filtering behavior could silently diverge.

4. Silent metadata parse failures:
- Malformed `metadata_json` was swallowed without any visibility.

## 2. Files changed

1. `app/infrastructure/knowledge_graph/neo4j.py`
2. `tests/test_neo4j_provider_p0.py`

## 3. Detailed implementation changes

## 3.1 Repo-id normalization in provider constructor

File: `app/infrastructure/knowledge_graph/neo4j.py`

What was added:
- `_normalize_repo_id(repo_id: str) -> str`

Behavior:
- Accepts both forms:
  - `owner/repo`
  - `repo://owner/repo`
- Stores normalized internal form as `owner/repo`.
- Uses canonical URI form (`repo://owner/repo`) for Cypher params where needed.

Why:
- Prevents false negatives in repository verification and downstream prefix filtering.

## 3.2 Repository verification query hardened

File: `app/infrastructure/knowledge_graph/neo4j.py`

Before:
- Match by exact URI only.
- Debug print emitted at runtime.

After:
- Match by URI OR repository name:
  - `r.uri = $repo_uri OR r.name = $repo_id`
- Removed stdout print and replaced constructor failure message with actionable context (`repo_id` included).

Why:
- Better compatibility across ingestion variants.
- Cleaner logs and better failure diagnostics.

## 3.3 Fixed `get_modified_files` to real KG schema

File: `app/infrastructure/knowledge_graph/neo4j.py`

Before:
- Used non-canonical labels/properties (`REPOSITORY`, `FILE`, `id`, `summary`, `metadata`).

After:
- Uses graph schema as deployed in this repository:
  - Repository node: `:KGNode {kind: 'REPOSITORY'}`
  - File node path traversal: `(r)-[:CONTAINS*1..3]->(f:KGNode {kind: 'FILE', file_path: $file_path})`
  - Code entities under file: `(f)-[:CONTAINS]->(n:KGNode)`
  - Summary fields read from:
    - `summary_purpose`
    - `summary_feature_domain`
    - `summary_complexity_score`
  - Metadata read from `metadata_json`.

Additional compatibility shaping:
- Output now also includes:
  - `metadata` (parsed dict)
  - `summary` object with `purpose/feature_domain/complexity_score`
- Rows sorted by `metadata.start_line` after safe parse.

Why:
- Restores correct behavior for changed-file comment flows and any callers relying on file-scope symbol retrieval.

## 3.4 Fixed `get_file_content` source field and traversal

File: `app/infrastructure/knowledge_graph/neo4j.py`

Before:
- Used non-canonical labels and `f.content` field.

After:
- Traverses repository to file via canonical graph pattern.
- Returns `COALESCE(f.code_snippet, '') AS content`.
- Adds `LIMIT 1` for deterministic shape.

Why:
- Aligns with actual file-node storage model in this project.

## 3.5 Removed duplicate relation validator and retained strict allowlist

File: `app/infrastructure/knowledge_graph/neo4j.py`

Before:
- Two `_validate_rel_type` methods existed.

After:
- Single `_validate_rel_type` remains.
- Validation logic:
  - Uppercases input.
  - Enforces membership in `_ALLOWED_REL_TYPES`.
  - Raises `ValueError` with allowed set listed.

Why:
- Eliminates ambiguity and keeps relationship-type interpolation safe.

## 3.6 Added safe metadata parsing with logging

File: `app/infrastructure/knowledge_graph/neo4j.py`

What was added:
- `_parse_metadata_json(metadata_json, uri)` helper.

Behavior:
- Parses JSON when possible.
- On decode errors:
  - Logs warning with node URI.
  - Returns `{}` safely.

Why:
- Keeps runtime resilient while surfacing data-quality issues.

## 3.7 Minor cleanup and consistency

File: `app/infrastructure/knowledge_graph/neo4j.py`

- Removed duplicate imports.
- Removed duplicate `query`/`kg_vector_search` method copies.
- Added `DISTINCT` to `get_api_context` returns to reduce duplicate context rows.
- Added warning log when unknown node `kind` is encountered and fallback to `MODULE` is used.

## 4. Query shape reference (before/after)

## 4.1 `get_modified_files`

Old shape (non-canonical):
- `MATCH (r:REPOSITORY {id: ...})-[:CONTAINS]->(f:FILE ...)-[:CONTAINS]->(n)`

New shape (canonical):
- `MATCH (r:KGNode {kind: 'REPOSITORY'}) ...`
- `MATCH (r)-[:CONTAINS*1..3]->(f:KGNode {kind:'FILE', file_path:$file_path})`
- `MATCH (f)-[:CONTAINS]->(n:KGNode)`

## 4.2 `get_file_content`

Old return field:
- `f.content`

New return field:
- `COALESCE(f.code_snippet, '') AS content`

## 5. Regression tests added

File: `tests/test_neo4j_provider_p0.py`

Coverage included:
1. Repo-id normalization and verification parameter correctness.
2. `get_modified_files` schema alignment and start-line sorting behavior.
3. `get_file_content` retrieval from file-node `code_snippet`.

Test strategy:
- Monkeypatches `Neo4jGraph` with a fake in-memory query responder.
- Validates generated Cypher and parameter values directly.
- Avoids requiring live Neo4j for unit-level behavior checks.

## 6. Validation result

Executed command:
- `pytest tests/test_neo4j_provider_p0.py`

Result:
- `3 passed`

## 7. Operational notes for reviewers

1. This batch intentionally focused on P0 correctness and did not yet include index/bootstrap automation.
2. Existing caller contracts were preserved as much as possible by keeping a `summary` dict and parsed `metadata` in modified-files output.
3. If future work introduces strict typed return objects for these helper methods, update both CommentAgent integration and these tests together.

## 8. Follow-up backlog (next implementation batches)

1. Add index/constraint bootstrap and timeout-safe query settings.
2. Add explicit query routing (local/global/hybrid) for retrieval strategy.
3. Add retrieval coverage metrics and dense fallback path for out-of-KG gaps.
4. Split evaluation metrics to isolate retrieval quality from generation quality.
