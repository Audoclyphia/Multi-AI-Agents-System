"""Upstream git-diff source for "which files were touched" in an update run.

The update workflow takes an already-documented repo and regenerates docs after
source changes. To know which SOURCE files the update actually modified, we
inspect the upstream ``audoclyphia-evals/<base>`` repo's git history:

  f1573fe  Initial commit for cross-repo-eval          <- base source
  7485b4b  🤖 Audoclyphia: Generated Documentation      <- INIT docs
  3ef9523  🤖 Audoclyphia: Generated Documentation      <- INIT docs (repeat)
  31b6fe3  feat: add GET /vets/{vetId} endpoint         <- UPDATE source change
  32da217  Merge pull request #7                        <- HEAD

The update's touched SOURCE files = files changed between the last "Generated
Documentation" commit (the init-doc boundary) and HEAD, MINUS the doc outputs
the system itself generated (CHANGELOG/README/diagrams). What remains is the
real source delta the update had to react to.

Output: ``<repo>/touched_files.json`` consumed by both the deterministic
comments evaluator and the comments RAGAS lane.

Network/offline safety:
  - ``EVAL_SKIP_GIT=1`` (or no network) skips cloning and writes no manifest;
    callers fall back to FALLBACK_FILE_PATTERNS.
  - All git calls are wrapped; failures are logged loudly and never raise into
    the eval run.
"""
from __future__ import annotations

import json
import logging
import os
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional

log = logging.getLogger(__name__)

CACHE_DIR_NAME = "_upstream_cache"
UPSTREAM_ORG = "audoclyphia-evals"
SOURCE_ROOT_NAMES = ("src", "include", "lib", "pkg", "cmd", "internal", "app")
_SOURCE_EXTS = (
    ".py", ".java", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".c", ".h",
    ".cpp", ".hpp", ".cc", ".kt", ".scala", ".rb", ".cs",
)
# Commit messages that mark the INIT documentation boundary. The update source
# delta is everything AFTER the most recent such commit.
_INIT_DOC_MARKERS = ("generated documentation", "initial commit", "initial state")

_MAX_FILE_BYTES = 200_000


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _cache_root() -> Path:
    return _project_root() / "tests" / "artifacts" / CACHE_DIR_NAME


def canonical_base_name(repo_name: str) -> str:
    """Strip lifecycle suffix + org prefix: audoclyphia-evals_code_update -> code."""
    name = repo_name
    for suffix in ("_update", "_regen", "_refix"):
        if name.endswith(suffix):
            name = name[: -len(suffix)]
            break
    prefix = "audoclyphia-evals_"
    if name.startswith(prefix):
        name = name[len(prefix):]
    return name


def upstream_url(base: str) -> str:
    return f"https://github.com/{UPSTREAM_ORG}/{base}.git"


def _run_git(args: List[str], cwd: Optional[Path] = None, timeout: int = 60) -> Optional[str]:
    """Run a git command, returning stdout or None on failure. Never raises."""
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(cwd) if cwd else None,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired, OSError) as exc:
        log.warning("git command failed ('%s'): %s", " ".join(args), exc)
        return None
    if result.returncode != 0:
        stderr = (result.stderr or "").strip()
        log.debug("git %s rc=%s: %s", " ".join(args), result.returncode, stderr[:200])
        return None
    return result.stdout


def ensure_upstream_clone(base: str) -> Optional[Path]:
    """Clone the upstream repo (full history) into the cache; return path or None.

    A shallow clone cannot reveal the init/update commit boundary, so we fetch
    the full history. Clones are cached and refreshed on subsequent runs.
    """
    if os.environ.get("EVAL_SKIP_GIT", "").strip():
        log.info("EVAL_SKIP_GIT set; skipping upstream clone for %s", base)
        return None
    url = upstream_url(base)
    cache_root = _cache_root()
    cache_root.mkdir(parents=True, exist_ok=True)
    dest = cache_root / base

    if dest.exists() and dest.is_dir():
        # An existing clone may be shallow (from a previous partial run);
        # unshallow it so the full history is visible for boundary detection.
        if _run_git(["rev-parse", "--is-shallow-repository"], cwd=dest, timeout=30) == "true\n":
            log.info("Unshallowing existing clone for %s", base)
            _run_git(["fetch", "--unshallow"], cwd=dest, timeout=300)
        _run_git(["fetch", "--all"], cwd=dest, timeout=90)
        return dest

    out = _run_git(["clone", url, str(dest)], timeout=300)
    if out is None and not dest.exists():
        log.warning("Clone failed for %s (offline or private?). Falling back.", url)
        return None
    return dest


def _find_init_doc_boundary(upstream_dir: Path) -> Optional[str]:
    """Return the SHA of the most recent commit whose message marks the init-doc
    state (i.e. the last commit BEFORE the update source changes)."""
    log_all = _run_git(["log", "--pretty=%H%x09%s"], cwd=upstream_dir)
    if not log_all:
        return None
    for line in log_all.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        sha, subject = parts
        if any(marker in subject.lower() for marker in _INIT_DOC_MARKERS):
            return sha.strip()
    return None


def _is_source_path(rel_path: str) -> bool:
    """True if a repo-relative path is a source file under a known source root."""
    p = Path(rel_path)
    if p.suffix.lower() not in _SOURCE_EXTS:
        return False
    try:
        top = p.parts[0]
    except IndexError:
        return False
    return top in SOURCE_ROOT_NAMES


def compute_touched_files_from_history(upstream_dir: Path) -> Dict[str, Any]:
    """Diff HEAD against the init-doc boundary; keep only source files."""
    boundary = _find_init_doc_boundary(upstream_dir)
    if boundary is None:
        log.warning("No init-doc boundary commit found in %s; cannot compute delta", upstream_dir.name)
        return {
            "boundary_commit": None,
            "changed_files": [],
            "added_files": [],
            "touched_files": [],
            "note": "no_init_doc_boundary_found",
        }

    # name-status output: "<status>\t<path>" (added files get A, modified M).
    diff = _run_git(
        ["diff", "--name-status", f"{boundary}..HEAD"],
        cwd=upstream_dir,
    )
    changed: List[str] = []
    added: List[str] = []
    if diff:
        for line in diff.splitlines():
            parts = line.split("\t")
            if len(parts) < 2:
                continue
            status = parts[0].strip().upper()
            # R100/C90 renames/copies put the path in the last field.
            path = parts[-1].strip()
            if not _is_source_path(path):
                continue
            if status.startswith("A"):
                added.append(path)
            else:
                changed.append(path)

    return {
        "boundary_commit": boundary,
        "changed_files": sorted(changed),
        "added_files": sorted(added),
        "touched_files": sorted(changed + added),
    }


def build_touched_files_manifest(repo_dir: Path, force: bool = False) -> Optional[Dict[str, Any]]:
    """Build + persist ``<repo>/touched_files.json`` for one repo folder.

    Returns the manifest dict, or None if it could not be built (offline /
    EVAL_SKIP_GIT). Existing manifests are reused unless ``force``.
    """
    manifest_path = repo_dir / "touched_files.json"
    if manifest_path.exists() and not force:
        try:
            return json.loads(manifest_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    base = canonical_base_name(repo_dir.name)
    upstream_dir = ensure_upstream_clone(base)
    if upstream_dir is None:
        return None
    manifest = compute_touched_files_from_history(upstream_dir)
    manifest["repo"] = repo_dir.name
    manifest["upstream"] = str(upstream_dir)
    manifest["source"] = "upstream_git_history"
    try:
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    except OSError as exc:
        log.warning("Could not write manifest for %s: %s", repo_dir.name, exc)
    return manifest


def build_all_manifests(
    artifacts_root: Optional[Path] = None,
    force: bool = False,
) -> Dict[str, Optional[Dict[str, Any]]]:
    """Build manifests for every audoclyphia-evals_*_update repo under artifacts."""
    if artifacts_root is None:
        artifacts_root = _project_root() / "tests" / "artifacts" / "orchestrator"
    out: Dict[str, Optional[Dict[str, Any]]] = {}
    if not artifacts_root.is_dir():
        return out
    for d in sorted(artifacts_root.iterdir()):
        if not d.is_dir():
            continue
        if not (d.name.startswith("audoclyphia-evals_") and d.name.endswith("_update")):
            continue
        log.info("Building touched-file manifest for %s", d.name)
        out[d.name] = build_touched_files_manifest(d, force=force)
    return out


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    built = build_all_manifests(force=bool(os.environ.get("EVAL_FORCE_MANIFEST", "").strip()))
    print(f"Built {sum(1 for v in built.values() if v)} manifests for {len(built)} repos")
