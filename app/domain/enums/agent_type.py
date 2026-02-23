from enum import Enum
from typing import List


class AgentType(str, Enum):
    """Types of agents in the documentation system."""

    # Top-level orchestrators
    ORCHESTRATOR = "orchestrator"
    DOC_SYNTHESIZER = "doc_synthesizer"

    # DocSynthesizer sub-agents
    README = "readme"
    OPENAPI = "openapi"
    COMMENTS = "comments"

    DIAGRAMS = "diagrams"
    
    # Other specialised agents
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

    @classmethod
    def doc_synthesizer_sub_agents(cls) -> List["AgentType"]:
        """Return the set of agent types managed by the DocSynthesizer."""
        return [cls.README, cls.DIAGRAMS, cls.OPENAPI, cls.COMMENTS]