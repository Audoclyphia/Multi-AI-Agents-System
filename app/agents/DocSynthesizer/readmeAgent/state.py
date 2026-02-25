"""State definitions for README generation agent."""

from typing import TypedDict, Optional, List, Literal, Dict, Any
from enum import Enum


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
    sibling_repositories: List[Dict[str, Any]]  # [{"full_name": ..., "id": ...}, ...]


class ReadmeAgentState(TypedDict, total=False):
    """State for README generation workflow."""
    # Input
    repository_id: str
    task_id: str

    # Configuration
    config: ReadmeConfig

    # Context from KG
    repository_context: RepositoryContext

    # Generation state
    current_step: Literal[
        "gather_context",
        "analyze",
        "plan_sections",
        "generate_sections",
        "assemble",
        "validate",
        "complete"
    ]

    # Section planning
    planned_sections: List[str]

    # Generated sections
    sections: List[ReadmeSection]

    # Output
    readme_content: str

    # Error handling
    error: Optional[str]
    retry_count: int