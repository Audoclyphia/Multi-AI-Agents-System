"""
Import all strategy modules to trigger @StrategyRegistry.register decorators.

Each module registers itself under its own doc_type at import time.
Order does not matter — the registry is keyed by doc_type string.

To add a new doc type:
  1. Create strategies/my_new_type.py with a class decorated @StrategyRegistry.register
  2. Add the import here
  3. No other file needs to change
"""

from .chunked_claim import ChunkedClaimStrategy
from .uml_relational import UMLRelationalStrategy
from .changelog import ChangelogStrategy
from .api import StructuralApiStrategy
from .registry import StrategyRegistry

# To add a new doc type:
#   1. Create strategies/my_new_type.py with @StrategyRegistry.register
#   2. Add the import here — no other file needs to change.

__all__ = [
    "ChunkedClaimStrategy",
    "UMLRelationalStrategy",
    "ChangelogStrategy",
    "StructuralApiStrategy",
    "StrategyRegistry",
]