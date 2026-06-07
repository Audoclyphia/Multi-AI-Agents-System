#!/usr/bin/env python
"""
Run Ragas-based tests for the API Documentation Agent.

Usage:
    python tests/run_tests.py                    # Run all tests
    python tests/run_tests.py --quick            # Run quick subset
    python tests/run_tests.py --verbose          # Run with verbose output
    python tests/run_tests.py --metrics-only     # Test metrics without agent
"""

import sys
import os
import argparse
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def check_dependencies():
    """Check if required dependencies are installed."""
    missing = []
    
    try:
        import ragas
        print(f"✓ ragas {ragas.__version__ if hasattr(ragas, '__version__') else 'installed'}")
    except ImportError:
        missing.append("ragas")
    
    try:
        import openai
        print(f"✓ openai {openai.__version__}")
    except ImportError:
        missing.append("openai")
    
    try:
        import pytest
        print(f"✓ pytest {pytest.__version__}")
    except ImportError:
        missing.append("pytest")
    
    try:
        import pytest_asyncio
        print(f"✓ pytest-asyncio installed")
    except ImportError:
        missing.append("pytest-asyncio")
    
    try:
        from langchain_openai import ChatOpenAI
        print("✓ langchain-openai installed")
    except ImportError:
        missing.append("langchain-openai")
    
    try:
        from dotenv import load_dotenv
        print("✓ python-dotenv installed")
    except ImportError:
        missing.append("python-dotenv")
    
    if missing:
        print(f"\n❌ Missing dependencies: {', '.join(missing)}")
        print("\nInstall with:")
        print(f"  pip install {' '.join(missing)}")
        return False
    
    return True


def check_env():
    """Check environment variables."""
    from dotenv import load_dotenv
    load_dotenv(PROJECT_ROOT / ".env")
    
    api_key = os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        print("❌ OPENROUTER_API_KEY not set in environment")
        return False
    
    print("✓ OPENROUTER_API_KEY is set")
    print(f"✓ OPENROUTER_MODEL: {os.getenv('OPENROUTER_MODEL', 'not set')}")
    print(f"✓ OPENROUTER_EVAL_MODEL: {os.getenv('OPENROUTER_EVAL_MODEL', 'not set')}")
    
    return True


def run_tests(args):
    """Run the test suite."""
    import pytest
    
    pytest_args = [
        str(PROJECT_ROOT / "tests" / "test_api_agent_ragas.py"),
        "-v",
        "--tb=short",
    ]
    
    if args.verbose:
        pytest_args.append("-s")
    
    if args.quick:
        pytest_args.extend(["-k", "test_completeness or test_clarity"])
    
    if args.metrics_only:
        pytest_args.extend(["-k", "TestApiDocEvaluatorMetrics"])
    
    if args.agent_only:
        pytest_args.extend(["-k", "TestApiAgentWithRagas"])
    
    print("\n" + "="*60)
    print("RUNNING RAGAS API AGENT TESTS")
    print("="*60 + "\n")
    
    return pytest.main(pytest_args)


async def run_quick_evaluation():
    """Run a quick evaluation without pytest."""
    import json
    import yaml
    from tests.ragas_llm_setup import OpenRouterConfig
    from tests.test_api_agent_ragas import ApiDocEvaluator
    
    print("\n" + "="*60)
    print("QUICK RAGAS EVALUATION")
    print("="*60 + "\n")
    
    config = OpenRouterConfig()
    evaluator = ApiDocEvaluator(config.get_eval_llm())
    
    # Test with sample documentation - OpenAPI 3.0 format
    sample_docs = {
        "openapi": "3.0.3",
        "info": {
            "title": "Auth API",
            "version": "1.0.0",
            "description": "Authentication endpoints"
        },
        "paths": {
            "/auth/login": {
                "post": {
                    "summary": "User login",
                    "description": "Authenticates user with email and password credentials. Returns JWT access and refresh tokens on success.",
                    "operationId": "loginUser",
                    "tags": ["Authentication"],
                    "requestBody": {
                        "required": True,
                        "content": {
                            "application/json": {
                                "schema": {
                                    "type": "object",
                                    "required": ["email", "password"],
                                    "properties": {
                                        "email": {
                                            "type": "string",
                                            "format": "email",
                                            "description": "User's email address",
                                            "example": "user@example.com"
                                        },
                                        "password": {
                                            "type": "string",
                                            "format": "password",
                                            "description": "User's password",
                                            "minLength": 8,
                                            "example": "********"
                                        }
                                    }
                                }
                            }
                        }
                    },
                    "responses": {
                        "200": {
                            "description": "Successfully authenticated",
                            "content": {
                                "application/json": {
                                    "schema": {
                                        "type": "object",
                                        "properties": {
                                            "access_token": {
                                                "type": "string",
                                                "description": "JWT access token"
                                            },
                                            "refresh_token": {
                                                "type": "string",
                                                "description": "JWT refresh token"
                                            },
                                            "token_type": {
                                                "type": "string",
                                                "example": "Bearer"
                                            },
                                            "expires_in": {
                                                "type": "integer",
                                                "description": "Token expiry in seconds",
                                                "example": 3600
                                            }
                                        }
                                    }
                                }
                            }
                        },
                        "400": {
                            "description": "Invalid request body"
                        },
                        "401": {
                            "description": "Invalid credentials"
                        },
                        "429": {
                            "description": "Too many login attempts"
                        }
                    }
                }
            }
        }
    }
    
    # Save to files
    output_dir = PROJECT_ROOT / "tests" / "output"
    output_dir.mkdir(exist_ok=True)
    
    json_path = output_dir / "api_documentation.json"
    yaml_path = output_dir / "api_documentation.yaml"
    
    with open(json_path, "w") as f:
        json.dump(sample_docs, f, indent=2)
    
    with open(yaml_path, "w") as f:
        yaml.dump(sample_docs, f, default_flow_style=False, sort_keys=False)
    
    print(f"📄 Saved documentation to:")
    print(f"   - {json_path}")
    print(f"   - {yaml_path}")
    print()
    
    print("Evaluating API documentation...")
    print(f"Endpoint: /auth/login")
    print("-" * 40)
    
    # Extract just the endpoint docs for evaluation
    endpoint_docs = sample_docs["paths"]["/auth/login"]["post"]
    endpoint_docs["method"] = "POST"
    
    results = await evaluator.evaluate_all(
        endpoint="/auth/login",
        generated_docs=endpoint_docs,
        expected_method="POST"
    )
    
    print("\nEvaluation Results:")
    for name, result in results.items():
        print(f"  {name}: {result.score:.2f}")
    
    avg_score = sum(r.score for r in results.values()) / len(results)
    print(f"\n  Average Score: {avg_score:.2f}")
    
    # Save evaluation results
    eval_results = {
        "endpoint": "/auth/login",
        "scores": {name: result.score for name, result in results.items()},
        "average_score": avg_score
    }
    
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "")
    fname = f"{prefix}_evaluation_results.json" if prefix else "evaluation_results.json"
    eval_path = output_dir / fname
    with open(eval_path, "w") as f:
        json.dump(eval_results, f, indent=2)
    
    print(f"\n📊 Saved evaluation results to: {eval_path}")
    
    return 0


def main():
    parser = argparse.ArgumentParser(description="Run Ragas-based API Agent tests")
    parser.add_argument("--check", action="store_true", help="Check dependencies only")
    parser.add_argument("--quick", action="store_true", help="Run quick subset of tests")
    parser.add_argument("--verbose", "-v", action="store_true", help="Verbose output")
    parser.add_argument("--metrics-only", action="store_true", help="Test metrics without agent")
    parser.add_argument("--agent-only", action="store_true", help="Test agent only")
    parser.add_argument("--eval", action="store_true", help="Run quick evaluation without pytest")
    parser.add_argument("--competitor-report", action="store_true", help="Generate competitor report using evals.competitor_report")
    
    args = parser.parse_args()
    
    if args.competitor_report:
        print("\n" + "="*60)
        print("GENERATING COMPETITOR REPORT")
        print("="*60 + "\n")
        import subprocess
        result = subprocess.run([sys.executable, "-m", "evals.competitor_report"], cwd=PROJECT_ROOT)
        return result.returncode
    
    print("\n" + "="*60)
    print("API DOCUMENTATION AGENT - RAGAS TEST SUITE")
    print("="*60 + "\n")
    
    print("Checking dependencies...")
    if not check_dependencies():
        return 1
    
    print("\nChecking environment...")
    if not check_env():
        return 1
    
    if args.check:
        print("\n✓ All checks passed!")
        return 0
    
    if args.eval:
        import asyncio
        return asyncio.run(run_quick_evaluation())
    
    return run_tests(args)


if __name__ == "__main__":
    sys.exit(main())
