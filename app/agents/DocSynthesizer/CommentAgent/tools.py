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

from .state import KGNodeData, CommentConfig, CommentPatch, CommentStyle
from app.infrastructure.knowledge_graph.neo4j import KnowledgeGraphProvider
from app.infrastructure.knowledge_graph import queries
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

        query = queries.comment_get_repository()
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

        query = queries.comment_get_node_by_uri()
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

        query = queries.comment_get_nodes_by_uris()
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
            query = queries.comment_get_modified_files()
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

        query = queries.comment_get_file_content()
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

        NOTE: ``is_modified`` is intentionally NOT checked here.  The KG does
        not store that flag, and the upstream caller (DocSynthesizer /
        CommentAgent.generate) already pre-filters the input URIs to modified
        nodes only before invoking this agent.  Every node that reaches this
        method should therefore be treated as eligible for (re-)commenting.

        Rules (in priority order):
        1. Public-only mode + private node → skip
        2. Is public → comment
        3. Complexity >= threshold → comment
        4. Name doesn't reflect purpose → comment
        5. Otherwise → skip

        When ``has_existing_comment`` is True the downstream diff pipeline
        (``scan_existing_comment`` → ``replace_range``) will replace the old
        comment instead of inserting a duplicate.
        """
        summary = node.get("summary", {})
        complexity = summary.get("complexity_score", 1)
        
        # Rule 1: complex nodes always get comments
        if complexity and complexity >= config["complexity_threshold"]:
            return True

        # Rule 2: name doesn't reflect purpose (from SemanticSummary)
        purpose = summary.get("purpose", "")
        if purpose and node.get("name", "").lower() not in purpose.lower():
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

def _find_trailing_inline_comment(line: str, prefixes: tuple[str, ...]) -> Optional[int]:
    """Return column index of an inline comment prefix outside of string literals."""
    in_string: Optional[str] = None
    i = 0
    length = len(line)
    while i < length:
        ch = line[i]
        if in_string:
            if ch == in_string and (i == 0 or line[i - 1] != "\\"):
                in_string = None
            i += 1
            continue
        if ch in ('"', "'"):
            if ch * 3 in line[i:i + 3]:
                in_string = ch * 3
                i += 3
                continue
            in_string = ch
            i += 1
            continue
        for prefix in prefixes:
            if line.startswith(prefix, i) and i > 0:
                return i
        i += 1
    return None


class PatchApplicator:
    """Applies comment patches to file content (in-memory) – fallback method."""

    def apply_patch(
        self,
        file_content: str,
        patch: CommentPatch,
    ) -> str:
        """
        Insert or append a comment at the specified line.

        For inline comments (// ...  # ...):
          - Appends to the END of the target line, separated by two spaces.
          - Any existing trailing inline comment is stripped first to avoid doubles.

        For block/docstring comments:
          - Inserts on a new line BEFORE the target line.
          - For C-style blocks (/** ... */, /* ... */), removes blank lines at
            insertion point and may add one separator line above.
          - For Python docstrings (triple-quoted), does NOT force an empty line
            above, so docstrings can sit cleanly as the first statement in a function/class.
        """
        lines = file_content.split("\n")
        insert_line = patch["insert_at_line"] - 1  # 0-indexed
        
        # Allow append-at-end insertion too (clamp to len instead of len-1)
        insert_line = max(0, min(insert_line, len(lines)))

        comment_text = patch["comment_text"]
        stripped_comment = comment_text.strip()

        is_python_docstring = (
            stripped_comment.startswith('"""') or stripped_comment.startswith("'''")
        )
        is_c_block = (
            stripped_comment.startswith("/**") or stripped_comment.startswith("/*")
        )
        is_block = is_c_block or is_python_docstring
        is_inline = patch.get("comment_style") == "inline" and not is_block

        # ── INLINE: append to the end of the target line ─────────────────────
        if is_inline:
            if insert_line >= len(lines):
                lines.append(comment_text.strip())
                return "\n".join(lines)

            target = lines[insert_line]
            # Strip any existing trailing inline comment first to avoid doubles
            for prefix in ("//", "#", "--"):
                pos = target.find(f"  {prefix}")
                if pos > 0:
                    target = target[:pos]
            lines[insert_line] = target.rstrip() + "  " + comment_text.strip()
            return "\n".join(lines)

        # ── BLOCK/DOCSTRING: insert on a new line before the target ──────────
        
        # Only C-style blocks aggressively trim blank insertion lines
        if is_c_block:
            while insert_line < len(lines) and lines[insert_line].strip() == "":
                lines.pop(insert_line)

        # Detect indent from the target line
        if insert_line < len(lines):
            target = lines[insert_line]
            indent = target[: len(target) - len(target.lstrip())]
        else:
            indent = ""

        # For Python docstrings inserted just after def/class, if the target line 
        # is blank, derive the body indent based on the previous declaration line.
        if is_python_docstring and not indent and insert_line > 0 and insert_line - 1 < len(lines):
            decl = lines[insert_line - 1]
            decl_indent = decl[: len(decl) - len(decl.lstrip())]
            indent_unit = "\t" if decl_indent.startswith("\t") else "    "
            indent = decl_indent + indent_unit

        comment_lines = comment_text.split("\n")
        indented = [
            f"{indent}{cl}" if not cl.startswith(indent) else cl
            for cl in comment_lines
        ]

        # Keep original spacing behavior only for C-style blocks
        if is_c_block:
            # Ensure one blank line above /** (separates from imports/previous code)
            if insert_line > 0 and lines[insert_line - 1].strip() != "":
                indented.insert(0, "")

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

    def scan_existing_comment(
        self,
        file_content: str,
        start_line: int,
        end_line: Optional[int],
        style: str,
        language: str,
    ) -> Optional[Dict[str, Any]]:
        """
        Scan live file content to detect an existing comment for a node.

        Case 1 — block comment ABOVE the element (docstring/block style):
          Walks upward from start_line past blank lines and @annotations to
          find an existing /** ... */ or triple-quote block.
          Returns: {"existing_start": N, "existing_end": M, "inline": False}

        Case 2 — inline comment ON the element's own line (inline style):
          Checks start_line itself for a trailing // or # after code.
          Returns: {"existing_start": N, "existing_end": N, "inline": True}

        Case 3 — inline comments INSIDE the body (inline style, needs end_line):
          Scans every line from start_line to end_line for // or # after code.
          Returns: {"existing_start": first, "existing_end": last, "inline": True}

        Returns None if no existing comment is detected.
        """
        lines = file_content.splitlines()
        total = len(lines)

        block_open_markers  = ("/**", "/*", '"""', "'''", "<!--", "=begin")
        block_close_markers = ("*/", " */", '"""', "'''", "-->", "=end")
        line_prefixes       = ("//", "#", "--")

        # ── Case 1: block comment above element ─────────────────────────────
        if style in ("docstring", "block"):
            
            idx   = max(0, min(start_line - 1, total - 1))
            
            # ── Case 1b: Python docstring INSIDE the body ────────────────────
            # Python docstrings are placed as the first statement *after* the
            # `def` / `class` line, not above it.  The upward scan above will
            # never find them, so we also check the lines immediately following
            # the declaration line (skipping blank lines / decorators).
            if language.lower() == "python":
                fwd = idx + 1  # start AFTER the declaration line itself
                # Skip past any blank lines
                while fwd < total and lines[fwd].strip() == "":
                    fwd += 1
                # fwd now points to the first real statement inside the body
                if fwd < total:
                    first_stmt = lines[fwd].strip()
                    # Check if it's a triple-quoted docstring (single or multi-line)
                    for q in ('"""', "'''"):
                        if first_stmt.startswith(q):
                            # Find the closing quote
                            close_fwd = fwd
                            # Single-line docstring: open and close on same line
                            tail = first_stmt[len(q):]
                            if q in tail:
                                return {
                                    "existing_start": fwd + 1,
                                    "existing_end":   fwd + 1,
                                    "inline": False,
                                }
                            # Multi-line docstring: scan forward for closing quotes
                            close_fwd += 1
                            while close_fwd < total:
                                if q in lines[close_fwd].strip():
                                    return {
                                        "existing_start": fwd + 1,
                                        "existing_end":   close_fwd + 1,
                                        "inline": False,
                                    }
                                close_fwd += 1
                            break
            else:
                check = idx - 1
                while check >= 0:
                    stripped = lines[check].strip()
                    if stripped == "" or stripped.startswith("@"):
                        check -= 1
                        continue
                    if any(stripped == m or stripped.endswith(m) for m in block_close_markers):
                        close_idx = check
                        # Start search one line above the close marker so that
                        # symmetric delimiters like """ don't match themselves.
                        open_idx  = close_idx - 1
                        while open_idx >= 0:
                            s = lines[open_idx].strip()
                            if any(s.startswith(m) for m in block_open_markers):
                                return {
                                    "existing_start": open_idx + 1,
                                    "existing_end":   close_idx + 1,
                                    "inline": False,
                                }
                            open_idx -= 1
                        break
                    if stripped.startswith(line_prefixes):
                        c_end   = check
                        c_start = check
                        while c_start > 0 and lines[c_start - 1].strip().startswith(line_prefixes):
                            c_start -= 1
                        return {
                            "existing_start": c_start + 1,
                            "existing_end":   c_end + 1,
                            "inline": False,
                        }
                    break


        # ── Case 2: inline comment on the element's own line ─────────────────
        if style == "inline" and 1 <= start_line <= total:
            line = lines[start_line - 1].rstrip()
            pos = _find_trailing_inline_comment(line, line_prefixes)
            if pos is not None:
                return {
                    "existing_start": start_line,
                    "existing_end":   start_line,
                    "inline": True,
                    "inline_col": pos,
                }

        # ── Case 3: inline comments anywhere inside the body ─────────────────
        if style == "inline" and end_line is not None:
            body_end    = min(end_line, total)
            first_found = None
            last_found  = None
            for lineno in range(start_line, body_end + 1):
                line = lines[lineno - 1].rstrip()
                pos = _find_trailing_inline_comment(line, line_prefixes)
                if pos is not None:
                    if first_found is None:
                        first_found = lineno
                    last_found = lineno
            if first_found is not None:
                return {
                    "existing_start": first_found,
                    "existing_end":   last_found,
                    "inline": True,
                }

        return None


# ============================================================================
# DiffApplicator – pure Python unified diff application (no unidiff dependency)
# ============================================================================

class DiffApplicator:
    """
    Applies a unified diff to file content using pure Python — no unidiff.

    unidiff throws "Hunk is shorter than expected" when context lines in the
    diff have trailing whitespace differences vs the original file (e.g. a
    blank context line ' \\n' vs the file's bare '\\n').  This implementation
    avoids that entirely by taking context lines directly from the original
    file rather than from the diff string.

    If the diff is malformed or cannot be applied, returns None.
    """

    def apply_diff(self, original_content: str, diff_str: str) -> Optional[str]:
        """
        Apply a unified diff to original_content and return the patched result.

        Parses @@ hunk headers with a regex, then for each hunk:
          - '+' lines are inserted as-is
          - '-' lines are consumed from the original (dropped)
          - ' ' context lines are taken from the original file (not the diff),
            so whitespace differences between diff and file never cause errors.

        Returns patched content string, or None on any error.
        """
        if not diff_str or not diff_str.strip():
            return None

        diff_str = self._strip_markdown_fences(diff_str)

        try:
            import re
            file_lines = original_content.splitlines(keepends=True)
            # Ensure every line ends with \n for consistent slicing
            file_lines = [l if l.endswith('\n') else l + '\n' for l in file_lines]

            # Parse hunks: (src_start_1based, src_len, [(type, value), ...])
            hunks = []
            current = None
            hunk_re = re.compile(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')
            for raw in diff_str.splitlines(keepends=True):
                m = hunk_re.match(raw)
                if m:
                    if current:
                        hunks.append(current)
                    src_start = int(m.group(1))
                    src_len   = int(m.group(2)) if m.group(2) is not None else 1
                    current   = [src_start, src_len, []]
                    continue
                if current is None:
                    continue  # still in --- / +++ headers
                if raw.startswith('+'):
                    val = raw[1:]
                    if not val.endswith('\n'):
                        val += '\n'
                    current[2].append(('+', val))
                elif raw.startswith('-'):
                    current[2].append(('-', None))
                elif raw.startswith(' ') or raw in ('\n', '\r\n'):
                    current[2].append((' ', None))  # sentinel: take from original
                # skip \ no-newline markers and blank diff lines
            if current:
                hunks.append(current)

            if not hunks:
                logger.warning("DiffApplicator: no hunks found in diff")
                return None

            # Apply hunks in reverse so earlier line numbers stay valid
            for src_start, src_len, hunk_lines in reversed(hunks):
                start_idx = src_start - 1  # 0-based
                end_idx   = start_idx + src_len
                orig_slice = file_lines[start_idx:end_idx]

                new_lines = []
                orig_idx  = 0
                for ltype, val in hunk_lines:
                    if ltype == '+':
                        new_lines.append(val)
                    elif ltype == '-':
                        orig_idx += 1   # consume from original, don't emit
                    else:               # context
                        # Take from original to avoid any whitespace mismatch
                        if orig_idx < len(orig_slice):
                            new_lines.append(orig_slice[orig_idx])
                        orig_idx += 1

                file_lines[start_idx:end_idx] = new_lines

            patched = ''.join(file_lines)
            # Restore original trailing-newline convention
            if not original_content.endswith('\n') and patched.endswith('\n'):
                patched = patched[:-1]
            return patched

        except Exception as e:
            logger.error("DiffApplicator: failed to apply diff: %s", e)
            return None

    @staticmethod
    def _strip_markdown_fences(text: str) -> str:
        """Remove markdown code fences (```diff … ```) if present."""
        lines = text.strip().splitlines()
        if lines and lines[0].strip().startswith('```'):
            lines = lines[1:]
        if lines and lines[-1].strip() == '```':
            lines = lines[:-1]
        return '\n'.join(lines) + '\n'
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


# ============================================================================
# EmbeddingRelevanceChecker
# ============================================================================