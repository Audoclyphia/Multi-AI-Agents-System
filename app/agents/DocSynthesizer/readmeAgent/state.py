"""State definitions for README generation agent.

Implements the hybrid **GraphSearch + Youtu-GraphRAG** agentic retrieval
approach:

1.  Agentic dual-channel retrieval  – LLM-driven tool-calling loop that
    issues both *relational* Cypher queries and *semantic* vector searches
    against Neo4j
2.  Context verification  – LLM checks completeness per section and
    optionally triggers a remediation retrieval round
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
    """Badge inclusion style."""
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
    "license",
]


# ============================================================================
# TypedDicts
# ============================================================================

class ReadmeConfig(TypedDict):
    """Configuration for README generation."""
    audience: Audience
    goal: Goal
    verbosity: Verbosity
    tone: Tone
    include_badges: BadgeStyle
    custom_badges: Optional[List[str]]
    sections: List[str]
    project_scope: bool  # True → README covers the full project (all sibling repos)
    mode: str  # "generate" (default) | "update" | "partial"


class ReadmeSection(TypedDict):
    """Individual README section."""
    name: str
    content: str
    order: int
    included: bool


class RepositoryContext(TypedDict, total=False):
    """Context gathered from knowledge graph."""
    name: str
    description: Optional[str]
    tech_stack: List[str]
    main_languages: List[str]
    entry_points: List[str]
    files: List[str]
    directory_structure: str
    dependencies: List[str]
    core_components: List[Dict[str, Any]]
    key_features: List[str]
    has_cli: bool
    has_api: bool
    has_tests: bool
    license_type: Optional[str]
    package_manager: Optional[str]
    scripts: Dict[str, str]
    config_files: List[str]
    project_types: List[str]
    detected_badges: List[str]

    # Project-scope fields (populated when project_scope=True in config)
    project_name: Optional[str]
    project_description: Optional[str]
    sibling_repositories: List[Dict[str, Any]]

    # Badge guidance text (from BadgeDetectorTool)
    badge_guidance: Optional[str]


# ============================================================================
# KG Schema representation
# ============================================================================

class KGSchemaInfo(TypedDict, total=False):
    """Knowledge-graph schema descriptor."""
    node_kinds: List[str]                         # e.g. ["REPOSITORY","FILE","CLASS",...]
    relationship_types: List[str]                  # e.g. ["CONTAINS","USES",...]
    properties_by_kind: Dict[str, List[str]]       # kind → [prop1, prop2, ...]
    sample_nodes: List[Dict[str, Any]]             # small sample for LLM orientation
    has_vector_index: bool                          # whether a vector index exists


# Hardcoded schema — the indexing pipeline guarantees this structure.
KG_SCHEMA: KGSchemaInfo = {
    "node_kinds": [
        "REPOSITORY", "MODULE", "FILE", "CLASS",
        "INTERFACE", "FUNCTION", "CLUSTER",
    ],
    "relationship_types": [
        "CONTAINS", "INHERITS", "USES", "IMPLEMENTS", "DEPENDS_ON",
    ],
    "properties_by_kind": {
        "REPOSITORY": ["name", "uri", "file_path", "metadata_json", "created_at", "updated_at"],
        "MODULE":     ["name", "uri", "file_path", "metadata_json", "created_at", "updated_at"],
        "FILE":       ["name", "uri", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "text_embedding",
                       "metadata_json", "created_at", "updated_at"],
        "CLASS":      ["name", "uri", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "text_embedding",
                       "metadata_json", "created_at", "updated_at"],
        "INTERFACE":  ["name", "uri", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "text_embedding",
                       "metadata_json", "created_at", "updated_at"],
        "FUNCTION":   ["name", "uri", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "text_embedding",
                       "metadata_json", "created_at", "updated_at"],
        "CLUSTER":    ["name", "uri", "centroid", "summary_purpose", "summary_feature_domain",
                       "metadata_json", "created_at", "updated_at"],
    },
    "has_vector_index": True,
}


# ============================================================================
# Context collected during agentic retrieval
# ============================================================================

class ContextChunk(TypedDict, total=False):
    """A single piece of retrieved context."""
    source: str                       # "relational" | "semantic"
    query: str                        # the Cypher or search text used
    data: Any                         # raw result rows / text snippets
    relevant_sections: List[str]      # which README sections this serves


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

    # ---- Update mode (optional) -----------------------------------------
    existing_readme: Optional[str]       # previous README content for updates
    changed_files: Optional[List[str]]   # files that changed (scoped updates)

    # ---- Error handling --------------------------------------------------
    error: Optional[str]
    retry_count: int