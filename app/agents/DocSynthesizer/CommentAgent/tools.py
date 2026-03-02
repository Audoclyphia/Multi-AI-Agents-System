"""Tools for Comment Agent workflow.

Aligned with the project's KG Node schema:
- Node.uri, Node.name, Node.kind (NodeKind enum)
- Node.summary (SemanticSummary: purpose, feature_domain)
- Node.metadata dict: is_public, complexity_cyclomatic,
  has_existing_comment, is_modified, start_line, end_line
- Node.code_snippet: raw source text
- Node.language: python | typescript | go | …

The Comment Agent does NOT parse code or build ASTs.
These tools query precomputed facts and apply deterministic policy.
"""

from __future__ import annotations

import logging
from typing import Dict, Any, List, Optional

from .state import KGNodeData, CommentConfig, CommentPatch, CommentStyle
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG

logger = logging.getLogger(__name__)


# ============================================================================
# Knowledge Graph Query Tool (delegates to Neo4jKG)
# ============================================================================

class CommentKGTool:
    """Queries the Knowledge Graph for code nodes and metadata.

    Delegates all Cypher queries to Neo4jKG in the infrastructure layer.
    Falls back to mock data when no KG client is available.
    """

    def __init__(self, kg_client: Optional[Neo4jKG] = None):
        self.kg_client = kg_client

    # ----------------------------------------------------------------
    # Modified files
    # ----------------------------------------------------------------

    async def get_modified_files(self, repository_id: str) -> List[str]:
        """Return file paths containing at least one modified node."""
        if self.kg_client is None:
            return self._get_mock_data(repository_id).get("modified_files", [])
        try:
            return self.kg_client.get_modified_files(repository_id)
        except Exception as e:
            logger.error("CommentKGTool: get_modified_files failed: %s", e)
            return []

    # ----------------------------------------------------------------
    # Nodes for a file
    # ----------------------------------------------------------------

    async def get_nodes_for_file(
        self, repository_id: str, file_path: str
    ) -> List[KGNodeData]:
        """Return all commentable code nodes for a given file."""
        if self.kg_client is None:
            rows = self._get_mock_data(repository_id).get("rows", [])
        else:
            try:
                rows = self.kg_client.get_nodes_for_file(repository_id, file_path)
            except Exception as e:
                logger.error("CommentKGTool: get_nodes_for_file failed: %s", e)
                rows = []

        nodes: List[KGNodeData] = []
        for row in rows:
            # summary may come back as a dict or a serialised SemanticSummary
            summary_raw = row.get("summary")
            if summary_raw is None:
                summary_raw = {}
            elif hasattr(summary_raw, "dict"):
                # Pydantic model → dict
                summary_raw = summary_raw.dict()

            metadata_raw = row.get("metadata") or {}

            nodes.append(
                KGNodeData(
                    uri=row.get("uri", ""),
                    name=row.get("name", ""),
                    kind=row.get("kind", "FUNCTION"),
                    file_path=row.get("file_path", file_path),
                    language=row.get("language", ""),
                    code_snippet=row.get("code_snippet", ""),
                    code_hash=row.get("code_hash", ""),
                    summary=summary_raw,
                    metadata=metadata_raw,
                )
            )
        return nodes

    # ----------------------------------------------------------------
    # File content
    # ----------------------------------------------------------------

    async def get_file_content(
        self, repository_id: str, file_path: str
    ) -> str:
        """Retrieve the current file content from the KG."""
        if self.kg_client is None:
            return self._get_mock_data(repository_id).get("content", "")
        try:
            return self.kg_client.get_file_content(repository_id, file_path)
        except Exception as e:
            logger.error("CommentKGTool: get_file_content failed: %s", e)
            return ""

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
                    "summary": {"purpose": "Handles user authentication", "feature_domain": "Auth"},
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

        Rules (in priority order):
        1. Already commented + NOT modified → skip
        2. Public-only mode + private node → skip
        3. Is public → comment
        4. Complexity >= threshold → comment
        5. Name doesn't reflect purpose → comment
        6. Otherwise → skip
        """
        meta = node.get("metadata", {})

        has_existing = meta.get("has_existing_comment", False)
        is_modified = meta.get("is_modified", False)
        is_public = meta.get("is_public", True)
        complexity = meta.get("complexity_cyclomatic", 1)

        # Rule 1: already commented and unchanged → skip
        if has_existing and not is_modified:
            return False

        # Rule 2: user only wants public nodes commented
        if config["comment_public_only"] and not is_public:
            return False

        # Rule 3: public nodes always get comments
        if is_public:
            return True

        # Rule 4: complex nodes always get comments
        if complexity >= config["complexity_threshold"]:
            return True

        # Rule 5: name doesn't reflect purpose (from SemanticSummary)
        summary = node.get("summary", {})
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
# Comment Style Resolver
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
        "METHOD": "docstring",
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
        Determine whether the given language and style correspond to a line‑based
        comment (e.g., '//', '#', '--') rather than a block comment.
        """
        # These languages use line comments for docstrings and inline styles
        line_comment_langs = {'go', 'rust', 'shell', 'sql', 'ruby'}
        if lang in line_comment_langs:
            return True
        # For others, inline is line-based, docstring may be block
        if style == 'inline':
            return True
        # Python docstring is block (triple quotes)
        return False

    def _extract_marker(self, template: str) -> str:
        """
        Extract the comment marker from a template like '// {text}' or '# {text}'.
        Returns the marker including any trailing space (if present).
        """
        if '{text}' not in template:
            return ''
        parts = template.split('{text}')
        # The marker is whatever comes before {text}
        marker = parts[0]
        # If marker ends with a space, keep it; otherwise we'll add one later
        return marker

    def format_comment(
        self, text: str, style: str, language: str, indent: str = ""
    ) -> str:
        """
        Wrap raw comment text in the correct syntax for the language.

        Handles both single‑line and multi‑line raw text, using language‑appropriate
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

        # Helper: prefix every line of a string with a marker
        def prefix_lines(s: str, marker: str) -> str:
            lines = s.split('\n')
            # If marker doesn't end with a space, add one for readability
            if marker and not marker.endswith(' '):
                marker += ' '
            prefixed = []
            for line in lines:
                if line == "":
                    # Empty line: just the marker (stripped of trailing space)
                    prefixed.append(marker.rstrip())
                else:
                    prefixed.append(marker + line)
            return '\n'.join(prefixed)

        # ----- Single‑line case -----
        if '\n' not in text:
            formatted = template.format(text=text)
        else:
            # ----- Multi‑line case -----
            # Determine if this style is line‑based (each line needs a marker)
            if self._is_line_comment_style(lang, style):
                marker = self._extract_marker(template)
                if marker:
                    formatted = prefix_lines(text, marker)
                else:
                    # Fallback: use template as is (may produce incorrect result,
                    # but should not happen for line‑based styles)
                    formatted = template.format(text=text)
            else:
                # Block‑based style: embed text inside block markers
                # For Javadoc‑like templates, we need to insert * per line
                if lang in ('javascript', 'typescript', 'java', 'c', 'cpp',
                            'csharp', 'php', 'kotlin') and style in ('docstring', 'block'):
                    lines = text.split('\n')
                    body = '\n'.join(f" * {line}" for line in lines)
                    formatted = f"/**\n{body}\n */"
                elif lang == 'python' and style in ('docstring', 'block'):
                    # Triple quotes – just embed
                    formatted = f'"""{text}"""'
                elif lang in ('html', 'xml') and style in ('docstring', 'block'):
                    formatted = f"<!--\n{text}\n-->"
                elif lang == 'ruby' and style == 'block':
                    formatted = f"=begin\n{text}\n=end"
                elif lang == 'go' and style == 'block':
                    formatted = f"/*\n{text}\n*/"
                else:
                    # Generic block: try to split template and insert text
                    # This is a best effort for unknown cases
                    if '/*' in template and '*/' in template:
                        # Assume block comment
                        formatted = f"/*\n{text}\n*/"
                    elif '<!--' in template and '-->' in template:
                        formatted = f"<!--\n{text}\n-->"
                    else:
                        # Fallback to line comments
                        marker = self._extract_marker(template)
                        if marker:
                            formatted = prefix_lines(text, marker)
                        else:
                            formatted = template.format(text=text)

        # ----- Apply indentation to every line -----
        if indent:
            formatted = '\n'.join(indent + line for line in formatted.split('\n'))

        return formatted


# ============================================================================
# Patch Applicator
# ============================================================================

class PatchApplicator:
    """Applies comment patches to file content (in-memory)."""

    def apply_patch(
        self,
        file_content: str,
        patch: CommentPatch,
    ) -> str:
        """Insert a comment at the specified line (original behaviour)."""
        lines = file_content.split("\n")
        insert_line = patch["insert_at_line"] - 1  # 0-indexed
        insert_line = max(0, min(insert_line, len(lines)))

        # Detect indentation from the target line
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

        for i, cl in enumerate(indented):
            lines.insert(insert_line + i, cl)

        return "\n".join(lines)

    def replace_range(
        self,
        file_content: str,
        start_line: int,          # 1‑based, inclusive
        end_line: int,            # 1‑based, inclusive
        new_text: str,
    ) -> str:
        """
        Replace a range of lines (start_line to end_line) with new_text.
        The new_text is inserted as whole lines, preserving the original
        indentation of the first line of the range.
        """
        lines = file_content.split("\n")
        start_idx = max(0, start_line - 1)
        end_idx = min(len(lines) - 1, end_line - 1)

        if start_idx > end_idx or start_idx >= len(lines):
            return file_content  # invalid range

        # Determine indentation from the first line of the range
        indent = lines[start_idx][: len(lines[start_idx]) - len(lines[start_idx].lstrip())]

        # Split the new_text into lines and apply indentation
        new_lines = new_text.split("\n")
        indented_new = [
            f"{indent}{line}" if not line.startswith(indent) else line
            for line in new_lines
        ]

        # Build the result: lines before range + indented new lines + lines after range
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
# Tool Factory
# ============================================================================

def create_comment_tools(kg_client: Optional[Neo4jKG] = None) -> Dict[str, Any]:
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
    }