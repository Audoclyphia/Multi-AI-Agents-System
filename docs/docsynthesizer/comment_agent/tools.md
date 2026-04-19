# Tools Reference — Comment Agent

**Source:** `app/agents/DocSynthesizer/CommentAgent/tools.py`

---

## Overview

The `CommentAgent` relies on deterministic, pre-built tools that interact with the system's Knowledge Graph via `Neo4jKG`. These tools isolate the retrieval logic from the core LLM reasoning nodes, fetching strict, schema-compliant Code Nodes (`NodeKind`, `SemanticSummary`, `metadata_json`). 

Unlike agents that parse live code streams or ASTs directly, the Comment Agent trusts the precomputed facts inside the KG. It uses these facts to understand complex relationships, determine if documentation is already present, decide comment applicability, and apply patching.

All tools are primarily encapsulated within the `CommentKGTool` class.

---

## `CommentKGTool` Class

`CommentKGTool` is initialized with an instance of `KnowledgeGraphProvider` (usually `Neo4jKG`). If no client is passed, it manages a graceful fallback to a mocked internal dataset, allowing off-line logic testing. 

Rather than using inline Cypher queries, all methods in this class import exact deterministic queries from `app/infrastructure/knowledge_graph/queries.py`.

### Methods

#### `get_repository(repository_id: str)`
Fetches core repository metadata at the start of a run. Used to set global run contextual defaults in the state.

- **Parameters**
  - `repository_id` (`str`): The unique name/ID of the target repository.
- **Returns:** A dictionary containing:
  - `uri` (e.g., `repo://my_project`)
  - `language` (the dominant project language determining commenting style defaults)
  - `code_hash`, `summary_purpose`, `summary_feature_domain`

#### `get_node_by_uri(uri: str)`
Resolves a precise location in the code graph (such as a specific Function, Class, Endpoint, etc.).

- **Parameters**
  - `uri` (`str`): Exact node identifier (e.g., `repo://test/src/main.py#CLASS:User`)
- **Returns:** A fully hydrated `KGNodeData` dictionary containing the `code_snippet`, semantic summaries, and internal metrics (`start_line`, `end_line`, `is_public`, `has_existing_comment`).

#### `get_nodes_by_uris(repository_id: str, uris: List[str])`
A batched bulk-fetch method. Optimized to minimize Cypher round-trips for the agent when working off a provided array of identifiers.

- **Parameters**
  - `repository_id` (`str`): Unique repo ID constraint.
  - `uris` (`List[str]`): List of strict string URIs to fetch.
- **Returns:** A `List[KGNodeData]`. Automatically groups resolution and injects mapping details, such as the `cluster_id` mapping if the node belongs to a logical feature cluster.

#### `get_modified_files(repository_id: str)`
Identifies and returns all files within a repository that currently include modified nodes. Critical for delta runs in a CI pipeline where documentation checks should only apply to Git diffs.

- **Parameters**
  - `repository_id` (`str`): Project origin string.
- **Returns:** `List[str]`: An alphabetically ordered list of relative file paths.

#### `get_nodes_for_file(repository_id: str, file_path: str)`
Used for broad file-level documentation sweeps rather than single-symbol overrides. Collects every documentable node belonging to a singular file.

- **Parameters**
  - `repository_id` (`str`): Target repo bounds.
  - `file_path` (`str`): Root-relative path to the file.
- **Returns:** A `List[KGNodeData]` sorted internally by line-number appearance (`start_line` in metadata). Essential for building sequential prompts.

#### `get_file_content(repository_id: str, file_path: str)`
Extremely important utility for the final patching phase. Pulls the absolute raw multi-line file artifact. Since nodes only know their own snippets, the holistic patch engine requires the exact full file layout to anchor changes safely.

- **Parameters**
  - `repository_id` (`str`): Scoped ID.
  - `file_path` (`str`): File mapping string.
- **Returns:** Raw plaintext string containing the file's code.

---

## Validation & Diff Injection

The Comment Agent utilizes deterministic tools for string diffing and patching, preventing the LLM from hallucinating destructive codebase rewrites.

### Standard Patch Workflows
- **`CommentPatch` Mechanism:** Once a comment is approved by the reflection engine, a standard diff-patch is generated containing surrounding context (`start_line`, `end_line`, code text). 
- **Fail-fast application:** If the generated comment diff doesn't seamlessly align via standard patching algorithms on the true source from `get_file_content`, it fails back to memory state recording rather than risking structural corruption of unrelated code snippets.
