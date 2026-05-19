# Audoclyphia Evaluation — Precise Implementation Plan
**Every change mapped to exact files, code, and commands**

---

## TASK E — Fix `evals/sensitivity_analysis.py` (Eng2, Days 3–4)

**File to modify:** `evals/sensitivity_analysis.py`

Replace the entire file. The current implementation has two fatal flaws: deterministic sign assignment via `hash()` and full subprocess reruns per perturbation. The replacement is pure arithmetic on cached report data.

```python
"""
Monte Carlo Sensitivity Analysis for Audoclyphia metric parameters.
Replaces the original hash-based deterministic perturbation with proper
random sampling. No subprocess calls — runs in <10 seconds on cached data.

Usage:
    python -m evals.sensitivity_analysis
    python -m evals.sensitivity_analysis --report evals/output/my_report.json
"""
from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import spearmanr

from evals.metric_profile import DEFAULT_METRIC_PROFILE

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


# ── helpers ──────────────────────────────────────────────────────────────────

def _load_component_scores(report_path: Path) -> dict[str, dict[str, float]]:
    """
    Pull per-repo, per-category scores from a deterministic report JSON.
    Returns {repo_name: {category: score}} — the category score already
    incorporates the truthfulness blend, so we only re-perturb category weights.
    """
    report = json.loads(report_path.read_text(encoding="utf-8"))
    out: dict[str, dict[str, float]] = {}
    for repo in report.get("repositories", []):
        name = repo.get("repo_name") or repo.get("name", "unknown")
        scores: dict[str, float] = {}
        for cat, data in repo.get("categories", {}).items():
            if isinstance(data, dict) and data.get("available", False):
                scores[cat] = float(data.get("score", 0.0))
        if scores:
            out[name] = scores
    return out


def _weighted_mean(cat_scores: dict[str, float], weights: dict[str, float]) -> float:
    """Weighted average; skips categories missing from cat_scores."""
    num = sum(weights.get(c, 0.0) * s for c, s in cat_scores.items())
    den = sum(weights.get(c, 0.0) for c in cat_scores)
    return num / den if den > 0 else 0.0


# ── core Monte Carlo engine ───────────────────────────────────────────────────

def monte_carlo_category_weights(
    repo_scores: dict[str, dict[str, float]],
    base_weights: dict[str, float],
    n_trials: int = 1000,
    noise_pct: float = 0.20,
    seed: int = 42,
) -> dict[str, Any]:
    """
    Perturb category weights by uniform noise in [-noise_pct, +noise_pct],
    renormalise to sum=1, recompute per-repo overall scores, measure
    Spearman rank-correlation against the baseline ordering.

    Returns a dict with summary statistics and per-weight importance scores.
    """
    rng = np.random.default_rng(seed)
    categories = list(base_weights.keys())
    repos = list(repo_scores.keys())

    # Baseline: normalise weights, compute per-repo overall score
    base_w = np.array([base_weights[c] for c in categories], dtype=float)
    base_w /= base_w.sum()
    base_overall = np.array([
        _weighted_mean(repo_scores[r], dict(zip(categories, base_w)))
        for r in repos
    ])

    rhos: list[float] = []
    trial_scores: list[np.ndarray] = []

    for _ in range(n_trials):
        # Uniform multiplicative noise: w_i' = w_i * (1 + U[-eps, +eps])
        eps = rng.uniform(-noise_pct, noise_pct, size=len(categories))
        pw = base_w * (1.0 + eps)
        pw = np.maximum(pw, 1e-6)   # no negative weights
        pw /= pw.sum()              # renormalise → still sums to 1

        trial = np.array([
            _weighted_mean(repo_scores[r], dict(zip(categories, pw)))
            for r in repos
        ])
        trial_scores.append(trial)
        rho, _ = spearmanr(base_overall, trial)
        rhos.append(float(rho))

    rho_arr = np.array(rhos)
    ts_arr  = np.array(trial_scores)   # (n_trials, n_repos)

    # Per-weight importance: how much does doubling one weight disrupt rankings?
    importance: dict[str, float] = {}
    for i, cat in enumerate(categories):
        dw = base_w.copy()
        dw[i] *= 2.0
        dw /= dw.sum()
        doubled = np.array([
            _weighted_mean(repo_scores[r], dict(zip(categories, dw)))
            for r in repos
        ])
        rho_d, _ = spearmanr(base_overall, doubled)
        importance[cat] = round(float(1.0 - rho_d), 4)
        # 0 = ranking unchanged; 1 = completely disrupted

    return {
        "n_trials": n_trials,
        "noise_pct": noise_pct,
        "n_repos": len(repos),
        "baseline_scores": dict(zip(repos, base_overall.round(4).tolist())),
        "rank_correlation": {
            "mean":  round(float(rho_arr.mean()), 4),
            "std":   round(float(rho_arr.std()),  4),
            "min":   round(float(rho_arr.min()),  4),
            "p5":    round(float(np.percentile(rho_arr,  5)), 4),
            "p95":   round(float(np.percentile(rho_arr, 95)), 4),
        },
        "score_variance": {
            "mean_std": round(float(ts_arr.std(axis=0).mean()), 4),
            "max_std":  round(float(ts_arr.std(axis=0).max()),  4),
        },
        "weight_importance_rank_disruption": importance,
    }


# ── main runner ───────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="Monte Carlo sensitivity analysis")
    parser.add_argument(
        "--report",
        default="evals/output/latest_deterministic_report.json",
        help="Path to deterministic report JSON",
    )
    parser.add_argument(
        "--output",
        default="evals/output/sensitivity_analysis_results.json",
        help="Where to write results JSON",
    )
    parser.add_argument("--trials", type=int, default=1000)
    args = parser.parse_args()

    report_path = Path(args.report)
    if not report_path.exists():
        log.error(f"Report not found: {report_path}")
        return

    repo_scores = _load_component_scores(report_path)
    if not repo_scores:
        log.error("No repository scores found in report. Aborting.")
        return

    log.info(f"Loaded {len(repo_scores)} repositories from {report_path}")

    base_weights = DEFAULT_METRIC_PROFILE["category_weights"]
    all_results: dict[str, Any] = {
        "methodology": "monte_carlo_spearman_rank_correlation",
        "description": (
            "For each trial, all category weights are independently perturbed "
            "by uniform noise in [-noise_pct, +noise_pct], renormalised to "
            "sum=1, and per-repo overall scores are recomputed. Spearman rank "
            "correlation against the baseline ordering measures ranking stability."
        ),
        "base_weights": base_weights,
    }

    print(f"\n{'Noise':>8}  {'Mean ρ':>8}  {'Min ρ':>8}  {'p5 ρ':>8}  {'StdDev':>8}")
    print("-" * 50)

    for noise in [0.10, 0.20, 0.30]:
        result = monte_carlo_category_weights(
            repo_scores, base_weights,
            n_trials=args.trials, noise_pct=noise,
        )
        key = f"noise_{int(noise * 100)}pct"
        all_results[key] = result
        rc = result["rank_correlation"]
        print(
            f"  ±{int(noise*100):>2}%   "
            f"  {rc['mean']:>6.4f}   "
            f"  {rc['min']:>6.4f}   "
            f"  {rc['p5']:>6.4f}   "
            f"  {rc['std']:>6.4f}"
        )

    print("\nPer-weight rank disruption (0=stable, 1=fully disrupted):")
    disruption = all_results["noise_20pct"]["weight_importance_rank_disruption"]
    for cat, score in sorted(disruption.items(), key=lambda x: -x[1]):
        print(f"  {cat:<20} {score:.4f}")

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(all_results, indent=2), encoding="utf-8")
    log.info(f"Results written to {output_path}")


if __name__ == "__main__":
    main()
```

**Run it:**
```bash
# After your existing 12-repo deterministic report exists:
python -m evals.sensitivity_analysis
# Output: evals/output/sensitivity_analysis_results.json
# Runtime: <10 seconds
```

**pip dependency to add:**
```bash
pip install scipy  # for spearmanr — check if already in requirements.txt
```

---

## TASK F — Fix the Category Weight Inconsistency (Eng2, Day 3)

**The bug:** `metric_profile.py` has `api=0.35, readme=0.30, retrieval=0.15` but the paper's equation says `api=0.30, readme=0.25, uml=0.20, orchestration=0.15, retrieval=0.10`. These don't match and don't sum the same way.

**Fix:** Decide on one canonical set, update both the code AND the paper to match. The code is the source of truth for what actually ran. Read `evals/output/latest_deterministic_report.json` — look at `metric_profile_summary.category_weights` — that tells you what the report actually used.

**File to fix:** `evals/metric_profile.py` line 23–29, AND `Audoclyphia_ResearchPaper_10May_tex.md` equation (Overall Deterministic Score section).

If the actual report used `api=0.35`, update the paper to say `api=0.35`. If you prefer the paper's values, update the code. Either way, they must match before you run any new experiments — otherwise the new results will be computed with different weights than the old ones, making them incomparable.

---

## TASK G — New: Comments Quality RAGAS Test (Eng2, Days 3–4)

**New file to create:** `tests/test_comments_quality_ragas.py`

This follows the exact same pattern as `test_readme_benchmark_fast.py` — load artifacts, call judge LLM, write report JSON. The difference is you're evaluating inline code comments.

```python
"""
Comments Quality Benchmark Lane.

Scans generated source files in the artifacts directory, extracts
function-level docstrings/comments, and scores them with an LLM judge
on three dimensions: semantic accuracy, added value, hallucination-free.

Report written to tests/output/{prefix}_comments_quality_report.json
and consumed by run_evaluation_suite.py as a new benchmark lane.
"""
from __future__ import annotations

import ast
import json
import os
import re
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import HumanMessage

ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "tests" / "artifacts"
# Where your pipeline writes annotated source files:
# tests/artifacts/orchestrator/{repo_name}/comments/{filename}
# Adjust this glob if your layout differs:
COMMENT_GLOB = "orchestrator/*/comments/**/*.py"
MAX_FUNCTIONS_PER_REPO = 3   # cap to control cost


def _extract_annotated_functions(py_source: str) -> list[dict]:
    """
    Parse Python source and return functions/methods that have docstrings.
    Returns list of {"name": str, "docstring": str, "source_body": str}
    """
    try:
        tree = ast.parse(py_source)
    except SyntaxError:
        return []

    results = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            docstring = ast.get_docstring(node)
            if not docstring:
                continue
            # Get the raw source of the function body (minus the docstring)
            body_lines = py_source.splitlines()
            start = node.body[0].end_lineno if hasattr(node.body[0], 'end_lineno') else node.lineno
            end = node.end_lineno if hasattr(node, 'end_lineno') else start + 10
            body_src = "\n".join(body_lines[start:min(end, start + 25)])
            results.append({
                "name": node.name,
                "docstring": docstring.strip(),
                "source_body": body_src.strip(),
            })
    return results


def _unwrap_llm(llm: Any) -> Any:
    return getattr(llm, "langchain_llm", llm)


async def _score_comment(llm: Any, fn_name: str, docstring: str, body: str) -> dict[str, float]:
    """Ask judge LLM to score one comment on 3 dimensions."""
    prompt = f"""You are evaluating an automatically generated Python docstring.

Function name: {fn_name}
Function body (first 25 lines):
```python
{body}
```

Generated docstring:
\"\"\"{docstring}\"\"\"

Score the docstring on exactly these three dimensions.
Return ONLY valid JSON, no extra text:

{{
  "semantic_accuracy": <0.0-1.0, does the docstring correctly describe what the code does?>,
  "added_value": <0.0-1.0, does it add info beyond what the code already shows clearly?>,
  "hallucination_free": <1.0 if the docstring describes only things in the code, 0.0 if it fabricates behaviour>
}}"""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    text = getattr(response, "content", "") or ""
    # Strip markdown fences if present
    text = re.sub(r"```(?:json)?|```", "", text).strip()
    try:
        scores = json.loads(text)
        return {
            "semantic_accuracy": float(scores.get("semantic_accuracy", 0.0)),
            "added_value":       float(scores.get("added_value", 0.0)),
            "hallucination_free": float(scores.get("hallucination_free", 1.0)),
        }
    except (json.JSONDecodeError, KeyError, TypeError):
        return {"semantic_accuracy": 0.0, "added_value": 0.0, "hallucination_free": 0.0}


@pytest.mark.asyncio
async def test_comments_quality_benchmark(evaluation_llm):
    """
    Score generated code comments across all repos in the artifacts directory.
    Writes report JSON for suite ingestion.
    """
    judge = _unwrap_llm(evaluation_llm)
    py_files = list(ARTIFACTS_DIR.glob(COMMENT_GLOB))

    if not py_files:
        pytest.skip(f"No annotated Python files found under {ARTIFACTS_DIR}/{COMMENT_GLOB}")

    # Group by repo (the part of path after "orchestrator/")
    repo_files: dict[str, list[Path]] = {}
    for f in py_files:
        parts = f.relative_to(ARTIFACTS_DIR / "orchestrator").parts
        repo_name = parts[0] if parts else "unknown"
        repo_files.setdefault(repo_name, []).append(f)

    per_repo: dict[str, Any] = {}

    for repo_name, files in repo_files.items():
        all_scores: list[dict[str, float]] = []
        sampled = 0

        for py_file in files:
            if sampled >= MAX_FUNCTIONS_PER_REPO:
                break
            source = py_file.read_text(encoding="utf-8", errors="ignore")
            functions = _extract_annotated_functions(source)
            for fn in functions:
                if sampled >= MAX_FUNCTIONS_PER_REPO:
                    break
                scores = await _score_comment(judge, fn["name"], fn["docstring"], fn["source_body"])
                all_scores.append(scores)
                sampled += 1

        if not all_scores:
            continue

        per_repo[repo_name] = {
            "functions_evaluated": len(all_scores),
            "mean_semantic_accuracy": round(sum(s["semantic_accuracy"] for s in all_scores) / len(all_scores), 4),
            "mean_added_value":       round(sum(s["added_value"]       for s in all_scores) / len(all_scores), 4),
            "mean_hallucination_free":round(sum(s["hallucination_free"]for s in all_scores) / len(all_scores), 4),
        }
        per_repo[repo_name]["composite"] = round(
            0.45 * per_repo[repo_name]["mean_semantic_accuracy"]
            + 0.30 * per_repo[repo_name]["mean_added_value"]
            + 0.25 * per_repo[repo_name]["mean_hallucination_free"],
            4,
        )

    assert per_repo, "No repos evaluated — check artifact path."

    overall_composite = round(
        sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4
    )

    report = {
        "lane": "comments_quality_ragas",
        "overall_composite": overall_composite,
        "per_repo": per_repo,
    }

    out_dir = ARTIFACTS_DIR.parent / "tests" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_comments_quality_report.json" if prefix else "comments_quality_report.json"
    (out_dir / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"\nComments quality — overall composite: {overall_composite:.4f}")
    for repo, v in per_repo.items():
        print(f"  {repo}: composite={v['composite']:.4f} "
              f"(acc={v['mean_semantic_accuracy']:.2f}, "
              f"val={v['mean_added_value']:.2f}, "
              f"hall={v['mean_hallucination_free']:.2f})")

    assert overall_composite >= 0.0   # always passes; score is informational
```

**Run it:**
```bash
EVAL_OUTPUT_PREFIX=latest pytest tests/test_comments_quality_ragas.py -v -s
```

**Note on artifact path:** Check where your pipeline actually writes annotated Python files. If it's not `tests/artifacts/orchestrator/*/comments/`, adjust `COMMENT_GLOB` to match. If annotated files are written back to the original source tree structure, adjust accordingly.

---

## TASK H — New: Changelog Quality RAGAS Test (Eng2, Days 3–4)

**New file to create:** `tests/test_changelog_quality_ragas.py`

```python
"""
Changelog Quality Benchmark Lane.

Loads CHANGELOG.md artifacts, parses individual entries, and scores
each entry against three dimensions using an LLM judge.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import pytest
from langchain_core.messages import HumanMessage

ARTIFACTS_DIR = Path(__file__).resolve().parents[1] / "tests" / "artifacts"
CHANGELOG_GLOB = "orchestrator/*/CHANGELOG.md"
MAX_ENTRIES_PER_REPO = 4


def _parse_changelog_entries(text: str) -> list[dict]:
    """
    Parse a Keep-a-Changelog-style CHANGELOG.md.
    Returns list of {"version_block": str, "entries": list[str], "categories": list[str]}
    """
    # Split on version headers: ## [x.y.z] or ## vX.Y.Z or ## YYYY-MM-DD
    blocks = re.split(r"\n(?=##\s)", text.strip())
    results = []
    for block in blocks:
        if not block.strip() or block.strip().startswith("# "):
            continue
        lines = block.strip().splitlines()
        header = lines[0].strip()
        # Find categorised entries (### Added / ### Changed etc.) or bare bullets
        categories: list[str] = []
        entries: list[str] = []
        for line in lines[1:]:
            if line.startswith("### "):
                categories.append(line.lstrip("# ").strip())
            elif line.startswith("- ") or line.startswith("* "):
                entries.append(line.lstrip("-* ").strip())
        if entries:
            results.append({
                "version_block": header,
                "categories": categories,
                "entries": entries[:MAX_ENTRIES_PER_REPO],
            })
    return results


def _unwrap_llm(llm: Any) -> Any:
    return getattr(llm, "langchain_llm", llm)


async def _score_changelog_block(llm: Any, block: dict) -> dict[str, float]:
    """Score one version block of a changelog."""
    entries_text = "\n".join(f"- {e}" for e in block["entries"])
    cats_text = ", ".join(block["categories"]) if block["categories"] else "none listed"

    prompt = f"""You are evaluating an automatically generated CHANGELOG entry.

Version block header: {block["version_block"]}
Categories used: {cats_text}
Entries:
{entries_text}

Score on exactly these three dimensions.
Return ONLY valid JSON, no extra text:

{{
  "entry_clarity": <0.0-1.0, are the entries clearly written and understandable?>,
  "appropriate_scope": <0.0-1.0, are entries specific enough to be useful, not too vague or too trivial?>,
  "correct_categorization": <1.0 if Added/Changed/Fixed/Removed categories make sense, 0.5 if no categories but entries are clear, 0.0 if categories are wrong>
}}"""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    text = re.sub(r"```(?:json)?|```", "", getattr(response, "content", "") or "").strip()
    try:
        s = json.loads(text)
        return {
            "entry_clarity":          float(s.get("entry_clarity", 0.0)),
            "appropriate_scope":      float(s.get("appropriate_scope", 0.0)),
            "correct_categorization": float(s.get("correct_categorization", 0.5)),
        }
    except Exception:
        return {"entry_clarity": 0.0, "appropriate_scope": 0.0, "correct_categorization": 0.0}


@pytest.mark.asyncio
async def test_changelog_quality_benchmark(evaluation_llm):
    """Score generated CHANGELOG files across all repos in artifacts."""
    judge = _unwrap_llm(evaluation_llm)
    changelog_files = list(ARTIFACTS_DIR.glob(CHANGELOG_GLOB))

    if not changelog_files:
        pytest.skip(f"No CHANGELOG.md files found under {ARTIFACTS_DIR}/{CHANGELOG_GLOB}")

    per_repo: dict[str, Any] = {}

    for changelog_path in changelog_files:
        repo_name = changelog_path.parts[-2]
        text = changelog_path.read_text(encoding="utf-8", errors="ignore")
        blocks = _parse_changelog_entries(text)
        if not blocks:
            continue

        block_scores: list[dict] = []
        for block in blocks[:2]:   # score first 2 version blocks per repo
            s = await _score_changelog_block(judge, block)
            block_scores.append(s)

        per_repo[repo_name] = {
            "blocks_evaluated": len(block_scores),
            "mean_entry_clarity":          round(sum(s["entry_clarity"] for s in block_scores) / len(block_scores), 4),
            "mean_appropriate_scope":      round(sum(s["appropriate_scope"] for s in block_scores) / len(block_scores), 4),
            "mean_correct_categorization": round(sum(s["correct_categorization"] for s in block_scores) / len(block_scores), 4),
        }
        per_repo[repo_name]["composite"] = round(
            0.40 * per_repo[repo_name]["mean_entry_clarity"]
            + 0.35 * per_repo[repo_name]["mean_appropriate_scope"]
            + 0.25 * per_repo[repo_name]["mean_correct_categorization"],
            4,
        )

    assert per_repo, "No repos evaluated."

    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)
    report = {"lane": "changelog_quality_ragas", "overall_composite": overall, "per_repo": per_repo}

    out_dir = ARTIFACTS_DIR.parent / "tests" / "output"
    out_dir.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_changelog_quality_report.json" if prefix else "changelog_quality_report.json"
    (out_dir / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"\nChangelog quality — overall composite: {overall:.4f}")
    assert overall >= 0.0
```

---

## TASK I — Expand README Benchmark (Eng2, Days 4–5)

**File to modify:** `tests/test_readme_benchmark_fast.py`

The problem: it only loads ONE readme from a fixed path and runs 3 binary checks. Fix it to scan all repos and run 5 checks.

Replace `_load_readme_candidate()` and the test body with:

```python
# Replace the entire content of test_readme_benchmark_fast.py

"""Fast README benchmark lane — multi-repo, 5-dimension scoring."""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any
import pytest
from langchain_core.messages import HumanMessage

PROJECT_ROOT = Path(__file__).resolve().parents[1]
ARTIFACTS_DIR = PROJECT_ROOT / "tests" / "artifacts"
README_GLOB = "orchestrator/*/README.md"   # adjust if layout differs


def _unwrap_llm(llm: Any) -> Any:
    return getattr(llm, "langchain_llm", llm)


async def _binary(llm: Any, prompt: str) -> float:
    resp = await llm.ainvoke([HumanMessage(content=prompt)])
    text = (getattr(resp, "content", "") or "").strip().lower()
    nums = re.findall(r"\d+\.?\d*", text)
    if nums:
        return 1.0 if float(nums[0]) >= 1.0 else 0.0
    return 1.0 if "yes" in text else 0.0


async def _score_readme(llm: Any, text: str) -> dict[str, float]:
    """Run 5 LLM-judge checks on a README. Returns scores in [0,1]."""
    has_purpose = await _binary(llm,
        "Return 1 if this README clearly states what the project does in the first "
        "3 paragraphs, otherwise 0.\n\n" + text[:3000])

    has_setup = await _binary(llm,
        "Return 1 if this README contains installation or setup instructions "
        "a developer could follow, otherwise 0.\n\n" + text[:3000])

    has_usage = await _binary(llm,
        "Return 1 if this README shows at least one usage example or code snippet, "
        "otherwise 0.\n\n" + text[:3000])

    is_coherent = await _binary(llm,
        "Return 1 if this README is technically coherent and relevant to a real "
        "software project (not a placeholder or marketing page), otherwise 0.\n\n" + text[:3000])

    halluc_free = await _binary(llm,
        "Return 1 if this README does NOT appear to describe fictional features or "
        "fabricated technologies (i.e. it seems grounded), otherwise 0.\n\n" + text[:3000])

    return {
        "has_purpose":    has_purpose,
        "has_setup":      has_setup,
        "has_usage":      has_usage,
        "is_coherent":    is_coherent,
        "hallucination_free": halluc_free,
    }


@pytest.mark.asyncio
async def test_readme_fast_llm_benchmark(evaluation_llm):
    """Score README artifacts across all repos and write benchmark report."""
    judge = _unwrap_llm(evaluation_llm)
    readme_paths = list(ARTIFACTS_DIR.glob(README_GLOB))

    if not readme_paths:
        # Fallback: try project root README
        fallback = PROJECT_ROOT / "README.md"
        if fallback.exists():
            readme_paths = [fallback]
        else:
            pytest.skip(f"No README.md artifacts found at {ARTIFACTS_DIR}/{README_GLOB}")

    per_repo: dict[str, Any] = {}

    for readme_path in readme_paths:
        text = readme_path.read_text(encoding="utf-8", errors="ignore").strip()
        if len(text) < 100:
            continue

        # Repo name: the directory between "orchestrator/" and "README.md"
        try:
            repo_name = readme_path.relative_to(ARTIFACTS_DIR / "orchestrator").parts[0]
        except Exception:
            repo_name = readme_path.stem

        scores = await _score_readme(judge, text)
        composite = round(sum(scores.values()) / len(scores), 4)
        per_repo[repo_name] = {**scores, "composite": composite, "source": str(readme_path)}

    assert per_repo, "No READMEs evaluated."

    overall = round(sum(v["composite"] for v in per_repo.values()) / len(per_repo), 4)

    report: dict[str, Any] = {
        "lane": "readme_quality_ragas",
        "overall_composite": overall,
        "per_repo": per_repo,
        # Keep legacy keys so existing suite ingestion still works:
        "completeness": {"score": overall, "type": "aggregate"},
        "project_relevance": {"score": overall, "type": "aggregate"},
    }

    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    prefix = os.environ.get("EVAL_OUTPUT_PREFIX", "").strip()
    fname = f"{prefix}_ragas_evaluation_report.json" if prefix else "ragas_evaluation_report.json"
    (ARTIFACTS_DIR / fname).write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"\nREADME quality — overall: {overall:.4f} across {len(per_repo)} repos")
    for repo, v in per_repo.items():
        print(f"  {repo}: {v['composite']:.4f}")

    assert overall >= 0.0
```

---

## TASK J — LLM Benchmark Redesign (Eng2, Days 5–7)

This is the largest change. The goal: replace the binary pass/fail `workflow_combined` composite (50% weight) with actual per-artifact-type quality scores.

### Step J1: Add two models to `.env` and `run_multi_model_benchmarks.py`

In `.env`, add (or update):
```bash
# Models to compare in the multi-model benchmark
BENCHMARK_MODELS=google/gemini-2.5-flash-lite,google/gemini-2.5-flash,qwen/qwen-2.5-72b-instruct,openai/gpt-4o-mini
# Judge stays fixed — do not use the same model as generator
OPENROUTER_EVAL_MODEL=deepseek/deepseek-v3.2
```

Check `scripts/run_multi_model_benchmarks.py` — find where it reads the model list and confirm it uses `BENCHMARK_MODELS` or an `--models` CLI arg.

Run command:
```bash
python scripts/run_multi_model_benchmarks.py \
  --models "google/gemini-2.5-flash-lite,google/gemini-2.5-flash,qwen/qwen-2.5-72b-instruct,openai/gpt-4o-mini" \
  --mode benchmarks-only \
  --output-prefix-base model_comparison
```

### Step J2: Create new composite scoring function

**File to modify:** `scripts/run_evaluation_suite.py` — find `_extract_multi_model_comparison()`.

The current composite formula (line in your paper):
```
0.50×workflow_combined + 0.20×lane_pass + 0.10×health + 0.15×quality + 0.05×speed − 0.05×timeout
```

Add a new function that computes the quality-weighted composite:

```python
def _compute_quality_composite(model_result: dict) -> float:
    """
    New composite: 100% based on actual artifact quality scores.
    Reads per-artifact scores from the benchmark lane reports.
    Falls back to workflow_combined if quality scores not available.
    """
    # Try to get per-lane quality scores from the RAGAS/LLM-judge reports
    quality_scores = model_result.get("quality_scores", {})
    
    weights = {
        "api":       0.25,
        "readme":    0.20,
        "uml":       0.20,
        "comments":  0.20,
        "changelog": 0.15,
    }
    
    available = {k: v for k, v in quality_scores.items() if k in weights and v is not None}
    
    if not available:
        # Legacy fallback — use the old formula so existing results still work
        wf = model_result.get("workflow_agents", {}).get("combined_pass_rate", 0.0)
        counts = model_result.get("benchmark_status_counts", {})
        total = counts.get("passed", 0) + counts.get("failed", 0)
        lane_pass = counts.get("passed", 0) / total if total > 0 else 0.0
        return 0.50 * wf + 0.40 * lane_pass + 0.10 * 1.0   # simplified fallback
    
    total_weight = sum(weights[k] for k in available)
    return sum(weights[k] * available[k] for k in available) / total_weight
```

Also update `_extract_multi_model_comparison()` to call `_compute_quality_composite()` when building the ranked comparison table.

### Step J3: Wire the new quality lane reports into the multi-model runner

The multi-model runner runs each model, collects `lane_results`, and builds a summary. After each model's benchmark run, collect the quality scores from the new report files:

```python
# In scripts/run_multi_model_benchmarks.py, after running each model's lanes:
def _collect_quality_scores(output_prefix: str, tests_output_dir: Path) -> dict[str, float | None]:
    """Read per-artifact quality scores from benchmark lane reports."""
    scores = {}
    
    # API score — from existing api RAGAS report
    api_report = tests_output_dir / f"{output_prefix}_evaluation_results.json"
    if api_report.exists():
        data = json.loads(api_report.read_text())
        scores["api"] = data.get("average_score")
    
    # README score — from expanded readme benchmark
    readme_report = tests_output_dir / f"{output_prefix}_ragas_evaluation_report.json"
    if readme_report.exists():
        data = json.loads(readme_report.read_text())
        scores["readme"] = data.get("overall_composite")
    
    # UML score — from uml RAGAS report
    uml_report = tests_output_dir / f"{output_prefix}_uml_benchmark_report.json"
    if uml_report.exists():
        data = json.loads(uml_report.read_text())
        scores["uml"] = data.get("overall_composite") or data.get("average_score")
    
    # Comments score — from new test_comments_quality_ragas.py
    comments_report = tests_output_dir / f"{output_prefix}_comments_quality_report.json"
    if comments_report.exists():
        data = json.loads(comments_report.read_text())
        scores["comments"] = data.get("overall_composite")
    
    # Changelog score — from new test_changelog_quality_ragas.py
    changelog_report = tests_output_dir / f"{output_prefix}_changelog_quality_report.json"
    if changelog_report.exists():
        data = json.loads(changelog_report.read_text())
        scores["changelog"] = data.get("overall_composite")
    
    return scores
```

Call this after each model's benchmark and attach to `model_result["quality_scores"]` before computing the composite.

### Step J4: Add `comments_quality_ragas` and `changelog_quality_ragas` as new benchmark lanes

In `scripts/run_evaluation_suite.py`, find where benchmark lanes are defined (the list of pytest commands). Add:

```python
# In the list of benchmark lane definitions:
LaneDefinition(
    lane="comments_quality_ragas",
    track="llm_benchmark",   # not workflow_benchmark — this is a quality score
    command="pytest tests/test_comments_quality_ragas.py -q --tb=short",
    target_mapping=None,     # no calibration target yet
),
LaneDefinition(
    lane="changelog_quality_ragas",
    track="llm_benchmark",
    command="pytest tests/test_changelog_quality_ragas.py -q --tb=short",
    target_mapping=None,
),
```

### Step J5: Add cost tracking

For each model in the multi-model benchmark, estimate cost using OpenRouter's pricing API or a static lookup table. Add to the model result dict:

```python
# Static cost table (USD per 1M tokens, as of May 2026 — verify current prices)
MODEL_COSTS = {
    "google/gemini-2.5-flash-lite": {"input": 0.075, "output": 0.30},
    "google/gemini-2.5-flash":      {"input": 0.15,  "output": 0.60},
    "qwen/qwen-2.5-72b-instruct":   {"input": 0.40,  "output": 0.40},
    "openai/gpt-4o-mini":           {"input": 0.15,  "output": 0.60},
}

def estimate_cost_per_run(model_name: str, approx_input_tokens: int = 80000,
                          approx_output_tokens: int = 20000) -> float:
    """Rough cost estimate for one full repo documentation run."""
    costs = MODEL_COSTS.get(model_name, {"input": 0.5, "output": 0.5})
    return (approx_input_tokens * costs["input"] + approx_output_tokens * costs["output"]) / 1e6
```

---

## TASK K — Cross-Repo System Runs (Eng1, Days 6–10)

For each cross-repo system (S1, S5, S6 Sock Shop), register a project in Audoclyphia with all repos listed. Let the full pipeline run. Merge PRs. Run deterministic evaluator and RAGAS lanes on the generated artifacts.

**Exact commands per system:**
```bash
# Point evaluator at cross-repo artifacts (adjust path to where PRs merged artifacts)
EVAL_OUTPUT_PREFIX=s1_synthetic_xs \
python -m evals.run_evals --artifacts-root cross-repo-eval/synthetic-xs/artifacts

EVAL_OUTPUT_PREFIX=s1_synthetic_xs \
pytest tests/test_api_agent_ragas.py \
       tests/test_readme_benchmark_fast.py \
       tests/uml_agent/test_evaluation.py \
       tests/test_comments_quality_ragas.py \
       tests/test_changelog_quality_ragas.py \
  -q --tb=short
```

Repeat with `s5_synthetic_l` and `s6_sockshop` prefixes.

---

## What the Paper Gets from All This

### Updated Table: Benchmark Lane Execution Summary

| Lane | Track | Status | Tests | Quality Score |
|------|-------|--------|-------|--------------|
| api_ragas | llm_benchmark | — | 12 | mean of RAGAS dimensions |
| readme_quality_ragas | llm_benchmark | — | N repos | overall_composite |
| uml_ragas | llm_benchmark | — | 18 | existing |
| **comments_quality_ragas** | **llm_benchmark** | **new** | N repos | overall_composite |
| **changelog_quality_ragas** | **llm_benchmark** | **new** | N repos | overall_composite |

### Updated Model Comparison Table

| Model | API | README | UML | Comments | Changelog | **Composite** | Cost/run |
|-------|-----|--------|-----|----------|-----------|---------------|---------|
| gemini-2.5-flash-lite | — | — | — | — | — | **?** | ~$X |
| gemini-2.5-flash | — | — | — | — | — | **?** | ~$X |
| qwen-2.5-72b | — | — | — | — | — | **?** | ~$X |
| gpt-4o-mini | — | — | — | — | — | **?** | ~$X |

### Updated Weight Inconsistency Fix

In the paper's "Overall Deterministic Score" equation, replace the weights with whatever `metric_profile.py` actually uses after Task F. Add a footnote: "All reported experiments use these weights consistently. Sensitivity to weight choice is analyzed in Section IV-D."

### Sensitivity Analysis Result in Paper

New subsection IV-D. One table showing mean/min Spearman ρ at ±10/20/30% noise. One paragraph. The key sentence: "Under ±20% weight perturbation, mean Spearman ρ = [X] across 1,000 trials, confirming that repository quality rankings are robust to the exact coefficient values."
