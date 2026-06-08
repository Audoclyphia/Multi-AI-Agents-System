"""Node functions for Changelog Composer Agent workflow.

Workflow Steps:
1. FETCH COMMIT - Extract last commit from task payload
2. QUERY KG - Get context for changed files
3. EVALUATE WORTH - Determine if commit is worth logging
4. CATEGORIZE - Assign category (Added, Fixed, etc.)
5. GENERATE DESCRIPTION - Create user-friendly description
6. CHECK DUPLICATES - Verify entry isn't already in changelog
7. OUTPUT - Format and generate final changelog
"""

from typing import Dict, Any, Optional, List
from app.domain.enums.KG_Schema.node import Node
import time

from langchain_core.runnables import RunnableConfig

from .state import (
    ChangelogAgentState,
    CommitData,
    ProcessedCommit,
    CommitChangeGroup,
    ChangelogEntry,
    AgentOutput,
    FormatStyle,
    KGNodeContext
)
from app.agents.DocSynthesizer.memory_manager import (
    read_memories_hierarchical,
    write_memories_hierarchical,
    build_hierarchical_memory_context,
)
from app.agents.DocSynthesizer import langmem_manager
from .tools import (
    CommitFetcherTool,
    KnowledgeGraphQueryTool,
    ChangeEvaluatorTool,
    CommitCategorizerTool,
    DescriptionGeneratorTool,
    DuplicateCheckerTool,
    ChangelogFormatterTool,
)


# ============================================================================
# STEP 1: FETCH COMMIT FROM TASK PAYLOAD
# ============================================================================

async def fetch_commit_node(
    state: ChangelogAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 1: Extract the last commit and file changes from task payload.
    
    The task data comes from GitHub webhook processed through protobuf.
    We only process the last/latest commit.
    """
    config = config or {}
    configurable = config.get("configurable", {})
    commit_fetcher: CommitFetcherTool = configurable.get("commit_fetcher")
    task_data: Dict = configurable.get("task_data", {})
    
    start_time = time.time()
    
    if commit_fetcher is None:
        commit_fetcher = CommitFetcherTool()
    
    commit, added, modified, deleted = commit_fetcher.extract_commit(task_data)
    
    return {
        "commit": commit,
        "added": added,
        "modified": modified,
        "deleted": deleted,
        "commit_fetched": commit is not None,
        "current_step": "query_kg" if commit else "output",
        "start_time": start_time,
        "errors": state.get("errors", []),
    }


# ============================================================================
# STEP 2: QUERY KNOWLEDGE GRAPH
# ============================================================================

async def query_kg_node(
    state: ChangelogAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 2: Query Knowledge Graph for context about changed nodes.
    """
    config = config or {}
    configurable = config.get("configurable", {})
    kg_query: KnowledgeGraphQueryTool = configurable.get("kg_query")
    
    added = state.get("added") or []
    modified = state.get("modified") or []
    deleted = state.get("deleted") or []
    task_data = configurable.get("task_data", {})
    repo = task_data.get("repository", {})
    repository_id = repo.get("full_name", "")
    errors = state.get("errors", [])
    
    if kg_query is None:
        return {
            "kg_context": {},
            "kg_query_success": False,
            "current_step": "evaluate_worth",
            "errors": errors + ["Knowledge Graph tool not available"],
        }
        
    nodes_uris: List[str] = []
    
    nodes_uris.extend(added)
    nodes_uris.extend([node.uri for node in modified])
    
    try:
        fetched_nodes: Dict[str, Node] = kg_query.get_context_for_nodes(nodes_uris, repository_id) if nodes_uris else {}

        kg_context: Dict[str, KGNodeContext] = {}
        
        for uri in added:
            node = fetched_nodes.get(uri)
            summary_purpose = node.summary.purpose if (node and node.summary) else ""
            kg_context[uri] = KGNodeContext(
                uri=uri,
                name=node.name if node else uri.split("/")[-1],
                kind=node.kind.value if node else "FILE",
                summary_purpose=summary_purpose,
                status="ADDED",
            )
            
        for node in modified:
            new_node = fetched_nodes.get(node.uri)
            new_summary = new_node.summary.purpose if (new_node and new_node.summary) else ""
            old_summary = node.summary.purpose if node.summary else None
            kg_context[node.uri] = KGNodeContext(
                uri=node.uri,
                name=new_node.name if new_node else node.name,
                kind=(new_node.kind.value if new_node else node.kind.value),
                summary_purpose=new_summary,
                status="MODIFIED",
                old_summary=old_summary,
            )
        
        for node in deleted:
            summary_purpose = node.summary.purpose if node.summary else ""
            kg_context[node.uri] = KGNodeContext(
                uri=node.uri,
                name=node.name,
                kind=node.kind.value,
                summary_purpose=summary_purpose,
                status="DELETED",
            )
        
        return {
            "kg_context": kg_context,
            "kg_query_success": len(kg_context) > 0,
            "current_step": "evaluate_worth",
        }
    except Exception as e:
        return {
            "kg_context": {},
            "kg_query_success": False,
            "current_step": "evaluate_worth",
            "errors": errors + [f"KG query failed: {str(e)}"],
        }


# ============================================================================
# STEP 3: EVALUATE IF COMMIT IS WORTH LOGGING
# ============================================================================

async def evaluate_worth_node(
    state: ChangelogAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 3: Evaluate if the commit is worth adding to changelog.
    
    Uses LLM to analyze commit message and KG context.
    """
    config = config or {}
    configurable = config.get("configurable", {})
    evaluator: ChangeEvaluatorTool = configurable.get("evaluator")
    
    commit = state.get("commit")
    kg_context = state.get("kg_context", {})
    errors = state.get("errors", [])
    
    if evaluator is None:
        evaluator = ChangeEvaluatorTool(llm=None)
    
    if commit is None:
        return {
            "evaluated_commit": None,
            "current_step": "output",
            "errors": errors + ["No commit to evaluate"],
        }
    
    # ── Memory: inject past false-positives and good entries ──────────────
    store = configurable.get("store")
    repo_id = state.get("repository_id", "")
    user_id = state.get("user_id")
    (global_good, global_bad), (repo_good, repo_bad), user_prefs = await read_memories_hierarchical(
        store,
        "changelog",
        repo_id,
        user_id,
        limit_global_good=2,
        limit_global_bad=2,
        limit_repo_good=3,
        limit_repo_bad=2,
    )
    valid_types = {"good_entry", "false_positive"}
    global_good = [m for m in global_good if m.get("type") in valid_types]
    global_bad = [m for m in global_bad if m.get("type") in valid_types]
    repo_good = [m for m in repo_good if m.get("type") in valid_types]
    repo_bad = [m for m in repo_bad if m.get("type") in valid_types]
    eval_memory_ctx = build_hierarchical_memory_context(
        global_good,
        global_bad,
        repo_good,
        repo_bad,
        user_prefs,
    )

    # ── LangMem: append consolidated procedural rules ───────────────────
    import logging as _log
    _changelog_logger = _log.getLogger(__name__)
    project_id = state.get("project_id") or repo_id
    try:
        langmem_ctx = await langmem_manager.read_memories_for_agent(
            store=store,
            project_id=project_id,
            repo_id=repo_id,
            agent_name="changelog",
            doc_type="changelog",
            language="markdown",
            user_id=user_id,
        )
        procedural_rules = (
            langmem_ctx.get("procedural_project", [])
            + langmem_ctx.get("procedural_global", [])
        )
        if procedural_rules:
            rules_text = "\n".join(
                f"- [{r.get('context', '')}] {r.get('instruction', r.get('rule', ''))}"
                for r in procedural_rules
                if isinstance(r, dict)
            )
            eval_memory_ctx = (eval_memory_ctx or "") + (
                f"\n\nLearned procedural rules (must follow):\n{rules_text}"
            )
            _changelog_logger.info(
                "ChangelogComposer: injected %d LangMem procedural rules", len(procedural_rules)
            )
    except Exception as _lm_exc:
        _changelog_logger.warning(
            "ChangelogComposer: failed to retrieve LangMem procedural rules: %s", _lm_exc
        )

    try:
        result = await evaluator.evaluate_worth(
            commit,
            kg_context,
            memory_context=eval_memory_ctx,
        )
        
        evaluated_commit = ProcessedCommit(
            sha=commit["sha"],
            message=commit["message"],
            is_worth_logging=result.get("is_worth_logging", True),
            is_duplicate=False,  # Will be checked later
        )
    except Exception as e:
        errors.append(f"Evaluation failed for commit {commit.get('sha', '')[:8]}: {str(e)}")
        # Default to logging on error
        evaluated_commit = ProcessedCommit(
            sha=commit["sha"],
            message=commit["message"],
            is_worth_logging=True,
            is_duplicate=False,
        )
    
    # Determine next step based on worth
    next_step = "categorize" if evaluated_commit.get("is_worth_logging", True) else "output"
    
    return {
        "evaluated_commit": evaluated_commit,
        "current_step": next_step,
        "errors": errors,
    }


# ============================================================================
# STEP 4: CATEGORIZE COMMIT
# ============================================================================

async def categorize_commit_node(
    state: ChangelogAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 4: Categorize the commit (Added, Changed, Fixed, etc.)
    
    Uses LLM with conventional commit patterns and KG context.
    """
    config = config or {}
    configurable = config.get("configurable", {})
    categorizer: CommitCategorizerTool = configurable.get("categorizer")
    
    evaluated_commit = state.get("evaluated_commit")
    kg_context = state.get("kg_context", {})
    errors = state.get("errors", [])
    
    if categorizer is None:
        categorizer = CommitCategorizerTool(llm=None)
    
    if evaluated_commit is None or not evaluated_commit.get("is_worth_logging", True):
        return {
            "categorized_commit": evaluated_commit,
            "current_step": "output",
            "errors": errors,
        }
    
    try:
        # Create CommitData from ProcessedCommit for the categorizer
        commit_data = CommitData(
            sha=evaluated_commit["sha"],
            message=evaluated_commit["message"],
        )

        result = await categorizer.categorize(commit_data, kg_context)

        # result now contains "change_groups": [{category, affected_areas, reasoning}, ...]
        change_groups: List[CommitChangeGroup] = [
            CommitChangeGroup(
                category=g.get("category", "Changed"),
                affected_areas=g.get("affected_areas", []),
                description="",
                is_duplicate=False,
            )
            for g in result.get("change_groups", [])
        ]

        commit_base = {k: v for k, v in evaluated_commit.items()
                       if k not in ("change_groups",)}
        categorized_commit = ProcessedCommit(
            **commit_base,
            change_groups=change_groups,
        )

    except Exception as e:
        errors.append(f"Categorization failed for {evaluated_commit.get('sha', '')[:8]}: {str(e)}")
        commit_base = {k: v for k, v in evaluated_commit.items()
                       if k not in ("change_groups",)}
        categorized_commit = ProcessedCommit(
            **commit_base,
            change_groups=[CommitChangeGroup(
                category="Changed", affected_areas=[], description="", is_duplicate=False
            )],
        )

    return {
        "categorized_commit": categorized_commit,
        "current_step": "generate_descriptions",
        "errors": errors,
    }


# ============================================================================
# STEP 5: GENERATE DESCRIPTION
# ============================================================================

async def generate_description_node(
    state: ChangelogAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 5: Generate user-friendly description for the commit.
    
    Uses LLM to create clear, end-user focused description.
    """
    config = config or {}
    configurable = config.get("configurable", {})
    description_generator: DescriptionGeneratorTool = configurable.get("description_generator")
    
    categorized_commit = state.get("categorized_commit")
    kg_context = state.get("kg_context", {})
    errors = state.get("errors", [])
    
    if description_generator is None:
        description_generator = DescriptionGeneratorTool(llm=None)
    
    if categorized_commit is None or not categorized_commit.get("is_worth_logging", True):
        return {
            "described_commit": categorized_commit,
            "current_step": "output",
            "errors": errors,
        }
    
    # ── Memory: inject good entry examples for description generation ────
    store = configurable.get("store")
    repo_id = state.get("repository_id", "")
    user_id = state.get("user_id")
    (global_good, _global_bad), (repo_good, _repo_bad), user_prefs = await read_memories_hierarchical(
        store,
        "changelog",
        repo_id,
        user_id,
        limit_global_good=2,
        limit_global_bad=0,
        limit_repo_good=3,
        limit_repo_bad=0,
    )
    global_good = [m for m in global_good if m.get("type") == "good_entry"]
    repo_good = [m for m in repo_good if m.get("type") == "good_entry"]
    desc_memory_ctx = build_hierarchical_memory_context(
        global_good,
        [],
        repo_good,
        [],
        user_prefs,
    )

    try:
        commit_data = CommitData(
            sha=categorized_commit["sha"],
            message=categorized_commit["message"],
        )

        # Generate a description for EVERY change group in this commit
        change_groups = categorized_commit.get("change_groups", [])
        described_groups = await description_generator.generate_descriptions_for_groups(
            commit_data,
            list(change_groups),
            kg_context,
            memory_context=desc_memory_ctx,
        )

        commit_base = {k: v for k, v in categorized_commit.items()
                       if k not in ("description", "change_groups")}
        described_commit = ProcessedCommit(
            **commit_base,
            change_groups=[CommitChangeGroup(**g) for g in described_groups],
        )

    except Exception as e:
        errors.append(f"Description generation failed for {categorized_commit.get('sha', '')[:8]}: {str(e)}")
        fallback_desc = categorized_commit.get("message", "")[:100]
        commit_base = {k: v for k, v in categorized_commit.items()
                       if k not in ("description", "change_groups")}
        # Carry forward existing groups with a fallback description
        fallback_groups = [
            CommitChangeGroup(**{**g, "description": fallback_desc})
            for g in categorized_commit.get("change_groups", [])
        ]
        described_commit = ProcessedCommit(
            **commit_base,
            change_groups=fallback_groups or [CommitChangeGroup(
                category="Changed", description=fallback_desc,
                affected_areas=[], is_duplicate=False,
            )],
        )

    return {
        "described_commit": described_commit,
        "current_step": "check_duplicates",
        "errors": errors,
    }


# ============================================================================
# STEP 6: CHECK FOR DUPLICATES
# ============================================================================

async def check_duplicates_node(
    state: ChangelogAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 6: Check if entry already exists in changelog.
    
    Compares against existing changelog.md content.
    """
    config = config or {}
    configurable = config.get("configurable", {})
    duplicate_checker: DuplicateCheckerTool = configurable.get("duplicate_checker")
    existing_changelog: str = state.get("existing_changelog", "")
    
    described_commit = state.get("described_commit")
    errors = state.get("errors", [])
    
    if duplicate_checker is None:
        duplicate_checker = DuplicateCheckerTool(llm=None)
    
    if described_commit is None or not described_commit.get("is_worth_logging", True):
        return {
            "final_commit": described_commit,
            "existing_changelog": existing_changelog,
            "current_step": "output",
            "errors": errors,
        }
    
    try:
        sha = described_commit.get("sha", "")
        change_groups = described_commit.get("change_groups", [])

        # Check every group individually so each can be independently flagged
        checked_groups: List[CommitChangeGroup] = []
        for group in change_groups:
            entry = {
                "sha": sha,
                "category": group.get("category", "Changed"),
                "description": group.get("description", ""),
            }
            dup_result = await duplicate_checker.check_duplicate(entry, existing_changelog)
            checked_groups.append(CommitChangeGroup(
                **{**group, "is_duplicate": dup_result.get("is_duplicate", False)}
            ))

        # The commit-level is_duplicate is True only when ALL groups are duplicates
        all_duplicate = bool(checked_groups) and all(
            g.get("is_duplicate", False) for g in checked_groups
        )

        commit_base = {k: v for k, v in described_commit.items()
                       if k not in ("is_duplicate", "change_groups")}
        final_commit = ProcessedCommit(
            **commit_base,
            is_duplicate=all_duplicate,
            change_groups=checked_groups,
        )

    except Exception as e:
        errors.append(f"Duplicate check failed for {described_commit.get('sha', '')[:8]}: {str(e)}")
        commit_base = {k: v for k, v in described_commit.items()
                       if k not in ("is_duplicate", "change_groups")}
        final_commit = ProcessedCommit(
            **commit_base,
            is_duplicate=False,
            change_groups=described_commit.get("change_groups", []),
        )

    return {
        "final_commit": final_commit,
        "existing_changelog": existing_changelog,
        "current_step": "output",
        "errors": errors,
    }


# ============================================================================
# STEP 7: FORMAT AND OUTPUT
# ============================================================================

async def output_node(
    state: ChangelogAgentState,
    config: Optional[RunnableConfig] = None
) -> Dict[str, Any]:
    """
    STEP 7: Format entry and generate final changelog output.
    
    Adds the processed commit to the changelog if valid.
    """
    config = config or {}
    configurable = config.get("configurable", {})
    formatter: ChangelogFormatterTool = configurable.get("formatter")
    
    final_commit = state.get("final_commit")
    existing_changelog = state.get("existing_changelog", "")
    version = state.get("version")
    format_style = state.get("format_style", FormatStyle.KEEPACHANGELOG)
    errors = state.get("errors", [])
    start_time = state.get("start_time", time.time())
    
    if formatter is None:
        formatter = ChangelogFormatterTool()
    
    # Determine if the commit is worth logging at all
    is_worth = (
        final_commit is not None and
        final_commit.get("is_worth_logging", False)
    )

    # Convert each non-duplicate change group into its own ChangelogEntry
    changelog_entries: List[ChangelogEntry] = []
    if is_worth and final_commit is not None:
        sha = final_commit.get("sha", "")
        for group in final_commit.get("change_groups", []):
            if not group.get("is_duplicate", False) and group.get("description"):
                changelog_entries.append(ChangelogEntry(
                    category=group.get("category", "Changed"),
                    description=group.get("description", ""),
                    commit_sha=sha,
                    affected_areas=group.get("affected_areas", []),
                ))

    # Format the changelog
    updated_changelog = ""
    if changelog_entries:
        updated_changelog = formatter.format_changelog(
            changelog_entries,
            version,
            format_style,
            existing_changelog,
        )
    else:
        updated_changelog = existing_changelog or formatter.format_changelog(
            [],
            version,
            format_style,
            "",
        )

    # Calculate statistics
    total_groups = len(final_commit.get("change_groups", [])) if final_commit else 0
    entries_added = len(changelog_entries)
    entries_skipped = total_groups - entries_added if state.get("commit") else 0
    
    # Calculate processing time
    processing_time_ms = int((time.time() - start_time) * 1000)
    
    # Determine status
    if not state.get("commit_fetched"):
        status = "skipped"
    elif errors and entries_added == 0:
        status = "error"
    else:
        status = "success"
    error_message = "; ".join(errors) if errors else None
    
    agent_output = AgentOutput(
        agent="changelog_composer",
        version=version,
        changelog_content=updated_changelog,
        entries_added=entries_added,
        entries_skipped=entries_skipped,
        status=status,
        processing_time_ms=processing_time_ms,
        error_message=error_message,
    )
    
    # ── Memory: store outcomes for future runs ────────────────────────────
    store = configurable.get("store")
    repo_id = state.get("repository_id", "")
    commit = state.get("commit") or {}
    commit_msg = commit.get("message", "")[:120]
    memory_entries = []

    if final_commit is not None:
        is_worth = final_commit.get("is_worth_logging", False)
        if not is_worth:
            # Not worth logging — store as false positive so future runs skip faster
            memory_entries.append({
                "type": "false_positive",
                "commit_pattern": commit_msg,
                "reason_not_worth_logging": "LLM evaluated as not worth logging",
            })
        else:
            # Store each accepted change group as a good entry example
            for entry in changelog_entries:
                memory_entries.append({
                    "type": "good_entry",
                    "category": entry.get("category", ""),
                    "description": entry.get("description", "")[:200],
                    "commit_pattern": commit_msg,
                })

    if memory_entries:
        await write_memories_hierarchical(
            store,
            "changelog",
            repo_id,
            memory_entries,
            scope="repo",
            user_id=state.get("user_id"),
        )

    return {
        "changelog_entries": changelog_entries,
        "updated_changelog": updated_changelog,
        "agent_output": agent_output,
        "current_step": "complete",
    }


# ============================================================================
# CONDITIONAL EDGES
# ============================================================================

def should_continue_after_fetch(state: ChangelogAgentState) -> str:
    """Determine next step after fetching commit."""
    if not state.get("commit_fetched", False):
        return "output"
    return "query_kg"


def should_continue_after_evaluate(state: ChangelogAgentState) -> str:
    """Determine next step after evaluating commit."""
    evaluated = state.get("evaluated_commit")
    
    if evaluated is None or not evaluated.get("is_worth_logging", False):
        return "output"
    return "categorize"