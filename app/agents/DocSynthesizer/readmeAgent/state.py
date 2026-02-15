 
# from typing import Dict, Any, List, Optional
# from pydantic import Field, BaseModel
# from enum import Enum

# from ..base.state import AgentState
# from ...domain.enums.agent_type import AgentType
# from ...domain.enums.task_type import TaskType


# class ReadmeAgentState(AgentState):
#     """
#     Extended state for README generation agent with protobuf task support.
#     """
    
#     # Task information
#     task_type: str = Field(
#         default="unknown",
#         description="Type of task (initialize, update, regenerate)"
#     )
    
#     task_analysis: Dict[str, Any] = Field(
#         default_factory=dict,
#         description="Analysis of the protobuf task"
#     )
    
#     # Repository data from protobuf
#     repository_context: Dict[str, Any] = Field(
#         default_factory=dict,
#         description="Repository information from protobuf"
#     )
    
#     file_structure: List[Dict[str, Any]] = Field(
#         default_factory=list,
#         description="File structure from protobuf"
#     )
    
#     package_info: Optional[Dict[str, Any]] = Field(
#         default=None,
#         description="Package/dependency information"
#     )
    
#     documentation_config: Optional[Dict[str, Any]] = Field(
#         default=None,
#         description="Documentation configuration from protobuf"
#     )
    
#     # Analysis results
#     knowledge_graph_data: Dict[str, Any] = Field(
#         default_factory=dict,
#         description="Data retrieved from knowledge graph"
#     )
    
#     changes_analysis: Dict[str, Any] = Field(
#         default_factory=dict,
#         description="Analysis of file changes (for UpdateTask)"
#     )
    
#     # README generation
#     readme_outline: Optional[str] = Field(
#         default=None,
#         description="Generated README outline"
#     )
    
#     readme_outline_structured: List[Dict[str, Any]] = Field(
#         default_factory=list,
#         description="Structured outline"
#     )
    
#     readme_content: Optional[str] = Field(
#         default=None,
#         description="Complete README content"
#     )
    
#     readme_sections: Dict[str, str] = Field(
#         default_factory=dict,
#         description="README content by sections"
#     )
    
#     readme_metadata: Dict[str, Any] = Field(
#         default_factory=dict,
#         description="Metadata about the generated README"
#     )
    
#     # Validation
#     validation_results: Dict[str, Any] = Field(
#         default_factory=dict,
#         description="README validation results"
#     )
    
#     quality_score: float = Field(
#         default=0.0,
#         ge=0.0,
#         le=1.0,
#         description="Quality score of generated README"
#     )
    
#     # Generation stats
#     rewrite_count: int = Field(
#         default=0,
#         description="Number of rewrites"
#     )
    
#     # Output
#     final_result: Optional[Dict[str, Any]] = Field(
#         default=None,
#         description="Final documentation file structure"
#     )
    
#     def is_initialization_task(self) -> bool:
#         """Check if this is an initialization task"""
#         return self.task_type.lower() in ['initialize', 'initialization']
    
#     def is_update_task(self) -> bool:
#         """Check if this is an update task"""
#         return self.task_type.lower() in ['update', 'patch']
    
#     def get_repository_name(self) -> str:
#         """Get repository full name"""
#         return self.repository_context.get('full_name', 'unknown')
    
#     def get_repository_language(self) -> str:
#         """Get primary programming language"""
#         return self.repository_context.get('language', 'unknown')
    
#     def get_config_value(self, key: str, default: Any = None) -> Any:
#         """Get value from documentation config"""
#         if not self.documentation_config:
#             return default
#         return self.documentation_config.get(key, default)
    
#     def should_include_diagrams(self) -> bool:
#         """Check if diagrams should be included"""
#         return self.get_config_value('include_diagrams', False)
    
#     def should_include_examples(self) -> bool:
#         """Check if examples should be included"""
#         return self.get_config_value('include_examples', True)
    
#     def get_tone(self) -> str:
#         """Get documentation tone"""
#         return self.get_config_value('tone', 'technical')
    
#     def get_dependencies_summary(self) -> Dict[str, List[str]]:
#         """Get summary of dependencies"""
#         if not self.package_info:
#             return {}
        
#         summary = {}
        
#         # Map dependency types
#         dep_types = ['dependencies', 'dev_dependencies', 'peer_dependencies']
        
#         for dep_type in dep_types:
#             if dep_type in self.package_info and self.package_info[dep_type]:
#                 deps = self.package_info[dep_type]
#                 if isinstance(deps, dict):
#                     summary[dep_type] = list(deps.keys())[:10]  # Top 10
        
#         return summary
    
#     def get_changed_files_summary(self) -> Dict[str, Any]:
#         """Get summary of changed files for UpdateTask"""
#         if not self.is_update_task() or not self.changes_analysis:
#             return {}
        
#         return {
#             "total_changed": len(self.changes_analysis.get('changed_files', [])),
#             "added": sum(1 for f in self.changes_analysis.get('changed_files', []) 
#                         if f.get('status') == 'ADDED'),
#             "modified": sum(1 for f in self.changes_analysis.get('changed_files', []) 
#                           if f.get('status') == 'MODIFIED'),
#             "deleted": sum(1 for f in self.changes_analysis.get('changed_files', []) 
#                           if f.get('status') == 'DELETED'),
#             "impact_areas": self.changes_analysis.get('impact_areas', [])
#         }
    
#     def to_task_result_format(self) -> Dict[str, Any]:
#         """Convert to format compatible with TaskResult protobuf"""
#         if not self.final_result:
#             return {}
        
#         return {
#             "generated_files": [self.final_result],
#             "stats": {
#                 "total_files": 1,
#                 "total_tokens": len(self.readme_content.split()) if self.readme_content else 0,
#                 "processing_time_seconds": self.metadata.get('processing_time', 0),
#                 "models_used": [self.metadata.get('model', 'unknown')]
#             },
#             "metadata": {
#                 "agent": self.agent_type.value if hasattr(self.agent_type, 'value') else str(self.agent_type),
#                 "task_type": self.task_type,
#                 "quality_score": self.quality_score,
#                 "validation_passed": self.validation_results.get('passed', False)
#             }
#         }
    
#     @classmethod
#     def from_protobuf_task(cls, task: Any, agent_type: AgentType) -> 'ReadmeAgentState':
#         """Create state from protobuf task"""
#         # This would be implemented in the ProtobufMapper
#         # For now, return a basic state
#         return cls(
#             agent_type=agent_type,
#             current_task=task,
#             task_type=getattr(task, 'task_type', 'unknown')
#         )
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
    project_type: str
    detected_badges: List[str]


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