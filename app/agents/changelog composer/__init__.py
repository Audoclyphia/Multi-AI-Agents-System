"""Changelog Composer Agent - Generate changelog from GitHub commits.

Uses Knowledge Graph for file context and LLM for intelligent
categorization and description generation.

Workflow:
1. Fetch commits from GitHub webhook payload
2. Query KG for context about changed files
3. Evaluate if changes are worth logging
4. Categorize commits (Added, Changed, Fixed, etc.)
5. Generate user-friendly descriptions
6. Check for duplicate entries in existing changelog
7. Format and output updated changelog
"""

from .changelog_agent import ChangelogComposerAgent
from .state import (
    ChangeCategory,
    FormatStyle,
    CommitData,
    FileChangeData,
    KGNodeContext,
    ProcessedCommit,
    ChangelogEntry,
    AgentOutput,
    ChangelogAgentState,
)
from .tools import (
    create_changelog_agent_tools,
    CommitFetcherTool,
    KnowledgeGraphQueryTool,
    ChangeEvaluatorTool,
    CommitCategorizerTool,
    DescriptionGeneratorTool,
    DuplicateCheckerTool,
    ChangelogFormatterTool,
)

__all__ = [
    # Main Agent
    "ChangelogComposerAgent",
    
    # State & Types
    "ChangeCategory",
    "FormatStyle",
    "CommitData",
    "FileChangeData",
    "KGNodeContext",
    "ProcessedCommit",
    "ChangelogEntry",
    "AgentOutput",
    "ChangelogAgentState",
    
    # Tools
    "create_changelog_agent_tools",
    "CommitFetcherTool",
    "KnowledgeGraphQueryTool",
    "ChangeEvaluatorTool",
    "CommitCategorizerTool",
    "DescriptionGeneratorTool",
    "DuplicateCheckerTool",
    "ChangelogFormatterTool",
]
