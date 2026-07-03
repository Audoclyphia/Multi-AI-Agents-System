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
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Dict, List

import pytest

from tests.smoke_payload_utils import build_indexing_initialize_payload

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
        from app.infrastructure.knowledge_graph.neo4j import Neo4jKG

        # Neo4jKG expects the repo_id without the "repo://" prefix
        repo_id = repo_uri.removeprefix("repo://")
        return Neo4jKG(repo_id=repo_id)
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

def _render_and_save_diagram(name: str, mermaid_text: str) -> None:
    _save_artifact(f"{name}.mmd", mermaid_text)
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

        _save_artifact(f"{name}.svg", svg_content)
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

    # Strip fenced code blocks if present.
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

def _extract_and_save_individual_files(result_metadata: Dict[str, Any], safe_name: str) -> None:
    docs = result_metadata.get("documentation_sections", {})
    
    readme_content = docs.get("readme")
    if readme_content:
        _save_artifact(f"{safe_name}_README.md", readme_content)
    
    api_content = docs.get("api")
    if api_content:
        _save_artifact(f"{safe_name}_api_documentation.json", _parse_api_document(api_content))
        
    diagrams_json = docs.get("diagrams")
    if diagrams_json:
        try:
            diagrams_dict = json.loads(diagrams_json) if isinstance(diagrams_json, str) else diagrams_json
            if isinstance(diagrams_dict, dict):
                for key, mmd_text in diagrams_dict.items():
                    _render_and_save_diagram(f"{safe_name}_diagram_{key}", mmd_text)
        except Exception as e:
            print(f"Failed to process diagrams: {e}")
            
    sub_results = result_metadata.get("sub_agent_results", {})
    comments_res = sub_results.get("comments", {})
    
    file_results = comments_res.get("file_results", [])
    if isinstance(file_results, list):
        for f_res in file_results:
            if isinstance(f_res, dict):
                f_path = f_res.get("file_path", "unknown_file").replace("/", "_")
                updated_code = f_res.get("updated_content")
                if updated_code:
                    _save_artifact(f"{safe_name}_commented_{f_path}", updated_code)
            
    for sec_key, sec_content in docs.items():
        if sec_key not in ("readme", "api", "diagrams", "comments") and isinstance(sec_content, str):
            _save_artifact(f"{safe_name}_{sec_key}.md", sec_content)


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
            init_payload = await build_indexing_initialize_payload(repo_uri, knowledge_graph=kg)

            safe_name = repo_uri.replace("repo://", "").replace("/", "__")
            task_id = f"smoke-init-{safe_name}"

            t0 = time.perf_counter()
            agent_result = await doc_agent.execute(
                repository_id=repo_uri,
                task_id=task_id,
                task_type="initialize",
                repository_context=init_payload.get("repository_context") or None,
                agent_configs=init_payload.get("agent_configs") or None,
                config=_run_config(repo_uri, "generate"),
            )
            docs = agent_result.content
            elapsed = time.perf_counter() - t0

            assert docs, f"generate() returned empty docs for {repo_uri}"
            assert len(docs) > 50, (
                f"Docs for {repo_uri} suspiciously short ({len(docs)} chars)"
            )

            results.append({
                "repo": repo_uri,
                "chars": len(docs),
                "elapsed_s": round(elapsed, 2),
                "input_node_uris": len(init_payload.get("input_node_uris") or []),
            })
            _save_artifact(f"{safe_name}_generate.md", docs)
            _save_artifact(f"{safe_name}_initialize_task_payload", init_payload.get("initialize_task") or {})
            _extract_and_save_individual_files(agent_result.metadata, f"{safe_name}_generate")

            comment_uris = init_payload.get("input_node_uris") or []
            if comment_uris:
                comment_result = (
                    (agent_result.metadata or {})
                    .get("sub_agent_results", {})
                    .get("comments", {})
                )
                assert comment_result.get("status") == "success", (
                    f"Comment agent did not succeed for {repo_uri} despite {len(comment_uris)} input URIs"
                )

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

        # Select the 2 smallest repos by file count to reduce test time
        def _get_repo_size(repo_uri: str) -> int:
            """Get approximate repo size by counting FILE nodes in KG."""
            try:
                from langchain_neo4j import Neo4jGraph
                neo4j_uri = os.getenv("NEO4J_URI")
                graph = Neo4jGraph(
                    url=neo4j_uri,
                    username=os.getenv("NEO4J_USERNAME", "neo4j"),
                    password=os.getenv("NEO4J_PASSWORD", ""),
                    database=os.getenv("NEO4J_DATABASE", "neo4j"),
                )
                repo_id = repo_uri.removeprefix("repo://")
                result = graph.query(
                    "MATCH (r:KGNode {kind:'REPOSITORY', repo_id:$repo_id}) "
                    "OPTIONAL MATCH (r)-[:CONTAINS*]->(f:KGNode {kind:'FILE'}) "
                    "RETURN count(DISTINCT f) AS file_count",
                    {"repo_id": repo_id}
                )
                return result[0]["file_count"] if result else 0
            except Exception:
                # Fallback: return large number so this repo is deprioritized
                return 999999

        # Sort repos by size and pick the 2 smallest
        repos_with_sizes = [(uri, _get_repo_size(uri)) for uri in smoke_repo_ids]
        repos_with_sizes.sort(key=lambda x: x[1])
        repo_a, repo_b = repos_with_sizes[0][0], repos_with_sizes[1][0]
        print(f"\n[smoke] Selected smallest repos for parallelism: {repo_a} ({repos_with_sizes[0][1]} files), {repo_b} ({repos_with_sizes[1][1]} files)")

        async def _generate_one(repo_uri: str) -> tuple:
            kg = _build_kg(repo_uri)
            sub_agents = _build_real_sub_agents(smoke_llm, kg)
            doc_agent = _build_doc_synthesizer(smoke_llm, sub_agents)
            init_payload = await build_indexing_initialize_payload(repo_uri, knowledge_graph=kg)
            safe_name = repo_uri.replace("repo://", "").replace("/", "__")
            t0 = time.perf_counter()
            agent_result = await doc_agent.execute(
                repository_id=repo_uri,
                task_id=f"smoke-parallel-{safe_name}",
                task_type="initialize",
                repository_context=init_payload.get("repository_context") or None,
                agent_configs=init_payload.get("agent_configs") or None,
                config=_run_config(repo_uri, "parallel"),
            )
            docs = agent_result.content
            
            _extract_and_save_individual_files(agent_result.metadata, f"{safe_name}_parallel")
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

        # Wall time should be less than the sum of individual times (proves some concurrency)
        # Allow for overhead: wall time should be < max individual + 20% overhead
        # This is more realistic than requiring ideal 90% parallelism
        max_individual = max(individual_times)
        expected_max = max_individual * 1.2  # Allow 20% overhead for parallel execution
        assert wall_time < expected_max, (
            f"Parallel run took {wall_time:.1f}s but max individual was {max_individual:.1f}s "
            f"(with 20% overhead threshold: {expected_max:.1f}s). "
            f"Sum of individual times: {sum_times:.1f}s. "
            "May not be running concurrently or has high overhead."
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
        init_payload = await build_indexing_initialize_payload(repo_uri, knowledge_graph=kg)

        safe_name = repo_uri.replace("repo://", "").replace("/", "__")
        task_id = f"smoke-update-{safe_name}"

        existing_docs = {
            "readme": "# Old README\n\nThis is the old content that needs updating."
        }
        sample_files = (init_payload.get("initialize_task") or {}).get("sample_files") or []
        changed_paths = [f.get("path") for f in sample_files if isinstance(f, dict) and f.get("path")][:2]
        if not changed_paths:
            changed_paths = ["README.md"]

        file_changes = [{"path": p, "change_type": "modified"} for p in changed_paths]

        t0 = time.perf_counter()
        agent_result = await doc_agent.execute(
            repository_id=repo_uri,
            task_id=task_id,
            task_type="update",
            existing_docs=existing_docs,
            file_changes=file_changes,
            repository_context=init_payload.get("repository_context") or None,
            agent_configs=init_payload.get("agent_configs") or None,
            config=_run_config(repo_uri, "update"),
        )
        docs = agent_result.content
        elapsed = time.perf_counter() - t0

        assert docs, f"update() returned empty docs for {repo_uri}"
        assert len(docs) > 50, (
            f"Updated docs suspiciously short ({len(docs)} chars)"
        )

        _save_artifact(f"{safe_name}_update.md", docs)
        _extract_and_save_individual_files(agent_result.metadata, f"{safe_name}_update")
        print(f"\n[smoke] update {repo_uri}: {len(docs)} chars in {elapsed:.1f}s")
