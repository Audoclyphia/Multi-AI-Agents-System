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
import json
import os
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

PROJECT_ROOT = Path(__file__).parent.parent.parent
ARTIFACTS_DIR = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator"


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

import urllib.request
import zlib
import base64

def _render_and_save_diagram(name: str, mermaid_text: str, repo_subdir: str) -> None:
    _save_artifact(f"{name}.mmd", mermaid_text, repo_subdir=repo_subdir)
    try:
        compressed = zlib.compress(mermaid_text.encode('utf-8'), 9)
        encoded = base64.urlsafe_b64encode(compressed).decode('utf-8')
        url = f"https://kroki.io/mermaid/svg/{encoded}"
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req) as response:
            svg_content = response.read().decode('utf-8')
            _save_artifact(f"{name}.svg", svg_content, repo_subdir=repo_subdir)
    except Exception as e:
        print(f"Failed to render diagram {name} via Kroki: {e}")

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
        _save_artifact("api_documentation.yaml", api_content, repo_subdir=safe_name)
    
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

    async def test_doc_and_changelog_run_concurrently(self, mock_llm):
        from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent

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

        assert elapsed < self.DELAY * 1.8, (
            f"Agents appear to run sequentially: {elapsed:.3f}s "
            f"(expected < {self.DELAY * 1.8:.3f}s for parallel execution)"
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
            "app.agents.changelog composer.changelog_agent"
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

            t0 = time.perf_counter()
            result = await orch.run(
                task_id=f"smoke-orch-init-{safe_name}",
                repository_id=repo_uri,
                task_type="initialize",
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
            })
            _save_artifact("orch_init.md", result["documentation"], repo_subdir=safe_name)
            _save_artifact("orch_init_full_result.json", result, repo_subdir=safe_name)
            
            _extract_and_save_individual_files(result, safe_name)
            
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

        task_data = {
            "commits": [
                {"sha": "deadbeef", "message": "fix: corrected edge case in parser"},
                {"sha": "cafebabe", "message": "feat: added retry logic"},
            ],
            "changed_files": [{"path": "src/main.py"}, {"path": "src/utils.py"}],
            "current_readme_files": [
                {"file_path": "README.md", "content": "# Old Readme\n\nOld content."}
            ],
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
