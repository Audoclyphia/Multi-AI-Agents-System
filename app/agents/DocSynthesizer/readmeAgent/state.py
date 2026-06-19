"""State definitions for README generation agent.

Implements the hybrid **GraphSearch + Youtu-GraphRAG** agentic retrieval
approach:

1.  Agentic dual-channel retrieval  – LLM-driven tool-calling loop that
    issues both *relational* Cypher queries and *semantic* vector searches
    against Neo4j
2.  Context verification  – deterministic check for required context blocks
    and optionally triggers a remediation retrieval round
3.  Per-section generation  – each section receives only its relevant
    context slice
4.  Grounded validation  – reviewer has access to context, not just the
    draft
"""

from typing import TypedDict, Optional, List, Literal, Dict, Any
from enum import Enum
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages
from typing import Annotated


# ============================================================================
# Configuration Enums
# ============================================================================

class Audience(str, Enum):
    """Target audience for the README."""
    USERS = "users"
    DEVELOPERS = "developers"
    CONTRIBUTORS = "contributors"
    INTERNAL = "internal"


class Goal(str, Enum):
    """Primary goal of the README."""
    GET_STARTED_FAST = "get_started_fast"
    API_REFERENCE = "api_reference"
    CONTRIBUTION_FOCUSED = "contribution_focused"
    ARCHITECTURE_OVERVIEW = "architecture_overview"


class Verbosity(str, Enum):
    """Level of detail in the README."""
    MINIMAL = "minimal"
    STANDARD = "standard"
    DETAILED = "detailed"


class Tone(str, Enum):
    """Writing tone for the README."""
    NEUTRAL = "neutral"
    FRIENDLY = "friendly"
    FORMAL = "formal"


class BadgeStyle(str, Enum):
    """Badge inclusion style (kept for internal backwards compat)."""
    NONE = "none"
    DETECTED = "detected"
    CUSTOM = "custom"


# ============================================================================
# Available Sections
# ============================================================================

ALL_AVAILABLE_SECTIONS: List[str] = [
    "title_description",
    "project_overview",
    "features",
    "requirements",
    "installation",
    "quickstart",
    "usage",
    "configuration",
    "api",
    "cli_reference",
    "architecture",
    "project_structure",
    "development",
    "testing",
    "contributing",
    "additional_documentation",  # Cross-references to other markdown files
    "license",
]


# ============================================================================
# TypedDicts
# ============================================================================

class ReadmeConfig(TypedDict, total=False):
    """Configuration for README generation."""
    audience: Audience
    goal: Goal
    verbosity: Verbosity
    tone: Tone
    include_badges: bool           # plain boolean — True to include, False to omit
    sections: List[str]
    mode: str                       # "generate" (default) | "update" | "partial"
    custom_markdowns: Optional[List["MarkdownOutputConfig"]]


class MarkdownOutputConfig(TypedDict, total=False):
    """Per-output custom markdown file spec."""
    path: str           # destination file path (required)
    title: Optional[str]
    # Internal fields kept for backward-compatibility with nodes
    file_path: Optional[str]
    tone: Optional[Any]
    sections: Optional[List[str]]
    include_badges: Optional[Any]
    include_folder_structure: Optional[bool]
    image_path: Optional[str]



# ============================================================================
# Shared types  (canonical definitions live in DocSynthesizer/state.py)
# Re-exported here so existing consumers don't need to change imports.
# ============================================================================

from ..state import (              # noqa: E402  — after local definitions
    ContextChunk,
    RepositoryContext,
    KGSchemaInfo,
    KG_SCHEMA,
    KG_CONCEPTUAL_SCHEMA,
    MarkdownReference,
)


# ============================================================================
# Main workflow state
# ============================================================================

class ReadmeAgentState(TypedDict, total=False):
    """State for the agentic README generation workflow.

    The ``messages`` field uses LangGraph's ``add_messages`` reducer so
    the agentic retrieval node can accumulate tool-call / tool-result
    messages across iterations.
    """

    # ---- Input ----------------------------------------------------------
    repository_id: str
    task_id: str
    user_id: Optional[str]  # User identifier for personalized memory

    # ---- Configuration ---------------------------------------------------
    config: ReadmeConfig

    # ---- LLM message history (for the agentic retrieval loop) -----------
    messages: Annotated[list[AnyMessage], add_messages]

    # ---- Agentic retrieval results --------------------------------------
    retrieved_context: List[ContextChunk]
    retrieval_rounds: int              # how many retrieve→verify iterations done
    context_sufficient: bool           # set by the verification node

    # ---- Structured context (built from context chunks) -----------------
    repository_context: RepositoryContext
    cross_repo_topology: Dict[str, Any]

    # ---- Section planning ------------------------------------------------
    planned_sections: List[str]

    # ---- Generation state ------------------------------------------------
    current_step: Literal[
        "agentic_retrieval",
        "verify_context",
        "plan_sections",
        "generate_sections",
        "grounded_validation",
        "complete",
    ]

    # ---- Output ----------------------------------------------------------
    readme_content: str
    readme_outputs: List[Dict[str, Any]]
    markdown_outputs: Optional[List[MarkdownOutputConfig]]
    markdown_references: Optional[List[MarkdownReference]]  # other markdown files being generated

    # ---- Update mode (optional) -----------------------------------------
    existing_markdowns: Optional[Dict[str, Any]]       # previous README content for updates
    added_nodes: Optional[List[Dict[str, Any]]]
    modified_nodes: Optional[List[Dict[str, Any]]]
    after_modification_nodes: Optional[List[Dict[str, Any]]]
    deleted_nodes: Optional[List[Dict[str, Any]]]
    files: Optional[List[Dict[str, Any]]]

    # ---- Project mode ---------------------------------------------------
    project_context: Optional[Dict[str, Any]]
    project_readme: Optional[str]
    topology_edge_snapshot: Optional[List[str]]

    # ---- Error handling --------------------------------------------------
    error: Optional[str]

    # ---- Feedback --------------------------------------------------------
    qa_feedback: Optional[Dict[str, Any]]