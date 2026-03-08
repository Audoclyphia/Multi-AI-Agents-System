"""Tools for Comment Agent workflow.

Aligned with the project's KG Node schema:
- Node.uri, Node.name, Node.kind (NodeKind enum)
- Node.summary (SemanticSummary: purpose, feature_domain, complexity_score)
- Node.metadata dict: is_public, complexity_cyclomatic,
  has_existing_comment, is_modified, start_line, end_line
- Node.code_snippet: raw source text
- Node.language: python | typescript | go | …

The Comment Agent does NOT parse code or build ASTs.
These tools query precomputed facts and apply deterministic policy.
"""

from __future__ import annotations

import json
import logging
from typing import Dict, Any, List, Optional

import numpy as np
import unidiff  # for parsing and applying unified diffs

from .state import KGNodeData, CommentConfig, CommentPatch, CommentStyle
from app.infrastructure.knowledge_graph.neo4j import KnowledgeGraphProvider

logger = logging.getLogger(__name__)


# ============================================================================
# Knowledge Graph Query Tool (delegates to Neo4jKG)
# ============================================================================

class CommentKGTool:
    """Queries the Knowledge Graph for code nodes and metadata.

    Delegates all Cypher queries to Neo4jKG in the infrastructure layer.
    Falls back to mock data when no KG client is available.
    """

    def __init__(self, kg_client: KnowledgeGraphProvider = None):
        self.kg_client = kg_client

    # ----------------------------------------------------------------
    # Repository initialization
    # ----------------------------------------------------------------

    def get_repository(self, repository_id: str) -> Optional[Dict[str, Any]]:
        """
        Fetch repository metadata from the KG.
        Used once at initialization to validate and set context.

        Schema: Node with kind='REPOSITORY', uri='repo://<repository_id>'
        """
        if self.kg_client is None:
            return {
                "uri": f"repo://{repository_id}",
                "name": "mock-repo",
                "language": "python",
                "kind": "REPOSITORY",
            }

        query = """
        MATCH (r:KGNode {kind: 'REPOSITORY', uri: $repo_uri})
        RETURN r.uri AS uri,
               r.name AS name,
               r.kind AS kind,
               r.language AS language,
               r.file_path AS file_path,
               r.code_hash AS code_hash,
               r.summary_purpose AS summary_purpose,
               r.summary_feature_domain AS summary_feature_domain,
               r.metadata_json AS metadata_json
        """
        try:
            result = self.kg_client.query(
                query, {"repo_uri": f"repo://{repository_id}"}
            )
            if result and len(result) > 0:
                return dict(result[0])
            return None
        except Exception as exc:
            logger.error(
                "CommentKGTool: failed to fetch repository %s: %s",
                repository_id, exc,
            )
            return None

    # ----------------------------------------------------------------
    # Resolve single node by URI
    # ----------------------------------------------------------------

    def get_node_by_uri(
        self, uri: str
    ) -> Optional[Dict[str, Any]]:
        """
        Fetch a single code node from the KG by its URI.

        Schema: Node label, BELONGS_TO relation to FILE and CLUSTER nodes.
        """

        query = """
        MATCH (n:KGNode {uri: $uri})
        WHERE n.kind IN ['FUNCTION', 'CLASS', 'INTERFACE', 'ENDPOINT', 'FILE']
        OPTIONAL MATCH (n)<-[:CONTAINS]-(f:KGNode {kind: 'FILE'})
        OPTIONAL MATCH (n)-[:BELONGS_TO]->(c:KGNode {kind: 'CLUSTER'})
        RETURN n.uri AS uri,
               n.name AS name,
               n.kind AS kind,
               n.language AS language,
               n.code_snippet AS code_snippet,
               n.code_hash AS code_hash,
               n.file_path AS file_path,
               n.summary_purpose AS summary_purpose,
               n.summary_feature_domain AS summary_feature_domain,
               n.summary_complexity_score AS summary_complexity_score,
               n.metadata_json AS metadata_json
        """
        try:
            result = self.kg_client.query(query, {"uri": uri})
            if result and len(result) > 0:
                row = dict(result[0])
                return self._normalize_query_result(row)
            return None
        except Exception as exc:
            logger.error(
                "CommentKGTool: failed to fetch node %s: %s", uri, exc
            )
            return None

    # ----------------------------------------------------------------
    # Batch resolve multiple URIs
    # ----------------------------------------------------------------

    def get_nodes_by_uris(
        self, repository_id: str, uris: List[str]
    ) -> List[Dict[str, Any]]:
        """
        Batch-fetch multiple nodes by their URIs in a single query.
        """
        if self.kg_client is None:
            mock = self._get_mock_data(repository_id)
            return [r for r in mock.get("rows", []) if r.get("uri") in uris]

        if not uris:
            return []

        query = """
        UNWIND $uris AS target_uri
        MATCH (n:KGNode {uri: target_uri})
        WHERE n.kind IN ['FUNCTION', 'CLASS', 'INTERFACE', 'MODULE', 'ENDPOINT']
        OPTIONAL MATCH (n)-[:BELONGS_TO]->(f:KGNode {kind: 'FILE'})
        OPTIONAL MATCH (n)-[:BELONGS_TO]->(c:KGNode {kind: 'CLUSTER'})
        RETURN n.uri AS uri,
               n.name AS name,
               n.kind AS kind,
               n.language AS language,
               n.code_snippet AS code_snippet,
               n.code_hash AS code_hash,
               COALESCE(f.file_path, n.file_path) AS file_path,
               n.summary_purpose AS summary_purpose,
               n.summary_feature_domain AS summary_feature_domain,
               n.summary_complexity_score AS summary_complexity_score,
               n.metadata_json AS metadata_json,
               c.uri AS cluster_id
        """
        try:
            result = self.kg_client.query(query, {"uris": uris})
            nodes = []
            if result:
                for r in result:
                    row = dict(r)
                    nodes.append(self._normalize_query_result(row))
            return nodes
        except Exception as exc:
            logger.error(
                "CommentKGTool: batch fetch failed for %d URIs: %s",
                len(uris), exc,
            )
            return []

    # ----------------------------------------------------------------
    # Modified files
    # ----------------------------------------------------------------

    def get_modified_files(self, repository_id: str) -> List[str]:
        """Return file paths containing at least one modified node.

        Schema: Node.metadata.is_modified = true, BELONGS_TO → Node(kind='FILE')
        """
        if self.kg_client is None:
            return self._get_mock_data(repository_id).get("modified_files", [])

        query = """
        MATCH (n:KGNode)
        WHERE n.uri STARTS WITH $repo_prefix
          AND n.kind IN ['FUNCTION', 'CLASS', 'INTERFACE', 'MODULE', 'ENDPOINT']
          AND n.metadata_json IS NOT NULL
        OPTIONAL MATCH (n)-[:BELONGS_TO]->(f:KGNode {kind: 'FILE'})
        WITH COALESCE(f.file_path, n.file_path) AS fp
        WHERE fp IS NOT NULL
        RETURN DISTINCT fp AS file_path
        ORDER BY fp
        """
        try:
            result = self.kg_client.query(
                query, {"repo_prefix": f"repo://{repository_id}/"}
            )
            return [r["file_path"] for r in result if r.get("file_path")]
        except Exception as e:
            logger.error("CommentKGTool: get_modified_files failed: %s", e)
            return []

    # ----------------------------------------------------------------
    # Nodes for a file
    # ----------------------------------------------------------------

    def get_nodes_for_file(
        self, repository_id: str, file_path: str
    ) -> List[KGNodeData]:
        """Return all commentable code nodes for a given file.

        Schema: Node-[:BELONGS_TO]->Node(kind='FILE', file_path=...)
        """
        if self.kg_client is None:
            rows = self._get_mock_data(repository_id).get("rows", [])
        else:
            query = """
            MATCH (n:KGNode)-[:BELONGS_TO]->(f:KGNode {kind: 'FILE', file_path: $file_path})
            WHERE n.uri STARTS WITH $repo_prefix
              AND n.kind IN ['FUNCTION', 'CLASS', 'INTERFACE', 'MODULE', 'ENDPOINT']
            OPTIONAL MATCH (n)-[:BELONGS_TO]->(c:KGNode {kind: 'CLUSTER'})
            RETURN n.uri AS uri,
                   n.name AS name,
                   n.kind AS kind,
                   n.language AS language,
                   n.code_snippet AS code_snippet,
                   n.code_hash AS code_hash,
                   f.file_path AS file_path,
                   n.summary_purpose AS summary_purpose,
                   n.summary_feature_domain AS summary_feature_domain,
                   n.summary_complexity_score AS summary_complexity_score,
                   n.metadata_json AS metadata_json,
                   c.uri AS cluster_id
            """
            try:
                result = self.kg_client.query(
                    query,
                    {
                        "repo_prefix": f"repo://{repository_id}/",
                        "file_path": file_path,
                    },
                )
                rows = [dict(r) for r in result] if result else []
            except Exception as e:
                logger.error("CommentKGTool: get_nodes_for_file failed: %s", e)
                rows = []

        nodes: List[KGNodeData] = []
        for row in rows:
            nodes.append(self._normalize_query_result(row))
        nodes.sort(key=lambda n: n.get("metadata", {}).get("start_line", 0))
        return nodes

    # ----------------------------------------------------------------
    # File content
    # ----------------------------------------------------------------

    def get_file_content(
        self, repository_id: str, file_path: str
    ) -> str:
        """Retrieve the current file content from the KG.

        Schema: Node(kind='FILE') stores content in code_snippet.
        """
        if self.kg_client is None:
            return self._get_mock_data(repository_id).get("content", "")

        query = """
        MATCH (f:KGNode {kind: 'FILE', file_path: $file_path})
        WHERE f.uri STARTS WITH $repo_prefix
        RETURN f.code_snippet AS content
        """
        try:
            result = self.kg_client.query(
                query,
                {
                    "repo_prefix": f"repo://{repository_id}/",
                    "file_path": file_path,
                },
            )
            if result and len(result) > 0:
                return result[0].get("content", "") or ""
            return ""
        except Exception as e:
            logger.error("CommentKGTool: get_file_content failed: %s", e)
            return ""

    # ----------------------------------------------------------------
    # Internal helpers
    # ----------------------------------------------------------------

    def _normalize_query_result(self, row: Dict[str, Any]) -> KGNodeData:
        """
        Normalize a flat Cypher query result row into a KGNodeData dict.

        Handles summary fields (returned as separate columns) and
        injects cluster_id into metadata.
        """
        # Build summary dict from flat columns
        summary = {
            "purpose": row.get("summary_purpose", "") or "",
            "feature_domain": row.get("summary_feature_domain", "") or "",
            "complexity_score": row.get("summary_complexity_score"),
        }

        # metadata_json comes from Neo4j as a serialized JSON string;
        # mock data rows carry "metadata" as a plain dict — handle both.
        raw = row.get("metadata_json") or row.get("metadata")
        if isinstance(raw, str):
            try:
                metadata = json.loads(raw)
            except (ValueError, TypeError):
                metadata = {}
        elif isinstance(raw, dict):
            metadata = raw
        else:
            metadata = {}

        # Inject cluster_id into metadata if present
        cluster_id = row.get("cluster_id")
        if cluster_id:
            metadata["cluster_id"] = cluster_id

        return KGNodeData(
            uri=row.get("uri", ""),
            name=row.get("name", ""),
            kind=row.get("kind", "FUNCTION"),
            file_path=row.get("file_path", ""),
            language=row.get("language", ""),
            code_snippet=row.get("code_snippet", ""),
            code_hash=row.get("code_hash", ""),
            summary=summary,
            metadata=metadata,
        )

    # ----------------------------------------------------------------
    # Mock data (no KG client)
    # ----------------------------------------------------------------

    def _get_mock_data(self, repository_id: str) -> Dict[str, Any]:
        """Fallback mock data when no KG client is available."""
        return {
            "modified_files": ["src/auth.py"],
            "rows": [
                {
                    "uri": f"repo://{repository_id}/src/auth.py#login",
                    "name": "login",
                    "kind": "FUNCTION",
                    "file_path": "src/auth.py",
                    "language": "python",
                    "code_snippet": "def login(username, password):\n    ...",
                    "code_hash": "abc123",
                    "summary_purpose": "Handles user authentication",
                    "summary_feature_domain": "Auth",
                    "summary_complexity_score": 3,
                    "metadata": {
                        "has_existing_comment": False,
                        "is_public": True,
                        "complexity_cyclomatic": 8,
                        "is_modified": True,
                        "start_line": 12,
                        "end_line": 30,
                    },
                },
            ],
            "content": "# auth module\ndef login(username, password):\n    ...\n",
        }


# ============================================================================
# Comment Decision Engine (NO LLM — pure rule-based)
# ============================================================================

class CommentDecisionEngine:
    """Determines whether a KG node needs a comment based on metadata only.

    Consumes Node.metadata keys:
    - has_existing_comment (bool)
    - is_modified          (bool)
    - is_public            (bool)
    - complexity_cyclomatic (int)

    And Node.summary.purpose for the name-vs-purpose heuristic.
    """

    def needs_comment(self, node: KGNodeData, config: CommentConfig) -> bool:
        """
        Evaluate whether this node warrants a comment.

        Uses only fields confirmed present in the KG:
          - summary.complexity_score  (LLM-estimated int, always present)
          - summary.purpose           (always present)
          - metadata.start_line       (always present)
          - metadata.http_method/url  (ENDPOINT nodes only)

        Rules (in priority order):
        1. No purpose → skip (nothing meaningful to document)
        2. complexity_score >= threshold → always comment
        3. ENDPOINT node → always comment (public API surface)
        4. Purpose is non-trivial (more than 5 words) → comment
        5. Otherwise → skip
        """
        summary = node.get("summary", {})
        purpose = summary.get("purpose", "").strip()
        complexity_score = summary.get("complexity_score")
        kind = node.get("kind", "")
        threshold = config.get("complexity_threshold", 2)

        # Rule 1: no purpose means nothing to document
        if not purpose:
            return False

        # Rule 2: LLM flagged this as complex enough
        if complexity_score is not None and complexity_score >= threshold:
            return True

        # Rule 3: endpoints are always part of the public API surface
        if kind == "ENDPOINT":
            return True

        # Rule 4: purpose is a real sentence worth preserving as a comment
        if len(purpose.split()) > 5:
            return True

        return False

    def filter_and_sort(
        self, nodes: List[KGNodeData], config: CommentConfig
    ) -> List[KGNodeData]:
        """
        Filter nodes needing comments, then sort by start_line DESCENDING.

        Bottom-to-top ordering ensures line numbers remain valid as we
        insert comments above each node.
        """
        filtered = [n for n in nodes if self.needs_comment(n, config)]
        # start_line lives in metadata
        filtered.sort(
            key=lambda n: n.get("metadata", {}).get("start_line", 0),
            reverse=True,
        )
        return filtered


# ============================================================================
# Comment Style Resolver (unchanged)
# ============================================================================

class CommentStyleResolver:
    """Decides the concrete comment format based on NodeKind + language + config."""

    LANGUAGE_STYLES: Dict[str, Dict[str, str]] = {
        "python": {
            "docstring": '"""{text}"""',
            "inline": "# {text}",
            "block": '"""\n{text}\n"""',
        },
        "javascript": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/**\n * {text}\n */",
        },
        "typescript": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/**\n * {text}\n */",
        },
        "java": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/**\n * {text}\n */",
        },
        "go": {
            "docstring": "// {text}",
            "inline": "// {text}",
            "block": "/*\n{text}\n*/",
        },
        "rust": {
            "docstring": "/// {text}",
            "inline": "// {text}",
            "block": "/*\n{text}\n*/",
        },
        "c": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/*\n{text}\n*/",
        },
        "cpp": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/*\n{text}\n*/",
        },
        "csharp": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/*\n{text}\n*/",
        },
        "ruby": {
            "docstring": "# {text}",
            "inline": "# {text}",
            "block": "=begin\n{text}\n=end",
        },
        "php": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/*\n{text}\n*/",
        },
        "swift": {
            "docstring": "/// {text}",
            "inline": "// {text}",
            "block": "/*\n{text}\n*/",
        },
        "kotlin": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/*\n{text}\n*/",
        },
        "shell": {
            "docstring": "# {text}",
            "inline": "# {text}",
            "block": ": '\n{text}\n'",
        },
        "sql": {
            "docstring": "-- {text}",
            "inline": "-- {text}",
            "block": "/*\n{text}\n*/",
        },
        "html": {
            "docstring": "<!-- {text} -->",
            "inline": "<!-- {text} -->",
            "block": "<!--\n{text}\n-->",
        },
        "xml": {
            "docstring": "<!-- {text} -->",
            "inline": "<!-- {text} -->",
            "block": "<!--\n{text}\n-->",
        },
    }

    # Map NodeKind → preferred default style
    _KIND_TO_STYLE: Dict[str, str] = {
        "FUNCTION": "docstring",
        "CLASS": "docstring",
        "INTERFACE": "docstring",
        "MODULE": "docstring",
        "ENDPOINT": "docstring",
    }

    def resolve_style(self, node: KGNodeData, config: CommentConfig) -> str:
        """Return the concrete style key (docstring / inline / block)."""
        if config["comment_style"] != CommentStyle.AUTO:
            return config["comment_style"].value

        kind = node.get("kind", "FUNCTION")
        return self._KIND_TO_STYLE.get(kind, "inline")

    def _is_line_comment_style(self, lang: str, style: str) -> bool:
        """
        Determine whether the given language and style correspond to a line-based
        comment (e.g., '//', '#', '--') rather than a block comment.
        """
        line_comment_langs = {'go', 'rust', 'shell', 'sql', 'ruby'}
        if lang in line_comment_langs:
            return True
        if style == 'inline':
            return True
        return False

    def _extract_marker(self, template: str) -> str:
        """
        Extract the comment marker from a template like '// {text}' or '# {text}'.
        """
        if '{text}' not in template:
            return ''
        parts = template.split('{text}')
        marker = parts[0]
        return marker

    def format_comment(
        self, text: str, style: str, language: str, indent: str = ""
    ) -> str:
        """
        Wrap raw comment text in the correct syntax for the language.

        Handles both single-line and multi-line raw text, using language-appropriate
        markers. The output is ready to be inserted into the source file at the
        correct indentation level.

        Args:
            text:    Raw comment text (may contain newlines).
            style:   One of "docstring", "inline", or "block".
            language: Programming language (e.g., "python", "go", "typescript").
            indent:  Whitespace to prepend to each line of the final comment.

        Returns:
            Fully formatted comment string.
        """
        lang = language.lower().strip()
        styles = self.LANGUAGE_STYLES.get(lang, self.LANGUAGE_STYLES["python"])
        template = styles.get(style, styles.get("docstring", styles["inline"]))

        def prefix_lines(s: str, marker: str) -> str:
            lines = s.split('\n')
            if marker and not marker.endswith(' '):
                marker += ' '
            prefixed = []
            for line in lines:
                if line == "":
                    prefixed.append(marker.rstrip())
                else:
                    prefixed.append(marker + line)
            return '\n'.join(prefixed)

        # Single-line case
        if '\n' not in text:
            formatted = template.format(text=text)
        else:
            # Multi-line case
            if self._is_line_comment_style(lang, style):
                marker = self._extract_marker(template)
                if marker:
                    formatted = prefix_lines(text, marker)
                else:
                    formatted = template.format(text=text)
            else:
                if lang in ('javascript', 'typescript', 'java', 'c', 'cpp',
                            'csharp', 'php', 'kotlin') and style in ('docstring', 'block'):
                    lines = text.split('\n')
                    body = '\n'.join(f" * {line}" for line in lines)
                    formatted = f"/**\n{body}\n */"
                elif lang == 'python' and style in ('docstring', 'block'):
                    formatted = f'"""{text}"""'
                elif lang in ('html', 'xml') and style in ('docstring', 'block'):
                    formatted = f"<!--\n{text}\n-->"
                elif lang == 'ruby' and style == 'block':
                    formatted = f"=begin\n{text}\n=end"
                elif lang == 'go' and style == 'block':
                    formatted = f"/*\n{text}\n*/"
                else:
                    if '/*' in template and '*/' in template:
                        formatted = f"/*\n{text}\n*/"
                    elif '<!--' in template and '-->' in template:
                        formatted = f"<!--\n{text}\n-->"
                    else:
                        marker = self._extract_marker(template)
                        if marker:
                            formatted = prefix_lines(text, marker)
                        else:
                            formatted = template.format(text=text)

        if indent:
            formatted = '\n'.join(indent + line for line in formatted.split('\n'))

        return formatted


# ============================================================================
# Patch Applicator (kept as fallback)
# ============================================================================

class PatchApplicator:
    """Applies comment patches to file content (in-memory) – fallback method."""

    # Languages that use Javadoc-style block comments (/** ... */)
    _JAVADOC_LANGS = {"java", "kotlin", "javascript", "typescript"}

    def apply_patch(
        self,
        file_content: str,
        patch: CommentPatch,
    ) -> str:
        """Insert a comment at the specified line.

        Blank-line hygiene for Javadoc-style comments (Java, Kotlin, JS, TS):
          - Ensures exactly one blank line *before* the comment block when the
            preceding line is non-empty (e.g. an import or closing brace).
          - Removes any accidental blank line that sits *between* the comment
            block and the element it documents (the line immediately after).
        """
        lines = file_content.split("\n")
        insert_line = patch["insert_at_line"] - 1  # 0-indexed
        insert_line = max(0, min(insert_line, len(lines)))

        if insert_line < len(lines):
            target = lines[insert_line]
            indent = target[: len(target) - len(target.lstrip())]
        else:
            indent = ""

        comment_lines = patch["comment_text"].split("\n")
        indented = [
            f"{indent}{cl}" if not cl.startswith(indent) else cl
            for cl in comment_lines
        ]

        # ── Blank-line hygiene for Javadoc-style comments ──────────────────
        style = patch.get("comment_style", "")
        is_javadoc = style in ("docstring", "block") and patch["comment_text"].strip().startswith("/**")

        if is_javadoc:
            # 1. Ensure a blank line BEFORE the comment (after imports / code).
            #    Only add one if the preceding line is non-empty and not already blank.
            if insert_line > 0 and lines[insert_line - 1].strip() != "":
                indented.insert(0, "")

            # 2. Remove a blank line AFTER the comment block if one exists,
            #    so the Javadoc sits flush against the element it documents.
            after_idx = insert_line + len(indented)
            if after_idx < len(lines) and lines[after_idx].strip() == "":
                lines.pop(after_idx)
        # ────────────────────────────────────────────────────────────────────

        for i, cl in enumerate(indented):
            lines.insert(insert_line + i, cl)

        return "\n".join(lines)

    def replace_range(
        self,
        file_content: str,
        start_line: int,
        end_line: int,
        new_text: str,
    ) -> str:
        """
        Replace a range of lines (start_line to end_line) with new_text.
        """
        lines = file_content.split("\n")
        start_idx = max(0, start_line - 1)
        end_idx = min(len(lines) - 1, end_line - 1)

        if start_idx > end_idx or start_idx >= len(lines):
            return file_content

        indent = lines[start_idx][: len(lines[start_idx]) - len(lines[start_idx].lstrip())]

        new_lines = new_text.split("\n")
        indented_new = [
            f"{indent}{line}" if not line.startswith(indent) else line
            for line in new_lines
        ]

        result = lines[:start_idx] + indented_new + lines[end_idx + 1:]
        return "\n".join(result)

    def apply_patches(
        self, file_content: str, patches: List[CommentPatch]
    ) -> str:
        """Apply multiple patches. Assumes patches are sorted bottom-to-top."""
        content = file_content
        for patch in patches:
            content = self.apply_patch(content, patch)
        return content


# ============================================================================
# DiffApplicator – applies unified diffs using unidiff library
# ============================================================================

class DiffApplicator:
    """
    Applies a unified diff to file content using the unidiff library for
    parsing and a manual hunk-application algorithm.

    If the diff is malformed or cannot be applied, returns None.
    """

    # ----------------------------------------------------------------
    # Public API
    # ----------------------------------------------------------------

    def apply_diff(self, original_content: str, diff_str: str) -> Optional[str]:
        """
        Apply the given unified diff to the original content.

        Args:
            original_content: The original file content as a string.
            diff_str: A unified diff string (like from ``git diff``).

        Returns:
            The patched content as a string, or None if the diff could not be applied.
        """
        if not diff_str or not diff_str.strip():
            return None

        # LLMs often wrap output in markdown fences — strip them.
        diff_str = self._strip_markdown_fences(diff_str)

        # Ensure the diff has --- / +++ headers (required by unidiff).
        diff_str = self._ensure_diff_headers(diff_str)

        try:
            patch_set = unidiff.PatchSet(diff_str)

            if not patch_set:
                logger.warning("DiffApplicator: no patches found in diff")
                return None

            patched_file = patch_set[0]
            lines = original_content.splitlines(keepends=True)

            # Apply hunks in *reverse* order so earlier line numbers stay valid.
            for hunk in reversed(list(patched_file)):
                # hunk.source_start is 1-based.
                src_start = hunk.source_start - 1  # convert to 0-based index
                src_len = hunk.source_length

                new_lines: List[str] = []
                for line in hunk:
                    value = line.value
                    # Ensure every line ends with a newline for consistency.
                    if not value.endswith('\n'):
                        value += '\n'

                    if line.line_type == '+':
                        new_lines.append(value)
                    elif line.line_type == ' ':
                        new_lines.append(value)
                    # '-' lines are removed (not added to new_lines)

                lines[src_start:src_start + src_len] = new_lines

            patched_content = ''.join(lines)
            # Preserve the original trailing-newline convention.
            if not original_content.endswith('\n') and patched_content.endswith('\n'):
                patched_content = patched_content[:-1]
            return patched_content

        except Exception as e:
            logger.error("DiffApplicator: failed to apply diff: %s", e)
            return None

    # ----------------------------------------------------------------
    # Helpers
    # ----------------------------------------------------------------

    @staticmethod
    def _strip_markdown_fences(text: str) -> str:
        """Remove markdown code fences (```diff … ```) that LLMs love to add."""
        lines = text.strip().splitlines()
        if lines and lines[0].strip().startswith('```'):
            lines = lines[1:]
        if lines and lines[-1].strip() == '```':
            lines = lines[:-1]
        return '\n'.join(lines) + '\n'

    @staticmethod
    def _ensure_diff_headers(diff_str: str) -> str:
        """Prepend generic --- / +++ headers if the diff is missing them.

        ``unidiff.PatchSet`` requires these to parse correctly.
        """
        lines = diff_str.splitlines(keepends=True)
        has_minus = any(l.startswith('--- ') for l in lines)
        has_plus = any(l.startswith('+++ ') for l in lines)
        if has_minus and has_plus:
            return diff_str
        # Insert headers right before the first @@ line.
        result: List[str] = []
        headers_inserted = False
        for l in lines:
            if not headers_inserted and l.startswith('@@'):
                result.append('--- a/file\n')
                result.append('+++ b/file\n')
                headers_inserted = True
            result.append(l)
        if not headers_inserted:
            # No @@ found — prepend headers at the top as a last resort.
            result = ['--- a/file\n', '+++ b/file\n'] + lines
        return ''.join(result)

class EmbeddingRelevanceChecker:
    """Checks semantic relevance between a generated comment and a reference text
    using a sentence-transformers embedding model.

    Usage:
        checker = EmbeddingRelevanceChecker("all-MiniLM-L6-v2")
        score = checker.similarity("Calculates sums.", "Computes addition.")
        is_ok = checker.is_relevant("Calculates sums.", "Computes addition.", threshold=0.5)
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2", model: object = None):
        self._model = model
        self._model_name = model_name

    @property
    def model(self):
        """Lazy-load the embedding model on first use."""
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                logger.info("Loading embedding model: %s", self._model_name)
                self._model = SentenceTransformer(self._model_name)
                logger.info("Embedding model loaded successfully.")
            except ImportError:
                raise ImportError(
                    "sentence-transformers is required for semantic relevance checks. "
                    "Install with: pip install sentence-transformers"
                )
        return self._model

    def encode(self, text: str) -> np.ndarray:
        """Encode a single text into an embedding vector."""
        return self.model.encode(text, convert_to_numpy=True)

    def similarity(self, text_a: str, text_b: str) -> float:
        """Compute cosine similarity between two texts."""
        vec_a = self.encode(text_a)
        vec_b = self.encode(text_b)
        dot = np.dot(vec_a, vec_b)
        norm = np.linalg.norm(vec_a) * np.linalg.norm(vec_b)
        if norm == 0:
            return 0.0
        return float(dot / norm)

    def is_relevant(
        self, comment: str, reference: str, threshold: float = 0.5
    ) -> tuple[bool, float]:
        """Check if a comment is semantically relevant to a reference text.

        Args:
            comment: The generated comment text.
            reference: The reference text (e.g., KG summary purpose).
            threshold: Minimum cosine similarity to pass.

        Returns:
            Tuple of (is_relevant: bool, similarity_score: float).
        """
        score = self.similarity(comment, reference)
        return score >= threshold, score
# ============================================================================
# Tool Factory
# ============================================================================

def create_comment_tools(kg_client: KnowledgeGraphProvider= None) -> Dict[str, Any]:
    """
    Create all tools needed for comment generation.

    Args:
        kg_client: Knowledge graph client (Neo4jKG instance or None for mock)

    Returns:
        Dictionary of tool instances
    """
    return {
        "kg_tool": CommentKGTool(kg_client),
        "decision_engine": CommentDecisionEngine(),
        "style_resolver": CommentStyleResolver(),
        "patch_applicator": PatchApplicator(),
        "diff_applicator": DiffApplicator(),
        "relevance_checker": EmbeddingRelevanceChecker(),
    }