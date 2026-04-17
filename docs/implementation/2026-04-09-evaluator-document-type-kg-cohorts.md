# Evaluator Update: Document-Type KG Grounding and Cohort Reporting (2026-04-09)

## Scope

This update improves artifact-level evaluation by making grounding signals more explicit, separating results by lifecycle stage, and supporting nested experiment folders.

## Why the update was needed

1. Artifact folders are organized both at root level and under experiment batches.
2. Knowledge-graph evidence files often store retrieval chunk records instead of a single flat entity list.
3. Applying one global entity inventory to every document type can hide category-specific grounding differences.
4. Some retrieval input files provide chunk traces but not direct hit-rate metrics.

## Implemented changes

### 1) Nested experiment folder discovery

Files:
- [evals/loaders.py](../../evals/loaders.py)

Evaluator discovery supports both:
- direct repository folders under `tests/artifacts/orchestrator`
- nested repository folders under `tests/artifacts/orchestrator/experiments/<batch_id>/<repo>`

### 2) Lifecycle and experiment metadata

Files:
- [evals/loaders.py](../../evals/loaders.py)
- [evals/run_evals.py](../../evals/run_evals.py)

Per-repository metadata includes:
- `lifecycle_stage`: initialize, update, or unknown
- `experiment_batch`: batch identifier when present

### 3) Document-type KG inventories

Files:
- [evals/loaders.py](../../evals/loaders.py)
- [evals/run_evals.py](../../evals/run_evals.py)

Behavior:
- If the KG evidence file provides explicit grouped entities (`entities_by_document_type`), evaluator uses them directly.
- Otherwise, evaluator infers document types (`readme`, `api`, `uml`) from retrieval chunk metadata (`source`, `query`, `relevant_sections`).
- Category scoring uses document-type-specific inventories first, then falls back to global KG entities.

### 4) Lifecycle cohort summaries

File:
- [evals/run_evals.py](../../evals/run_evals.py)

Global summary now includes cohort-level aggregates for initialize/update/unknown runs.

### 5) Retrieval metric estimation from chunk records

File:
- [evals/metrics.py](../../evals/metrics.py)

When retrieval metrics are not provided explicitly, evaluator estimates:
- file_hit_rate
- symbol_hit_rate
- span_hit_rate
- coverage_ratio
- precision_ratio

from `context_chunks` and covered sections.

## Methodology alignment

This implementation follows stage-aware and graph-aware evaluation principles from the referenced literature while keeping score formulas stable for comparability across runs.

## Validation summary

Primary validation targets:
1. nested repository discovery
2. lifecycle and batch metadata inference
3. document-type KG extraction
4. retrieval metric estimation from chunk records

Key tests:
- [tests/test_evals_loader_doc_scoping.py](../../tests/test_evals_loader_doc_scoping.py)
- [tests/test_evals_retrieval_context_derivation.py](../../tests/test_evals_retrieval_context_derivation.py)

## Reproducible commands

1. Run targeted evaluator tests:
- `pytest tests/test_evals_loader_doc_scoping.py tests/test_evals_retrieval_context_derivation.py -q`

2. Generate evaluation report for all orchestrator artifacts:
- `python -m evals.run_evals --artifacts-root tests/artifacts/orchestrator --output evals/output/latest_report.json`

3. Generate evaluation report for one experiment batch:
- `python -m evals.run_evals --artifacts-root tests/artifacts/orchestrator/experiments/7 --output evals/output/latest_report_batch7.json`
