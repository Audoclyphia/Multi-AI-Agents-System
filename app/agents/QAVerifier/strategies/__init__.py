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
from .registry import StrategyRegistry

# ── Placeholder imports ─────────────────────────────────────────────────────
# The strategies below are defined by the plan but not yet implemented.
# Uncomment each line as the corresponding file is created.
# Until then, all non-readme doc_types fall back to ChunkedClaimStrategy
# via the registry's fallback mechanism — verified but non-specific.
#
# from .structural_api import StructuralApiStrategy    # doc_type="api"
# from .uml_relational import UMLRelationalStrategy    # doc_type="uml"
# from .sampled_comment import SampledCommentStrategy  # doc_type="comments"
# from .changelog_commit import ChangelogCommitStrategy  # doc_type="changelog"

__all__ = [
    "ChunkedClaimStrategy",
    "UMLRelationalStrategy",
    "ChangelogStrategy",
    "StrategyRegistry",
]