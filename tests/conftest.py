"""
Pytest configuration and fixtures for Ragas-based API Agent testing.
"""

import sys
import os
from pathlib import Path
import pytest

# Add the project root to Python path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "app"))

from dotenv import load_dotenv

# Load environment variables
load_dotenv(PROJECT_ROOT / ".env")


def pytest_configure(config):
    try:
        mark_expr = config.getoption("markexpr", default="")
    except ValueError:
        mark_expr = ""
    if "smoke" not in mark_expr:
        os.environ["LANGCHAIN_TRACING_V2"] = "false"


@pytest.fixture(scope="function")
def openrouter_config():
    """Fixture providing OpenRouter configuration."""
    from tests.ragas_llm_setup import OpenRouterConfig
    return OpenRouterConfig()


@pytest.fixture(scope="function")
def evaluation_llm(openrouter_config):
    """Fixture providing the evaluation LLM for Ragas metrics."""
    return openrouter_config.get_eval_llm()


@pytest.fixture(scope="function")
def agent_llm(openrouter_config):
    """Fixture providing the LangChain LLM for API Agent."""
    return openrouter_config.get_agent_llm()


@pytest.fixture
def api_agent(agent_llm):
    """Fixture providing an instance of the API Documentation Agent."""
    from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
    
    return ApiDocumentationAgent(
        llm=agent_llm,
        knowledge_graph=None,  # No KG for unit tests
    )


@pytest.fixture
def sample_endpoints():
    """Fixture providing sample API endpoints for testing."""
    return [
        {
            "endpoint": "/auth/login",
            "summary": "Authenticates user with email and password credentials",
            "expected_method": "POST",
            "expected_tags": ["Auth", "Authentication"],
        },
        {
            "endpoint": "/users/{id}",
            "summary": "Retrieves user details by their unique identifier",
            "expected_method": "GET",
            "expected_tags": ["Users"],
        },
        {
            "endpoint": "/products",
            "summary": "Lists all available products with pagination support",
            "expected_method": "GET",
            "expected_tags": ["Products"],
        },
        {
            "endpoint": "/orders",
            "summary": "Creates a new order with specified items",
            "expected_method": "POST",
            "expected_tags": ["Orders"],
        },
        {
            "endpoint": "/users/{id}",
            "summary": "Deletes a user account permanently",
            "expected_method": "DELETE",
            "expected_tags": ["Users"],
        },
    ]


@pytest.fixture
def reference_openapi_docs():
    """Fixture providing reference OpenAPI documentation for comparison."""
    return {
        "/auth/login": {
            "method": "POST",
            "summary": "Authenticate user with credentials",
            "description": "Authenticates a user using email and password, returning a JWT token for subsequent requests.",
            "operation_id": "loginUser",
            "tags": ["Auth"],
            "parameters": [],
            "request_body": {
                "required": True,
                "content": {
                    "application/json": {
                        "schema": {
                            "type": "object",
                            "required": ["email", "password"],
                            "properties": {
                                "email": {"type": "string", "format": "email"},
                                "password": {"type": "string", "format": "password"},
                            }
                        }
                    }
                }
            },
            "responses": {
                "200": {"description": "Login successful, returns JWT token"},
                "400": {"description": "Invalid request body"},
                "401": {"description": "Invalid credentials"},
                "500": {"description": "Internal server error"}
            }
        },
        "/users/{id}": {
            "method": "GET",
            "summary": "Get user by ID",
            "description": "Retrieves detailed information about a specific user by their unique identifier.",
            "operation_id": "getUserById",
            "tags": ["Users"],
            "parameters": [
                {
                    "name": "id",
                    "in": "path",
                    "required": True,
                    "schema": {"type": "string"},
                    "description": "Unique user identifier"
                }
            ],
            "request_body": None,
            "responses": {
                "200": {"description": "User details retrieved successfully"},
                "404": {"description": "User not found"},
                "500": {"description": "Internal server error"}
            }
        },
    }


@pytest.fixture
def evaluation_rubrics():
    """Fixture providing rubrics for API documentation quality evaluation."""
    return {
        "completeness": {
            "score1_description": "Documentation is severely incomplete - missing essential fields like method, description, or responses.",
            "score2_description": "Documentation has major gaps - missing several important fields like parameters or request body when needed.",
            "score3_description": "Documentation is partially complete - has basic fields but lacks details in parameters or response schemas.",
            "score4_description": "Documentation is mostly complete - includes all major fields with minor omissions in examples or descriptions.",
            "score5_description": "Documentation is fully complete - includes method, summary, description, parameters, request body, responses, and examples.",
        },
        "accuracy": {
            "score1_description": "Documentation has critical inaccuracies - wrong HTTP method or completely incorrect endpoint behavior.",
            "score2_description": "Documentation has major inaccuracies - incorrect parameter types or wrong response codes.",
            "score3_description": "Documentation has moderate inaccuracies - some fields are plausible but not accurate.",
            "score4_description": "Documentation has minor inaccuracies - mostly correct with small errors in details.",
            "score5_description": "Documentation is highly accurate - correctly infers method, parameters, and responses based on endpoint patterns.",
        },
        "clarity": {
            "score1_description": "Documentation is very unclear - descriptions are confusing, poorly written, or meaningless.",
            "score2_description": "Documentation is mostly unclear - descriptions are vague and don't explain the endpoint well.",
            "score3_description": "Documentation is somewhat clear - basic understanding possible but lacks detail.",
            "score4_description": "Documentation is mostly clear - well-written descriptions with minor ambiguities.",
            "score5_description": "Documentation is very clear - descriptions are concise, informative, and well-structured.",
        },
        "standards_compliance": {
            "score1_description": "Does not follow OpenAPI 3.0 structure at all - invalid or missing required fields.",
            "score2_description": "Partially follows OpenAPI 3.0 - has structural issues or misnamed fields.",
            "score3_description": "Mostly follows OpenAPI 3.0 - correct structure with minor deviations.",
            "score4_description": "Follows OpenAPI 3.0 well - proper structure with correct field naming.",
            "score5_description": "Fully compliant with OpenAPI 3.0 - perfect structure, valid schemas, proper response formats.",
        },
    }
