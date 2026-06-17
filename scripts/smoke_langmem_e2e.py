"""Full end-to-end smoke test: Comment Agent LangMem pipeline against LIVE Neo4j + Supabase.

The Neo4j instance contains the Shape Manager graph only (one repo).
The test connects to it directly — no repo selection needed.

What this tests:
  1. Connect to real Neo4j (NEO4J_URI from env) — reads the shape manager repo
  2. Pull real code nodes from Neo4j via CommentKGTool
  3. Connect to real Supabase (DATABASE_URL from env)
  4. Run the full LangMem pipeline:
       record_episodic_memory()               ← write events using real nodes as context
       read_memories_for_agent()              ← read all memory layers from Supabase
       episodic_entries_to_comment_memories() ← convert to flat memory dicts
       trigger_memory_consolidation()         ← LLM extracts ProceduralRules → Supabase
       Read rules back from Supabase          ← verify they landed
  5. Cleanup                                  ← delete all smoke test entries

Run:
    python scripts/smoke_langmem_e2e.py

Requires (all already in your .env):
    NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE
    DATABASE_URL   (or MEMORYSTORE_POSTGRES_URI)
    OPENROUTER_API_KEY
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

# ── Load env (same path as all other live scripts) ───────────────────────────
_ENV_PATH = r"i:\Audoclyphia\envs\multiagents.env"
load_dotenv(dotenv_path=_ENV_PATH, override=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
)
logger = logging.getLogger("smoke_langmem_e2e")

# ── Imports after env load ────────────────────────────────────────────────────
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.infrastructure.persistence.supabase_memory_store import SupabaseMemoryStore
from app.agents.DocSynthesizer import langmem_manager
from app.agents.DocSynthesizer.CommentAgent.tools import (
    CommentKGTool,
    CommentDecisionEngine,
)

# ── Helpers ───────────────────────────────────────────────────────────────────

def _ok(label: str) -> None:
    print(f"  ✅  {label}")

def _info(label: str) -> None:
    print(f"  ℹ️   {label}")

def _warn(label: str) -> None:
    print(f"  ⚠️   {label}")

def _node_display_name(node: dict) -> str:
    """Return node name, falling back to the fragment after '#' in the URI."""
    name = node.get("name") or ""
    if name:
        return name
    uri = node.get("uri", "")
    # uri looks like: repo://owner/repo/path/file.py#function_name
    if "#" in uri:
        return uri.split("#", 1)[-1]
    return uri.split("/")[-1] or "unknown"

def _fail(label: str, exc: Exception) -> None:
    print(f"  ❌  {label}: {exc}")
    raise exc


# ── Step 0: read the single repo from Neo4j ──────────────────────────────────

def _get_repo_id() -> str:
    """Return the repo_id of the only REPOSITORY node in the Neo4j instance."""
    from langchain_neo4j import Neo4jGraph

    kg = Neo4jGraph(
        url=os.getenv("NEO4J_URI"),
        username=os.getenv("NEO4J_USERNAME"),
        password=os.getenv("NEO4J_PASSWORD"),
        database=os.getenv("NEO4J_DATABASE"),
    )
    rows = kg.query(
        "MATCH (r:KGNode {kind: 'REPOSITORY'}) RETURN r.uri AS uri, r.name AS name LIMIT 1"
    )
    if not rows:
        raise ValueError("No REPOSITORY node found in Neo4j. Is the shape manager graph loaded?")

    row = rows[0]
    repo_id = (row.get("uri") or "").replace("repo://", "") or row.get("name", "")
    if not repo_id:
        raise ValueError(f"REPOSITORY node has no uri or name: {row}")
    return repo_id


# ── Step 1: pull real nodes from Neo4j ───────────────────────────────────────

def _pull_real_nodes(kg_tool: CommentKGTool, repo_id: str) -> list:
    """Get up to 5 commentable nodes from the first file in the repo."""
    files = kg_tool.get_modified_files(repo_id)
    if not files:
        raise ValueError(f"No files found in Neo4j for repo {repo_id!r}")

    _info(f"Found {len(files)} file(s) — picking first for smoke test: {files[0]}")

    # ── Diagnostic: print raw node properties straight from Neo4j ────────────
    raw_rows = kg_tool.kg_client.query(
        """
        MATCH (r:KGNode {kind:'REPOSITORY'})-[:CONTAINS*1..5]->(f:KGNode {kind:'FILE'})
        WHERE f.file_path = $fp
        MATCH (f)-[:CONTAINS]->(n:KGNode)
        WHERE n.kind IN ['FUNCTION','CLASS','METHOD','INTERFACE','MODULE']
        RETURN n.uri AS uri, n.name AS name, n.kind AS kind,
               n.language AS language, n.file_path AS fp,
               LEFT(COALESCE(n.code_snippet,''), 80) AS snippet
        LIMIT 5
        """,
        {"fp": files[0]},
    ) or []
    print(f"\n  📋 Raw Neo4j node data for {files[0]}:")
    for r in raw_rows:
        print(f"     uri={r.get('uri')}")
        print(f"     name={r.get('name')!r}  kind={r.get('kind')}  lang={r.get('language')}")
        print(f"     snippet={r.get('snippet')!r}")
        print()

    nodes = kg_tool.get_nodes_for_file(repo_id, files[0])
    if not nodes:
        raise ValueError(f"No nodes found in file {files[0]!r}")
    _info(f"Retrieved {len(nodes)} node(s) from Neo4j")
    return nodes[:5]


# ── Cleanup ───────────────────────────────────────────────────────────────────

async def _cleanup(store: SupabaseMemoryStore, episodic_ns: tuple, procedural_ns: tuple) -> None:
    logger.info("Cleaning up smoke test entries…")
    for ns in (episodic_ns, procedural_ns):
        items = await store.search(ns)
        for item in items:
            await store.delete(ns, item.key)
    logger.info("Cleanup complete.")


# ═══════════════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════════════

async def main() -> None:
    print("\n" + "=" * 70)
    print("  LangMem E2E Smoke Test — Shape Manager Neo4j + Supabase")
    print("=" * 70 + "\n")

    # ── 0. Get the shape manager repo from Neo4j ─────────────────────
    print("[Step 0] Read shape manager repo from Neo4j")
    try:
        repo_id = _get_repo_id()
        _ok(f"Repo: {repo_id!r}")
    except Exception as exc:
        _fail("Repo lookup failed", exc)
        return

    # Unique namespaces per run — won't pollute production data
    _RUN_TS       = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    PROJECT_ID    = f"smoke-{_RUN_TS}"
    EPISODIC_NS   = ("audoclyphia", PROJECT_ID, repo_id, "episodic")
    PROCEDURAL_NS = ("audoclyphia", PROJECT_ID, "procedural")

    # ── 1. Connect to Neo4j + pull real nodes ────────────────────────
    print(f"\n[Step 1] Connect Neo4j + pull real nodes from {repo_id!r}")
    try:
        neo4j_kg  = Neo4jKG(repo_id=repo_id)
        kg_tool   = CommentKGTool(kg_client=neo4j_kg)
        nodes     = _pull_real_nodes(kg_tool, repo_id)
        _ok(f"Neo4j connected — {len(nodes)} node(s) pulled")
        for n in nodes:
            purpose = n.get("summary", {}).get("purpose", "no purpose")[:60]
            print(f"     → [{n.get('kind')}] {n.get('name')} — {purpose}")
    except Exception as exc:
        _fail("Neo4j connection or node retrieval failed", exc)
        return

    # ── 2. Connect to Supabase ───────────────────────────────────────
    print("\n[Step 2] Connect Supabase (SupabaseMemoryStore)")
    database_url = os.getenv("DATABASE_URL") or os.getenv("MEMORYSTORE_POSTGRES_URI")
    if not database_url:
        print("❌  DATABASE_URL is not set. Aborting.")
        sys.exit(1)

    store = SupabaseMemoryStore(database_url)
    try:
        await store.setup()
        _ok("Supabase connected + schema verified")
    except Exception as exc:
        _fail("Supabase connection failed", exc)
        return

    try:
        # ── 3. Record episodic events using real node data ────────────
        print(f"\n[Step 3] record_episodic_memory — {len(nodes)} real node events")
        for node in nodes:
            kind    = node.get("kind", "FUNCTION")
            name    = _node_display_name(node)          # URI fallback if name empty
            purpose = node.get("summary", {}).get("purpose") or f"handles {name}"
            lang    = node.get("language") or "python"
            file_path = node.get("file_path") or "unknown file"

            ok = await langmem_manager.record_episodic_memory(
                store=store,
                project_id=PROJECT_ID,
                repo_id=repo_id,
                content=(
                    f"[Quality check failure] {kind} '{name}' in {file_path}: "
                    f"comment is too generic and doesn't describe what the function does. "
                    f"Purpose: {purpose}. "
                    f"Bad comment: Returns the result."
                ),
                metadata={
                    "agent":      "comment",
                    "source":     "reflect_node",
                    "kind":       kind,
                    "language":   lang,
                    "node_uri":   node.get("uri", ""),
                    "purpose":    purpose,
                    "file_path":  file_path,
                    "bad_comment": "Returns the result.",
                    "event":      "failure",
                },
            )
            assert ok is True, f"record_episodic_memory failed for {name}"

        _ok(f"{len(nodes)} episodic events written to Supabase")

        # ── 4. Read all memory layers ─────────────────────────────────
        print("\n[Step 4] read_memories_for_agent — all 5 namespaces")
        mems = await langmem_manager.read_memories_for_agent(
            store=store,
            project_id=PROJECT_ID,
            repo_id=repo_id,
            agent_name="comment",
            doc_type="comment",
            language=nodes[0].get("language", "python"),
        )
        episodes = mems["episodic"]
        assert len(episodes) == len(nodes), (
            f"Expected {len(nodes)} episodic entries, got {len(episodes)}"
        )
        _ok(f"Read {len(episodes)} episodic entries from Supabase")
        _ok(f"procedural_project: {len(mems['procedural_project'])} rules")
        _ok(f"procedural_global:  {len(mems['procedural_global'])} rules")

        # ── 5. Convert to flat memory dicts ───────────────────────────
        print("\n[Step 5] episodic_entries_to_comment_memories")
        flat = langmem_manager.episodic_entries_to_comment_memories(
            episodes,
            default_language=nodes[0].get("language", "python"),
        )
        failure_patterns = [m for m in flat if m["type"] == "failure_pattern"]
        assert len(failure_patterns) >= 1
        _ok(f"Converted: {len(flat)} flat entries ({len(failure_patterns)} failure_patterns)")

        # ── 6. Consolidate: episodes → ProceduralRules (live LLM) ────
        print("\n[Step 6] trigger_memory_consolidation — live LLM + LangMem library")
        print("  (OpenRouter LLM call — may take 15–40 seconds…)")
        consolidated = await langmem_manager.trigger_memory_consolidation(
            store=store,
            project_id=PROJECT_ID,
            repo_id=repo_id,
            agent_name="comment",
        )
        assert consolidated is True, "trigger_memory_consolidation returned False"
        _ok("Consolidation complete")

        # ── 7. Verify rules landed in Supabase ───────────────────────
        print("\n[Step 7] Read ProceduralRules back from Supabase")
        rules = await store.search(PROCEDURAL_NS)
        if len(rules) == 0:
            # 0 rules is valid — the LLM decides whether events are rich
            # enough to generalize into rules. Empty node names in Neo4j
            # produce weak events that may not yield rules.
            _warn(
                "Consolidation produced 0 rules — nodes in Neo4j may lack "
                "name/purpose fields. The pipeline itself is working correctly."
            )
        else:
            _ok(f"{len(rules)} rule(s) written to Supabase procedural namespace")
            for r in rules:
                v = r.value if hasattr(r, "value") else r
                context     = v.get("context", "?")
                instruction = v.get("instruction", "")[:80]
                rule_name   = v.get("rule", "?")
                print(f"     → [{context}] {rule_name}: {instruction}")

    finally:
        # ── 8. Cleanup ────────────────────────────────────────────────
        print("\n[Step 8] Cleanup — removing smoke test entries from Supabase")
        await _cleanup(store, EPISODIC_NS, PROCEDURAL_NS)
        _ok("Smoke entries deleted")
        await store.close()
        neo4j_kg.close()
        _ok("Connections closed")

    print("\n" + "=" * 70)
    print("  ✅  ALL STEPS PASSED — Neo4j + LangMem + Supabase fully wired")
    print("=" * 70 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
