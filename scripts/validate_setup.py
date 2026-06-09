#!/usr/bin/env python3
"""Validation script to check if the system is ready for evaluation workflow."""

from __future__ import annotations

import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

# Load .env file
try:
    from dotenv import load_dotenv
    env_file = PROJECT_ROOT / ".env"
    if env_file.exists():
        load_dotenv(env_file)
except ImportError:
    print("Warning: python-dotenv not installed, skipping .env file loading")
    print("Install with: pip install python-dotenv")

# Color codes for terminal output
GREEN = "\033[92m"
RED = "\033[91m"
YELLOW = "\033[93m"
RESET = "\033[0m"


def check(name: str, condition: bool, details: str = "") -> bool:
    """Print check result with color."""
    if condition:
        print(f"{GREEN}✓{RESET} {name}")
        if details:
            print(f"  → {details}")
        return True
    else:
        print(f"{RED}✗{RESET} {name}")
        if details:
            print(f"  → {details}")
        return False


def warn(name: str, details: str = "") -> None:
    """Print warning."""
    print(f"{YELLOW}⚠{RESET} {name}")
    if details:
        print(f"  → {details}")


def main() -> int:
    print("\n" + "=" * 70)
    print("Multi-AI-Agents System - Setup Validation")
    print("=" * 70 + "\n")

    checks_passed = 0
    checks_total = 0

    # 1. Python dependencies
    print("🔍 Checking Python Dependencies...")
    checks_total += 1
    try:
        import neo4j  # noqa
        import pika  # noqa
        import pytest  # noqa
        from langchain_core.language_models import BaseChatModel  # noqa
        checks_passed += check("Core dependencies installed", True)
    except ImportError as e:
        check("Core dependencies installed", False, f"Missing: {e}")

    # 2. Eval modules
    print("\n🔍 Checking Evaluation Modules...")
    checks_total += 1
    try:
        from evals.kg_coverage import evaluate_kg_documentation_coverage  # noqa
        from evals.metrics import evaluate_api_document  # noqa
        from evals.run_evals import main as eval_main  # noqa
        checks_passed += check("Evaluation modules importable", True)
    except ImportError as e:
        check("Evaluation modules importable", False, f"Error: {e}")

    # 3. Scripts
    print("\n🔍 Checking Scripts...")
    checks_total += 1
    export_script = PROJECT_ROOT / "scripts" / "export_eval_context.py"
    checks_passed += check(
        "export_eval_context.py exists",
        export_script.exists(),
        str(export_script)
    )

    # 4. Environment variables
    print("\n🔍 Checking Environment Variables...")
    env_vars = {
        "NEO4J_URI": os.getenv("NEO4J_URI"),
        "NEO4J_USERNAME": os.getenv("NEO4J_USERNAME"),
        "NEO4J_PASSWORD": os.getenv("NEO4J_PASSWORD"),
        "LLM_BACKEND": os.getenv("LLM_BACKEND"),
    }

    for var, value in env_vars.items():
        checks_total += 1
        if value:
            checks_passed += check(f"{var} set", True, f"'{value[:20]}...' (truncated)")
        else:
            check(f"{var} set", False, "Not found in environment")

    # 5. Neo4j connectivity (optional check)
    print("\n🔍 Checking Neo4j Connection...")
    checks_total += 1
    try:
        from neo4j import GraphDatabase
        neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        neo4j_user = os.getenv("NEO4J_USERNAME", "neo4j")
        neo4j_pass = os.getenv("NEO4J_PASSWORD", "")
        
        if neo4j_pass:
            driver = GraphDatabase.driver(neo4j_uri, auth=(neo4j_user, neo4j_pass))
            driver.verify_connectivity()
            driver.close()
            checks_passed += check("Neo4j connection", True, neo4j_uri)
        else:
            warn("Neo4j connection", "Password not set, skipping connection test")
            checks_total -= 1  # Don't count this check
    except Exception as e:
        check("Neo4j connection", False, f"{type(e).__name__}: {e}")

    # 6. RabbitMQ (optional for evaluation mode)
    print("\n🔍 Checking RabbitMQ (Optional for Eval Mode)...")
    rabbitmq_host = os.getenv("RABBITMQ_HOST")
    if rabbitmq_host:
        warn("RabbitMQ configured", "Not required for offline evaluation mode")
    else:
        warn("RabbitMQ not configured", "Required for production mode, optional for eval mode")

    # 7. Artifact directories
    print("\n🔍 Checking Artifact Directories...")
    artifacts_root = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator"
    checks_total += 1
    checks_passed += check(
        "Artifact root exists",
        artifacts_root.exists(),
        str(artifacts_root)
    )

    if artifacts_root.exists():
        repo_folders = [d for d in artifacts_root.iterdir() if d.is_dir() and not d.name.startswith('.')]
        if repo_folders:
            print(f"  Found {len(repo_folders)} repository folder(s):")
            for folder in repo_folders[:5]:  # Show first 5
                has_readme = (folder / "README.md").exists()
                has_api = (folder / "api_documentation.yaml").exists() or (folder / "api_documentation.json").exists()
                has_kg = (folder / "kg_entities.json").exists()
                status = []
                if has_readme:
                    status.append("README")
                if has_api:
                    status.append("API")
                if has_kg:
                    status.append("KG")
                status_str = ", ".join(status) if status else "empty"
                print(f"    - {folder.name} ({status_str})")
            if len(repo_folders) > 5:
                print(f"    ... and {len(repo_folders) - 5} more")
        else:
            warn("No repository folders found", f"Create folders under {artifacts_root}")

    # 8. Test suite
    print("\n🔍 Checking Test Suite...")
    checks_total += 1
    kg_coverage_test = PROJECT_ROOT / "tests" / "test_kg_coverage.py"
    checks_passed += check(
        "KG coverage tests exist",
        kg_coverage_test.exists(),
        str(kg_coverage_test)
    )

    # Summary
    print("\n" + "=" * 70)
    print("Summary")
    print("=" * 70)
    print(f"Checks passed: {checks_passed}/{checks_total}")
    
    if checks_passed == checks_total:
        print(f"\n{GREEN}✓ All checks passed! You're ready to run evaluations.{RESET}")
        print("\nNext steps:")
        print("  1. Export KG ground truth:")
        print("     python scripts/export_eval_context.py --repo-name <repo_id> \\")
        print("       --artifact-dir tests/artifacts/orchestrator/<repo_folder>")
        print("\n  2. Run evaluation:")
        print("     python -m evals.run_evals --repo-filter <repo_name>")
        return 0
    elif checks_passed >= checks_total - 2:
        print(f"\n{YELLOW}⚠ Most checks passed. Review warnings above.{RESET}")
        print("\nYou can likely proceed with evaluation mode.")
        print("For production mode, ensure all checks pass.")
        return 0
    else:
        print(f"\n{RED}✗ Multiple checks failed. Please review and fix issues.{RESET}")
        print("\nRefer to docs/evaluation/EVALUATION_WORKFLOW_GUIDE.md for setup instructions.")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
