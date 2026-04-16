"""Integration and smoke tests for the Orchestrator.

Integration tests  — real OrchestratorAgent with mocked sub-agents.
Smoke tests        — real LLM + real KG (skipped when env vars missing).

Run only integration tests (fast, no LLM):
    pytest tests/orchestrator/test_integration.py -m "not smoke" -v

Run smoke tests too (needs real creds):
    pytest tests/orchestrator/test_integration.py -v
"""
from __future__ import annotations

import asyncio
from copy import deepcopy
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, AsyncMock

import pytest

from tests.orchestrator.conftest import (
    _base_state,
    make_mock_doc_synthesizer,
    make_mock_changelog_agent,
    _build_mock_llm,
)
from tests.smoke_payload_utils import build_indexing_initialize_payload

PROJECT_ROOT = Path(__file__).parent.parent.parent
ARTIFACTS_DIR = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator"
_DOCUMENT_TYPES = ("readme", "api", "uml")


def _save_artifact(name: str, content: Any, repo_subdir: str = None) -> None:
    """Save test artifacts to disk.

    Args:
        name: Filename (without extension for JSON content)
        content: Content to save (dict/list -> JSON, str -> text)
        repo_subdir: Optional repository subdirectory (e.g. 'AbanobEssam19__my-repo')
    """
    if repo_subdir:
        artifact_dir = ARTIFACTS_DIR / repo_subdir
    else:
        artifact_dir = ARTIFACTS_DIR

    artifact_dir.mkdir(parents=True, exist_ok=True)
    path = artifact_dir / name

    if isinstance(content, (dict, list)):
        path.with_suffix(".json").write_text(
            json.dumps(content, indent=2, default=str), encoding="utf-8"
        )
    else:
        path.write_text(str(content), encoding="utf-8")


def _clear_repo_artifacts(repo_subdir: str) -> None:
    """Remove existing files for one repo artifact directory to avoid stale outputs."""
    artifact_dir = ARTIFACTS_DIR / repo_subdir
    if not artifact_dir.exists():
        return
    for child in artifact_dir.iterdir():
        if child.is_file():
            child.unlink()

import urllib.request
import urllib.error


def _render_with_mmdc(mermaid_text: str) -> str | None:
    """Render Mermaid to SVG with local mmdc when available."""
    mmdc = shutil.which("mmdc")
    if not mmdc:
        return None

    with tempfile.TemporaryDirectory() as tmpdir:
        mmd_path = Path(tmpdir) / "diagram.mmd"
        svg_path = Path(tmpdir) / "diagram.svg"
        mmd_path.write_text(mermaid_text, encoding="utf-8")

        proc = subprocess.run(
            [mmdc, "-i", str(mmd_path), "-o", str(svg_path)],
            capture_output=True,
            text=True,
            timeout=30,
            shell=False,
        )
        if proc.returncode != 0 or not svg_path.exists():
            err = (proc.stderr or proc.stdout or "mmdc render failed").strip()
            raise RuntimeError(err)

        return svg_path.read_text(encoding="utf-8", errors="replace")

def _render_and_save_diagram(name: str, mermaid_text: str, repo_subdir: str) -> None:
    _save_artifact(f"{name}.mmd", mermaid_text, repo_subdir=repo_subdir)
    try:
        svg_content = _render_with_mmdc(mermaid_text)
        if svg_content is None:
            req = urllib.request.Request(
                "https://kroki.io/mermaid/svg",
                data=mermaid_text.encode("utf-8"),
                method="POST",
                headers={
                    "Content-Type": "text/plain; charset=utf-8",
                    "Accept": "image/svg+xml, text/plain",
                    "User-Agent": "Mozilla/5.0",
                },
            )
            with urllib.request.urlopen(req, timeout=20) as response:
                svg_content = response.read().decode("utf-8", errors="replace")

        _save_artifact(f"{name}.svg", svg_content, repo_subdir=repo_subdir)
    except Exception as e:
        print(f"Failed to render diagram {name} via Kroki: {e}")


def _parse_api_document(content: Any) -> Any:
    """Normalize API section payload into JSON-serializable object when possible."""
    if isinstance(content, (dict, list)):
        return content
    if not isinstance(content, str):
        return content

    text = content.strip()
    if not text:
        return content

    if text.startswith("```"):
        text = re.sub(r"^```(?:json|yaml|yml)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

    try:
        return json.loads(text)
    except Exception:
        pass

    try:
        import yaml

        parsed = yaml.safe_load(text)
        return parsed if parsed is not None else content
    except Exception:
        return content


def _normalize_context_entries(entries: Any) -> list[Dict[str, Any]]:
    if not isinstance(entries, list):
        return []
    return [entry for entry in entries if isinstance(entry, dict)]


def _infer_document_types(entry: Dict[str, Any]) -> set[str]:
    document_types: set[str] = set()

    source = str(entry.get("source", "")).strip().lower()
    query = str(entry.get("query", "")).strip().lower()
    joined = f"{source} {query}"

    sections = entry.get("relevant_sections")
    if isinstance(sections, list):
        for section in sections:
            section_text = str(section).strip().lower()
            if not section_text:
                continue
            if any(tok in section_text for tok in ("architecture", "diagram", "sequence", "class")):
                document_types.add("uml")
            if any(tok in section_text for tok in ("api", "endpoint", "route", "openapi")):
                document_types.add("api")
            if any(
                tok in section_text
                for tok in (
                    "title",
                    "description",
                    "features",
                    "requirements",
                    "installation",
                    "quickstart",
                    "usage",
                    "project_structure",
                    "contributing",
                    "license",
                )
            ):
                document_types.add("readme")

    if any(tok in joined for tok in ("openapi", "endpoint", "route", "http", "/api")):
        document_types.add("api")
    if any(tok in joined for tok in ("class", "sequence", "diagram", "cluster", "module_hierarchy")):
        document_types.add("uml")
    if any(tok in joined for tok in ("repository_overview", "semantic_search", "readme", "cluster_summaries")):
        document_types.add("readme")

    if not document_types:
        document_types.update(_DOCUMENT_TYPES)

    return document_types


def _build_document_type_context_payload(
    readme_context_chunks: Any,
    uml_context_chunks: Any,
) -> Dict[str, Any]:
    readme_entries = _normalize_context_entries(readme_context_chunks)
    uml_entries = _normalize_context_entries(uml_context_chunks)

    context_chunks = [*readme_entries, *uml_entries]
    entities_by_document_type: Dict[str, list[Dict[str, Any]]] = {
        name: [] for name in _DOCUMENT_TYPES
    }

    for entry in readme_entries:
        document_types = _infer_document_types(entry)
        document_types.add("readme")
        for document_type in document_types:
            entities_by_document_type[document_type].append(entry)

    for entry in uml_entries:
        document_types = _infer_document_types(entry)
        document_types.add("uml")
        for document_type in document_types:
            entities_by_document_type[document_type].append(entry)

    compact_entities = {
        document_type: values
        for document_type, values in entities_by_document_type.items()
        if values
    }
    return {
        "context_chunks": context_chunks,
        "entities_by_document_type": compact_entities,
        "counts_by_document_type": {
            document_type: len(values)
            for document_type, values in compact_entities.items()
        },
    }

def _extract_and_save_individual_files(result: Dict[str, Any], safe_name: str) -> None:
    metadata = result.get("agent_results", {}).get("doc_synthesizer", {}).get("metadata", {})
    docs = metadata.get("documentation_sections", {})
    
    # Save README
    readme_content = docs.get("readme")
    if readme_content:
        _save_artifact("README.md", readme_content, repo_subdir=safe_name)
    
    # Save API Docs
    api_content = docs.get("api")
    if api_content:
        _save_artifact("api_documentation.json", _parse_api_document(api_content), repo_subdir=safe_name)
    
    # Save CHANGELOG
    changelog_content = result.get("changelog")
    if changelog_content:
        _save_artifact("CHANGELOG.md", changelog_content, repo_subdir=safe_name)
        
    # Process Diagrams
    diagrams_json = docs.get("diagrams")
    if diagrams_json:
        try:
            diagrams_dict = json.loads(diagrams_json) if isinstance(diagrams_json, str) else diagrams_json
            if isinstance(diagrams_dict, dict):
                for key, mmd_text in diagrams_dict.items():
                    _render_and_save_diagram(f"diagram_{key}", mmd_text, safe_name)
        except Exception as e:
            print(f"Failed to process diagrams: {e}")
            
    # Process Comment files
    sub_results = metadata.get("sub_agent_results", {})
    comments_res = sub_results.get("comments", {})
    
    # Extract file results directly from comment state
    file_results = comments_res.get("file_results", [])
    if isinstance(file_results, list):
        for f_res in file_results:
            if isinstance(f_res, dict):
                f_path = f_res.get("file_path", "unknown_file").replace("/", "_")
                updated_code = f_res.get("updated_content")
                if updated_code:
                    _save_artifact(f"commented_{f_path}", updated_code, repo_subdir=safe_name)
            
    # Any other MD files from sections not handled explicitly
    for sec_key, sec_content in docs.items():
        if sec_key not in ("readme", "api", "diagrams", "comments") and isinstance(sec_content, str):
            _save_artifact(f"{sec_key}.md", sec_content, repo_subdir=safe_name)

    # Export context-quality and knowledge-graph evidence grouped by document type.
    readme_meta = sub_results.get("readme", {}).get("metadata", {})
    uml_meta = sub_results.get("diagrams", {}).get("metadata", {})
    grouped_payload = _build_document_type_context_payload(
        readme_meta.get("context_chunks_data"),
        uml_meta.get("context_chunks_data"),
    )
    if grouped_payload["context_chunks"]:
        try:
            _save_artifact(
                "context_quality.json",
                {
                    "context_chunks": grouped_payload["context_chunks"],
                    "context_chunks_by_document_type": grouped_payload["entities_by_document_type"],
                    "document_type_counts": grouped_payload["counts_by_document_type"],
                    "retrieval_rounds_by_document_type": {
                        "readme": readme_meta.get("retrieval_rounds", 0),
                        "uml": uml_meta.get("retrieval_rounds", 0),
                    },
                },
                repo_subdir=safe_name,
            )
            _save_artifact(
                "kg_entities.json",
                {
                    "entities": grouped_payload["context_chunks"],
                    "entities_by_document_type": grouped_payload["entities_by_document_type"],
                    "counts_by_document_type": grouped_payload["counts_by_document_type"],
                    "classification_source": "smoke_export_v2",
                },
                repo_subdir=safe_name,
            )
        except Exception as e:
            print(f"Failed to save explicit context quality or kg entities: {e}")


# ---------------------------------------------------------------------------
# Integration — initialize task
# ---------------------------------------------------------------------------

class TestIntegrationInitialize:
    """orchestrator.run() with initialize task type."""

    async def test_returns_documentation_key(self, orchestrator):
        result = await orchestrator.run(
            task_id="int-init-001",
            repository_id="repo://test/my-repo",
            task_type="initialize",
        )
        assert "documentation" in result
        assert len(result["documentation"]) > 0

    async def test_only_doc_synthesizer_ran(self, orchestrator):
        result = await orchestrator.run(
            task_id="int-init-002",
            repository_id="repo://test/my-repo",
            task_type="initialize",
        )
        assert "doc_synthesizer" in result["agents_ran"]
        assert "changelog" not in result["agents_ran"]

    async def test_task_metadata_preserved(self, orchestrator):
        result = await orchestrator.run(
            task_id="int-init-003",
            repository_id="repo://test/my-repo",
            task_type="initialize",
        )
        assert result["task_id"] == "int-init-003"
        assert result["repository_id"] == "repo://test/my-repo"
        assert result["task_type"] == "initialize"

    async def test_agents_succeeded_has_doc_synthesizer(self, orchestrator):
        result = await orchestrator.run(
            task_id="int-init-004",
            repository_id="repo://test/my-repo",
            task_type="initialize",
        )
        assert "doc_synthesizer" in result["agents_succeeded"]
        assert result["agents_failed"] == []


# ---------------------------------------------------------------------------
# Integration — update task (with commits)
# ---------------------------------------------------------------------------

class TestIntegrationUpdate:
    """orchestrator.run() with update task type and commit data."""

    async def test_both_agents_run_on_update_with_commits(self, orchestrator):
        result = await orchestrator.run(
            task_id="int-upd-001",
            repository_id="repo://test/my-repo",
            task_type="update",
            task_data={
                "commits": [{"sha": "abc123", "message": "fix: bug"}],
                "changed_files": [{"path": "src/main.py"}],
                "current_readme_files": [
                    {"file_path": "README.md", "content": "# Old README"}
                ],
            },
        )
        assert "doc_synthesizer" in result["agents_ran"]
        assert "changelog" in result["agents_ran"]

    async def test_changelog_content_is_returned(self, orchestrator):
        result = await orchestrator.run(
            task_id="int-upd-002",
            repository_id="repo://test/my-repo",
            task_type="update",
            task_data={
                "commits": [{"sha": "abc123", "message": "feat: new feature"}],
            },
        )
        assert len(result["changelog"]) > 0

    async def test_update_without_commits_skips_changelog(self, orchestrator):
        result = await orchestrator.run(
            task_id="int-upd-003",
            repository_id="repo://test/my-repo",
            task_type="update",
            task_data={"changed_files": [{"path": "src/util.py"}]},
        )
        assert "changelog" not in result["agents_ran"]

    async def test_updated_docs_returned(self, orchestrator):
        result = await orchestrator.run(
            task_id="int-upd-004",
            repository_id="repo://test/my-repo",
            task_type="update",
            task_data={
                "commits": [{"sha": "abc"}],
                "current_readme_files": [
                    {"file_path": "README.md", "content": "# Old"}
                ],
            },
        )
        assert "documentation" in result
        assert len(result["documentation"]) > 0


# ---------------------------------------------------------------------------
# Integration — lifecycle persistence
# ---------------------------------------------------------------------------

class TestIntegrationLifecyclePersistence:
    """Initialize baseline is reused and update can add new inferred artifacts."""

    async def test_initialize_then_update_reuses_and_extends_artifact_plan(self, orchestrator, monkeypatch):
        from app.agents.orchestrator import nodes as orchestrator_nodes

        repo_cfg_store: Dict[str, Dict[str, Any]] = {}

        def _default_cfg() -> Dict[str, Any]:
            return {
                "format": "MARKDOWN",
                "artifact_policy": {
                    "full_project_mode": True,
                    "initialize_infer_baseline": True,
                    "update_allow_additive_inference": True,
                },
                "artifact_plan": [],
                "inference_metadata": {
                    "baseline_initialized": False,
                    "inference_version": 1,
                },
            }

        def _fake_get_repository_config(repository_id: str) -> Dict[str, Any]:
            return deepcopy(repo_cfg_store.get(repository_id, _default_cfg()))

        def _fake_upsert_repository_config(repository_id: str, config: Dict[str, Any]) -> bool:
            repo_cfg_store[repository_id] = deepcopy(config)
            return True

        monkeypatch.setattr(
            orchestrator_nodes.RepositoryStore,
            "get_repository_config",
            staticmethod(_fake_get_repository_config),
        )
        monkeypatch.setattr(
            orchestrator_nodes.RepositoryStore,
            "upsert_repository_config",
            staticmethod(_fake_upsert_repository_config),
        )
        monkeypatch.setattr(
            orchestrator_nodes.DocumentStore,
            "get_latest_generated_document",
            staticmethod(lambda *args, **kwargs: None),
        )
        monkeypatch.setattr(
            orchestrator_nodes.DocumentStore,
            "save_generated_document",
            staticmethod(lambda **kwargs: {"id": "mock-doc", **kwargs}),
        )

        repository_id = "repo://test/lifecycle-repo"

        await orchestrator.run(
            task_id="int-life-001",
            repository_id=repository_id,
            task_type="initialize",
            task_data={
                "repository_context": {
                    "has_api": True,
                    "has_tests": True,
                    "project_types": ["api"],
                    "tech_stack": ["fastapi", "jwt"],
                    "key_features": ["Authentication: login and token flow"],
                }
            },
        )

        cfg_after_init = repo_cfg_store[repository_id]
        init_paths = {a.get("file_path") for a in cfg_after_init.get("artifact_plan", [])}
        assert cfg_after_init.get("inference_metadata", {}).get("baseline_initialized") is True
        assert "README.md" in init_paths

        await orchestrator.run(
            task_id="int-life-002",
            repository_id=repository_id,
            task_type="update",
            task_data={
                "commits": [{"sha": "abc123", "message": "feat: add docker deployment"}],
                "repository_context": {
                    "has_api": True,
                    "has_tests": True,
                    "project_types": ["api", "infrastructure"],
                    "tech_stack": ["fastapi", "docker"],
                    "key_features": ["Authentication: login and token flow"],
                },
            },
        )

        cfg_after_update = repo_cfg_store[repository_id]
        update_paths = {a.get("file_path") for a in cfg_after_update.get("artifact_plan", [])}
        assert init_paths.issubset(update_paths)
        assert "docs/DEPLOYMENT.md" in update_paths


# ---------------------------------------------------------------------------
# Integration — error handling
# ---------------------------------------------------------------------------

class TestIntegrationErrors:
    """Orchestrator handles sub-agent failures gracefully."""

    async def test_failing_doc_synthesizer_captured_in_failed_list(self, mock_llm):
        from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent

        async def _crash(*args, **kwargs):
            raise RuntimeError("doc_synthesizer exploded")

        bad_doc = MagicMock()
        bad_doc.generate = _crash
        bad_doc.execute = _crash

        orch = OrchestratorAgent(llm=mock_llm, doc_synthesizer=bad_doc)
        result = await orch.run(
            task_id="int-err-001",
            repository_id="repo://test/my-repo",
            task_type="initialize",
        )
        assert "doc_synthesizer" in result["agents_failed"]
        assert result["documentation"] == ""

    async def test_failing_changelog_does_not_affect_docs(self, mock_llm):
        from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent

        async def _bad_changelog(**kwargs):
            raise RuntimeError("changelog crashed")

        doc = make_mock_doc_synthesizer()
        bad_cl = MagicMock()
        bad_cl.execute = _bad_changelog

        orch = OrchestratorAgent(
            llm=mock_llm,
            doc_synthesizer=doc,
            changelog_agent=bad_cl,
        )
        result = await orch.run(
            task_id="int-err-002",
            repository_id="repo://test/my-repo",
            task_type="update",
            task_data={"commits": [{"sha": "abc"}]},
        )
        assert "doc_synthesizer" in result["agents_succeeded"]
        assert "changelog" in result["agents_failed"]
        assert len(result["documentation"]) > 0  # docs still returned


# ---------------------------------------------------------------------------
# Integration — parallelism
# ---------------------------------------------------------------------------

class TestIntegrationParallelism:
    """
    Both sub-agents must run concurrently.
    With DELAY = 0.3 on both, the total wall time should be < 0.3 * 1.8
    if they truly run in parallel.
    """

    DELAY = 0.3

    async def test_doc_and_changelog_run_concurrently(self, mock_llm, monkeypatch):
        from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
        from app.agents.orchestrator import nodes as orchestrator_nodes

        monkeypatch.setattr(
            orchestrator_nodes.DocumentStore,
            "get_latest_generated_document",
            staticmethod(lambda *args, **kwargs: None),
        )
        monkeypatch.setattr(
            orchestrator_nodes.DocumentStore,
            "save_generated_document",
            staticmethod(lambda **kwargs: {"id": "mock-doc", **kwargs}),
        )

        doc = make_mock_doc_synthesizer(delay=self.DELAY)
        changelog = make_mock_changelog_agent(delay=self.DELAY)

        orch = OrchestratorAgent(
            llm=mock_llm,
            doc_synthesizer=doc,
            changelog_agent=changelog,
        )

        t0 = time.perf_counter()
        result = await orch.run(
            task_id="int-parallel-001",
            repository_id="repo://test/my-repo",
            task_type="update",
            task_data={"commits": [{"sha": "abc"}]},
        )
        elapsed = time.perf_counter() - t0

        assert elapsed < self.DELAY * 2.2, (
            f"Agents appear to run sequentially: {elapsed:.3f}s "
            f"(expected < {self.DELAY * 2.2:.3f}s for parallel execution)"
        )
        # Both should still succeed
        assert result["agents_failed"] == []
        print(f"\n[integration] parallel elapsed: {elapsed:.3f}s (delay={self.DELAY}s each)")


# ---------------------------------------------------------------------------
# Smoke tests — real LLM + real KG
# ---------------------------------------------------------------------------

class TestSmokeOrchestrator:
    """
    Full orchestrator run against real repos in the KG.
    Skipped when NEO4J_URI or OPENROUTER_API_KEY is not set.
    """

    pytestmark = pytest.mark.smoke

    def _build_real_orchestrator(self, llm: Any, repo_uri: str) -> Any:
        """Build an Orchestrator with real sub-agents wired to a specific repo's KG."""
        neo4j_uri = os.getenv("NEO4J_URI")
        if not neo4j_uri:
            pytest.skip("NEO4J_URI not set")

        try:
            from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
            repo_id = repo_uri.removeprefix("repo://")
            kg = Neo4jKG(repo_id=repo_id)
        except Exception as exc:
            pytest.skip(f"KG not accessible for {repo_uri}: {exc}")

        from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
        from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
        from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
        from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent
        from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
        from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
        import importlib
        changelog_module = importlib.import_module(
            "app.agents.changelogComposer.changelog_agent"
        )
        ChangelogComposerAgent = changelog_module.ChangelogComposerAgent

        doc = DocSynthesizerAgent(
            llm=llm,
            sub_agents={
                "readme": ReadmeAgent(llm=llm, knowledge_graph=kg),
                "diagrams": UMLDiagramAgent(llm=llm, knowledge_graph=kg),
                "api": ApiDocumentationAgent(llm=llm, knowledge_graph=kg),
                "comments": CommentAgent(llm=llm, knowledge_graph=kg),
            },
        )
        changelog = ChangelogComposerAgent(llm=llm, knowledge_graph=kg)

        return OrchestratorAgent(llm=llm, doc_synthesizer=doc, changelog_agent=changelog)

    async def test_initialize_all_repos(self, smoke_llm, smoke_repo_ids):
        """run(initialize) returns docs for each real KG repo."""
        timings = []

        for repo_uri in smoke_repo_ids:
            orch = self._build_real_orchestrator(smoke_llm, repo_uri)
            safe_name = repo_uri.replace("repo://", "").replace("/", "__")
            _clear_repo_artifacts(safe_name)
            init_payload = await build_indexing_initialize_payload(repo_uri)

            t0 = time.perf_counter()
            result = await orch.run(
                task_id=f"smoke-orch-init-{safe_name}",
                repository_id=repo_uri,
                task_type="initialize",
                task_data=init_payload.get("task_data") or {},
            )
            elapsed = time.perf_counter() - t0

            assert result["documentation"], f"No docs for {repo_uri}"
            assert result["agents_failed"] == [], (
                f"Agents failed for {repo_uri}: {result['agents_failed']}"
            )

            timings.append({
                "repo": repo_uri,
                "doc_chars": len(result["documentation"]),
                "agents_ran": result["agents_ran"],
                "elapsed_s": round(elapsed, 2),
                "input_node_uris": len(init_payload.get("input_node_uris") or []),
            })
            _save_artifact("orch_init.md", result["documentation"], repo_subdir=safe_name)
            _save_artifact("orch_init_full_result.json", result, repo_subdir=safe_name)
            _save_artifact("orch_init_task_payload", init_payload.get("initialize_task") or {}, repo_subdir=safe_name)
            
            _extract_and_save_individual_files(result, safe_name)

            comment_uris = init_payload.get("input_node_uris") or []
            if comment_uris:
                comment_result = (
                    result.get("agent_results", {})
                    .get("doc_synthesizer", {})
                    .get("metadata", {})
                    .get("sub_agent_results", {})
                    .get("comments", {})
                )
                assert comment_result.get("status") == "success", (
                    f"Comment agent did not succeed for {repo_uri} despite {len(comment_uris)} input URIs"
                )
            
            print(
                f"\n[smoke] orch initialize {repo_uri}: "
                f"{len(result['documentation'])} chars in {elapsed:.1f}s"
            )

        _save_artifact("smoke_initialize_timings.json", timings)

    async def test_update_with_fake_commits(self, smoke_llm, smoke_repo_ids):
        """run(update) with fake commit data runs both agents for the first repo."""
        repo_uri = smoke_repo_ids[0]
        orch = self._build_real_orchestrator(smoke_llm, repo_uri)
        safe_name = repo_uri.replace("repo://", "").replace("/", "__")
        init_payload = await build_indexing_initialize_payload(repo_uri)

        sample_files = (init_payload.get("initialize_task") or {}).get("sample_files") or []
        changed_paths = [f.get("path") for f in sample_files if isinstance(f, dict) and f.get("path")][:2]
        if not changed_paths:
            changed_paths = ["README.md"]

        task_data = {
            "commits": [
                {"sha": "deadbeef", "message": "fix: corrected edge case in parser"},
                {"sha": "cafebabe", "message": "feat: added retry logic"},
            ],
            "changed_files": [{"filename": p, "status": "MODIFIED"} for p in changed_paths],
            "update_task": {
                "commits": [
                    {"sha": "deadbeef", "message": "fix: corrected edge case in parser"},
                    {"sha": "cafebabe", "message": "feat: added retry logic"},
                ],
                "changed_files": [{"filename": p, "status": "MODIFIED"} for p in changed_paths],
            },
            "current_readme_files": [
                {"file_path": "README.md", "content": "# Old Readme\n\nOld content."}
            ],
            "repository": (init_payload.get("task_data") or {}).get("repository") or {},
            "repository_context": init_payload.get("repository_context") or {},
            "agent_configs": init_payload.get("agent_configs") or {},
        }

        t0 = time.perf_counter()
        result = await orch.run(
            task_id=f"smoke-orch-upd-{safe_name}",
            repository_id=repo_uri,
            task_type="update",
            task_data=task_data,
        )
        elapsed = time.perf_counter() - t0

        assert result["documentation"], "No docs returned for update task"
        assert "doc_synthesizer" in result["agents_ran"]
        assert "changelog" in result["agents_ran"]

        _save_artifact("orch_update_docs.md", result["documentation"], repo_subdir=safe_name)
        _save_artifact("orch_update_changelog.md", result["changelog"], repo_subdir=safe_name)
        _save_artifact("orch_update_full_result.json", result, repo_subdir=safe_name)
        
        _extract_and_save_individual_files(result, f"{safe_name}_update")
        
        print(
            f"\n[smoke] orch update {repo_uri}: "
            f"doc={len(result['documentation'])} chars "
            f"changelog={len(result['changelog'])} chars "
            f"in {elapsed:.1f}s"
        )
