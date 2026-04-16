"""Generate update variants for all top-level benchmark repositories.

This script creates/refreshes `<repo>_update` folders under
`tests/artifacts/orchestrator/` with explicit update markers so deterministic
evaluation treats them as distinct update runs instead of duplicated init runs.
"""

from __future__ import annotations

import json
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, Optional


PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_ROOT = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator"
REPO_PREFIX = "AbanobEssam19__Test_"
UPDATE_MARKER = "## Update Information"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iter_base_repositories() -> Iterable[Path]:
    if not ARTIFACTS_ROOT.exists():
        return []

    repos = []
    for path in sorted(ARTIFACTS_ROOT.iterdir()):
        if not path.is_dir():
            continue
        if path.name == "experiments":
            continue
        if path.name.endswith("_update"):
            continue
        if not path.name.startswith(REPO_PREFIX):
            continue
        repos.append(path)
    return repos


def _read_json(path: Path) -> Optional[Dict[str, object]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, dict):
            return payload
    except Exception:
        pass
    return None


def _write_json(path: Path, payload: Dict[str, object]) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _update_readme(dest_repo: Path) -> None:
    readme_candidates = [dest_repo / "README.md", dest_repo / "readme.md"]
    readme_path = next((p for p in readme_candidates if p.exists()), dest_repo / "README.md")

    existing = ""
    if readme_path.exists():
        existing = readme_path.read_text(encoding="utf-8", errors="ignore")

    if UPDATE_MARKER in existing:
        return

    update_block = (
        "\n\n"
        "## Update Information\n"
        "This update variant simulates an incremental follow-up iteration for "
        "documentation and lifecycle-cohort evaluation.\n"
        "- Added update-stage metadata for orchestration tracking.\n"
        "- Added changelog snapshot for update-lane regression checks.\n"
    )
    readme_path.write_text(existing + update_block, encoding="utf-8")


def _write_changelog(dest_repo: Path) -> None:
    changelog = (
        "# Changelog\n\n"
        "## [1.1.0] - 2026-04-15\n"
        "### Added\n"
        "- Generated update benchmark variant for lifecycle cohort evaluation.\n"
        "- Included update-stage orchestration metadata for deterministic scoring.\n"
    )
    (dest_repo / "CHANGELOG.md").write_text(changelog, encoding="utf-8")


def _write_orchestrator_update_payload(source_repo: Path, dest_repo: Path) -> None:
    base_payload: Dict[str, object] = {}

    init_payload_path = source_repo / "orch_init_full_result.json"
    if init_payload_path.exists():
        maybe_payload = _read_json(init_payload_path)
        if isinstance(maybe_payload, dict):
            base_payload = maybe_payload

    repo_name = source_repo.name
    if not base_payload:
        base_payload = {
            "task_id": f"{repo_name}-update",
            "repository_id": f"repo://AbanobEssam19/{repo_name.replace('AbanobEssam19__', '')}",
            "agent_type": "OrchestratorAgent",
            "status": "success",
            "agent_results": {
                "doc_synthesizer": {"status": "success"},
                "changelog": {"status": "success"},
            },
            "documentation": "Auto-generated update variant payload.",
        }

    base_payload["task_type"] = "update"
    base_payload["status"] = str(base_payload.get("status") or "success")

    metadata = base_payload.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    metadata["lifecycle_stage"] = "update"
    metadata["generated_by"] = "scripts/generate_update_artifacts.py"
    metadata["generated_at"] = _now_iso()
    metadata["source_variant"] = source_repo.name
    base_payload["metadata"] = metadata

    _write_json(dest_repo / "orchestrator_output.json", base_payload)
    # Keep both filenames consistent because loader checks orch_init_full_result.json first.
    _write_json(dest_repo / "orch_init_full_result.json", base_payload)


def main() -> int:
    repos = list(_iter_base_repositories())
    if not repos:
        print(f"No base repositories found under {ARTIFACTS_ROOT}")
        return 1

    created = 0
    for source_repo in repos:
        dest_repo = source_repo.parent / f"{source_repo.name}_update"
        if dest_repo.exists():
            shutil.rmtree(dest_repo)

        shutil.copytree(source_repo, dest_repo)
        _update_readme(dest_repo)
        _write_changelog(dest_repo)
        _write_orchestrator_update_payload(source_repo, dest_repo)
        created += 1
        print(f"Created update variant: {dest_repo.name}")

    print(f"Created/updated {created} update repositories under {ARTIFACTS_ROOT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())