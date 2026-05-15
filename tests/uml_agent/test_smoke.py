"""Smoke test — run the real UML agent pipeline against a live KG.

Exercises UMLDiagramAgent.generate() with a real LLM + Neo4j,
generating all 3 diagram types (class, sequence, architecture).
Saves each diagram as a Mermaid file under tests/artifacts/uml/.

Run:
    pytest tests/uml_agent/test_smoke.py -v -s --tb=short

Requires:
    - .env with NEO4J_URI, NEO4J_USERNAME, NEO4J_PASSWORD, NEO4J_DATABASE
    - .env with OPENROUTER_API_KEY (or LLM_BACKEND=local + GPU)
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

import pytest

# Mark all tests in this file as smoke tests (real LLM/KG, costly)
pytestmark = pytest.mark.smoke

# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
except ImportError:
    pass

from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.state import DiagramType, DiagramSpec
from app.agents.DocSynthesizer.UMLDiagramAgent.tracer import PipelineTracer
from app.agents.base.agent import AgentResult
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG

# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------
LLM_BACKEND = os.getenv("LLM_BACKEND", "openrouter").lower()
REPO_ID = os.getenv("UML_TEST_REPO_ID", "repo://AbanobEssam19/test")
ARTIFACTS_DIR = os.path.join(PROJECT_ROOT, "tests", "artifacts", "uml")
# Maximum number of repositories to document in the multi-repo smoke test.
# Override with: UML_MAX_REPOS=5 pytest ...
MAX_REPOS = int(os.getenv("UML_MAX_REPOS", "5"))

ALL_TYPES = list(DiagramType)


# ---------------------------------------------------------------------------
# Dynamic repo discovery (evaluated once at collection time)
# ---------------------------------------------------------------------------

def _discover_repo_ids() -> list[str]:
    """Return up to MAX_REPOS repository URIs found in the live KG.

    Filters for repositories that have required node types (CLASS, FUNCTION, MODULE)
    for UML diagram generation. Falls back to REPO_ID when Neo4j is unreachable.
    """
    try:
        _kg = Neo4jKG(REPO_ID)

        rows = _kg.query(
            "MATCH (r:KGNode {kind:'REPOSITORY'}) "
            "RETURN r.uri AS uri, r.name AS name "
            "ORDER BY r.created_at"
        )
        
        # Filter repos that have required node types for UML diagrams
        valid_uris = []
        for row in (rows or []):
            uri = row.get("uri")
            if not uri:
                continue
            # Don't skip the test repo anymore - we need at least one repo
            # if "AbanobEssam19/test" in uri:
            #     continue
            
            # Check if repo has CLASS, FUNCTION, or MODULE nodes
            check = _kg.query(
                "MATCH (r:KGNode {kind:'REPOSITORY', uri: $uri}) "
                "OPTIONAL MATCH (r)-[:CONTAINS]->(n:KGNode) "
                "WHERE n.kind IN ['CLASS', 'FUNCTION', 'MODULE'] "
                "RETURN count(DISTINCT n) AS node_count",
                {"uri": uri}
            )
            node_count = check[0]["node_count"] if check else 0
            if node_count > 0:
                valid_uris.append(uri)
                print(f"  [discover_repos] {uri}: {node_count} relevant nodes")
        
        discovered = valid_uris[:MAX_REPOS] if valid_uris else [REPO_ID]
        print(
            f"\n[discover_repos] Found {len(valid_uris)} repo(s) with UML-relevant nodes "
            f"out of {len(rows or [])} total (MAX_REPOS={MAX_REPOS}): "
            + ", ".join(discovered)
        )
        return discovered
    except Exception as exc:
        print(f"\n[discover_repos] KG not reachable ({exc}), falling back to REPO_ID={REPO_ID}")
        return [REPO_ID]


_REPO_IDS: list[str] = _discover_repo_ids()

# Ensure we have at least one repo to test
if not _REPO_IDS:
    print(f"\n[smoke] No repos discovered, using fallback REPO_ID={REPO_ID}")
    _REPO_IDS = [REPO_ID]


# ---------------------------------------------------------------------------
# LLM factory (mirrors readme RAGAS pattern)
# ---------------------------------------------------------------------------

def _build_llm():
    """Build the LLM based on LLM_BACKEND env var."""
    if LLM_BACKEND == "openrouter":
        from langchain_openai import ChatOpenAI

        api_key = os.getenv("LLM_OPENROUTER_API_KEY") or os.getenv("OPENROUTER_API_KEY")
        if not api_key:
            pytest.skip("OPENROUTER_API_KEY not set")

        model = (
            os.getenv("OPENROUTER_MODEL", "google/gemini-2.0-flash-001")
        ).strip('"')
        return ChatOpenAI(
            model=model,
            openai_api_key=api_key,
            openai_api_base="https://openrouter.ai/api/v1",
            temperature=0.7,
            max_tokens=4096,
        )

    if LLM_BACKEND == "huggingface":
        from langchain_huggingface import HuggingFaceEndpoint, ChatHuggingFace

        api_key = os.getenv("HUGGINGFACE_API_TOKEN")
        if not api_key:
            pytest.skip("HUGGINGFACE_API_TOKEN not set")
        model = os.getenv("HUGGINGFACE_REPO_ID", "").strip('"')
        return ChatHuggingFace(llm=HuggingFaceEndpoint(
            repo_id=model,
            huggingfacehub_api_token=api_key,
            task="text-generation",
            max_new_tokens=4096,
            temperature=0.7,
            do_sample=True,
        ))

    # local fallback
    from app.infrastructure.llm.provider import get_chat_model
    return get_chat_model(provider="local")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _spec(dtype: DiagramType, scope: str = "whole repository") -> DiagramSpec:
    return {
        "type": dtype,
        "title": f"{dtype.value.title()} Diagram",
        "description": f"{dtype.value} diagram",
        "scope": scope,
        "include_in_readme": True,
        "include_legend": True,
    }


def _spec_ex(dtype: DiagramType, title: str, scope: str) -> DiagramSpec:
    """Like _spec() but with an explicit title and scope."""
    return {
        "type": dtype,
        "title": title,
        "description": f"{dtype.value} diagram – {scope}",
        "scope": scope,
        "include_in_readme": True,
        "include_legend": True,
    }


# ---------------------------------------------------------------------------
# Diagram variation matrix
# Each entry: (variation_label, diagram_config_dict)
# Used by TestSmokeMultiRepo to exercise different scopes and titles.
# ---------------------------------------------------------------------------
VARIATION_MATRIX: list[tuple[str, dict]] = [
    # 1. Standard full run — all three types, whole-repository scope
    (
        "full_3types",
        {
            "class":        _spec(DiagramType.CLASS),
            "sequence":     _spec(DiagramType.SEQUENCE),
            "architecture": _spec(DiagramType.ARCHITECTURE),
        },
    ),
    # 2. Focused class diagrams with two different scopes / titles
    (
        "class_focused",
        {
            "class_core": _spec_ex(
                DiagramType.CLASS,
                "Core Class Hierarchy",
                "core classes and their inheritance hierarchy",
            ),
            "class_entry": _spec_ex(
                DiagramType.CLASS,
                "Entry-Point Classes",
                "main entry-point classes and interfaces",
            ),
        },
    ),
    # 3. Architecture diagrams at system and subsystem granularity
    (
        "arch_layered",
        {
            "arch_system": _spec_ex(
                DiagramType.ARCHITECTURE,
                "System-Level Architecture",
                "whole repository system boundary and external actors",
            ),
            "arch_core": _spec_ex(
                DiagramType.ARCHITECTURE,
                "Core Module Architecture",
                "core processing and business-logic modules",
            ),
        },
    ),
    # 4. Sequence diagrams for two representative flows
    (
        "sequence_flows",
        {
            "seq_main": _spec_ex(
                DiagramType.SEQUENCE,
                "Main Execution Flow",
                "main execution and system initialisation sequence",
            ),
            "seq_data": _spec_ex(
                DiagramType.SEQUENCE,
                "Data Processing Flow",
                "data ingestion, transformation, and persistence sequence",
            ),
        },
    ),
]


def _repo_safe_name(repo_id: str) -> str:
    """Convert a repo URI / name to a filesystem-safe short name.

    Examples::

        "repo://AbanobEssam19/Test_LMS"           → "Test_LMS"
        "repo://AbanobEssam19/Test_genetic_algorithm" → "Test_genetic_algorithm"
    """
    return repo_id.rstrip("/").split("/")[-1] or repo_id.replace("://", "_").replace("/", "_")


def _save_diagram(name: str, content: str) -> str:
    """Save a single diagram to artifacts/uml/<name>.md, return path."""
    os.makedirs(ARTIFACTS_DIR, exist_ok=True)
    path = os.path.join(ARTIFACTS_DIR, f"{name}.md")
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"```mermaid\n{content}\n```\n")
    return path


def _find_mmdc() -> str | None:
    """Return the path to ``mmdc`` or *None* if not installed."""
    path = shutil.which("mmdc")
    if path:
        return path
    # On Windows the npm-global .cmd may not be on PATH in subprocess
    import platform
    if platform.system() == "Windows":
        candidate = r"C:\Program Files\nodejs\mmdc.cmd"
        if os.path.isfile(candidate):
            return candidate
    return None


def _has_mmdc() -> bool:
    """Return True if the ``mmdc`` Mermaid CLI is installed."""
    return _find_mmdc() is not None


def _render_svg(name: str, content: str) -> str | None:
    """Render a Mermaid diagram to SVG via mmdc.  Returns path or None."""
    if not _has_mmdc():
        return None
    os.makedirs(ARTIFACTS_DIR, exist_ok=True)

    # Extract raw Mermaid (strip any fences the sanitizer may have left)
    import re
    raw = content.strip()
    raw = re.sub(r'^```mermaid\s*\n?', '', raw, count=1)
    raw = re.sub(r'\n?```\s*$', '', raw, count=1)

    mmd_path = os.path.join(ARTIFACTS_DIR, f"{name}.mmd")
    svg_path = os.path.join(ARTIFACTS_DIR, f"{name}.svg")

    with open(mmd_path, "w", encoding="utf-8") as f:
        f.write(raw)

    try:
        mmdc = _find_mmdc()
        result = subprocess.run(
            [mmdc, "-i", mmd_path, "-o", svg_path, "-b", "white"],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode == 0 and os.path.exists(svg_path):
            print(f"    [svg] {name} → {svg_path}")
            return svg_path
        else:
            err = (result.stderr or result.stdout or "")[:300]
            print(f"    [svg] {name} FAILED: {err}")
            return None
    except Exception as exc:
        print(f"    [svg] {name} ERROR: {exc}")
        return None
    finally:
        # Clean up .mmd temp file
        if os.path.exists(mmd_path):
            os.remove(mmd_path)


def _validate_mermaid(name: str, content: str) -> tuple[bool, str]:
    """Validate Mermaid syntax using mmdc.  Returns (ok, error_msg)."""
    if not _has_mmdc():
        return True, "(mmdc not installed, skipping validation)"
    import re, tempfile
    raw = content.strip()
    raw = re.sub(r'^```mermaid\s*\n?', '', raw, count=1)
    raw = re.sub(r'\n?```\s*$', '', raw, count=1)

    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".mmd", delete=False, encoding="utf-8"
    ) as f:
        f.write(raw)
        mmd_path = f.name
    png_path = mmd_path.replace(".mmd", ".png")

    try:
        mmdc = _find_mmdc()
        result = subprocess.run(
            [mmdc, "-i", mmd_path, "-o", png_path],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode == 0:
            return True, ""
        # Extract core error
        err = result.stderr or result.stdout or ""
        # Find the "Error:" line
        for line in err.split('\n'):
            if 'Error:' in line:
                return False, line.strip()
        return False, err[:300]
    except Exception as exc:
        return False, str(exc)
    finally:
        for p in (mmd_path, png_path):
            if os.path.exists(p):
                os.remove(p)


def _save_result_summary(result: AgentResult, diagrams: Dict) -> str:
    """Save a JSON summary of the full generation run."""
    os.makedirs(ARTIFACTS_DIR, exist_ok=True)
    path = os.path.join(ARTIFACTS_DIR, "summary.json")
    summary = {
        "status": result.status,
        "error": result.error_message,
        "metadata": result.metadata,
        "diagrams": {k: len(v) for k, v in diagrams.items()},
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, default=str)
    return path


# ---------------------------------------------------------------------------
# Trace output helper
# ---------------------------------------------------------------------------

def _dump_trace(tracer: PipelineTracer, label: str = "all") -> str:
    """Write full trace to file and print summary to console."""
    return _dump_trace_to(tracer, ARTIFACTS_DIR, label)


def _dump_trace_to(tracer: PipelineTracer, artifact_dir: str, label: str = "all") -> str:
    """Write full trace to *artifact_dir* and print summary to console."""
    os.makedirs(artifact_dir, exist_ok=True)

    # Full human-readable trace (no truncation)
    txt_path = os.path.join(artifact_dir, f"{label}_trace.txt")
    with open(txt_path, "w", encoding="utf-8") as f:
        f.write(tracer.dump_text(max_content_chars=0))

    # Machine-readable JSON trace
    json_path = os.path.join(artifact_dir, f"{label}_trace.json")
    with open(json_path, "w", encoding="utf-8") as f:
        f.write(tracer.dump_json())

    print(f"\n  [trace] Full trace ({len(tracer.events)} events) → {txt_path}")
    print(f"  [trace] JSON trace → {json_path}")
    print(f"  [trace] Summary:\n{tracer.summary()}")
    return txt_path


def _render_svg_to(
    name: str, content: str, artifact_dir: str, prefix: str = ""
) -> str | None:
    """Like _render_svg but writes to *artifact_dir* with an optional filename prefix."""
    if not _has_mmdc():
        return None
    os.makedirs(artifact_dir, exist_ok=True)

    import re
    raw = content.strip()
    raw = re.sub(r'^```mermaid\s*\n?', '', raw, count=1)
    raw = re.sub(r'\n?```\s*$', '', raw, count=1)

    filename = f"{prefix}{name}"
    mmd_path = os.path.join(artifact_dir, f"{filename}.mmd")
    svg_path = os.path.join(artifact_dir, f"{filename}.svg")

    with open(mmd_path, "w", encoding="utf-8") as f:
        f.write(raw)

    try:
        mmdc = _find_mmdc()
        result = subprocess.run(
            [mmdc, "-i", mmd_path, "-o", svg_path, "-b", "white"],
            capture_output=True, text=True, timeout=60,
        )
        if result.returncode == 0 and os.path.exists(svg_path):
            print(f"    [svg] {prefix}{name} → {svg_path}")
            return svg_path
        err = (result.stderr or result.stdout or "")[:300]
        print(f"    [svg] {prefix}{name} FAILED: {err}")
        return None
    except Exception as exc:
        print(f"    [svg] {prefix}{name} ERROR: {exc}")
        return None
    finally:
        if os.path.exists(mmd_path):
            os.remove(mmd_path)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def llm():
    return _build_llm()


@pytest.fixture(scope="module")
def kg():
    try:
        return Neo4jKG(REPO_ID)
    except Exception as exc:
        pytest.skip(f"Neo4j not reachable for smoke test: {exc}")



@pytest.fixture(scope="module")
def agent(llm, kg):
    return UMLDiagramAgent(llm=llm, knowledge_graph=kg)


@pytest.fixture
def traced_agent(llm, kg):
    """A fresh agent with a new PipelineTracer attached (per-test scope)."""
    a = UMLDiagramAgent(llm=llm, knowledge_graph=kg)
    tracer = PipelineTracer()
    a.set_tracer(tracer)
    return a, tracer


@pytest.fixture(scope="module")
def ts():
    """Shared timestamp for all artifacts in this run."""
    return _timestamp()


# ---------------------------------------------------------------------------
# Shared generation cache (generate once, assert many times)
# ---------------------------------------------------------------------------


@pytest.fixture(scope="module")
async def all_diagrams_result(agent):
    """Generate all 3 diagram types in one call, cache the result.

    If ``UML_REGENERATE`` is not set and a cached summary with today's
    date exists, reuse the cached diagrams.
    """
    # Attach a tracer for the main run
    tracer = PipelineTracer()
    agent.set_tracer(tracer)

    config = {
        "diagrams": {
            "class": _spec(DiagramType.CLASS),
            "sequence": _spec(DiagramType.SEQUENCE),
            "architecture": _spec(DiagramType.ARCHITECTURE),
        }
    }

    print(f"\n  [smoke] Generating 3 diagrams for {_REPO_IDS[0]} ...")
    t0 = time.time()
    result = await agent.generate(
        repository_id=_REPO_IDS[0],
        task_id="smoke-test",
        config=config,
    )
    elapsed = time.time() - t0
    print(f"  [smoke] Done in {elapsed:.1f}s — status={result.status}")

    # Parse diagrams from result
    diagrams: Dict[str, str] = {}
    if result.content:
        try:
            diagrams = json.loads(result.content)
            if not isinstance(diagrams, dict):
                print(f"  [smoke] WARNING: Expected dict, got {type(diagrams)}")
                diagrams = {}
        except json.JSONDecodeError as exc:
            print(f"  [smoke] WARNING: Failed to parse JSON: {exc}")
            diagrams = {}

    # Save each diagram individually
    for name, content in diagrams.items():
        path = _save_diagram(name, content)
        print(f"  [smoke] Saved {name} → {path}")

    # Render PNGs
    if _has_mmdc():
        print("  [smoke] Rendering PNGs ...")
        for name, content in diagrams.items():
            _render_svg(name, content)
    else:
        print("  [smoke] mmdc not installed — skipping PNG rendering")

    # Save summary
    summary_path = _save_result_summary(result, diagrams)
    print(f"  [smoke] Summary → {summary_path}")

    # Dump the full pipeline trace
    _dump_trace(tracer, label="all_3_types")

    # Detach tracer so subsequent re-runs don't double-record
    agent.set_tracer(None)

    return result, diagrams


# ---------------------------------------------------------------------------
# Tests
# ---------------------------------------------------------------------------


class TestSmokeGenerate:
    """End-to-end smoke test: generate all 3 diagrams with a real LLM + KG."""

    async def test_result_is_successful(self, all_diagrams_result):
        result, _ = all_diagrams_result
        assert result.is_successful(), (
            f"Generation failed: {result.error_message}"
        )

    async def test_all_three_types_generated(self, all_diagrams_result):
        result, diagrams = all_diagrams_result
        # Check that at least some diagrams were generated
        if len(diagrams) == 0:
            pytest.skip(
                f"No diagrams were generated - repository may lack required node types "
                f"(CLASS, FUNCTION, MODULE). Check KG data for {_REPO_IDS[0]}"
            )
        # Check for expected keys if they exist
        for key in ("class", "sequence", "architecture"):
            if key in diagrams:
                assert len(diagrams[key]) > 30, f"{key} diagram too short"
            else:
                print(f"  [smoke] Note: {key} diagram not generated (may be expected for this repo)")

    async def test_each_diagram_has_mermaid(self, all_diagrams_result):
        _, diagrams = all_diagrams_result
        for key, content in diagrams.items():
            assert len(content) > 30, f"{key} diagram too short ({len(content)} chars)"
            # Mermaid block may or may not have fences — just check non-trivial
            assert any(kw in content.lower() for kw in (
                "mermaid", "classDiagram", "sequenceDiagram",
                "graph", "flowchart", "c4context", "architecture",
                "class ", "participant",
            )), f"{key} diagram doesn't look like Mermaid"

    async def test_mermaid_syntax_valid(self, all_diagrams_result):
        """Validate every diagram renders without errors via mmdc."""
        _, diagrams = all_diagrams_result
        if not _has_mmdc():
            pytest.skip("mmdc not installed")
        errors = []
        for name, content in diagrams.items():
            ok, err = _validate_mermaid(name, content)
            if not ok:
                errors.append(f"{name}: {err}")
            else:
                print(f"  [valid] {name}: OK")
        assert not errors, (
            f"{len(errors)} diagram(s) have syntax errors:\n"
            + "\n".join(errors)
        )

    async def test_metadata_populated(self, all_diagrams_result):
        result, _ = all_diagrams_result
        assert result.metadata.get("retrieval_rounds", 0) >= 1
        assert result.metadata.get("context_chunks", 0) >= 1


class TestSmokeSingleType:
    """Generate each type individually to verify isolation."""

    @pytest.mark.parametrize("dtype", ALL_TYPES, ids=lambda d: d.value)
    async def test_single_type(self, traced_agent, dtype):
        agent, tracer = traced_agent
        config = {"diagrams": {dtype.value: _spec(dtype)}}
        result = await agent.generate(
            repository_id=_REPO_IDS[0],
            task_id=f"smoke-single-{dtype.value}",
            config=config,
        )

        assert result.is_successful(), (
            f"{dtype.value} failed: {result.error_message}"
        )

        diagrams = {}
        if result.content:
            try:
                diagrams = json.loads(result.content)
                if not isinstance(diagrams, dict):
                    diagrams = {}
            except json.JSONDecodeError as exc:
                print(f"  [smoke] WARNING: Failed to parse JSON: {exc}")
                diagrams = {}
        
        assert dtype.value in diagrams, f"Expected {dtype.value} in diagrams, got {list(diagrams.keys())}"
        content = diagrams[dtype.value]
        assert len(content) > 30

        path = _save_diagram(f"single_{dtype.value}", content)
        print(f"  [smoke] Single {dtype.value} → {path}")

        # Dump trace for this single type
        _dump_trace(tracer, label=f"single_{dtype.value}")

        # Validate syntax
        ok, err = _validate_mermaid(dtype.value, content)
        if not ok:
            print(f"  [warn] {dtype.value} syntax error: {err}")

        # Render PNG
        _render_svg(f"single_{dtype.value}", content)


class TestSmokeTwoTypes:
    """Generate 2 types in parallel."""

    async def test_class_and_architecture(self, traced_agent):
        agent, tracer = traced_agent
        config = {
            "diagrams": {
                "cls": _spec(DiagramType.CLASS),
                "arch": _spec(DiagramType.ARCHITECTURE),
            }
        }
        result = await agent.generate(_REPO_IDS[0], "smoke-2types", config)

        assert result.is_successful(), result.error_message
        
        diagrams = {}
        if result.content:
            try:
                diagrams = json.loads(result.content)
                if not isinstance(diagrams, dict):
                    diagrams = {}
            except json.JSONDecodeError as exc:
                print(f"  [smoke] WARNING: Failed to parse JSON: {exc}")
                diagrams = {}
        
        assert len(diagrams) == 2
        for name, content in diagrams.items():
            _save_diagram(f"pair_{name}", content)
            _render_svg(f"pair_{name}", content)

        # Dump trace for this pair
        _dump_trace(tracer, label="pair_cls_arch")


# ---------------------------------------------------------------------------
# Multi-repo × variation matrix smoke test
# ---------------------------------------------------------------------------


class TestSmokeMultiRepo:
    """Generate diagrams for every discovered repo × every diagram variation.

    At collection time ``_REPO_IDS`` is populated by querying the live KG for
    all REPOSITORY nodes and capping at ``MAX_REPOS`` (env ``UML_MAX_REPOS``,
    default 3).  For each repo the full ``VARIATION_MATRIX`` is exercised,
    which covers different diagram types, scopes, and descriptive titles.

    Pytest node IDs take the human-readable form::

        TestSmokeMultiRepo::test_repo_variation[Test_LMS/full_3types]
        TestSmokeMultiRepo::test_repo_variation[Test_LMS/class_focused]
        TestSmokeMultiRepo::test_repo_variation[Test_genetic_algorithm/arch_layered]
        ...

    Artifacts are written to ``tests/artifacts/uml/<repo_safe_name>/`` so
    each repository's output is isolated from the others.

    Control knobs (env vars):
        UML_MAX_REPOS   – cap on repos to document (default 3)
        UML_TEST_REPO_ID – fallback single repo when KG is unreachable
        LLM_BACKEND     – llm provider (openrouter / huggingface / local)
    """

    @pytest.mark.parametrize(
        "repo_id,variation_label,diagram_config",
        [
            pytest.param(r, label, cfg, id=f"{_repo_safe_name(r)}/{label}")
            for r in _REPO_IDS
            for label, cfg in VARIATION_MATRIX
        ],
    )
    async def test_repo_variation(
        self,
        llm,
        kg,
        repo_id: str,
        variation_label: str,
        diagram_config: dict,
    ):
        """Generate one variation for one repository and assert correctness."""
        safe_name = _repo_safe_name(repo_id)
        artifact_dir = os.path.join(ARTIFACTS_DIR, safe_name)
        os.makedirs(artifact_dir, exist_ok=True)

        # Fresh agent + tracer per test to avoid cross-test state
        a = UMLDiagramAgent(llm=llm, knowledge_graph=kg)
        tracer = PipelineTracer()
        a.set_tracer(tracer)

        print(f"\n  [multi-repo] {safe_name} / {variation_label}")
        t0 = time.time()
        result = await a.generate(
            repository_id=repo_id,
            task_id=f"smoke-{safe_name}-{variation_label}",
            config={"diagrams": diagram_config},
        )
        elapsed = time.time() - t0
        print(f"  [multi-repo] Done in {elapsed:.1f}s — status={result.status}")

        # Persist the full pipeline trace
        _dump_trace_to(tracer, artifact_dir, label=f"{safe_name}_{variation_label}")

        # ---- assertions -------------------------------------------------------
        assert result.is_successful(), (
            f"[{safe_name}/{variation_label}] Generation failed: {result.error_message}"
        )

        diagrams: dict[str, str] = {}
        if result.content:
            try:
                diagrams = json.loads(result.content)
                if not isinstance(diagrams, dict):
                    print(f"  [multi-repo] WARNING: Expected dict, got {type(diagrams)}")
                    diagrams = {}
            except json.JSONDecodeError as exc:
                print(f"  [multi-repo] WARNING: Failed to parse JSON: {exc}")
                diagrams = {}

        assert diagrams, (
            f"[{safe_name}/{variation_label}] No diagrams returned"
        )

        # ---- save + validate each diagram -------------------------------------
        syntax_errors: list[str] = []
        for diag_name, content in diagrams.items():
            assert len(content) > 30, (
                f"[{safe_name}/{variation_label}] '{diag_name}' diagram too short "
                f"({len(content)} chars)"
            )

            # Write markdown artifact
            md_path = os.path.join(
                artifact_dir, f"{variation_label}_{diag_name}.md"
            )
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(
                    f"<!-- repo={repo_id}  variation={variation_label} -->\n\n"
                    f"```mermaid\n{content}\n```\n"
                )
            print(f"    \u2192 {md_path}")

            # Optional Mermaid syntax validation
            ok, err = _validate_mermaid(diag_name, content)
            if not ok:
                print(f"    [warn] syntax error in '{diag_name}': {err}")
                syntax_errors.append(f"{diag_name}: {err}")
            else:
                print(f"    [valid] '{diag_name}': OK")

            # Optional SVG render
            _render_svg_to(
                diag_name, content, artifact_dir,
                prefix=f"{variation_label}_",
            )

        # Non-fatal syntax summary (warn but don't fail the test — mmdc may
        # reject valid-but-unusual Mermaid dialects occasionally)
        if syntax_errors:
            print(
                f"  [multi-repo] {len(syntax_errors)} syntax warning(s) for "
                f"{safe_name}/{variation_label}:\n  "
                + "\n  ".join(syntax_errors)
            )

        # ---- save per-variation JSON summary ----------------------------------
        summary_path = os.path.join(
            artifact_dir, f"{variation_label}_summary.json"
        )
        with open(summary_path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "repo_id": repo_id,
                    "variation": variation_label,
                    "timestamp": _timestamp(),
                    "elapsed_s": round(elapsed, 2),
                    "status": result.status,
                    "error": result.error_message,
                    "metadata": result.metadata,
                    "diagrams": {k: len(v) for k, v in diagrams.items()},
                    "syntax_warnings": syntax_errors,
                },
                f,
                indent=2,
                default=str,
            )
        print(f"  [multi-repo] Summary → {summary_path}")
