from enum import Enum, auto

class TaskType(str, Enum):
    """Types of documentation tasks."""
    INITIALIZE = "initialize"      # New repository, generate from scratch
    UPDATE = "update"              # Update existing docs based on changes
    REGENERATE = "regenerate"      # Full regeneration of docs
    PARTIAL = "partial"            # Partial update (specific sections)
    UNKNOWN = "unknown"


class TaskStatus(str, Enum):
    """Status of a documentation task."""
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"
    PARTIAL_SUCCESS = "partial_success"
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMEOUT = "timeout"


class DocumentationSection(str, Enum):
    """Sections of documentation that can be generated."""
    TITLE = "title"
    DESCRIPTION = "description"
    BADGES = "badges"
    FEATURES = "features"
    INSTALLATION = "installation"
    QUICK_START = "quick_start"
    USAGE = "usage"
    API_REFERENCE = "api_reference"
    CONFIGURATION = "configuration"
    ARCHITECTURE = "architecture"
    CONTRIBUTING = "contributing"
    LICENSE = "license"
    CHANGELOG = "changelog"