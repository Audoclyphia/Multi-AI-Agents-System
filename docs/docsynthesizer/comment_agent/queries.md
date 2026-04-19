# Comment Agent Cypher Queries Report

This report outlines the central Cypher queries used by the `CommentAgent`, their specific integration points within the codebase, and the data they retrieve from the Neo4j Knowledge Graph (KG).

All these queries are defined in `app/infrastructure/knowledge_graph/queries.py` and are primarily consumed by `app/agents/DocSynthesizer/CommentAgent/tools.py` within the `CommentKGTool` class.

---

## 1. `comment_get_repository`
* **Where it is used:** `CommentKGTool.get_repository(repository_id)`
* **Purpose:** Fetches repository-level metadata to validate the repository setup and determine system-wide context (like predominant language) before the agent runs.
* **Outputs / Returned Columns:**
  * `uri`: Stable URI of the repository (e.g., `repo://owner/name`)
  * `name`: Repository short name
  * `kind`: Node kind (always `'REPOSITORY'`)
  * `language`: Primary programming language
  * `file_path`: Root path reference
  * `code_hash`: Hash of the repository node
  * `summary_purpose`: High-level purpose summary of the repo
  * `summary_feature_domain`: The technical domain of the repository
  * `metadata_json`: Additional unstructured repository metadata

## 2. `comment_get_node_by_uri`
* **Where it is used:** `CommentKGTool.get_node_by_uri(uri)`
* **Purpose:** Resolves a single specific code node (Function, Class, Interface, Endpoint, or File) via its exact URI to inspect it for generating an isolated comment.
* **Outputs / Returned Columns:**
  * `uri`, `name`, `kind`, `language`, `code_hash`, `file_path`
  * `code_snippet`: The raw source code of the specific node.
  * `summary_purpose`, `summary_feature_domain`, `summary_complexity_score`
  * `metadata_json`: Crucial component dictating `start_line`, `end_line`, `is_public`, and `has_existing_comment`.

## 3. `comment_get_nodes_by_uris`
* **Where it is used:** `CommentKGTool.get_nodes_by_uris(repository_id, uris)`
* **Purpose:** Performs a batch resolution of multiple specific code target URIs in a single round-trip. Useful when the agent is handed a list of exact symbols to comment.
* **Outputs / Returned Columns:**
  * Same base attributes as the single node query (`uri`, `name`, `kind`, `language`, `code_snippet`, etc.)
  * `cluster_id`: The URI of the logical code cluster the node belongs to (retrieved via `BELONGS_TO` relation).
  * *Note: Coalesces `file_path` by checking the parent FILE node if the item itself lacks it.*

## 4. `comment_get_modified_files`
* **Where it is used:** `CommentKGTool.get_modified_files(repository_id)`
* **Purpose:** Finds all files that contain at least one modified code node. This is used in differential/delta runs where the agent only comments on recently altered code.
* **Outputs / Returned Columns:**
  * `file_path`: A distinct list of relative paths for files containing modified commentable nodes. Ordered alphabetically.

## 5. `comment_get_nodes_for_file`
* **Where it is used:** `CommentKGTool.get_nodes_for_file(repository_id, file_path)`
* **Purpose:** Retrieves all commentable structural code nodes (Functions, Classes, Interfaces, Modules, Endpoints) that reside inside a specific file. Used when doing a broader file-level documentation sweep.
* **Outputs / Returned Columns:**
  * `uri`, `name`, `kind`, `language`, `code_snippet`, `code_hash`, `file_path`
  * `summary_purpose`, `summary_feature_domain`, `summary_complexity_score`, `metadata_json`
  * `cluster_id`: URI representing the domain/cluster the function belongs to.

## 6. `comment_get_file_content`
* **Where it is used:** `CommentKGTool.get_file_content(repository_id, file_path)`
* **Purpose:** Pulls the complete, raw, up-to-date source code of a specified file. Used by the agent to construct an accurate line-by-line patch/diff when injecting freshly generated comments back into the code.
* **Outputs / Returned Columns:**
  * `content` (`f.code_snippet`): The raw string contents of the entire file.

---