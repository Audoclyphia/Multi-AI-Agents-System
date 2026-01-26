from dataclasses import dataclass, field
from typing import Dict, List
from datetime import datetime, timezone

from app.domain.enums.doc_type import DocumentationType, OutputFormat


def _utc_now() -> datetime:
    """Returns current UTC time as timezone-aware datetime."""
    return datetime.now(timezone.utc)


@dataclass
class DocumentationFile:
    path: str
    content: str
    doc_type: DocumentationType
    format: OutputFormat = OutputFormat.MARKDOWN
    is_main_readme: bool = False
    metadata: Dict[str, str] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)
    generated_at: datetime = field(default_factory=_utc_now)


@dataclass
class GenerationResult:
    task_id: str
    status: str
    files: List[DocumentationFile] = field(default_factory=list)
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    processing_time_seconds: float = 0.0
    token_usage: Dict[str, int] = field(default_factory=dict)