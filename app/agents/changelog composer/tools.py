"""
Tools for Changelog Composer Agent.

Tools for:
1. Fetching commits from GitHub (via task payload)
2. Querying Knowledge Graph for file context
3. LLM evaluation, categorization, description
4. Changelog file management
"""

from typing import Any, Optional, Dict, List
import json
import re
from datetime import datetime

from .state import (
    CommitData,
    FileChangeData,
    KGNodeContext,
    ProcessedCommit,
    CommitChangeGroup,
    ChangelogEntry,
    ChangeCategory,
    FormatStyle,
)
from app.infrastructure.knowledge_graph.provider import KnowledgeGraphProvider
from app.domain.enums.KG_Schema.node import Node, NodeKind


class CommitFetcherTool:
    """Extract commit data from task payload (GitHub webhook data)."""
    
    def extract_commit(
        self, 
        task_data: Dict[str, Any]
    ) -> tuple[Optional[CommitData], List[FileChangeData]]:
        """
        Extract the last/latest commit and file changes from task payload.
        
        The task_data comes from a GitHub webhook processed through
        the protobuf message structure. We only process the last commit.
        
        Returns:
            Tuple of (commit, file_changes_list)
        """
        commit: Optional[CommitData] = None
        file_changes: List[FileChangeData] = []
        
        # Extract from update_task (standard webhook flow)
        update_task = task_data.get("update_task", {})
        
        # Get the last commit only
        raw_commits = update_task.get("commits", [])
        if raw_commits:
            # Take the last commit (most recent)
            raw_commit = raw_commits[-1] if isinstance(raw_commits, list) else raw_commits
            if isinstance(raw_commit, dict):
                commit = CommitData(
                    sha=raw_commit.get("sha", ""),
                    message=raw_commit.get("message", ""),
                )
        
        # Process file changes
        raw_changes = update_task.get("changed_files", [])
        for change in raw_changes:
            if isinstance(change, dict):
                status = str(change.get("status", "MODIFIED")).upper()
                filename = change.get("filename", "")
                old_summary = change.get("old_summary")

                file_changes.append(FileChangeData(
                    filename=filename,
                    status=status,
                    summary_purpose=change.get("summary_purpose", ""),
                    old_summary=old_summary,
                ))
        
        return commit, file_changes

    def _extract_author(self, commit: Dict) -> str:
        """Extract author name from commit data."""
        author = commit.get("author", {})
        if isinstance(author, dict):
            return author.get("login") or author.get("name", "Unknown")
        return str(author) if author else "Unknown"


class KnowledgeGraphQueryTool:
    """Query Knowledge Graph for file context using URIs."""
    
    def __init__(self, kg_client: KnowledgeGraphProvider):
        self.kg_client = kg_client
    
    def get_context_for_files(
        self,
        file_paths: List[str],
        repository_id: str,
    ) -> Dict[str, KGNodeContext]:
        """
        Query KG for context about changed files.
        
        Args:
            file_paths: List of file paths that changed
            repository_id: Repository identifier for URI construction
            
        Returns:
            Dict mapping file_path -> KGNodeContext
        """
        context: Dict[str, KGNodeContext] = {}
        
        for file_path in file_paths:
            try:
                # Construct URI pattern for the file
                # URI format: repo://<repo_id>/<file_path>#<signature>
                uri_pattern = f"repo://{repository_id}/{file_path}"
                
                # Query for nodes related to this file
                nodes = self._query_file_nodes(uri_pattern, file_path)
                
                if nodes:
                    # Aggregate context from all related nodes
                    context[file_path] = self._aggregate_node_context(
                        nodes, file_path
                    )
            except Exception:
                # Continue with other files if one fails
                continue
        
        return context
    
    def _query_file_nodes(
        self, 
        uri_pattern: str,
        file_path: str
    ) -> List[Node]:
        """Query KG for nodes matching file path."""
        try:
            # Query by file_path property
            cypher = """
            MATCH (n:KGNode)
            WHERE n.file_path = $file_path OR n.uri CONTAINS $uri_pattern
            RETURN properties(n) AS props
            LIMIT 10
            """
            results = self.kg_client.query(
                cypher, 
                {"file_path": file_path, "uri_pattern": uri_pattern}
            )
            
            nodes = []
            for row in results or []:
                props = row.get("props", {})
                if props:
                    nodes.append(self._props_to_node(props))
            
            return nodes
        except Exception:
            return []
    
    def _props_to_node(self, props: Dict) -> Node:
        """Convert Neo4j properties to Node object."""
        from app.domain.enums.KG_Schema.node import SemanticSummary
        
        summary = None
        if props.get("summary_purpose"):
            summary = SemanticSummary(
                purpose=props.get("summary_purpose", ""),
                feature_domain=props.get("summary_feature_domain", ""),
            )
        
        return Node(
            uri=props.get("uri", ""),
            name=props.get("name", ""),
            kind=props.get("kind", NodeKind.FILE),
            file_path=props.get("file_path", ""),
            summary=summary,
        )
    
    def _aggregate_node_context(
        self, 
        nodes: List[Node],
        file_path: str
    ) -> KGNodeContext:
        """Aggregate context from multiple nodes for a file."""
        purposes = []
        related_uris = []
        
        for node in nodes:
            if node.summary:
                if node.summary.purpose:
                    purposes.append(node.summary.purpose)
            related_uris.append(node.uri)
        
        # Use the most specific purpose (longest usually means more detail)
        main_purpose = max(purposes, key=len) if purposes else ""
        
        return KGNodeContext(
            uri=related_uris[0] if related_uris else "",
            name=file_path.split("/")[-1],
            kind=NodeKind.FILE.value,
            summary_purpose=main_purpose,
        )
    
    def get_related_nodes_by_uri(self, uri: str) -> List[Node]:
        """Get nodes related to a given URI."""
        try:
            return self.kg_client.get_related_nodes(uri)
        except Exception:
            return []


class ChangeEvaluatorTool:
    """Evaluate commits using LLM to determine if worth logging."""
    
    def __init__(self, llm: Optional[Any] = None):
        self.llm = llm
    
    async def evaluate_worth(
        self,
        commit: CommitData,
        file_changes: List[FileChangeData],
        kg_context: Dict[str, KGNodeContext],
    ) -> Dict[str, Any]:
        """
        Evaluate if a commit is worth adding to changelog.
        
        Returns:
            Dict with is_worth_logging, reason, confidence
        """
        from .prompts import SYSTEM_PROMPT, build_worth_evaluation_prompt
        
        # Quick heuristic checks first
        if self._is_obviously_not_worth(commit, file_changes):
            return {
                "is_worth_logging": False,
                "reason": "Merge commit or documentation-only change",
                "confidence": 0.95
            }
        
        if self.llm is None:
            # Default to logging without LLM
            return {
                "is_worth_logging": True,
                "reason": "Default: logging without LLM evaluation",
                "confidence": 0.5
            }
        
        prompt = build_worth_evaluation_prompt(
            commit["message"],
            [dict(f) for f in file_changes],
            {k: dict(v) for k, v in kg_context.items()}
        )
        
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        
        response = await self.llm.ainvoke(messages)
        return self._parse_json_response(response.content, {
            "is_worth_logging": True,
            "reason": "Could not parse response",
            "confidence": 0.5
        })
    
    def _is_obviously_not_worth(
        self, 
        commit: CommitData, 
        file_changes: List[FileChangeData]
    ) -> bool:
        """Quick heuristic check for commits not worth logging."""
        message = commit.get("message", "").lower()
        
        # Merge commits
        if message.startswith("merge"):
            return True
        
        # Revert of revert
        if "revert" in message and "revert" in message[message.index("revert")+6:]:
            return True
        
        # Only documentation/test changes
        all_docs_or_tests = all(
            f.get("filename", "").endswith((".md", ".txt", ".rst")) or
            "test" in f.get("filename", "").lower() or
            f.get("filename", "").startswith("docs/")
            for f in file_changes
        ) if file_changes else False
        
        return all_docs_or_tests
    
    def _parse_json_response(
        self, 
        content: str, 
        default: Dict
    ) -> Dict[str, Any]:
        """Parse JSON from LLM response."""
        try:
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return default


class CommitCategorizerTool:
    """Categorize commits using LLM."""
    
    def __init__(self, llm: Optional[Any] = None):
        self.llm = llm
    
    async def categorize(
        self,
        commit: CommitData,
        file_changes: List[FileChangeData],
        kg_context: Dict[str, KGNodeContext],
    ) -> Dict[str, Any]:
        """
        Categorize a commit into one or more changelog change groups.

        A single commit may contain added files, modified files, and deleted
        files simultaneously.  Each distinct type of change is returned as a
        separate group so the changelog can produce multiple entries (one per
        category section) for a single commit.

        Returns:
            Dict with ``change_groups`` — a list of {category, affected_areas,
            reasoning} dicts, one per distinct change type found.
        """
        from .prompts import SYSTEM_PROMPT, build_categorization_prompt

        # Try heuristic categorization first
        heuristic_result = self._heuristic_categorize(commit, file_changes)
        if heuristic_result and self.llm is None:
            return heuristic_result

        if self.llm is None:
            return {
                "change_groups": [
                    {
                        "category": ChangeCategory.CHANGED.value,
                        "affected_areas": [],
                        "reasoning": "Default categorization without LLM",
                    }
                ]
            }

        prompt = build_categorization_prompt(
            commit["message"],
            [dict(f) for f in file_changes],
            {k: dict(v) for k, v in kg_context.items()}
        )

        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]

        response = await self.llm.ainvoke(messages)
        default = {
            "change_groups": [
                {
                    "category": ChangeCategory.CHANGED.value,
                    "affected_areas": [],
                    "reasoning": "Could not parse response",
                }
            ]
        }
        result = self._parse_json_response(response.content, default)

        # Validate each group's category
        valid_categories = [c.value for c in ChangeCategory]
        for group in result.get("change_groups", []):
            if group.get("category") not in valid_categories:
                group["category"] = ChangeCategory.CHANGED.value

        # Ensure we have at least one group
        if not result.get("change_groups"):
            result["change_groups"] = default["change_groups"]

        return result
    
    def _heuristic_categorize(
        self,
        commit: CommitData,
        file_changes: List[FileChangeData]
    ) -> Optional[Dict]:
        """Quick heuristic categorization that returns multiple change groups.

        Groups are derived from two sources:
        1. Conventional commit prefix / keywords in the message (highest priority).
        2. The actual file statuses (ADDED / DELETED / MODIFIED) so that a commit
           which both adds *and* deletes files produces both an "Added" and a
           "Removed" group.
        """
        message = commit.get("message", "").lower()

        # ── 1. Conventional commit prefix ────────────────────────────────────
        prefix_patterns = {
            r"^feat(\(.+\))?: ": ChangeCategory.ADDED,
            r"^remove(\(.+\))?: ": ChangeCategory.REMOVED,
            r"^refactor(\(.+\))?: ": ChangeCategory.CHANGED,
            r"^perf(\(.+\))?: ": ChangeCategory.CHANGED,
        }

        primary_category: Optional[ChangeCategory] = None
        for pattern, category in prefix_patterns.items():
            if re.match(pattern, message):
                primary_category = category
                break

        # ── 2. Keyword fallback ───────────────────────────────────────────────
        if primary_category is None:
            if any(kw in message for kw in ["add", "new", "create", "implement"]):
                primary_category = ChangeCategory.ADDED
            elif any(kw in message for kw in ["fix", "bug", "issue", "resolve", "update", "change"]):
                primary_category = ChangeCategory.CHANGED
            elif any(kw in message for kw in ["remove", "delete", "drop"]):
                primary_category = ChangeCategory.REMOVED

        # ── 3. Build groups from file statuses ───────────────────────────────
        added_files    = [f for f in file_changes if f.get("status", "").upper() == "ADDED"]
        deleted_files  = [f for f in file_changes if f.get("status", "").upper() == "DELETED"]
        modified_files = [f for f in file_changes if f.get("status", "").upper() == "MODIFIED"]

        groups: List[Dict] = []
        seen_categories: set = set()

        def _add_group(cat: ChangeCategory, reasoning: str) -> None:
            if cat.value not in seen_categories:
                seen_categories.add(cat.value)
                groups.append({
                    "category": cat.value,
                    "affected_areas": [],
                    "reasoning": reasoning,
                })

        # If a conventional/keyword primary category was detected, add it first
        if primary_category is not None:
            _add_group(primary_category, "Matched commit message")

        # Then supplement with file-status-driven groups
        if added_files:
            _add_group(ChangeCategory.ADDED, "New files added in commit")
        if deleted_files:
            _add_group(ChangeCategory.REMOVED, "Files deleted in commit")
        if modified_files:
            _add_group(ChangeCategory.CHANGED, "Files modified in commit")

        if not groups:
            return None

        return {"change_groups": groups}
    
    def _parse_json_response(
        self, 
        content: str, 
        default: Dict
    ) -> Dict[str, Any]:
        """Parse JSON from LLM response."""
        try:
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return default


class DescriptionGeneratorTool:
    """Generate user-friendly descriptions using LLM."""
    
    def __init__(self, llm: Optional[Any] = None):
        self.llm = llm
    
    async def generate_descriptions_for_groups(
        self,
        commit: CommitData,
        change_groups: List[Dict],
        file_changes: List[FileChangeData],
        kg_context: Dict[str, KGNodeContext],
    ) -> List[Dict]:
        """Generate a description for every change group in a commit.

        Each group gets its own call to ``generate_description`` so that the
        wording is specific to what that particular category of change does.

        Returns:
            The same list of groups with a ``description`` key added to each.
        """
        result: List[Dict] = []
        for group in change_groups:
            category = group.get("category", "Changed")
            group_files = self._filter_files_for_category(file_changes, category)
            description = await self.generate_description(
                commit,
                category,
                group_files,
                kg_context,
                group.get("affected_areas", []),
            )
            result.append({**group, "description": description})
        return result

    def _filter_files_for_category(self, file_changes: List[FileChangeData], category: str) -> List[FileChangeData]:
        """Return files relevant to the given change category."""
        cat = category.lower()
        if cat == "added":
            return [f for f in file_changes if f.get("status", "").upper() == "ADDED"]
        if cat == "removed":
            return [f for f in file_changes if f.get("status", "").upper() == "DELETED"]
        if cat == "changed":
            return [f for f in file_changes if f.get("status", "").upper() == "MODIFIED"]
        return file_changes

    def _summary_based_description(self, category: str, file_changes: List[FileChangeData]) -> Optional[str]:
        """Build deterministic descriptions from provided and KG-derived summaries."""
        if not file_changes:
            return None

        cat = category.lower()

        if cat == "added":
            summaries = [f.get("summary_purpose", "").strip() for f in file_changes if f.get("summary_purpose")]
            if summaries:
                return f"Add {summaries[0].rstrip('.')}"
            return f"Add new functionality in {file_changes[0].get('filename', 'updated files')}"

        if cat == "removed":
            summaries = [f.get("summary_purpose", "").strip() for f in file_changes if f.get("summary_purpose")]
            if summaries:
                return f"Remove {summaries[0].rstrip('.')}"
            return f"Remove deprecated functionality from {file_changes[0].get('filename', 'updated files')}"

        if cat == "changed":
            diffs: List[str] = []
            for f in file_changes:
                old_summary = (f.get("old_summary") or "").strip()
                new_summary = (f.get("summary_purpose") or "").strip()
                if old_summary and new_summary and old_summary != new_summary:
                    diffs.append(f"{f.get('filename', 'file')}: from '{old_summary.rstrip('.')}' to '{new_summary.rstrip('.')}'")
                elif new_summary:
                    diffs.append(f"{f.get('filename', 'file')}: {new_summary.rstrip('.')}")

            if diffs:
                return f"Update behavior in {diffs[0]}"
            return f"Update existing functionality in {file_changes[0].get('filename', 'updated files')}"

        return None

    async def generate_description(
        self,
        commit: CommitData,
        category: str,
        file_changes: List[FileChangeData],
        kg_context: Dict[str, KGNodeContext],
        affected_areas: List[str],
    ) -> str:
        """
        Generate a user-friendly changelog description.
        
        Returns:
            Human-readable description string
        """
        from .prompts import SYSTEM_PROMPT, build_description_prompt

        summary_description = self._summary_based_description(category, file_changes)
        if summary_description:
            return summary_description
        
        if self.llm is None:
            # Clean up commit message as description
            return self._clean_commit_message(commit["message"])
        
        prompt = build_description_prompt(
            commit["message"],
            category,
            [dict(f) for f in file_changes],
            {k: dict(v) for k, v in kg_context.items()},
            affected_areas
        )
        
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        
        response = await self.llm.ainvoke(messages)
        result = self._parse_json_response(response.content, {
            "description": self._clean_commit_message(commit["message"]),
            "alternative": ""
        })
        
        return result.get("description", self._clean_commit_message(commit["message"]))
    
    def _clean_commit_message(self, message: str) -> str:
        """Clean up a commit message for changelog use."""
        # Remove conventional commit prefixes
        cleaned = re.sub(r"^(feat|fix|docs|style|refactor|perf|test|chore|ci|build)(\(.+\))?:\s*", "", message)
        
        # Take first line only
        cleaned = cleaned.split("\n")[0].strip()
        
        # Capitalize first letter
        if cleaned:
            cleaned = cleaned[0].upper() + cleaned[1:] if len(cleaned) > 1 else cleaned.upper()
        
        # Remove trailing period if present (we'll add consistently in formatting)
        cleaned = cleaned.rstrip(".")
        
        return cleaned or message
    
    def _parse_json_response(
        self, 
        content: str, 
        default: Dict
    ) -> Dict[str, Any]:
        """Parse JSON from LLM response."""
        try:
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return default


class DuplicateCheckerTool:
    """Check for duplicate entries in changelog."""
    
    def __init__(self, llm: Optional[Any] = None):
        self.llm = llm
    
    async def check_duplicate(
        self,
        entry: Dict[str, Any],
        existing_changelog: str,
    ) -> Dict[str, Any]:
        """
        Check if an entry is a duplicate of existing changelog content.
        
        Returns:
            Dict with is_duplicate, matching_entry, similarity, reason
        """
        from .prompts import SYSTEM_PROMPT, build_duplicate_check_prompt
        
        # Quick check: exact SHA match
        sha = entry.get("sha", "")[:8]
        if sha and sha in existing_changelog:
            return {
                "is_duplicate": True,
                "matching_entry": f"Found commit SHA {sha} in changelog",
                "similarity": 1.0,
                "reason": "Exact commit SHA match"
            }
        
        # Quick check: exact description match
        description = entry.get("description", "")
        if description and description in existing_changelog:
            return {
                "is_duplicate": True,
                "matching_entry": description,
                "similarity": 1.0,
                "reason": "Exact description match"
            }
        
        if self.llm is None or not existing_changelog:
            return {
                "is_duplicate": False,
                "matching_entry": "",
                "similarity": 0.0,
                "reason": "No LLM or empty changelog"
            }
        
        prompt = build_duplicate_check_prompt(entry, existing_changelog)
        
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": prompt},
        ]
        
        response = await self.llm.ainvoke(messages)
        return self._parse_json_response(response.content, {
            "is_duplicate": False,
            "matching_entry": "",
            "similarity": 0.0,
            "reason": "Could not parse response"
        })
    
    def _parse_json_response(
        self, 
        content: str, 
        default: Dict
    ) -> Dict[str, Any]:
        """Parse JSON from LLM response."""
        try:
            if "```json" in content:
                content = content.split("```json")[1].split("```")[0]
            elif "```" in content:
                content = content.split("```")[1].split("```")[0]
            return json.loads(content.strip())
        except Exception:
            return default


class ChangelogFormatterTool:
    """Format and update changelog file."""
    
    def format_changelog(
        self,
        entries: List[ChangelogEntry],
        version: Optional[str],
        format_style: FormatStyle,
        existing_content: str = "",
    ) -> str:
        """
        Format entries into changelog content.
        
        Args:
            entries: List of changelog entries to add
            version: Version string (e.g., "1.2.0") or None for Unreleased
            format_style: Formatting style
            existing_content: Existing changelog content to update
            
        Returns:
            Updated changelog content
        """
        if format_style == FormatStyle.KEEPACHANGELOG:
            return self._format_keepachangelog(entries, version, existing_content)
        elif format_style == FormatStyle.CONVENTIONAL:
            return self._format_conventional(entries, version, existing_content)
        else:
            return self._format_simple(entries, version, existing_content)
    
    def _format_keepachangelog(
        self,
        entries: List[ChangelogEntry],
        version: Optional[str],
        existing_content: str,
    ) -> str:
        """Format in Keep a Changelog style."""
        # Group entries by category
        grouped: Dict[str, List[ChangelogEntry]] = {}
        for entry in entries:
            category = entry.get("category", "Changed")
            if category not in grouped:
                grouped[category] = []
            grouped[category].append(entry)
        
        # Build new version section
        date_str = datetime.now().strftime("%Y-%m-%d")
        version_header = f"## [{version}] - {date_str}" if version else "## [Unreleased]"
        
        section_lines = [version_header, ""]
        
        # Category order per Keep a Changelog
        category_order = ["Added", "Changed", "Deprecated", "Removed", "Fixed", "Security"]
        
        for category in category_order:
            if category in grouped:
                section_lines.append(f"### {category}")
                section_lines.append("")
                for entry in grouped[category]:
                    desc = entry.get("description", "")
                    sha = entry.get("commit_sha", "")[:8]
                    areas = entry.get("affected_areas", [])
                    
                    line = f"- {desc}"
                    if areas:
                        line += f" ({', '.join(areas[:2])})"
                    if sha:
                        line += f" [{sha}]"
                    section_lines.append(line)
                section_lines.append("")
        
        new_section = "\n".join(section_lines)
        
        # Insert into existing content or create new
        if existing_content:
            return self._insert_section(new_section, existing_content)
        else:
            return self._create_new_changelog(new_section)
    
    def _format_conventional(
        self,
        entries: List[ChangelogEntry],
        version: Optional[str],
        existing_content: str,
    ) -> str:
        """Format in conventional changelog style."""
        date_str = datetime.now().strftime("%Y-%m-%d")
        version_str = version or "Unreleased"
        
        lines = [f"# {version_str} ({date_str})", ""]
        
        for entry in entries:
            category = entry.get("category", "changed").lower()
            desc = entry.get("description", "")
            areas = entry.get("affected_areas", [])
            
            scope = f"({areas[0]})" if areas else ""
            lines.append(f"* **{category}**{scope}: {desc}")
        
        lines.append("")
        new_section = "\n".join(lines)
        
        if existing_content:
            return new_section + "\n" + existing_content
        return new_section
    
    def _format_simple(
        self,
        entries: List[ChangelogEntry],
        version: Optional[str],
        existing_content: str,
    ) -> str:
        """Format in simple bullet list style."""
        date_str = datetime.now().strftime("%Y-%m-%d")
        version_str = f"v{version}" if version else "Changes"
        
        lines = [f"## {version_str} - {date_str}", ""]
        
        for entry in entries:
            desc = entry.get("description", "")
            lines.append(f"- {desc}")
        
        lines.append("")
        new_section = "\n".join(lines)
        
        if existing_content:
            return new_section + "\n" + existing_content
        return new_section
    
    def _insert_section(self, new_section: str, existing_content: str) -> str:
        """Insert new section, merging into existing Unreleased section if present."""
        lines = existing_content.split("\n")
        new_lines = new_section.split("\n")
        
        # Check if we're adding to Unreleased and there's already an Unreleased section
        is_unreleased = any("## [Unreleased]" in line for line in new_lines)
        existing_unreleased_idx = -1
        
        for i, line in enumerate(lines):
            if "## [Unreleased]" in line:
                existing_unreleased_idx = i
                break
        
        if is_unreleased and existing_unreleased_idx >= 0:
            # Merge into existing Unreleased section
            # Find where the existing Unreleased section ends (next ## or end)
            section_end = len(lines)
            for i in range(existing_unreleased_idx + 1, len(lines)):
                if lines[i].startswith("## "):
                    section_end = i
                    break
            
            # Extract just the category sections from new content (skip ## header)
            new_categories = []
            for line in new_lines:
                if line.startswith("### ") or (new_categories and not line.startswith("## ")):
                    new_categories.append(line)
            
            # Insert new categories right after ## [Unreleased] header
            insert_at = existing_unreleased_idx + 1
            # Skip blank lines after header
            while insert_at < section_end and not lines[insert_at].strip():
                insert_at += 1
            
            result_lines = (
                lines[:insert_at] + 
                [""] + new_categories + [""] + 
                lines[insert_at:]
            )
            return "\n".join(result_lines)
        
        # No existing Unreleased section, insert before first ## section
        insert_idx = 0
        found_header = False
        
        for i, line in enumerate(lines):
            if line.startswith("# ") and not found_header:
                found_header = True
                continue
            if found_header and line.startswith("## "):
                insert_idx = i
                break
        else:
            insert_idx = len(lines)
        
        result_lines = lines[:insert_idx] + new_lines + [""] + lines[insert_idx:]
        return "\n".join(result_lines)
    
    def _create_new_changelog(self, version_section: str) -> str:
        """Create a new changelog file with header."""
        header = """# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

"""
        return header + version_section


def create_changelog_agent_tools(
    kg_client: Optional[KnowledgeGraphProvider] = None,
    llm: Optional[Any] = None,
) -> Dict[str, Any]:
    """Create tool instances for the Changelog Composer agent."""
    return {
        "commit_fetcher": CommitFetcherTool(),
        "kg_query": KnowledgeGraphQueryTool(kg_client) if kg_client else None,
        "evaluator": ChangeEvaluatorTool(llm),
        "categorizer": CommitCategorizerTool(llm),
        "description_generator": DescriptionGeneratorTool(llm),
        "duplicate_checker": DuplicateCheckerTool(llm),
        "formatter": ChangelogFormatterTool(),
    }
