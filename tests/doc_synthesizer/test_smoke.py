"""Smoke tests for DocSynthesizer against real KG repos.

These tests use a real LLM (OpenRouter) and a real Neo4j knowledge graph.
They are skipped automatically when NEO4J_URI or OPENROUTER_API_KEY is missing.

Run with:
    pytest tests/doc_synthesizer/test_smoke.py -m smoke -s -v

Set SMOKE_MAX_REPOS (default 3) to limit how many repos are tested.
Set LANGCHAIN_TRACING_V2=true + LANGCHAIN_API_KEY to capture LangSmith traces.
"""
from __future__ import annotations

import asyncio
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List

import pytest

PROJECT_ROOT = Path(__file__).parent.parent.parent
ARTIFACTS_DIR = PROJECT_ROOT / "tests" / "artifacts" / "doc_synthesizer" / "smoke"

pytestmark = pytest.mark.smoke


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _build_real_sub_agents(llm: Any, knowledge_graph: Any) -> Dict[str, Any]:
    """Build all four sub-agents with real LLM and KG."""
    from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
    from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
    from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
    from app.agents.DocSynthesizer.CommentAgent.commentAgent import CommentAgent

    return {
        "readme": ReadmeAgent(llm=llm, knowledge_graph=knowledge_graph),
        "diagrams": UMLDiagramAgent(llm=llm, knowledge_graph=knowledge_graph),
        "api": ApiDocumentationAgent(llm=llm, knowledge_graph=knowledge_graph),
        "comments": CommentAgent(llm=llm, knowledge_graph=knowledge_graph),
    }


def _build_doc_synthesizer(llm: Any, sub_agents: Dict[str, Any]) -> Any:
    from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
    return DocSynthesizerAgent(llm=llm, sub_agents=sub_agents)


def _build_kg(repo_uri: str) -> Any:
    """Build a Neo4jKG for a single repo URI (strips 'repo://' prefix)."""
    neo4j_uri = os.getenv("NEO4J_URI")
    username = os.getenv("NEO4J_USERNAME", "neo4j")
    password = os.getenv("NEO4J_PASSWORD", "")
    database = os.getenv("NEO4J_DATABASE", "neo4j")

    try:
        from app.infrastructure.knowledge_graph.neo4j_kg import Neo4jKG

        # Neo4jKG expects the repo_id without the "repo://" prefix
        repo_id = repo_uri.removeprefix("repo://")
        return Neo4jKG(
            repo_id=repo_id,
            uri=neo4j_uri,
            username=username,
            password=password,
            database=database,
        )
    except Exception as exc:
        pytest.skip(f"Could not build KG for {repo_uri}: {exc}")


def _save_artifact(name: str, content: Any) -> None:
    """Write test output to the artifacts folder."""
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    path = ARTIFACTS_DIR / name
    if isinstance(content, (dict, list)):
        path.with_suffix(".json").write_text(
            json.dumps(content, indent=2, default=str), encoding="utf-8"
        )
    else:
        path.write_text(str(content), encoding="utf-8")


def _run_config(repo_uri: str, test_name: str) -> Dict[str, Any]:
    """Build a LangSmith-compatible run config for a single smoke test."""
    return {
        "run_name": f"smoke_{test_name}",
        "tags": ["smoke", "doc_synthesizer", "ci"],
        "metadata": {
            "repo_uri": repo_uri,
            "test": test_name,
        },
    }


# ---------------------------------------------------------------------------
# initialize — generate docs from scratch
# ---------------------------------------------------------------------------

class TestSmokeGenerate:
    """generate() smoke: one real LLM + KG call per repo."""

    async def test_generate_all_repos(self, smoke_llm, smoke_repo_ids):
        """generate() returns non-empty documentation for every discovered repo."""
        results = []

        for repo_uri in smoke_repo_ids:
            kg = _build_kg(repo_uri)
            sub_agents = _build_real_sub_agents(smoke_llm, kg)
            doc_agent = _build_doc_synthesizer(smoke_llm, sub_agents)

            safe_name = repo_uri.replace("repo://", "").replace("/", "__")
            task_id = f"smoke-init-{safe_name}"

            t0 = time.perf_counter()
            docs = await doc_agent.generate(
                repository_id=repo_uri,
                task_id=task_id,
                config=_run_config(repo_uri, "generate"),
            )
            elapsed = time.perf_counter() - t0

            assert docs, f"generate() returned empty docs for {repo_uri}"
            assert len(docs) > 50, (
                f"Docs for {repo_uri} suspiciously short ({len(docs)} chars)"
            )

            results.append({
                "repo": repo_uri,
                "chars": len(docs),
                "elapsed_s": round(elapsed, 2),
            })
            _save_artifact(f"{safe_name}_generate.md", docs)
            print(f"\n[smoke] {repo_uri}: {len(docs)} chars in {elapsed:.1f}s")

        _save_artifact("smoke_generate_timings", results)
        print(f"\n[smoke] generate timings: {results}")


# ---------------------------------------------------------------------------
# initialize — benchmark parallelism (two repos generated at the same time)
# ---------------------------------------------------------------------------

class TestSmokeParallelism:
    """
    Generate docs for 2 repos in parallel and confirm wall-clock time is
    less than the sum of their individual times (proves concurrency).
    """

    async def test_two_repos_run_concurrently(self, smoke_llm, smoke_repo_ids):
        """Two repo generations run concurrently (wall-clock < sum of individual)."""
        if len(smoke_repo_ids) < 2:
            pytest.skip("Need at least 2 repos for parallelism test")

        repo_a, repo_b = smoke_repo_ids[0], smoke_repo_ids[1]

        async def _generate_one(repo_uri: str) -> tuple:
            kg = _build_kg(repo_uri)
            sub_agents = _build_real_sub_agents(smoke_llm, kg)
            doc_agent = _build_doc_synthesizer(smoke_llm, sub_agents)
            safe_name = repo_uri.replace("repo://", "").replace("/", "__")
            t0 = time.perf_counter()
            docs = await doc_agent.generate(
                repository_id=repo_uri,
                task_id=f"smoke-parallel-{safe_name}",
                config=_run_config(repo_uri, "parallel"),
            )
            return repo_uri, len(docs), time.perf_counter() - t0

        t0 = time.perf_counter()
        results = await asyncio.gather(
            _generate_one(repo_a),
            _generate_one(repo_b),
        )
        wall_time = time.perf_counter() - t0

        individual_times = [r[2] for r in results]
        sum_times = sum(individual_times)

        print(
            f"\n[smoke] parallel: wall={wall_time:.1f}s "
            f"sum={sum_times:.1f}s max={max(individual_times):.1f}s"
        )

        _save_artifact("smoke_parallel_timing", {
            "wall_time_s": round(wall_time, 2),
            "sum_of_individual_s": round(sum_times, 2),
            "max_individual_s": round(max(individual_times), 2),
            "repos": [r[0] for r in results],
        })

        # Wall time should be significantly less than the sum; allow 90% as threshold
        assert wall_time < sum_times * 0.9, (
            f"Parallel run took {wall_time:.1f}s but individual sum was {sum_times:.1f}s — "
            "may not be running concurrently"
        )


# ---------------------------------------------------------------------------
# update — incremental refresh
# ---------------------------------------------------------------------------

class TestSmokeUpdate:
    """update() smoke: verify incremental docs are produced."""

    async def test_update_first_repo(self, smoke_llm, smoke_repo_ids):
        """update() with a fake prior README returns non-empty updated docs."""
        repo_uri = smoke_repo_ids[0]
        kg = _build_kg(repo_uri)
        sub_agents = _build_real_sub_agents(smoke_llm, kg)
        doc_agent = _build_doc_synthesizer(smoke_llm, sub_agents)

        safe_name = repo_uri.replace("repo://", "").replace("/", "__")
        task_id = f"smoke-update-{safe_name}"

        existing_docs = {
            "readme": "# Old README\n\nThis is the old content that needs updating."
        }
        file_changes = [
            {"path": "src/main.py", "change_type": "modified"},
            {"path": "src/utils.py", "change_type": "added"},
        ]

        t0 = time.perf_counter()
        docs = await doc_agent.update(
            repository_id=repo_uri,
            task_id=task_id,
            existing_docs=existing_docs,
            file_changes=file_changes,
            config=_run_config(repo_uri, "update"),
        )
        elapsed = time.perf_counter() - t0

        assert docs, f"update() returned empty docs for {repo_uri}"
        assert len(docs) > 50, (
            f"Updated docs suspiciously short ({len(docs)} chars)"
        )

        _save_artifact(f"{safe_name}_update.md", docs)
        print(f"\n[smoke] update {repo_uri}: {len(docs)} chars in {elapsed:.1f}s")
