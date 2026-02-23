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

logger = logging.getLogger(__name__)

# Node kinds that are commentable (subset of NodeKind enum)
_COMMENTABLE_KINDS = {"FUNCTION", "CLASS", "METHOD", "INTERFACE", "MODULE"}


# ============================================================================
# Knowledge Graph Query Tool
# ============================================================================

class CommentKGTool:
    """Queries the Knowledge Graph for code nodes and metadata.

    Queries use the project's actual node labels (NodeKind values)
    and property names (uri, name, kind, code_snippet, etc.).
    """

    def __init__(self, kg_client: Optional[Any] = None):
        self.kg_client = kg_client

    async def execute(self, query: str, repository_id: str) -> Dict[str, Any]:
        """Execute a Cypher query against the KG."""
        if self.kg_client is None:
            return self._get_mock_data(repository_id)
        try:
            result = await self.kg_client.execute_query(query)
            return result
        except Exception as e:
            logger.error("CommentKGTool: query failed: %s", e)
            return {"error": str(e), "data": {}}

    # ----------------------------------------------------------------
    # Modified files
    # ----------------------------------------------------------------

    async def get_modified_files(self, repository_id: str) -> List[str]:
        """Return file paths containing at least one modified node.

        The ``is_modified`` flag is set by the KG diff engine upstream.
        We query FILE nodes whose children have ``is_modified = true``.
        """
        query = f"""
        MATCH (r:REPOSITORY {{id: '{repository_id}'}})-[:CONTAINS]->(f:FILE)
              -[:CONTAINS]->(n)
        WHERE n.is_modified = true
        RETURN collect(DISTINCT f.file_path) as modified_files
        """
        result = await self.execute(query, repository_id)
        return result.get("modified_files", [])

    # ----------------------------------------------------------------
    # Nodes for a file
    # ----------------------------------------------------------------

    async def get_nodes_for_file(
        self, repository_id: str, file_path: str
    ) -> List[KGNodeData]:
        """Return all commentable code nodes for a given file.

        Returns nodes with kind in {FUNCTION, CLASS, METHOD, INTERFACE, MODULE}.
        Properties map directly to the project's ``Node`` Pydantic model.
        """
        kind_list = ", ".join(f"'{k}'" for k in _COMMENTABLE_KINDS)
        query = f"""
        MATCH (r:REPOSITORY {{id: '{repository_id}'}})-[:CONTAINS]->(f:FILE {{file_path: '{file_path}'}})
              -[:CONTAINS]->(n)
        WHERE n.kind IN [{kind_list}]
        RETURN n.uri           AS uri,
               n.name          AS name,
               n.kind          AS kind,
               n.file_path     AS file_path,
               n.language      AS language,
               n.code_snippet  AS code_snippet,
               n.code_hash     AS code_hash,
               n.summary       AS summary,
               n.metadata      AS metadata
        ORDER BY n.metadata.start_line
        """
        result = await self.execute(query, repository_id)
        rows = result.get("rows", [])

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
        query = f"""
        MATCH (r:REPOSITORY {{id: '{repository_id}'}})-[:CONTAINS]->(f:FILE {{file_path: '{file_path}'}})
        RETURN f.content AS content
        """
        result = await self.execute(query, repository_id)
        return result.get("content", "")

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
        "typescript": {
            "docstring": "/**\n * {text}\n */",
            "inline": "// {text}",
            "block": "/**\n * {text}\n */",
        },
        "javascript": {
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
            "block": "// {text}",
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

    def resolve_style(
        self, node: KGNodeData, config: CommentConfig
    ) -> str:
        """Return the concrete style key (docstring / inline / block)."""
        if config["comment_style"] != CommentStyle.AUTO:
            return config["comment_style"].value

        kind = node.get("kind", "FUNCTION")
        return self._KIND_TO_STYLE.get(kind, "inline")

    def format_comment(
        self, text: str, style: str, language: str, indent: str = ""
    ) -> str:
        """Wrap raw comment text in the correct syntax for the language."""
        lang_styles = self.LANGUAGE_STYLES.get(
            language, self.LANGUAGE_STYLES["python"]
        )
        template = lang_styles.get(style, lang_styles["docstring"])

        # Handle multi-line for block / docstring
        if style in ("block", "docstring") and "\n" in text:
            if language == "python":
                formatted = f'"""\n{text}\n"""'
            else:
                lines = text.split("\n")
                body = "\n".join(f" * {line}" for line in lines)
                formatted = f"/**\n{body}\n */"
        else:
            formatted = template.format(text=text)

        # Apply indentation
        if indent:
            formatted = "\n".join(
                f"{indent}{line}" for line in formatted.split("\n")
            )
        return formatted


# ============================================================================
# Patch Applicator
# ============================================================================

class PatchApplicator:
    """Applies comment patches to file content (in-memory).

    Patches are applied bottom-to-top so earlier line numbers remain valid.
    """

    def apply_patch(
        self,
        file_content: str,
        patch: CommentPatch,
    ) -> str:
        """Insert a comment at the specified line."""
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

def create_comment_tools(kg_client: Optional[Any] = None) -> Dict[str, Any]:
    """
    Create all tools needed for comment generation.

    Args:
        kg_client: Knowledge graph client (Neo4jService or compatible)

    Returns:
        Dictionary of tool instances
    """
    return {
        "kg_tool": CommentKGTool(kg_client),
        "decision_engine": CommentDecisionEngine(),
        "style_resolver": CommentStyleResolver(),
        "patch_applicator": PatchApplicator(),
    }