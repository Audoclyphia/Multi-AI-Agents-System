"""Strategy registry — maps doc_type strings to pre-instantiated strategy objects."""

from __future__ import annotations

import logging
from typing import ClassVar, Dict, Type

from .base import DocVerificationStrategy

logger = logging.getLogger(__name__)


class StrategyRegistry:
    """
    Singleton-style registry for Tier 2 verification strategies.

    Registration happens at import time via the @StrategyRegistry.register
    decorator on each concrete strategy class.  The decorator instantiates
    the class immediately and caches the instance — so get() is a simple
    dict lookup with no repeated construction.

    Unknown doc_types fall back to the 'readme' strategy (ChunkedClaimStrategy)
    rather than raising, so new doc types introduced elsewhere in the system
    degrade gracefully to NLI-based claim verification.

    Usage:
        strategy = StrategyRegistry.get("readme")
        result   = await strategy.verify(state, config)
    """

    # Maps doc_type → live strategy instance (not the class).
    _instances: ClassVar[Dict[str, DocVerificationStrategy]] = {}

    # The doc_type used as fallback when an unknown type is requested.
    _fallback_doc_type: ClassVar[str] = "readme"

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    @classmethod
    def register(
        cls, strategy_cls: Type[DocVerificationStrategy]
    ) -> Type[DocVerificationStrategy]:
        """
        Class decorator.  Instantiates the strategy and stores it.

        Example:
            @StrategyRegistry.register
            class MyStrategy(DocVerificationStrategy):
                @property
                def doc_type(self) -> str:
                    return "my_doc_type"
        """
        instance = strategy_cls()
        doc_type = instance.doc_type

        if doc_type in cls._instances:
            logger.warning(
                "StrategyRegistry: overwriting existing strategy for doc_type='%s' "
                "with %s — duplicate import?",
                doc_type,
                strategy_cls.__name__,
            )

        cls._instances[doc_type] = instance
        logger.debug(
            "StrategyRegistry: registered %s for doc_type='%s'",
            strategy_cls.__name__,
            doc_type,
        )
        return strategy_cls

    # ------------------------------------------------------------------
    # Retrieval
    # ------------------------------------------------------------------

    @classmethod
    def get(cls, doc_type: str) -> DocVerificationStrategy:
        """
        Return the strategy instance for the given doc_type.

        Falls back to the 'readme' strategy for unknown types so the system
        degrades gracefully rather than hard-failing.  Logs a warning so the
        fallback is visible in production logs.

        Raises RuntimeError only if neither the requested type nor the fallback
        are registered — which means __init__.py failed to import strategies.
        """
        instance = cls._instances.get(doc_type)
        if instance is not None:
            return instance

        fallback = cls._instances.get(cls._fallback_doc_type)
        if fallback is not None:
            logger.warning(
                "StrategyRegistry: no strategy for doc_type='%s', "
                "falling back to '%s'",
                doc_type,
                cls._fallback_doc_type,
            )
            return fallback

        raise RuntimeError(
            f"StrategyRegistry has no strategy for doc_type='{doc_type}' and no "
            f"fallback registered under '{cls._fallback_doc_type}'. "
            "Ensure strategies/__init__.py imports all strategy modules before "
            "any call to StrategyRegistry.get()."
        )

    # ------------------------------------------------------------------
    # Introspection helpers (used in tests)
    # ------------------------------------------------------------------

    @classmethod
    def registered_types(cls) -> list[str]:
        """Return all registered doc_type strings."""
        return list(cls._instances.keys())

    @classmethod
    def clear(cls) -> None:
        """Reset the registry.  Only call this from tests."""
        cls._instances.clear()