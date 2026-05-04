from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any, Dict
from langchain_core.runnables.config import RunnableConfig
from ..state import QAVerifierState

class DocVerificationStrategy(ABC):
    """Abstract base for all Tier 2 doc-type verification strategies."""
    
    @abstractmethod
    async def verify(self, state: QAVerifierState, config: RunnableConfig) -> Dict[str, Any]:
        """Execute the verification logic for this strategy."""
        pass
