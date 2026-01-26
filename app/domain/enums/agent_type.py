from enum import Enum


class AgentType(str, Enum):
    """Types of agents in the documentation system."""
    
    # Top-level orchestrators
    SUPERVISOR = "supervisor"
    DOC_SYNTHESIZER = "doc_synthesizer"
    
    CODE_ANALYZER = "code_analyzer"
    API_DOCUMENTER = "api_documenter"
    CHANGELOG_GENERATOR = "changelog_generator"
    DIAGRAM_GENERATOR = "diagram_generator"
    QUALITY_CHECKER = "quality_checker"
    UNKNOWN = "unknown"
    
    @classmethod
    def from_string(cls, value: str) -> "AgentType":
        """Convert string to AgentType, defaulting to UNKNOWN."""
        try:
            return cls(value.lower())
        except ValueError:
            return cls.UNKNOWN