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
    KGNodeContext,
    ChangelogEntry,
    ChangeCategory,
    FormatStyle,
)
from app.infrastructure.knowledge_graph.provider import KnowledgeGraphProvider
from app.domain.enums.KG_Schema.node import Node, NodeKind


def _serialize_kg_context_for_prompt(
    kg_context: Dict[str, KGNodeContext],
) -> Dict[str, Dict[str, Any]]:
    """Normalize KG context for prompt builders expecting filename/status keys."""
    serialized: Dict[str, Dict[str, Any]] = {}
    for uri, context in kg_context.items():
        normalized = dict(context)
        normalized.setdefault("filename", normalized.get("name") or uri)
        normalized.setdefault("status", "MODIFIED")
        serialized[uri] = normalized
    return serialized


class CommitFetcherTool:
    """Extract commit data from task payload (GitHub webhook data)."""
    
    def extract_commit(
        self, 
        task_data: Dict[str, Any]
    ) -> tuple[Optional[CommitData], List[str], List[Node], List[Node]]:
        """
        Extract commit data and aggregate file changes from all commits in the task payload.
        
        The task_data comes from a GitHub webhook processed through
        the protobuf message structure. We process and combine all commits.
        
        Returns:
            Tuple of (commit, added_uris, modified_nodes, deleted_nodes)
        """
        commit: Optional[CommitData] = None
        config_data = task_data.get("config", {}) if isinstance(task_data.get("config"), dict) else {}
        
        # Get all commits
        raw_commits = task_data.get("commits", [])
        if raw_commits:
            messages = []
            shas = []
            for raw_commit in (raw_commits if isinstance(raw_commits, list) else [raw_commits]):
                if isinstance(raw_commit, dict):
                    msg = str(raw_commit.get("message") or "").strip()
                    sha_val = str(raw_commit.get("sha") or "").strip()
                    if msg:
                        messages.append(msg)
                    if sha_val:
                        shas.append(sha_val)
                else:
                    msg = str(raw_commit).strip()
                    if msg:
                        messages.append(msg)
            
            if messages:
                if len(messages) == 1:
                    merged_message = messages[0]
                else:
                    merged_message = "\n".join(f"- {m}" for m in messages)
            else:
                merged_message = ""
                
            merged_sha = shas[-1] if shas else ""
            commit = CommitData(
                sha=merged_sha,
                message=merged_message,
            )
        else:
            # Fallback to commit_message and commit_sha lists
            messages = task_data.get("commit_message") or config_data.get("commit_message") or []
            shas = task_data.get("commit_sha") or config_data.get("commit_sha") or []
            if isinstance(messages, str):
                messages = [messages]
            if isinstance(shas, str):
                shas = [shas]
            
            cleaned_messages = [str(m).strip() for m in messages if str(m).strip()]
            if cleaned_messages:
                if len(cleaned_messages) == 1:
                    merged_message = cleaned_messages[0]
                else:
                    merged_message = "\n".join(f"- {m}" for m in cleaned_messages)
            else:
                merged_message = ""
            
            sha = str(shas[-1]) if shas else ""
            if merged_message or sha:
                commit = CommitData(
                    sha=sha,
                    message=merged_message,
                )

        # Aggregate and deduplicate lists across all commits
        added_list = []
        modified_list = []
        deleted_list = []

        for raw_commit in (raw_commits if isinstance(raw_commits, list) else []):
            if isinstance(raw_commit, dict):
                add = raw_commit.get("added") or raw_commit.get("added_nodes")
                if add:
                    added_list.extend(add if isinstance(add, list) else [add])
                mod = raw_commit.get("modified") or raw_commit.get("modified_nodes")
                if mod:
                    modified_list.extend(mod if isinstance(mod, list) else [mod])
                del_list = raw_commit.get("deleted") or raw_commit.get("deleted_nodes")
                if del_list:
                    deleted_list.extend(del_list if isinstance(del_list, list) else [del_list])

        # Also add top-level/config-level fallback items
        for key in ["added", "added_nodes"]:
            val = task_data.get(key) or config_data.get(key)
            if val:
                added_list.extend(val if isinstance(val, list) else [val])
        for key in ["modified", "modified_nodes"]:
            val = task_data.get(key) or config_data.get(key)
            if val:
                modified_list.extend(val if isinstance(val, list) else [val])
        for key in ["deleted", "deleted_nodes"]:
            val = task_data.get(key) or config_data.get(key)
            if val:
                deleted_list.extend(val if isinstance(val, list) else [val])

        # Coerce added items to list of strings (uris) and deduplicate
        added: List[str] = []
        seen_added = set()
        for item in added_list:
            uri = None
            if isinstance(item, str):
                uri = item
            elif isinstance(item, dict):
                uri = item.get("uri") or item.get("path")
            elif hasattr(item, "uri"):
                uri = getattr(item, "uri")
            elif hasattr(item, "path"):
                uri = getattr(item, "path")
            elif item is not None:
                uri = str(item)
                
            if uri:
                uri_str = str(uri)
                if uri_str not in seen_added:
                    seen_added.add(uri_str)
                    added.append(uri_str)

        # Coerce and deduplicate modified nodes
        coerced_modified = self._coerce_nodes(modified_list)
        modified_nodes = []
        seen_modified = set()
        for node in coerced_modified:
            if node.uri not in seen_modified:
                seen_modified.add(node.uri)
                modified_nodes.append(node)

        # Coerce and deduplicate deleted nodes
        coerced_deleted = self._coerce_nodes(deleted_list)
        deleted_nodes = []
        seen_deleted = set()
        for node in coerced_deleted:
            if node.uri not in seen_deleted:
                seen_deleted.add(node.uri)
                deleted_nodes.append(node)

        return commit, added, modified_nodes, deleted_nodes

    def _coerce_nodes(self, raw_nodes: List[Any]) -> List[Node]:
        """Convert mapper-provided node payloads into Node models."""
        nodes: List[Node] = []
        for raw_node in raw_nodes:
            if isinstance(raw_node, Node):
                nodes.append(raw_node)
                continue
            if isinstance(raw_node, dict):
                try:
                    nodes.append(Node.model_validate(raw_node))
                except Exception:
                    continue
        return nodes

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
    
    def get_context_for_nodes(
        self,
        nodes_uris: List[str],
        repository_id: str,
    ) -> Dict[str, Node]:
        """
        Query KG for context about added + changed nodes
        """
        return self.kg_client.get_nodes_details(nodes_uris, repository_id)
    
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
        kg_context: Dict[str, KGNodeContext],
        memory_context: str = "",
    ) -> Dict[str, Any]:
        """
        Evaluate if a commit is worth adding to changelog.
        
        Returns:
            Dict with is_worth_logging, reason, confidence
        """
        # Heuristic check for documentation-only changes
        message = commit.get("message", "").lower().strip()
        is_docs_message = message.startswith("docs:") or message.startswith("docs(")
        
        # Check if there are any non-doc files in kg_context
        doc_extensions = (".md", ".txt", ".mmd", ".puml", "readme")
        has_non_doc_files = False
        if kg_context:
            for node in kg_context.values():
                uri_lower = str(node.get("uri") or "").lower()
                name_lower = str(node.get("name") or "").lower()
                if not any(ext in uri_lower or ext in name_lower for ext in doc_extensions):
                    has_non_doc_files = True
                    break

        # Only skip if it's genuinely documentation-only:
        # Either the message indicates docs and we have no non-doc files, or all files in kg_context are doc-like
        is_docs_only = False
        if kg_context:
            if not has_non_doc_files:
                is_docs_only = True
        elif is_docs_message:
            is_docs_only = True
            
        if is_docs_only:
            return {
                "is_worth_logging": False,
                "reason": "Heuristic: documentation-only change",
                "confidence": 0.95
            }

        from .prompts import SYSTEM_PROMPT, build_worth_evaluation_prompt
                
        if self.llm is None:
            # Default to logging without LLM
            return {
                "is_worth_logging": True,
                "reason": "Default: logging without LLM evaluation",
                "confidence": 0.5
            }
        
        prompt_context = _serialize_kg_context_for_prompt(kg_context)
        prompt = build_worth_evaluation_prompt(
            commit["message"],
            prompt_context,
            memory_context,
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
        heuristic_result = self._heuristic_categorize(commit, kg_context)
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

        prompt_context = _serialize_kg_context_for_prompt(kg_context)
        prompt = build_categorization_prompt(
            commit["message"],
            prompt_context,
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
        kg_context: Dict[str, KGNodeContext],
    ) -> Optional[Dict]:
        """Quick heuristic categorization that returns multiple change groups.

        Groups are derived from two sources:
        1. Conventional commit prefix / keywords in the message (highest priority).
        2. The actual file statuses (ADDED / DELETED / MODIFIED) so that a commit
           which both adds *and* deletes files produces both an "Added" and a
           "Removed" group.
           
        Special case: A MODIFIED file that contains both removals and additions
        (e.g., removed Circle class + added NotCircle) should produce multiple groups.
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
            elif any(kw in message for kw in ["fix", "bug", "issue", "resolve", "update", "change", "refactor", "migrate"]):
                primary_category = ChangeCategory.CHANGED
            elif any(kw in message for kw in ["remove", "delete", "drop"]):
                primary_category = ChangeCategory.REMOVED

        # ── 3. Build groups from file statuses ───────────────────────────────
        nodes = list(kg_context.values())
        added_files = [n for n in nodes if str(n.get("status", "")).upper() == "ADDED"]
        deleted_files = [n for n in nodes if str(n.get("status", "")).upper() == "DELETED"]
        modified_files = [n for n in nodes if str(n.get("status", "")).upper() == "MODIFIED"]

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
            _add_group(primary_category, "Matched commit message pattern")

        # Then supplement with file-status-driven groups
        if added_files:
            _add_group(ChangeCategory.ADDED, f"New files added ({len(added_files)} file{'s' if len(added_files) > 1 else ''})")
        if deleted_files:
            _add_group(ChangeCategory.REMOVED, f"Files deleted ({len(deleted_files)} file{'s' if len(deleted_files) > 1 else ''})")
        if modified_files:
            _add_group(ChangeCategory.CHANGED, f"Files modified ({len(modified_files)} file{'s' if len(modified_files) > 1 else ''})")

        # ── 4. Special handling: Modified files with both additions and deletions ────────
        # This is a signal that the file might have both removals AND additions within it
        if modified_files and (added_files or deleted_files):
            # The file could be a "migration" or "refactor" that removes old code and adds new code
            # This is already captured by the file status groups above
            pass

        # Check commit message for keywords indicating both removals and additions
        if ("replac" in message or "migrat" in message or "convert" in message) and modified_files:
            # High likelihood of both removal and addition within the file
            if ChangeCategory.REMOVED.value not in seen_categories and ChangeCategory.ADDED.value not in seen_categories:
                _add_group(ChangeCategory.REMOVED, "Code replacement detected")
                _add_group(ChangeCategory.ADDED, "Code replacement detected")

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
        change_groups: List[Dict[str, Any]],
        kg_context: Dict[str, KGNodeContext],
        memory_context: str = "",
    ) -> List[Dict[str, Any]]:
        """Generate a description for every change group in a commit.

        Each group gets its own call to ``generate_description`` so that the
        wording is specific to what that particular category of change does.

        Returns:
            The same list of groups with a ``description`` key added to each.
        """
        result: List[Dict[str, Any]] = []
        for group in change_groups:
            category = group.get("category", "Changed")
            group_context = self._filter_context_for_category(kg_context, category)
            description = await self.generate_description(
                commit,
                category,
                group_context,
                group.get("affected_areas", []),
                memory_context=memory_context,
            )
            result.append({**group, "description": description})
        return result

    def _filter_context_for_category(
        self,
        kg_context: Dict[str, KGNodeContext],
        category: str,
    ) -> Dict[str, KGNodeContext]:
        """Return KG context relevant to the given change category."""
        cat = category.lower()
        status_map = {
            "added": "ADDED",
            "removed": "DELETED",
            "changed": "MODIFIED",
        }
        target_status = status_map.get(cat)
        if target_status is None:
            return dict(kg_context)

        return {
            uri: ctx
            for uri, ctx in kg_context.items()
            if str(ctx.get("status", "")).upper() == target_status
        }

    def _node_label(self, node_context: KGNodeContext) -> str:
        """Best effort short label for a node."""
        name = (node_context.get("name") or "").strip()
        if name:
            return name

        uri = (node_context.get("uri") or "").strip()
        if not uri:
            return "updated component"

        normalized = uri.replace("\\", "/")
        return normalized.split("/")[-1] or normalized

    def _summary_based_description(
        self,
        category: str,
        kg_context: Dict[str, KGNodeContext],
    ) -> Optional[str]:
        """Build deterministic descriptions from KG summaries."""
        if not kg_context:
            return None

        node_contexts = list(kg_context.values())

        cat = category.lower()

        if cat == "added":
            summaries = [
                node.get("summary_purpose", "").strip()
                for node in node_contexts
                if node.get("summary_purpose")
            ]
            if summaries:
                if len(summaries) > 1:
                    return f"Add {len(summaries)} new components: {', '.join([s.rstrip('.') for s in summaries[:3]])}"
                return f"Add {summaries[0].rstrip('.')}"
            
            # Get more specific from node names
            names = [self._node_label(n) for n in node_contexts if self._node_label(n)]
            if names:
                return f"Add {', '.join(names[:3])} ({len(names)} item{'s' if len(names) > 1 else ''})"
            return f"Add new functionality"

        if cat == "removed":
            summaries = [
                node.get("summary_purpose", "").strip()
                for node in node_contexts
                if node.get("summary_purpose")
            ]
            if summaries:
                if len(summaries) > 1:
                    return f"Remove {len(summaries)} components: {', '.join([s.rstrip('.') for s in summaries[:3]])}"
                return f"Remove {summaries[0].rstrip('.')}"
            
            # Get more specific from node names
            names = [self._node_label(n) for n in node_contexts if self._node_label(n)]
            if names:
                return f"Remove {', '.join(names[:3])} ({len(names)} item{'s' if len(names) > 1 else ''})"
            return f"Remove deprecated functionality"

        if cat == "changed":
            diffs: List[str] = []
            for node in node_contexts:
                old_summary = (node.get("old_summary") or "").strip()
                new_summary = (node.get("summary_purpose") or "").strip()
                label = self._node_label(node)
                if old_summary and new_summary and old_summary != new_summary:
                    diffs.append(f"{label}: from '{old_summary.rstrip('.')}' to '{new_summary.rstrip('.')}'")
                elif new_summary:
                    diffs.append(f"{label}: {new_summary.rstrip('.')}")

            if diffs:
                if len(diffs) > 1:
                    return f"Update {len(diffs)} components in {diffs[0].split(':')[0]} and others"
                return f"Update {diffs[0]}"
            return f"Update existing functionality"

        return None

    async def generate_description(
        self,
        commit: CommitData,
        category: str,
        kg_context: Dict[str, KGNodeContext],
        affected_areas: List[str],
        memory_context: str = "",
    ) -> str:
        """
        Generate a user-friendly changelog description.
        
        Returns:
            Human-readable description string
        """
        from .prompts import SYSTEM_PROMPT, build_description_prompt

        # Try KG-based description first (only shortcut when no LLM available)
        summary_description = self._summary_based_description(category, kg_context)
        if summary_description and self.llm is None:
            return summary_description
        
        if self.llm is None:
            # Clean up commit message as description
            return self._clean_commit_message(commit["message"])
        
        prompt_context = _serialize_kg_context_for_prompt(kg_context)
        prompt = build_description_prompt(
            commit["message"],
            category,
            prompt_context,
            affected_areas,
            memory_context,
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
        
        # Extract component names (Class names, function names in CAPS)
        components = re.findall(r'\b([A-Z][a-zA-Z]+(?:Class|Model|View|Controller|Agent)?)\b', cleaned)
        
        # Add specificity if possible
        if components and len(components) <= 3:
            if "remove" in cleaned.lower() or "delete" in cleaned.lower():
                cleaned = f"{cleaned}: {', '.join(components[:3])}"
            elif "add" in cleaned.lower() or "create" in cleaned.lower():
                cleaned = f"{cleaned}: {', '.join(components[:3])}"
        
        return cleaned or message
    
    def _extract_components_from_message(self, message: str) -> tuple[List[str], List[str], List[str]]:
        """Extract added, removed, and changed components from commit message.
        
        Returns:
            (added_components, removed_components, changed_components)
        """
        lower_msg = message.lower()
        
        # Extract class/function names (PascalCase)
        all_components = re.findall(r'\b([A-Z][a-zA-Z]+(?:Class|Model|View|Controller|Agent|Function|Route)?)\b', message)
        
        added = []
        removed = []
        changed = []
        
        # Look for patterns like "add X", "remove X", "update X"
        add_patterns = [
            r"add(?:s|ed)?\s+(?:new\s+)?(\w+(?:\w+)?)",
            r"creat(?:e|ed|es)\s+(\w+)",
            r"implement(?:s|ed|ing)?\s+(\w+)",
        ]
        
        remove_patterns = [
            r"remov(?:e|ed|es)\s+(\w+(?:\s+\w+)?)",
            r"delet(?:e|ed|es)\s+(\w+(?:\s+\w+)?)",
            r"drop(?:s|ped)?\s+(\w+(?:\s+\w+)?)",
        ]
        
        change_patterns = [
            r"updat(?:e|ed|es)\s+(\w+(?:\s+\w+)?)",
            r"chang(?:e|ed|es)\s+(\w+(?:\s+\w+)?)",
            r"modif(?:y|ied)\s+(\w+(?:\s+\w+)?)",
            r"refactor(?:s|ed)?\s+(\w+(?:\s+\w+)?)",
        ]
        
        for pattern in add_patterns:
            matches = re.findall(pattern, lower_msg, re.IGNORECASE)
            added.extend(matches)
        
        for pattern in remove_patterns:
            matches = re.findall(pattern, lower_msg, re.IGNORECASE)
            removed.extend(matches)
        
        for pattern in change_patterns:
            matches = re.findall(pattern, lower_msg, re.IGNORECASE)
            changed.extend(matches)
        
        # Fall back to found PascalCase components if patterns didn't match
        if not added and not removed and not changed and all_components:
            if "add" in lower_msg or "new" in lower_msg or "create" in lower_msg:
                added = all_components[:3]
            elif "remov" in lower_msg or "delet" in lower_msg:
                removed = all_components[:3]
            elif "updat" in lower_msg or "chang" in lower_msg or "refactor" in lower_msg:
                changed = all_components[:3]
        
        return list(set(added)), list(set(removed)), list(set(changed))
    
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
