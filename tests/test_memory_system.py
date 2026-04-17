"""
test_memory_system.py
─────────────────────
Standalone test for the memory manager.
No LLM, no Neo4j, no project imports needed.

Run with:
    py test_memory_system.py
"""

import sys, textwrap

# ── Inline the memory_manager so we don't need project imports ────────
import hashlib, logging
from typing import Any, Dict, List, Optional, Tuple

_GOOD_CAP = 20
_BAD_CAP  = 10
_GOOD_TYPES = {"good_section","good_diagram","good_entry","good_endpoint","good_example"}
_BAD_TYPES  = {"bad_section","render_fix","false_positive","reflection_fix","failure_pattern"}

def _key(entry_type, fingerprint): return f"{entry_type}_{fingerprint[:10]}"
def _fingerprint(text): return hashlib.md5(text.encode("utf-8","replace")).hexdigest()

def read_memories(store, agent_name, repository_id):
    if store is None: return []
    try: return store.get((agent_name, repository_id), [])
    except Exception: return []

def filter_memories(memories, entry_types=None, limit_good=3, limit_bad=2):
    if entry_types:
        memories = [m for m in memories if m.get("type") in entry_types]
    good = [m for m in memories if m.get("type") in _GOOD_TYPES][-limit_good:]
    bad  = [m for m in memories if m.get("type") in _BAD_TYPES ][-limit_bad:]
    return good, bad

def write_memories(store, agent_name, repository_id, new_entries):
    if store is None or not new_entries: return 0
    namespace = (agent_name, repository_id)
    existing = store.get(namespace, [])
    existing_keys = {e.get("_key") for e in existing}
    added = 0
    for entry in new_entries:
        text = (entry.get("content_preview") or entry.get("comment") or
                entry.get("description") or entry.get("doc_preview") or
                entry.get("bad_content_preview") or entry.get("bad_comment") or str(entry))
        fp  = _fingerprint(text)
        key = _key(entry.get("type","unknown"), fp)
        if key in existing_keys: continue
        entry["_key"] = key
        existing.append(entry)
        existing_keys.add(key)
        added += 1
    good_pool = [e for e in existing if e.get("type") in _GOOD_TYPES][-_GOOD_CAP:]
    bad_pool  = [e for e in existing if e.get("type") in _BAD_TYPES ][-_BAD_CAP:]
    store[namespace] = good_pool + bad_pool
    return added

def build_memory_context(good, bad, good_label="Good examples", bad_label="Past failures"):
    if not good and not bad: return ""
    parts = []
    if good:
        lines = []
        for m in good:
            preview = (m.get("content_preview") or m.get("comment") or
                       m.get("description") or m.get("doc_preview") or "")[:200]
            context = (m.get("section") or m.get("diagram_type") or
                       m.get("category") or m.get("endpoint_pattern") or m.get("kind") or "")
            lines.append(f"  [{context}] {preview}" if context else f"  {preview}")
        parts.append(f"## {good_label}\n" + "\n".join(lines))
    if bad:
        lines = []
        for m in bad:
            reason = (m.get("failure_reason") or m.get("error") or
                      m.get("issue_type") or m.get("reason_not_worth_logging") or "")
            bad_ex = (m.get("bad_content_preview") or m.get("bad_comment") or "")[:150]
            context = (m.get("section") or m.get("diagram_type") or
                       m.get("endpoint_pattern") or m.get("kind") or "")
            fix = m.get("fix_applied", "")
            line = f"  Failed [{context}]: {reason}" if context else f"  Failed: {reason}"
            if fix: line += f"\n    Fix: {fix[:200]}"
            if bad_ex: line += f'\n    Bad output: "{bad_ex}"'
            lines.append(line)
        parts.append(f"## {bad_label}\n" + "\n".join(lines))
    return "\n\n".join(parts)


# ── Test harness ──────────────────────────────────────────────────────
results = []

def check(label, cond, detail=""):
    icon = "\033[92m✅ PASS\033[0m" if cond else "\033[91m❌ FAIL\033[0m"
    print(f"  {icon}  {label}")
    if not cond and detail: print(f"         → {detail}")
    results.append(cond)

def section(title):
    print(f"\n{'─'*60}\n {title}\n{'─'*60}")


REPO = "test-org/my-repo"


# ══════════════════════════════════════════════════════════════════════
# CASE 1 — Basic read/write/dedup
# ══════════════════════════════════════════════════════════════════════
section("CASE 1 — Basic read / write / deduplication")

store = {}

# Empty store returns empty list
memories = read_memories(store, "readme", REPO)
check("read from empty store returns []", memories == [])

# Write one good entry
n = write_memories(store, "readme", REPO, [{
    "type": "good_section",
    "section": "installation",
    "content_preview": "Install with pip install mylib",
}])
check("write returns 1 (entry added)", n == 1)

memories = read_memories(store, "readme", REPO)
check("store now has 1 entry", len(memories) == 1)
check("entry type is good_section", memories[0]["type"] == "good_section")
check("entry has _key", "_key" in memories[0])

# Write same entry again — should be deduplicated
n2 = write_memories(store, "readme", REPO, [{
    "type": "good_section",
    "section": "installation",
    "content_preview": "Install with pip install mylib",  # same fingerprint
}])
check("duplicate write returns 0", n2 == 0)
check("store still has 1 entry after duplicate", len(read_memories(store, "readme", REPO)) == 1)


# ══════════════════════════════════════════════════════════════════════
# CASE 2 — Namespace isolation between agents and repos
# ══════════════════════════════════════════════════════════════════════
section("CASE 2 — Namespace isolation (agent × repo)")

store2 = {}
write_memories(store2, "readme",    "org/repo-a", [{"type": "good_section",  "content_preview": "readme A"}])
write_memories(store2, "uml",       "org/repo-a", [{"type": "good_diagram",  "content_preview": "uml A"}])
write_memories(store2, "changelog", "org/repo-b", [{"type": "good_entry",    "description":     "changelog B"}])

check("readme/repo-a has 1 entry",    len(read_memories(store2, "readme",    "org/repo-a")) == 1)
check("uml/repo-a has 1 entry",       len(read_memories(store2, "uml",       "org/repo-a")) == 1)
check("changelog/repo-b has 1 entry", len(read_memories(store2, "changelog", "org/repo-b")) == 1)
check("readme/repo-b is empty",       len(read_memories(store2, "readme",    "org/repo-b")) == 0)
check("uml/repo-b is empty",          len(read_memories(store2, "uml",       "org/repo-b")) == 0)
check("changelog/repo-a is empty",    len(read_memories(store2, "changelog", "org/repo-a")) == 0)


# ══════════════════════════════════════════════════════════════════════
# CASE 3 — Pool caps (20 good / 10 bad)
# ══════════════════════════════════════════════════════════════════════
section("CASE 3 — Pool caps (20 good, 10 bad)")

store3 = {}
# Write 25 good entries
for i in range(25):
    write_memories(store3, "api", REPO, [{
        "type": "good_endpoint",
        "endpoint_pattern": f"/endpoint/{i}",
        "doc_preview": f"Unique doc preview number {i} with enough text to differ",
    }])
# Write 15 bad entries
for i in range(15):
    write_memories(store3, "api", REPO, [{
        "type": "reflection_fix",
        "endpoint_pattern": f"/bad/{i}",
        "error": f"Error number {i} with unique description to avoid dedup",
        "fix_applied": f"fix {i}",
    }])

memories3 = read_memories(store3, "api", REPO)
good3 = [m for m in memories3 if m["type"] == "good_endpoint"]
bad3  = [m for m in memories3 if m["type"] == "reflection_fix"]

check("good pool capped at 20",  len(good3) == 20, f"got {len(good3)}")
check("bad pool capped at 10",   len(bad3)  == 10, f"got {len(bad3)}")
check("most recent kept (good)", any("24" in m.get("doc_preview","") for m in good3))
check("most recent kept (bad)",  any("14" in m.get("error","") for m in bad3))


# ══════════════════════════════════════════════════════════════════════
# CASE 4 — filter_memories
# ══════════════════════════════════════════════════════════════════════
section("CASE 4 — filter_memories (type filter + limits)")

store4 = {}
write_memories(store4, "changelog", REPO, [
    {"type": "good_entry",    "category": "Added",   "description": "Add login feature"},
    {"type": "good_entry",    "category": "Fixed",   "description": "Fix auth bug"},
    {"type": "false_positive","commit_pattern": "bump dep", "reason_not_worth_logging": "dep update"},
    {"type": "false_positive","commit_pattern": "typo fix", "reason_not_worth_logging": "typo"},
])

all_mem = read_memories(store4, "changelog", REPO)
good, bad = filter_memories(all_mem, limit_good=3, limit_bad=2)
check("filter_memories: 2 good entries", len(good) == 2)
check("filter_memories: 2 bad entries",  len(bad)  == 2)

# Filter by entry_types
good2, bad2 = filter_memories(all_mem, entry_types=["good_entry"], limit_good=3, limit_bad=2)
check("entry_types filter: only good_entry", len(good2) == 2 and len(bad2) == 0)

good3b, bad3b = filter_memories(all_mem, entry_types=["false_positive"], limit_good=3, limit_bad=2)
check("entry_types filter: only false_positive", len(good3b) == 0 and len(bad3b) == 2)


# ══════════════════════════════════════════════════════════════════════
# CASE 5 — build_memory_context prompt injection
# ══════════════════════════════════════════════════════════════════════
section("CASE 5 — build_memory_context (prompt string)")

good_entries = [
    {"type": "good_entry", "category": "Added", "description": "Add dark mode toggle"},
    {"type": "good_entry", "category": "Fixed", "description": "Fix password reset flow"},
]
bad_entries = [
    {"type": "false_positive", "commit_pattern": "bump X", "reason_not_worth_logging": "dependency update only"},
]

ctx = build_memory_context(good_entries, bad_entries,
                            good_label="Good changelog entries",
                            bad_label="Not worth logging")

check("context is non-empty",                    bool(ctx))
check("good label present",                      "Good changelog entries" in ctx)
check("bad label present",                       "Not worth logging" in ctx)
check("good entry description present",          "Add dark mode toggle" in ctx)
check("bad entry reason present",                "dependency update only" in ctx)
check("empty inputs return empty string",        build_memory_context([], []) == "")

print("\n  Context preview:")
for line in ctx.splitlines():
    print(f"    {line}")


# ══════════════════════════════════════════════════════════════════════
# CASE 6 — None store is safe (agents run without memory)
# ══════════════════════════════════════════════════════════════════════
section("CASE 6 — None store is safe (no crash when store not wired)")

check("read_memories(None) returns []",  read_memories(None, "readme", REPO) == [])
check("write_memories(None) returns 0",  write_memories(None, "readme", REPO, [{"type":"good_section","content_preview":"x"}]) == 0)
good_n, bad_n = filter_memories([])
check("filter_memories([]) returns [],[]", good_n == [] and bad_n == [])


# ══════════════════════════════════════════════════════════════════════
# CASE 7 — Simulate a full 2-run cycle (run 1 stores, run 2 reads)
# ══════════════════════════════════════════════════════════════════════
section("CASE 7 — Full 2-run cycle simulation")

shared_store = {}   # ← this is what OrchestratorAgent owns

# ── RUN 1: agents generate, store outcomes ──
# Changelog stores a good entry and a false positive
write_memories(shared_store, "changelog", REPO, [
    {"type": "good_entry",    "category": "Added", "description": "Add user avatar upload"},
    {"type": "false_positive","commit_pattern": "update README.md", "reason_not_worth_logging": "docs only"},
])
# UML stores a render fix
write_memories(shared_store, "uml", REPO, [
    {"type": "render_fix", "diagram_type": "class",
     "error": "nested namespace not supported",
     "fix_applied": "moved relationships outside namespace block"},
])
# API stores a good endpoint
write_memories(shared_store, "api", REPO, [
    {"type": "good_endpoint", "endpoint_pattern": "/auth/login",
     "method": "POST", "doc_preview": "POST /auth/login — Authenticates user with email/password"},
])

# ── RUN 2: agents read memories before generating ──
changelog_mems = read_memories(shared_store, "changelog", REPO)
uml_mems       = read_memories(shared_store, "uml",       REPO)
api_mems       = read_memories(shared_store, "api",       REPO)

check("run2: changelog has 2 entries", len(changelog_mems) == 2)
check("run2: uml has 1 entry",         len(uml_mems)       == 1)
check("run2: api has 1 entry",         len(api_mems)       == 1)

# Build context as agents would
good_c, bad_c = filter_memories(changelog_mems, limit_good=3, limit_bad=2)
ctx_c = build_memory_context(good_c, bad_c,
    good_label="Good changelog entries from this repo",
    bad_label="Commits not worth logging")

good_u, bad_u = filter_memories(uml_mems, limit_good=2, limit_bad=3)
ctx_u = build_memory_context(good_u, bad_u,
    good_label="Good diagrams",
    bad_label="Past render errors")

good_a, bad_a = filter_memories(api_mems, limit_good=3, limit_bad=2)
ctx_a = build_memory_context(good_a, bad_a,
    good_label="Good API docs",
    bad_label="Past reflector failures")

check("changelog ctx has good entry",      "Add user avatar upload" in ctx_c)
check("changelog ctx has false positive",  "docs only" in ctx_c)
check("uml ctx has render error",          "nested namespace" in ctx_u)
check("uml ctx has fix",                   "moved relationships" in ctx_u)
check("api ctx has good endpoint",         "/auth/login" in ctx_a)

# Verify namespaces don't bleed into each other
check("changelog ctx not in uml store",    "Add user avatar" not in ctx_u)
check("uml ctx not in changelog store",    "nested namespace" not in ctx_c)


# ══════════════════════════════════════════════════════════════════════
# Summary
# ══════════════════════════════════════════════════════════════════════
passed, total = sum(results), len(results)
print(f"\n{'═'*60}")
print(f" Results: {passed}/{total} passed  {'✅ all good' if passed == total else '❌ some failures'}")
print(f"{'═'*60}\n")