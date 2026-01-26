from dataclasses import dataclass, field
from typing import Optional, List
from datetime import datetime
from pathlib import PurePosixPath
import os


@dataclass
class FileMetadata:
    """Metadata information about a file."""
    path: str
    size: int
    encoding: str = "utf-8"
    last_modified: Optional[datetime] = None
    is_binary: bool = False
    lines_of_code: int = 0
    
    def __post_init__(self):
        if self.size < 0:
            raise ValueError("File size cannot be negative")


@dataclass
class File:
    """Represents a file in the repository with its content and metadata."""
    path: str
    content: str
    metadata: FileMetadata
    language: Optional[str] = None
    is_ignored: bool = False
    tags: List[str] = field(default_factory=list)
    
    def __post_init__(self):
        # Normalize path separators
        self.path = self.path.replace('\\', '/')
    
    @property
    def filename(self) -> str:
        """Returns the filename without the full path."""
        # Use PurePosixPath for consistent cross-platform behavior
        return PurePosixPath(self.path).name
    
    @property
    def extension(self) -> str:
        """Returns the file extension (without the leading dot).
        
        Returns empty string for dotfiles like .gitignore
        For .tar.gz, returns 'gz' (last extension only)
        """
        name = self.filename
        # Handle dotfiles (e.g., .gitignore, .env)
        if name.startswith('.') and name.count('.') == 1:
            return ""
        # Get suffix using pathlib
        suffix = PurePosixPath(name).suffix
        return suffix[1:] if suffix else ""  # Remove leading dot
    
    @property
    def full_extension(self) -> str:
        """Returns all extensions (e.g., 'tar.gz' for file.tar.gz)."""
        name = self.filename
        if name.startswith('.') and name.count('.') == 1:
            return ""
        parts = name.split('.')
        if len(parts) > 2:
            return '.'.join(parts[1:])
        elif len(parts) == 2:
            return parts[1]
        return ""