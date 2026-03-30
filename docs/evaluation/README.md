# Evaluation Documentation

This folder documents the first implementation slice of the evaluation framework.

Goal:
- make evaluation logic explicit and reproducible
- connect every metric to both theory (papers/web resources) and real code paths in this project

Scope of this first slice:
- documentation quality criteria for API docs, README, UML diagrams, and orchestration metadata
- truthfulness signals using entity existence-ratio checks when KG inventory is available
- retrieval/context-quality scoring when retrieval artifacts are available
- explicit metric formulas and weightings
- rubric mapping from normalized scores to a 1-5 quality level
- runnable evaluator implementation in [evals](../../evals/README.md)

## Files in this folder

- [criteria.md](criteria.md): what we evaluate and why
- [metrics.md](metrics.md): metric definitions and equations
- [rubrics.md](rubrics.md): 1-5 rubric scale and threshold mapping
- [code-traceability.md](code-traceability.md): links from criteria/metrics to code
- [references.md](references.md): papers and online references
- [latest-eval-results-2026-03-30.md](latest-eval-results-2026-03-30.md): latest run summary, interpretation, and prioritized improvement plan

## Methodology decisions (paper alignment)

Implemented now:
- deterministic multi-dimensional scoring across artifact types
- truthfulness/existence-ratio signals
- retrieval/context-quality category
- reliability notes through confidence proxies and diagnostic notes

Planned later:
- multi-judge ensemble evaluation
- human-evaluation protocol with inter-rater agreement
- significance testing workflow for publication-grade experiments

Reference-only (not directly replicated here):
- external benchmark leaderboard standings and paper-specific SOTA percentages

## Quick start

1. Run the evaluator:

```bash
python -m evals.run_evals
```

2. Run only one repository folder by name filter:

```bash
python -m evals.run_evals --repo-filter Test_LMS
```

3. Read generated report:

- default output: [evals/output/latest_report.json](../../evals/output/latest_report.json)

## Existing code anchors

The evaluation design intentionally mirrors current project behavior in:

- [tests/test_api_agent_ragas.py](../../tests/test_api_agent_ragas.py)
- [tests/test_readme_agent_ragas.py](../../tests/test_readme_agent_ragas.py)
- [tests/uml_agent/test_ragas_eval.py](../../tests/uml_agent/test_ragas_eval.py)
- [tests/conftest.py](../../tests/conftest.py)
- [app/protos/documentation_service.proto](../../app/protos/documentation_service.proto)
- [app/agents/orchestrator/nodes.py](../../app/agents/orchestrator/nodes.py)
- [app/infrastructure/persistence/relational_db/document_store.py](../../app/infrastructure/persistence/relational_db/document_store.py)
