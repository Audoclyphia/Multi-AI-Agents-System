import os
from abc import ABC, abstractmethod
from typing import Dict, List, Optional, Tuple

from ..state import DiagramSpec

# ── Clutter check thresholds ──────────────────────────────────────────
# Environment-backed constants to allow dynamic adjustment of diagram complexity.
UML_MAX_CLASS_NAMESPACES = int(os.environ.get("UML_MAX_CLASS_NAMESPACES", 5))
UML_MAX_CLASS_ENTITIES = int(os.environ.get("UML_MAX_CLASS_ENTITIES", 20))
UML_MAX_RENDER_FIX_RETRIES = int(os.environ.get("UML_RENDER_FIX_RETRIES", 5))

class DiagramPromptBuilder(ABC):
    """Strategy interface: builds LLM prompts for a specific diagram syntax (Mermaid, PlantUML, etc.)"""

    @abstractmethod
    def build_system_prompt(self, spec: DiagramSpec, guidance: str) -> str:
        """Return the system prompt for this diagram type and syntax."""

    @abstractmethod
    def build_generation_prompt(
        self,
        spec: DiagramSpec,
        repository_context: Dict,
        context_data: Optional[List[Dict]] = None,
        memory_context: str = "",
        syntax_rules: str = "",
        cross_repo_topology: Optional[Dict] = None,
        user_prompt: Optional[str] = None,
    ) -> str:
        """Build the user prompt for generating a diagram."""

    @abstractmethod
    def build_update_generation_prompt(
        self,
        spec: DiagramSpec,
        repository_context: Dict,
        context_data: List[Dict],
        existing_content: str,
        memory_context: str = "",
        syntax_rules: str = "",
        cross_repo_topology: Optional[Dict] = None,
        user_prompt: Optional[str] = None,
    ) -> str:
        """Build the user prompt for updating an existing diagram."""

    @abstractmethod
    def build_validation_prompt(
        self,
        spec: DiagramSpec,
        diagram_content: str,
        context_data: Optional[List[Dict]] = None,
    ) -> str:
        """Build the prompt for validating/correcting a diagram."""

    @abstractmethod
    def build_render_fix_prompt(
        self,
        broken_diagram: str,
        error: str,
        diagram_type: str,
    ) -> str:
        """Build the prompt for fixing a diagram that failed to render."""

    @abstractmethod
    def sanitize(self, diagram_content: str, diagram_type: str) -> str:
        """Apply syntax‑specific clean‑up (e.g., remove fences, fix common mistakes)."""

    @abstractmethod
    async def check_syntax(self, diagram_content: str, diagram_type: str) -> Tuple[bool, str]:
        """Return (is_valid, error_message) for the given diagram source."""