"""State definitions for Changelog Composer Agent.

Workflow:
1. Receive commits from GitHub (via task payload)
2. Query KG with file URIs for context
3. Evaluate if change is worth logging
4. Categorize commit (Added, Changed, Fixed, etc.)
5. Generate description via LLM
6. Check changelog.md for duplicates
7. Add to changelog.md if unique
"""

from typing import TypedDict, Optional, List, Dict, Any
from enum import Enum


class ChangeCategory(str, Enum):
    """Keep a Changelog standard categories."""
    ADDED = "Added"
    CHANGED = "Changed"
    REMOVED = "Removed"
 


class FormatStyle(str, Enum):
    """Changelog format styles."""
    KEEPACHANGELOG = "keepachangelog"
    CONVENTIONAL = "conventional"
    SIMPLE = "simple"


# ============================================================================
# DATA FROM GITHUB (via task payload)
# ============================================================================

class CommitData(TypedDict):
    """Commit data received from GitHub webhook."""
    sha: str                    # Commit SHA
    message: str                # Commit message
    # author: str                 # Author name/login
    # timestamp: str              # ISO timestamp
    # url: str                    # Commit URL
    # parents: List[str]          # Parent commit SHAs

# ============================================================================
# DATA FROM KNOWLEDGE GRAPH
# ============================================================================

class FileChangeData(TypedDict):
    """File change data from GitHub."""
    filename: str               # File path
    status: str                 # ADDED, MODIFIED, DELETED
    summary_purpose: str        # Summary from KG (if available)
    old_summary: Optional[str]  # For modified files, previous summary from KG

class KGNodeContext(TypedDict, total=False):
    """Context retrieved from Knowledge Graph for a file."""
    uri: str                    # Node URI
    name: str                   # Symbol/file name
    kind: str                   # FILE, FUNCTION, CLASS, etc.
    summary_purpose: str        # What this code does
   


# ============================================================================
# PROCESSED COMMIT FOR CHANGELOG
# ============================================================================

class CommitChangeGroup(TypedDict, total=False):
    """One logical change group within a single commit.

    A single commit can contain multiple change types — for example, it may
    add a new feature, update an existing one, and remove deprecated code all
    at once.  Each distinct type of change gets its own group so that the
    changelog gains a separate bullet under the appropriate section header.
    """
    category: str               # ChangeCategory value (e.g., "Added")
    description: str            # LLM-generated description for this group
    affected_areas: List[str]   # Feature domains affected by this group
    is_duplicate: bool          # Whether this group is already in changelog


class ProcessedCommit(TypedDict, total=False):
    """A commit processed and ready for changelog entry."""
    sha: str                    # Commit SHA
    message: str                # Original commit message
    change_groups: List[CommitChangeGroup]  # ALL change groups derived from this commit
    is_worth_logging: bool      # Whether to include in changelog
    is_duplicate: bool          # Whether already in changelog (all groups)
    # author: str                 # Commit author
    # timestamp: str              # Commit timestamp


class ChangelogEntry(TypedDict):
    """A single entry in the changelog."""
    category: str               # Added, Changed, Fixed, etc.
    description: str            # Human-readable description
    commit_sha: str             # Reference commit
    affected_areas: List[str]   # Feature domains


# ============================================================================
# OUTPUT TO ORCHESTRATOR
# ============================================================================

class AgentOutput(TypedDict, total=False):
    """Response returned to Orchestrator."""
    agent: str                  # "changelog_composer"
    version: Optional[str]      # Version being documented
    changelog_content: str      # Generated/updated changelog content
    entries_added: int          # Number of new entries
    entries_skipped: int        # Skipped (duplicates/not worth logging)
    status: str                 # "success" or "error"
    processing_time_ms: int     # Execution time
    error_message: Optional[str]


# ============================================================================
# WORKFLOW STATE
# ============================================================================

class ChangelogAgentState(TypedDict, total=False):
    """State passed through the workflow."""
    # Input
    repository_id: str          # Repository identifier
    task_id: str                # Task ID
    user_id: Optional[str]      # User identifier for personalized memory
    version: Optional[str]      # Target version (e.g., "1.2.0")
    format_style: FormatStyle   # Changelog format style
    
    # Step 1: Fetch Commit (from task payload - last commit only)
    commit: Optional[CommitData]       # Single latest commit
    file_changes: List[FileChangeData]
    commit_fetched: bool
    
    # Step 2: Query KG
    kg_context: Dict[str, KGNodeContext]  # file_path -> context
    kg_query_success: bool
    
    # Step 3: Evaluate Worth
    evaluated_commit: Optional[ProcessedCommit]  # Single evaluated commit
    
    # Step 4: Categorize (LLM)
    categorized_commit: Optional[ProcessedCommit]  # Single categorized commit
    
    # Step 5: Generate Descriptions (LLM)
    described_commit: Optional[ProcessedCommit]  # Single described commit
    
    # Step 6: Check Duplicates
    existing_changelog: str      # Current changelog.md content
    final_commit: Optional[ProcessedCommit]  # Final commit ready for changelog
    
    # Step 7: Generate Output
    changelog_entries: List[ChangelogEntry]
    updated_changelog: str
    
    # Final Output
    agent_output: AgentOutput
    
    # Workflow Control
    current_step: str
    errors: List[str]
    start_time: float
