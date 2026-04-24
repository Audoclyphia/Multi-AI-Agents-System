"""
Integration tests for the README Agent using a real local HuggingFace model.

Loads the model specified by LOCAL_HF_MODEL from .env (default:
Qwen/Qwen2.5-3B-Instruct) and runs it through the full workflow to verify
that real LLM output produces a valid README.

Requirements:
  - Enough RAM / VRAM to load the 3B model (~6 GB fp16, ~3 GB int4)
  - ``transformers``, ``torch``, ``langchain-huggingface`` installed
  - A .env file at project root with LOCAL_HF_MODEL set

Run:
    pytest tests/readme_agent/test_integration.py -v -s --tb=short

These tests are intentionally NOT part of the default fast suite.
Mark them with ``-m integration`` if you want selective execution.
"""

from __future__ import annotations

import pytest

# Mark all tests in this file as integration tests
pytestmark = pytest.mark.integration

import asyncio
import os
import sys
import time
import logging
from typing import Any, Dict, List, Optional

# ---------------------------------------------------------------------------
# Path setup
# ---------------------------------------------------------------------------
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Load .env
# ---------------------------------------------------------------------------
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(PROJECT_ROOT, ".env"))
except ImportError:
    pass  # python-dotenv not installed — rely on env being set externally

LOCAL_MODEL = os.getenv("LOCAL_HF_MODEL", "Qwen/Qwen2.5-3B-Instruct")


# ---------------------------------------------------------------------------
# Skip the entire module if torch/transformers aren't available or if model
# download is unwanted in CI.
# ---------------------------------------------------------------------------
torch = pytest.importorskip("torch", reason="PyTorch required for local LLM tests")
transformers = pytest.importorskip("transformers", reason="transformers required for local LLM tests")


# ---------------------------------------------------------------------------
# Imports after guards
# ---------------------------------------------------------------------------
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_huggingface import ChatHuggingFace, HuggingFacePipeline

from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
from app.agents.DocSynthesizer.readmeAgent.state import (
    Audience, BadgeStyle, Goal, ReadmeConfig,
    Tone, Verbosity, ALL_AVAILABLE_SECTIONS,
    ReadmeAgentState, RepositoryContext,
)
from app.agents.DocSynthesizer.readmeAgent.nodes import (
    agentic_retrieval_node,
    verify_context_node,
    plan_sections_node,
    generate_sections_node,
    grounded_validation_node,
)
from app.agents.base.agent import AgentResult


# ============================================================================
# Async wrapper for HuggingFacePipeline (it only supports sync invoke)
# ============================================================================

class AsyncChatWrapper(BaseChatModel):
    """Wraps a sync-only BaseChatModel so ``ainvoke`` works via ``asyncio.to_thread``.

    ``HuggingFacePipeline`` / ``ChatHuggingFace`` do not implement
    ``_agenerate``, causing ``ainvoke`` to raise.  This wrapper delegates
    ``_agenerate`` to the sync ``_generate`` inside a thread pool so the
    LangGraph async workflow can use it transparently.
    """

    inner: BaseChatModel  # the wrapped sync model
    model_name: str = "async-wrapper"

    model_config = {"arbitrary_types_allowed": True}

    @property
    def _llm_type(self) -> str:
        return f"async-wrapper({self.inner._llm_type})"

    def _generate(self, messages: List[BaseMessage], stop=None, **kwargs):
        return self.inner._generate(messages, stop=stop, **kwargs)

    async def _agenerate(self, messages: List[BaseMessage], stop=None, **kwargs):
        """Run sync _generate in a thread so it doesn't block the event loop."""
        return await asyncio.to_thread(
            self.inner._generate, messages, stop=stop, **kwargs
        )


# ============================================================================
# Model fixture  (session-scoped so we load the model only once)
# ============================================================================

@pytest.fixture(scope="session")
def local_llm() -> BaseChatModel:
    """Load the local HuggingFace model once for the whole test session.

    Uses ``HuggingFacePipeline`` which downloads and runs the model
    locally via ``transformers``.
    """
    logger.info("Loading local model: %s", LOCAL_MODEL)
    start = time.time()

    # Determine device: prefer CUDA GPU, fallback to CPU
    device = 0 if torch.cuda.is_available() else -1
    model_kwargs: Dict[str, Any] = {}
    if torch.cuda.is_available():
        model_kwargs["torch_dtype"] = torch.float16  # half-precision for VRAM efficiency

    pipeline = HuggingFacePipeline.from_model_id(
        model_id=LOCAL_MODEL,
        task="text-generation",
        device=device,
        model_kwargs=model_kwargs,
        pipeline_kwargs={
            "max_new_tokens": 4096,
            "temperature": 0.7,
            "do_sample": True,
            "return_full_text": False,
        },
    )
    chat = ChatHuggingFace(llm=pipeline)
    # Wrap in AsyncChatWrapper so ainvoke() works (HuggingFacePipeline is sync-only)
    llm = AsyncChatWrapper(inner=chat)

    elapsed = time.time() - start
    device_name = "GPU (CUDA)" if torch.cuda.is_available() else "CPU"
    logger.info("Model loaded in %.1fs on %s", elapsed, device_name)
    print(f"\n  [fixture] Loaded {LOCAL_MODEL} in {elapsed:.1f}s on {device_name}")
    return llm


@pytest.fixture(scope="session")
def readme_agent(local_llm: BaseChatModel) -> ReadmeAgent:
    """ReadmeAgent wired with the real local LLM."""
    return ReadmeAgent(llm=local_llm, knowledge_graph=None)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _default_config() -> ReadmeConfig:
    return ReadmeAgent.create_config()


def _small_config() -> ReadmeConfig:
    """A tiny config so the LLM doesn't have to generate 15 sections."""
    return ReadmeAgent.create_config(
        audience=Audience.DEVELOPERS,
        goal=Goal.GET_STARTED_FAST,
        verbosity=Verbosity.MINIMAL,
        tone=Tone.NEUTRAL,
        include_badges=BadgeStyle.NONE,
        sections=["title_description", "installation", "usage"],
    )


def _run_config(llm: BaseChatModel) -> dict:
    return {
        "configurable": {
            "llm": llm,
            "tools": [],
        }
    }


def _mock_context(**overrides) -> RepositoryContext:
    ctx: RepositoryContext = {
        "name": "my-fastapi-app",
        "description": "A FastAPI REST microservice for user management",
        "tech_stack": ["fastapi", "pydantic", "sqlalchemy", "uvicorn"],
        "main_languages": ["Python"],
        "entry_points": ["app/main.py"],
        "files": [
            "app/main.py", "app/routes/users.py", "app/models/user.py",
            "app/db.py", "tests/test_users.py", "requirements.txt",
            "Dockerfile", ".github/workflows/ci.yml",
        ],
        "dependencies": ["fastapi", "pydantic", "sqlalchemy", "uvicorn", "pytest"],
        "key_features": [],
        "has_cli": False,
        "has_api": True,
        "has_tests": True,
        "license_type": "MIT",
        "package_manager": "pip",
        "scripts": {"start": "uvicorn app.main:app --reload"},
        "config_files": ["pyproject.toml"],
        "project_types": ["api", "microservice"],
        "detected_badges": [],
    }
    ctx.update(overrides)  # type: ignore[arg-type]
    return ctx


# ============================================================================
# 1. Individual Node Tests with Real LLM
# ============================================================================

class TestVerifyContextNodeRealLLM:
    """Run the verify_context node to check context sufficiency (deterministic, no LLM)."""

    @pytest.mark.asyncio
    async def test_verify_context_checks_sufficiency(self, local_llm):
        """verify_context should return context_sufficient boolean."""
        state: ReadmeAgentState = {
            "repository_id": "repo-local",
            "task_id": "t-local",
            "config": _default_config(),
            "current_step": "verify_context",
            "repository_context": _mock_context(),
            "messages": [],
            "retrieved_context": [],
            "retrieval_rounds": 0,
            "context_sufficient": False,
        }
        result = await verify_context_node(state, _run_config(local_llm))

        assert "context_sufficient" in result
        print(f"\n  Context sufficient: {result['context_sufficient']}")


class TestGenerateNodeRealLLM:
    """Run the generate node with the real model."""

    @pytest.mark.asyncio
    async def test_generates_markdown_content(self, local_llm):
        """The LLM should produce non-empty markdown with headings."""
        state: ReadmeAgentState = {
            "repository_id": "repo-local",
            "task_id": "t-local",
            "config": _small_config(),
            "current_step": "generate_sections",
            "repository_context": _mock_context(),
            "planned_sections": ["title_description", "installation", "usage"],
            "retrieved_context": [],
        }
        result = await generate_sections_node(state, _run_config(local_llm))

        content = result["readme_content"]
        print(f"\n  Generated README length: {len(content)} chars")
        print(f"  First 500 chars:\n{content[:500]}")

        assert len(content) > 50, "README should be substantial"
        assert "#" in content, "README should contain markdown headings"
        assert result["current_step"] == "grounded_validation"


class TestGroundedValidationNodeRealLLM:
    """Run the grounded_validation node with the real model."""

    @pytest.mark.asyncio
    async def test_validation_returns_content(self, local_llm):
        """Validation should return a non-empty README."""
        input_readme = (
            "# My FastAPI App\n\n"
            "A user management microservice.\n\n"
            "## Installation\n\n"
            "```bash\npip install -r requirements.txt\n```\n"
        )
        state: ReadmeAgentState = {
            "repository_id": "repo-local",
            "task_id": "t-local",
            "config": _small_config(),
            "current_step": "grounded_validation",
            "readme_content": input_readme,
            "retrieved_context": [],
        }
        result = await grounded_validation_node(state, _run_config(local_llm))

        content = result["readme_content"]
        print(f"\n  Validated README length: {len(content)} chars")
        assert len(content) > 0, "Validated README should not be empty"
        assert result["current_step"] == "complete"


# ============================================================================
# 2. Manual Node Chain  (all 5 nodes, real LLM)
# ============================================================================

class TestFullNodeChainRealLLM:
    """Run all 5 nodes in sequence with the real LLM, verifying state at each step."""

    @pytest.mark.asyncio
    async def test_full_chain(self, local_llm):
        cfg = _run_config(local_llm)
        config = _small_config()  # keep it small to stay within token limits
        state: dict = {
            "repository_id": "repo-chain-local",
            "task_id": "t-chain-local",
            "config": config,
            "current_step": "agentic_retrieval",
            "messages": [],
            "retrieved_context": [],
            "retrieval_rounds": 0,
            "context_sufficient": False,
        }

        # Step 1: agentic_retrieval  (bulk KG retrieval + optional gap-fill)
        t0 = time.time()
        out = await agentic_retrieval_node(state, cfg)
        state.update(out)
        assert "retrieved_context" in state
        assert state["current_step"] == "verify_context"
        print(f"\n  [1/5] agentic_retrieval: {time.time() - t0:.2f}s")

        # Step 2: verify_context  (deterministic check)
        t0 = time.time()
        out = await verify_context_node(state, cfg)
        state.update(out)
        assert "context_sufficient" in state
        print(f"  [2/5] verify_context: {time.time() - t0:.2f}s  → sufficient={state.get('context_sufficient')}")

        # Step 3: plan_sections  (no LLM)
        t0 = time.time()
        out = await plan_sections_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "generate_sections"
        print(f"  [3/5] plan_sections: {time.time() - t0:.2f}s  → {state['planned_sections']}")
        assert "title_description" in state["planned_sections"]

        # Step 4: generate_sections  (LLM call — main generation)
        t0 = time.time()
        out = await generate_sections_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "grounded_validation"
        readme_len = len(state.get("readme_content", ""))
        print(f"  [4/5] generate_sections: {time.time() - t0:.2f}s  → {readme_len} chars")
        assert readme_len > 50

        # Step 5: grounded_validation  (LLM call)
        t0 = time.time()
        out = await grounded_validation_node(state, cfg)
        state.update(out)
        assert state["current_step"] == "complete"
        final_len = len(state.get("readme_content", ""))
        print(f"  [5/5] grounded_validation: {time.time() - t0:.2f}s  → {final_len} chars")
        assert final_len > 0

        # Print the final README
        print(f"\n{'='*60}")
        print("FINAL README OUTPUT")
        print(f"{'='*60}")
        print(state["readme_content"][:2000])
        if final_len > 2000:
            print(f"\n  ... ({final_len - 2000} more chars)")


# ============================================================================
# 3. Full Pipeline via ReadmeAgent.execute()  (compiled graph)
# ============================================================================

class TestFullPipelineRealLLM:
    """End-to-end through the compiled LangGraph with the real model."""

    @pytest.mark.asyncio
    async def test_execute_returns_success(self, readme_agent):
        """execute() should complete with status='success'."""
        t0 = time.time()
        result = await readme_agent.execute(
            repository_id="repo-e2e-local",
            task_id="task-e2e-local",
            config=_small_config(),
        )
        elapsed = time.time() - t0

        print(f"\n  execute() completed in {elapsed:.1f}s")
        print(f"  Status: {result.status}")
        print(f"  Content length: {len(result.content)} chars")

        assert isinstance(result, AgentResult)
        assert result.status == "success", f"Expected success, got: {result.status} — {result.error_message}"
        assert result.is_successful()
        assert len(result.content) > 50

    @pytest.mark.asyncio
    async def test_generate_returns_markdown(self, readme_agent):
        """generate() should return markdown string with headings."""
        t0 = time.time()
        content = await readme_agent.generate(
            repository_id="repo-e2e-local",
            task_id="task-e2e-local-2",
            config=_small_config(),
        )
        elapsed = time.time() - t0

        print(f"\n  generate() completed in {elapsed:.1f}s")
        print(f"  Content length: {len(content)} chars")
        print(f"  First 300 chars:\n{content[:300]}")

        assert isinstance(content, str)
        assert len(content) > 50
        assert "#" in content, "Output should contain at least one markdown heading"

    @pytest.mark.asyncio
    async def test_output_is_valid_markdown_structure(self, readme_agent):
        """Verify the output has basic markdown structure."""
        content = await readme_agent.generate(
            repository_id="repo-e2e-local",
            task_id="task-e2e-local-3",
            config=_small_config(),
        )

        lines = content.split("\n")
        headings = [l for l in lines if l.startswith("#")]
        print(f"\n  Found {len(headings)} headings: {headings[:10]}")

        # Should have at least a title and one section
        assert len(headings) >= 2, (
            f"Expected at least 2 headings (title + section), got {len(headings)}"
        )

    @pytest.mark.asyncio
    async def test_save_output_to_file(self, readme_agent):
        """Save the generated README for manual inspection."""
        content = await readme_agent.generate(
            repository_id="repo-e2e-local",
            task_id="task-e2e-local-save",
            config=_small_config(),
        )

        output_dir = os.path.join(PROJECT_ROOT, "tests", "artifacts")
        os.makedirs(output_dir, exist_ok=True)
        output_path = os.path.join(output_dir, "generated_readme_local_llm.md")
        with open(output_path, "w", encoding="utf-8") as f:
            f.write(content)
        print(f"\n  Saved generated README to: {output_path}")
        assert os.path.exists(output_path)


# ============================================================================
# Entry point
# ============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
