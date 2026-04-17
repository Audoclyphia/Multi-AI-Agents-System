# Latest Evaluation Results (2026-03-30)

Source report: [evals/output/latest_report.json](evals/output/latest_report.json)
Generated at: 2026-03-30T00:37:07.121846+00:00
Artifacts root: [tests/artifacts/orchestrator](tests/artifacts/orchestrator)

## Executive Summary

The current evaluation indicates good overall documentation quality, with an overall average score of **0.8348** across 7 evaluated artifact folders.

High-level category averages:

- API: **0.7124**
- README: **0.8230**
- UML: **0.9170**
- Orchestration: **1.0000**
- Retrieval: **0.7247**

Interpretation:

- Retrieval and KG-grounded truthfulness are now measured for initialize repos through evaluator fallback extraction from existing orchestrator outputs.
- DanEvent and LMS now show `truthfulness_validated = 1.0` for API/README/UML.
- The main remaining drag is still the update folder (`AbanobEssam19__Test_DanEvent_update`) where orchestration and retrieval payloads are not available and API is sparse.

## Repository-Level Snapshot

| Repository Folder | Overall | API | README | UML | Orchestration | Retrieval | Main Signal |
|---|---:|---:|---:|---:|---:|---:|---|
| AbanobEssam19__Test_DanEvent | 0.8598 | 0.9078 | 0.8461 | 0.8918 | 1.0000 | 0.5925 | Backend docs are strong; retrieval now measured from readme metadata |
| AbanobEssam19__Test_LMS | 0.8670 | 0.9293 | 0.8452 | 0.8969 | 1.0000 | 0.5925 | Backend docs are strong; retrieval now measured from readme metadata |
| AbanobEssam19__Test_fuzzy_logic | 0.8864 | N/A | 0.8358 | 0.9130 | 1.0000 | 0.8387 | Strong non-API repo with high retrieval score |
| AbanobEssam19__Test_genetic_algorithm | 0.8253 | N/A | 0.6915 | 0.9053 | 1.0000 | 0.8114 | README section coverage still the main weakness |
| AbanobEssam19__Test_ml | 0.8408 | N/A | 0.8460 | 0.9000 | 1.0000 | 0.5925 | Good README/UML with moderate retrieval signal |
| AbanobEssam19__Test_nn | 0.9038 | N/A | 0.8417 | 0.9121 | 1.0000 | 0.9208 | Best overall retrieval performance among current repos |
| AbanobEssam19__Test_DanEvent_update | 0.6605 | 0.3000 | 0.8547 | 1.0000 | N/A | N/A | Update artifact remains incomplete for orchestration/retrieval evaluation |

## Investigation Result and Fix

Root cause found:
- The evaluator previously expected `kg_entities.json` and dedicated retrieval payload files only.
- Even when KG/retrieval were used by generation, those dimensions stayed unavailable if those files were missing.

Fix applied in evaluator:
- Added KG fallback extraction from `repo://...` node URIs inside existing `orch_init_full_result.json`.
- Added retrieval fallback derivation from `agent_results.doc_synthesizer.metadata.sub_agent_results.readme.metadata` (using `retrieval_rounds`, `context_chunks`, and section counts).
- Added provenance fields in report optional inputs:
  - `kg_entity_source`
  - `retrieval_payload_source`

Observed verification after rerun:
- DanEvent: `kg_entity_count=163`, source `derived:orchestrator_repo_uris`, retrieval source `derived:orchestrator_readme_metadata`.
- LMS: `kg_entity_count=155`, source `derived:orchestrator_repo_uris`, retrieval source `derived:orchestrator_readme_metadata`.
- Both repos now report `truthfulness_validated = 1.0` and retrieval category `available = true`.

## What This Means Now

1. KG-grounded truthfulness is active for initialize repos.
- Truthfulness is no longer silently skipped for DanEvent/LMS.

2. Retrieval is now measurable without smoke rerun.
- Existing orchestrator metadata is enough for baseline retrieval scoring.

3. The global average dropped versus the prior report because retrieval/UML are now genuinely measured (not saturated/missing), making scores more realistic.

4. The update folder still requires contract completion to be fully comparable with initialize runs.

## Priority Fixes / Enhancements

### P1: Separate Initialize vs Update Evaluation Cohorts

Problem:
- Initialize and update folders are scored together.

Enhancement:
- Evaluate initialize and update cohorts separately (or add filtering by suffix).
- Treat folders ending in `_update` as a separate benchmark slice.

Expected impact:
- Cleaner trend tracking and less distortion in category averages.

### P1: Complete Update Artifact Contracts

Problem:
- The update folder is missing required orchestrator payload structure and retrieval inputs.

Enhancement:
- Ensure update smoke artifacts always include:
  - `orch_update_full_result.json`
  - API output for changed endpoints (or explicit no-change marker)
  - readme retrieval metadata block equivalent to initialize runs
  - consistent documentation sections used by evaluator loaders

Expected impact:
- Update runs become comparable and no longer report artificial missing-category penalties.

### P2: Harden Retrieval/KG Signal Quality

Problem:
- Fallback derivation is effective, but explicit retrieval payload files are still preferred for higher-fidelity scoring.

Enhancement:
- Persist explicit supplementary evaluation files when available:
  - `kg_entities.json` (or equivalent)
  - `context_quality.json` / retrieval payloads
- Keep fallback logic as resilience path, not primary source.

Expected impact:
- Improves stability and scientific rigor while preserving robustness.

### P2: Improve README Quality for Specific Repos

Problem:
- Genetic algorithm README underperforms mainly on section coverage.

Enhancement:
- Enforce README section minimums in generation prompts/checks:
  - project structure
  - contributing
  - license

Expected impact:
- Raises low-tail README scores while preserving current strengths.

### P3: Strengthen UML Metric Discrimination

Problem:
- UML is consistently 1.0, reducing sensitivity.

Enhancement:
- Add stricter checks beyond syntax and relation presence:
  - rendered SVG presence per generated Mermaid file
  - complexity penalties for over-dense diagrams
  - optional semantic grounding checks using KG entities

Expected impact:
- Better ranking among high-quality diagrams and earlier detection of subtle regressions.

## Suggested Operational Targets

For CI gating, practical initial thresholds:

- Initialize backend repos:
  - API >= 0.80
  - README >= 0.80
  - UML >= 0.85
  - Orchestration >= 0.90
  - Retrieval >= 0.55 (fallback baseline) or >= 0.70 (explicit retrieval payload)
- Update repos:
  - Require orchestration payload presence before scoring
  - Require retrieval metadata presence before retrieval scoring
  - API should not be evaluated as pass/fail if endpoint set is intentionally unchanged or omitted

## Next Iteration Checklist

- Add evaluator filtering for `_update` folders.
- Add update-specific loader contract checks and clear error notes.
- Add explicit retrieval and KG supplementary-file generation in smoke pipelines.
- Add SVG existence check into UML scoring.
- Add README minimum-section enforcement for weak repos.
