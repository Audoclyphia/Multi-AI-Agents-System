"""Shared lazy loader for the NLI cross-encoder model.

Placed inside strategies/ so it is co-located with the only consumers.
Loaded once per process via double-checked locking; subsequent calls return
the cached instance.  predict() is exposed as a coroutine so callers can
offload CPU work to a thread-pool executor without blocking the event loop.
"""

from __future__ import annotations

import asyncio
import logging
import threading

from ..verifier_config import TIER2_NLI_MODEL

logger = logging.getLogger(__name__)

_nli_model = None
_nli_lock = threading.Lock()


def get_nli_model():
    """
    Return the singleton CrossEncoder instance, loading it on first call.

    Thread-safe via double-checked locking: the outer check avoids acquiring
    the lock on every call after the model is loaded; the inner check prevents
    a second thread from re-loading after it waited on the lock.

    The model is ~85 MB and runs comfortably on CPU.  Loading takes ~2–3 s
    the first time; all subsequent calls are instant.

    Returns:
        sentence_transformers.CrossEncoder  with three output classes:
            index 0 → contradiction
            index 1 → entailment
            index 2 → neutral
        predict() returns a 2-D array: shape (n_pairs, 3).
        Use scores[i].argmax() to get the winning label index.
    """
    global _nli_model
    if _nli_model is None: # fast path - no lock needed once loaded
        with _nli_lock:
            if _nli_model is None: # second check inside the lock
                logger.info("Loading NLI model '%s' — first call only.", TIER2_NLI_MODEL)
                from sentence_transformers import CrossEncoder
                _nli_model = CrossEncoder(TIER2_NLI_MODEL)
                logger.info("NLI model loaded.")
    return _nli_model


async def nli_predict_async(pairs: list) -> "np.ndarray":
    """
    Run CrossEncoder.predict() in a thread-pool executor.

    predict() is CPU-bound and not thread-safe in all sentence-transformers
    versions when called concurrently.  Running it in run_in_executor:
      1. Frees the event loop during inference.
      2. Serialises calls through Python's GIL, which is sufficient for
         inference-only (read-only weights) thread safety in practice.

    Args:
        pairs: List of (premise, hypothesis) string tuples.

    Returns:
        ndarray of shape (n_pairs, 3): contradiction / entailment / neutral scores.
    """
    model = get_nli_model()
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, model.predict, pairs)


# Label index mapping — matches the deberta-v3-small NLI label order.
NLI_LABELS = ["contradiction", "entailment", "neutral"]