"""
Shared fixtures for all eval lanes in evals/lanes/.
Kept separate from tests/conftest.py so eval lanes can be run independently.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

# Make project root importable
PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")


def pytest_addoption(parser):
    parser.addoption(
        "--repo-filter",
        action="store",
        default="",
        help="Filter repositories for evaluation",
    )
    parser.addoption(
        "--output-prefix",
        action="store",
        default="",
        help="Prefix for output report files",
    )


def pytest_configure(config):
    repo_filter = config.getoption("--repo-filter")
    output_prefix = config.getoption("--output-prefix")
    if repo_filter:
        os.environ["CROSS_REPO_EVAL_FILTER"] = repo_filter
    if output_prefix:
        os.environ["EVAL_OUTPUT_PREFIX"] = output_prefix


@pytest.fixture(scope="session")
def openrouter_config():
    """OpenRouter configuration — session-scoped to avoid repeated setup."""
    from tests.ragas_llm_setup import OpenRouterConfig
    return OpenRouterConfig()


@pytest.fixture(scope="session")
def evaluation_llm(openrouter_config):
    """
    Session-scoped evaluation LLM fixture.
    The LLM is wrapped as a RAGAS-compatible LLM where needed inside each lane.
    """
    return openrouter_config.get_eval_llm()


@pytest.fixture(scope="session")
def ragas_llm(openrouter_config):
    """
    RAGAS-wrapped LLM for metrics that require BaseRagasLLM
    (Faithfulness, AnswerRelevancy, ContextPrecision, etc.).
    """
    from ragas.llms import LangchainLLMWrapper
    raw_llm = openrouter_config.get_eval_llm()
    langchain_llm = getattr(raw_llm, "langchain_llm", raw_llm)
    return LangchainLLMWrapper(langchain_llm)