"""Shared fixtures for infrastructure tests.

Tests for Neo4j, RabbitMQ, and other infrastructure components.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Any, Dict

import pytest

PROJECT_ROOT = Path(__file__).parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv(PROJECT_ROOT / ".env")


@pytest.fixture(scope="session")
def neo4j_config():
    """Return Neo4j connection configuration."""
    uri = os.getenv("NEO4J_URI")
    if not uri:
        pytest.skip("NEO4J_URI not set — skipping Neo4j tests")
    
    return {
        "uri": uri,
        "username": os.getenv("NEO4J_USERNAME", "neo4j"),
        "password": os.getenv("NEO4J_PASSWORD", ""),
        "database": os.getenv("NEO4J_DATABASE", "neo4j"),
    }


@pytest.fixture(scope="session")
def rabbitmq_config():
    """Return RabbitMQ connection configuration."""
    url = os.getenv("RABBITMQ_URL")
    if not url:
        pytest.skip("RABBITMQ_URL not set — skipping RabbitMQ tests")
    
    return {
        "url": url,
    }
