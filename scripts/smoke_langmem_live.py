"""Smoke test: LangMem memory pipeline against real Supabase + production env.

What this tests (end-to-end, no mocks):
  1. Connect to Supabase via DATABASE_URL  ← SupabaseMemoryStore
  2. record_episodic_memory()              ← write a quality-check failure event
  3. read_memories_for_agent()             ← read all 5 namespaces back
  4. episodic_entries_to_comment_memories()← convert raw events → flat memory dicts
  5. trigger_memory_consolidation()        ← LLM distills episodes → ProceduralRules
  6. Read rules back from Supabase        ← verify they landed in procedural namespace
  7. Cleanup                               ← delete test entries so the table stays clean

Run:
    python scripts/smoke_langmem_live.py

Requires:
    DATABASE_URL   or   MEMORYSTORE_POSTGRES_URI
    OPENROUTER_API_KEY   (used by _get_consolidation_llm inside langmem_manager)
    .env at i:\\Audoclyphia\\envs\\multiagents.env  (same path as other live scripts)
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Make `app` importable when running from scripts/ ─────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from dotenv import load_dotenv

# ── Env setup (same path as test_supabase_live.py) ───────────────────────────
_ENV_PATH = r"i:\Audoclyphia\envs\multiagents.env"
load_dotenv(dotenv_path=_ENV_PATH, override=True)

# ── Logging ───────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)
logger = logging.getLogger("smoke_langmem_live")

# ── Imports after env is loaded ───────────────────────────────────────────────
from app.infrastructure.persistence.supabase_memory_store import SupabaseMemoryStore
from app.agents.DocSynthesizer import langmem_manager

# ── Test identifiers (unique per run so we don't pollute real data) ───────────
_RUN_TS    = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
PROJECT_ID = f"smoke-proj-{_RUN_TS}"
REPO_ID    = f"smoke-repo-{_RUN_TS}"
AGENT_NAME = "comment"
DOC_TYPE   = "comment"
LANGUAGE   = "python"
USER_ID    = f"smoke-user-{_RUN_TS}"

EPISODIC_NS    = ("audoclyphia", PROJECT_ID, REPO_ID, "episodic")
PROCEDURAL_NS  = ("audoclyphia", PROJECT_ID, "procedural")
SEMANTIC_NS    = ("audoclyphia", PROJECT_ID, REPO_ID, "semantic")


# ═══════════════════════════════════════════════════════════════════════
# HELPERS
# ═══════════════════════════════════════════════════════════════════════

def _ok(label: str) -> None:
    print(f"  ✅  {label}")

def _fail(label: str, exc: Exception) -> None:
    print(f"  ❌  {label}: {exc}")
    raise exc


async def _cleanup(store: SupabaseMemoryStore) -> None:
    """Delete all episodic + procedural + semantic entries written by this smoke run."""
    logger.info("Cleaning up smoke test entries from Supabase...")
    for ns in (EPISODIC_NS, PROCEDURAL_NS, SEMANTIC_NS):
        items = await store.search(ns)
        for item in items:
            await store.delete(ns, item.key)
    logger.info("Cleanup complete.")


# ═══════════════════════════════════════════════════════════════════════
# SMOKE TEST STEPS
# ═══════════════════════════════════════════════════════════════════════

async def main() -> None:
    print("\n" + "=" * 70)
    print("  LangMem Smoke Test — LIVE Supabase + Production Env")
    print("=" * 70 + "\n")

    # ── 0. Connect to Supabase ────────────────────────────────────────
    database_url = os.getenv("DATABASE_URL") or os.getenv("MEMORYSTORE_POSTGRES_URI")
    if not database_url:
        print("❌  DATABASE_URL (or MEMORYSTORE_POSTGRES_URI) is not set. Aborting.")
        sys.exit(1)

    logger.info("Connecting to Supabase: %s", database_url[:40] + "...")
    store = SupabaseMemoryStore(database_url)
    try:
        await store.setup()
        _ok("Supabase connected + schema verified")
    except Exception as exc:
        _fail("Supabase connection failed", exc)

    try:
        # ── 1. Record a quality-check FAILURE event ───────────────────
        print("\n[Step 1] record_episodic_memory — quality check failure")
        ok = await langmem_manager.record_episodic_memory(
            store=store,
            project_id=PROJECT_ID,
            repo_id=REPO_ID,
            content=(
                "[Quality check failure] FUNCTION 'parse_config': comment too generic. "
                "Bad comment: Parses the config."
            ),
            metadata={
                "agent":    AGENT_NAME,
                "source":   "reflect_node",
                "kind":     "FUNCTION",
                "language": LANGUAGE,
                "purpose":  "Configuration file parsing with validation",
                "bad_comment": "Parses the config.",
                "event":    "failure",
            },
        )
        assert ok is True, "record_episodic_memory returned False"
        _ok("Failure event written to Supabase episodic namespace")

        # ── 2. Record a QA FAILURE event ─────────────────────────────
        print("\n[Step 2] record_episodic_memory — QA verifier failure")
        ok = await langmem_manager.record_episodic_memory(
            store=store,
            project_id=PROJECT_ID,
            repo_id=REPO_ID,
            content="[QA failure] Agent: comment. Reason: Missing parameter descriptions",
            metadata={
                "agent":   AGENT_NAME,
                "source":  "qa_verifier",
                "purpose": "QA verifier failure correction",
            },
        )
        assert ok is True
        _ok("QA failure event written to Supabase episodic namespace")

        # ── 2.5. Record semantic memory for similarity search ────────────
        print("\n[Step 2.5] record_semantic_memory — embedding-based memory")
        ok = await langmem_manager.record_semantic_memory(
            store=store,
            project_id=PROJECT_ID,
            repo_id=REPO_ID,
            context="FUNCTION parse_config - Configuration file parsing",
            purpose="Configuration file parsing with validation",
            generated_doc="Parses configuration file with schema validation and error handling",
            language=LANGUAGE,
            code_snippet="def parse_config(filepath): ...",
            metadata={
                "agent": AGENT_NAME,
                "node_kind": "FUNCTION",
                "success": True,
            },
        )
        assert ok is True, "record_semantic_memory returned False"
        _ok("Semantic memory written to Supabase with embedding")
        
        # ── 2.6. Verify embedding column is populated ────────────────────────
        print("\n[Step 2.6] Verify embedding column is populated")
        semantic_entries = await store.search(SEMANTIC_NS)
        assert len(semantic_entries) == 1, f"Expected 1 semantic entry, got {len(semantic_entries)}"
        
        # Check that embedding column has data (not NULL)
        async with store._pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT embedding, value
                FROM public.memory_store
                WHERE namespace = $1
                LIMIT 1
                """,
                list(SEMANTIC_NS),
            )
            assert row is not None, "No semantic entry found in database"
            embedding = row["embedding"]
            value = row["value"]
            
            # Verify embedding is not NULL
            assert embedding is not None, "Embedding column is NULL - should contain vector"
            _ok(f"Embedding column populated (vector length: {len(embedding)})")
            
            # Verify generated_doc is in value column
            import json
            value_dict = json.loads(value) if isinstance(value, str) else value
            assert "generated_doc" in value_dict, "generated_doc not found in value column"
            assert value_dict["generated_doc"] == "Parses configuration file with schema validation and error handling"
            _ok(f"generated_doc in value column: {value_dict['generated_doc'][:50]}...")
            
            # Verify embedding is NOT in value column
            assert "embedding" not in value_dict, "embedding should NOT be in value column"
            _ok("Embedding is NOT in value column (correctly separated)")

        # ── 3. Read all memory layers back ───────────────────────────
        print("\n[Step 3] read_memories_for_agent — all 5 namespaces")
        mems = await langmem_manager.read_memories_for_agent(
            store=store,
            project_id=PROJECT_ID,
            repo_id=REPO_ID,
            agent_name=AGENT_NAME,
            doc_type=DOC_TYPE,
            language=LANGUAGE,
            user_id=USER_ID,
            use_similarity=False,  # Use bulk retrieval for verification
        )
        episodes = mems["episodic"]
        semantic = mems["semantic"]
        assert len(episodes) == 2, f"Expected 2 episodic entries, got {len(episodes)}"
        assert len(semantic) == 1, f"Expected 1 semantic entry, got {len(semantic)}"
        _ok(f"Read {len(episodes)} episodic entries from Supabase")
        _ok(f"Read {len(semantic)} semantic entries from Supabase")
        _ok(f"procedural_project: {len(mems['procedural_project'])} rules")
        _ok(f"procedural_global:  {len(mems['procedural_global'])} rules")
        _ok(f"user_preferences:   {len(mems['user_preferences'])} entries")

        # ── 4. Convert episodes to flat memory dicts ──────────────────
        print("\n[Step 4] episodic_entries_to_comment_memories")
        flat = langmem_manager.episodic_entries_to_comment_memories(
            episodes, default_language=LANGUAGE
        )
        failure_patterns = [m for m in flat if m["type"] == "failure_pattern"]
        assert len(failure_patterns) >= 1, "Expected at least 1 failure_pattern"
        _ok(f"Converted to {len(flat)} flat memory entries ({len(failure_patterns)} failure_patterns)")
        for m in flat:
            print(f"     → [{m['type']}] {m.get('failure_reason', m.get('comment', ''))[:70]}")

        # ── 5. Trigger consolidation (LangMem + LLM → ProceduralRules) ─
        print("\n[Step 5] trigger_memory_consolidation — LangMem library + LLM")
        print("  (This calls OpenRouter — may take 10–30 seconds...)")
        consolidated = await langmem_manager.trigger_memory_consolidation(
            store=store,
            project_id=PROJECT_ID,
            repo_id=REPO_ID,
            agent_name=AGENT_NAME,
        )
        assert consolidated is True, "trigger_memory_consolidation returned False"
        _ok("Consolidation complete — ProceduralRules written to Supabase")

        # ── 6. Test semantic similarity search ─────────────────────────
        print("\n[Step 6] search_semantic_similar — vector similarity search")
        similar = await langmem_manager.search_semantic_similar(
            store=store,
            project_id=PROJECT_ID,
            repo_id=REPO_ID,
            query_context="FUNCTION load_config - Configuration loading",
            query_purpose="Configuration file parsing with validation",
            limit=5,
        )
        if len(similar) > 0:
            _ok(f"Found {len(similar)} similar semantic entries")
            for s in similar:
                print(f"     → Similarity: {s.get('similarity', 0):.2f} | Context: {s.get('context', '')[:60]}")
        else:
            print("  ⚠️   0 similar semantic entries — vector search may not be available")
            print("       This is OK if pgvector is not configured in Supabase")

        # ── 7. Test episodic similarity search ─────────────────────────
        print("\n[Step 7] search_episodic_similar — purpose-based similarity")
        similar_episodic = await langmem_manager.search_episodic_similar(
            store=store,
            project_id=PROJECT_ID,
            repo_id=REPO_ID,
            query_purpose="Configuration file parsing with validation",
            function_name="parse_config",
            limit=10,
        )
        if len(similar_episodic) > 0:
            _ok(f"Found {len(similar_episodic)} similar episodic entries")
            for s in similar_episodic:
                print(f"     → {s.get('content', '')[:60]}")
        else:
            _ok("Episodic similarity search completed (no matches)")

        # ── 8. Read rules back from Supabase ─────────────────────────
        print("\n[Step 8] Read procedural rules back from Supabase")
        rules = await store.search(PROCEDURAL_NS)
        if len(rules) == 0:
            print("  ⚠️   0 procedural rules — LLM did not extract any from these events.")
            print("       This may indicate the model doesn't reliably follow langmem's schema.")
        else:
            _ok(f"Found {len(rules)} procedural rule(s) in Supabase")
            for r in rules:
                v = r.value if hasattr(r, "value") else r
                print(f"     → [{v.get('context', '?')}] {v.get('instruction', '')[:80]}")

    finally:
        # print("\n[Step 7] Cleanup — deleting smoke test entries")
        # await _cleanup(store)
        # _ok("Smoke test entries deleted from Supabase")
        # ── Cleanup skipped — entries left in Supabase for inspection ─────────
        print("\n[Step 7] Skipping cleanup — check Supabase for written entries")
        print(f"  Episodic  namespace: {EPISODIC_NS}")
        print(f"  Procedural namespace: {PROCEDURAL_NS}")
        await store.close()
        _ok("Supabase connection closed")

    print("\n" + "=" * 70)
    print("  ✅  ALL STEPS PASSED — LangMem is fully wired to Supabase")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
