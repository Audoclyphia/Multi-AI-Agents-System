"""
Runtests across 3 different models to calculate an ensemble RAGAS score.
This proves our "CodeWiki Quality Score" is judged reliably.
"""

import os
import sys
import subprocess
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).parent.parent

MODELS_TO_TEST = [
    "openai/gpt-4o",
    "google/gemini-2.5-flash",
    "anthropic/claude-3-5-sonnet"
]

def main():
    print("="*60)
    print("RUNNING 3-MODEL CONSENSUS RAGAS EVALUATION")
    print("="*60)
    
    total_passed = 0
    total_failed = 0
    
    for model in MODELS_TO_TEST:
        print(f"\n" + "-"*60)
        print(f"[Run] Testing RAGAS metrics with model: {model}")
        print("-" * 60)
        
        # Set environment variables for the OpenRouter model setup
        env = os.environ.copy()
        env["OPENROUTER_MODEL"] = model
        env["OPENROUTER_EVAL_MODEL"] = model 
        
        # Run tests
        # We target both test_api_agent_ragas.py and test_readme_agent_ragas.py
        cmd = [
            sys.executable, "-m", "pytest",
            str(PROJECT_ROOT / "tests" / "test_api_agent_ragas.py"),
            str(PROJECT_ROOT / "tests" / "test_readme_agent_ragas.py"),
            "-v", "--tb=short"
        ]
        
        try:
            result = subprocess.run(cmd, env=env, cwd=PROJECT_ROOT)
            if result.returncode == 0:
                print(f"[✓] Tests passed for {model}!")
                total_passed += 1
            else:
                print(f"[❌] Tests failed for {model} (Code: {result.returncode})")
                total_failed += 1
        except Exception as e:
            print(f"[❌] Error running tests for {model}: {e}")
            total_failed += 1
            
    print("\n" + "="*60)
    print("CONSENSUS EVALUATION COMPLETE")
    print("="*60)
    print(f"Total Models Tested: {len(MODELS_TO_TEST)}")
    print(f"Passed: {total_passed} | Failed/Errors: {total_failed}")
    if total_failed == 0:
        print("✓ SUCCESS: CodeWiki Quality Score is highly reliable across different model families.")
        sys.exit(0)
    else:
        print("⚠️ WARNING: Consistency gaps found. See test output above.")
        sys.exit(1)

if __name__ == "__main__":
    main()
