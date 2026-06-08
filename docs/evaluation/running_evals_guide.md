# Audoclyphia Evaluation Suite: Multi-Version Strategy Guide

This guide explains how to properly configure, ingest, and execute the RAGAS-powered evaluation suite for any given repository/project. In modern development, static evaluations are rarely enough—projects evolve through initialization, breaking changes, and new features. 

The Audoclyphia evaluation framework uses environment variables and argument flags to naturally handle multi-version project comparisons.

---

## 🏗️ 1. Required Artifacts Architecture

To run the evals, the agents must be pointed to a single directory containing the outputs (API jsons, Markdown readmes, UML diagrams, etc.) you want evaluated for a specific scenario. 

When you run `python scripts/run_evaluation_suite.py --artifacts-dir <path>`, the suite expects the targeted directory to follow this structure:

```text
tests/artifacts/{scenario}/
├── api/                   # (Phase 5) API Endpoint evaluation
│   └── {repo_name}/ 
│       └── *.json 
├── changelog_composer/    # (Phase 4) Changelog evaluation
│   └── {repo_name}/ 
│       └── *_changelog.md 
├── commits/               # (Phase 4) Raw git diffs to ground changelog hallucination checks
│   └── {repo_name}_{commit_sha}.diff
├── orchestrator/          # (Phase 2) README & Docs evaluation 
│   └── {repo_name}/ 
│       └── *.md 
├── comments/              # (Phase 4) Comment Agents (Updated .py files)
│   └── {repo_name}/ 
│       └── *.py
└── uml_agent/             # (Phase 3) Semantic UML evaluation
    └── {repo_name}/ 
        └── *.mmd
```

> **Important**: The {repo_name} must exactly match the node namespace used inside the Neo4j KG if you are expecting factual verification to properly execute!

---

## 🚦 2. The Three Scenario Versions

When evaluating your target repos, you will likely create three separate artifact roots to run comparisons.

### Version 1: Init Workflow Results
* **Concept:** Evaluating the baseline performance of the documentation system when it encounters a repository for the first time.
* **Extraction:** Let the Audoclyphia system ingest a target repository and generate the artifacts.
* **Saving:** Save all outputs to `tests/artifacts/init/`.

### Version 2: Breaking Changes
* **Concept:** A major refactor occurred (e.g., you renamed a core class, changed function signatures). Did the agents accurately report this logic and modify the UML?
* **Extraction:** In your target repository, do the refactor and commit it. Run the agent update workflow.
* **Saving:** Save all outputs to `tests/artifacts/breaking_changes/`.

### Version 3: New Features
* **Concept:** Non-breaking iterative additions were merged. Does the changelog mention them gracefully? Are the API endpoints mapped?
* **Extraction:** Commit a new feature. Run the update workflow.
* **Saving:** Save all outputs to `tests/artifacts/new_features/`.

---

## ⚙️ 3. Capturing Required Inputs (SHAs & Diffs)

For the **Changelog Composer Evaluator** to work, it must ingest raw `.diff` files as physical `.diff` artifacts in the `/commits` subfolder to act as the Ground Truth for the RAGAS `Faithfulness` metric.

To reliably grab that payload from a target repository:

```bash
# Assuming you are inside your target repository:

# 1. Get the Diff between your last two commits:
git diff HEAD~1 HEAD > repoName_commitSha.diff

# 2. Or, get the Diff representing a specific feature branch against main:
git diff main...feature-branch > repoName_featureBranch.diff

# 3. Move the .diff file over to the evaluation artifacts branch:
mv repoName_commitSha.diff /path/to/Audoclyphia/tests/artifacts/{scenario}/commits/
```
*Note: The Changelog agent artifact should be named `{commit_sha}_changelog.md` so the evaluator links them correctly.*

---

## 🚀 4. Executing the Evaluation Suite

Once your directories are populated (e.g., `tests/artifacts/breaking_changes/`), you execute the benchmarking suite and export the scenario prefix. 

### Running Everything
```bash
python scripts/run_evaluation_suite.py \
    --artifacts-dir tests/artifacts/breaking_changes \
    --output-prefix breaking_changes \
    --pass-k 1 \
    --lane all
```

### Running Specific Lanes 
If you just want to run the semantic UML checker:
```bash
python scripts/run_evaluation_suite.py \
    --artifacts-dir tests/artifacts/init \
    --output-prefix init \
    --lane uml
```

### Understanding the Outputs
Once complete, check the **console summary** (CLEAR + RAGAS headline scores) and open `evals/output/`:

- `{prefix}_deterministic_report.json` — file-based scores + `clear_summary`
- `{prefix}_api_quality_report.json`, `{prefix}_docs_quality_report.json`, … — RAGAS lane composites
- `{prefix}_clear_metrics_report.json` — CLEAR lane composite
- `{prefix}_benchmark_report.json` / `{prefix}_comprehensive_evaluation.json` — merged run metadata

For production OSS runs with microservices, see **[production_runbook.md](production_runbook.md)**.

*(Using `--pass-k 3` will tell the evaluation judges to run 3 times and return averaged scores along with a variance dict to measure LLM strictness fluctuation.)*