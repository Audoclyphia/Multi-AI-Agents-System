"""
Evaluation Suite Runner.

Invokes the `evals/lanes/` pytest lanes.
"""
import argparse
import os
import sys
import subprocess
from pathlib import Path

def main():
    parser = argparse.ArgumentParser(description="Run RAGAS Evaluation Suite")
    parser.add_argument("--pass-k", type=int, default=1, help="Number of repetitions for variance tracking.")
    parser.add_argument("--lane", type=str, default="all", choices=["all", "docs", "api", "uml", "changelog", "comments"])
    parser.add_argument("--output-prefix", type=str, default="")
    parser.add_argument("--artifacts-dir", type=str, default="", help="Path to the directory containing artifacts for specific scenarios (e.g. init, breaking_changes).")
    args = parser.parse_args()

    os.environ["EVAL_JUDGE_RUNS"] = str(args.pass_k)
    if args.output_prefix:
        os.environ["EVAL_OUTPUT_PREFIX"] = args.output_prefix
    if args.artifacts_dir:
        os.environ["CROSS_REPO_EVAL_DIR"] = os.path.abspath(args.artifacts_dir)

    base_dir = Path(__file__).resolve().parents[1]
    
    lane_map = {
        "docs": "evals/lanes/test_readme_quality.py",
        "api": "evals/lanes/test_api_quality.py",
        "uml": "evals/lanes/test_uml_quality.py",
        "changelog": "evals/lanes/test_changelog_quality.py",
        "comments": "evals/lanes/test_comments_quality.py",
    }
    
    if args.lane == "all":
        pytest_args = ["pytest", "-v", "evals/lanes/"]
    else:
        pytest_args = ["pytest", "-v", lane_map[args.lane]]
        
    print(f"Running Evaluation Suite: {' '.join(pytest_args)} (Pass@K: {args.pass_k})")
    subprocess.run(pytest_args, cwd=str(base_dir))

if __name__ == "__main__":
    main()
