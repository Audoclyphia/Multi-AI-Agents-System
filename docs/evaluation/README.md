# Evaluation Documentation

This folder documents the first implementation slice of the evaluation framework.

Goal:
- make evaluation logic explicit and reproducible
- connect every metric to both theory (papers/web resources) and real code paths in this project

Scope boundary (explicit):
- runtime evaluator in [evals](../../evals/README.md) is deterministic and file-based.
- runtime evaluator does not call LLM-as-judge or RAGAS during `python -m evals.run_evals`.
- LLM-as-judge benchmarking exists as a separate test lane under `tests/*ragas*.py`.

Scope of this first slice:
- documentation quality criteria for API docs, README, UML diagrams, and orchestration metadata
- truthfulness signals using entity existence-ratio checks when KG inventory is available
- retrieval/context-quality scoring when retrieval artifacts are available
- explicit profile-driven metric formulas and weightings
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

Implemented now (runtime evaluator):
- deterministic multi-dimensional scoring across artifact types
- truthfulness/existence-ratio signals
- retrieval/context-quality category
- reliability notes through confidence proxies and diagnostic notes

Available now in separate benchmark lane (tests):
- RAGAS/LLM-as-judge checks in pytest modules for API/README/UML/workflow quality benchmarking

Planned later (runtime integration roadmap):
- multi-judge ensemble evaluation
- human-evaluation protocol with inter-rater agreement
- significance testing workflow for publication-grade experiments

Reference-only (not directly replicated here):
- external benchmark leaderboard standings and paper-specific SOTA percentages

## Quick start

**Production OSS runs:** see [production_runbook.md](production_runbook.md) (microservices, artifact harvest, CLEAR + RAGAS output paths).

1. Run unified comprehensive evaluation and benchmarking (recommended):

```bash
python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest
```

This runs deterministic scoring (`evals.run_evals`), RAGAS/LLM lanes under `evals/lanes/` (API, README, UML, changelog, comments), CLEAR metrics lane, workflow benchmarks, merges JSON reports, and prints a console summary with file paths.

Optional: pass a calibrated metric profile:

```bash
python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest --metric-profile evals/output/calibrated_metric_profile.json
```

2. Run deterministic runtime evaluator only:

```bash
python -m evals.run_evals --root-only --output evals/output/latest_deterministic_report.json
```

3. Run deterministic evaluator for one repository folder by name filter:

```bash
python -m evals.run_evals --repo-filter Test_LMS
```

4. Run separate LLM-as-judge benchmark lanes only (requires `OPENROUTER_API_KEY`):

```bash
python scripts/run_evaluation_suite.py --mode benchmarks-only --lane all --output-prefix latest
```

Legacy lane entry points still exist under `tests/readme_agent/test_evaluation.py` and related modules; prefer `evals/lanes/` for new runs.

5. Read generated reports:

- deterministic runtime report: [evals/output/latest_deterministic_report.json](../../evals/output/latest_deterministic_report.json)
- benchmark lane report: [evals/output/latest_benchmark_report.json](../../evals/output/latest_benchmark_report.json)
- merged comprehensive report: [evals/output/latest_comprehensive_evaluation.json](../../evals/output/latest_comprehensive_evaluation.json)
- CLEAR lane report: `evals/output/latest_clear_metrics_report.json`

6. Run benchmark lanes across multiple judge models:

```bash
python scripts/run_multi_model_benchmarks.py --models deepseek/deepseek-chat-v3-0324,google/gemini-2.0-flash-001,qwen/qwen-2.5-72b-instruct --mode benchmarks-only --output-prefix-base latest
```

7. Calibrate a metric profile against benchmark proxy targets (no human labels):

```bash
python scripts/calibrate_metric_profile.py --multi-model-summary evals/output/latest_multi_model_benchmark_summary.json --output-profile evals/output/calibrated_metric_profile.json --output-report evals/output/calibration_report.json
```

Calibration target notes:
- API/README/UML come from corresponding RAGAS benchmark artifacts.
- Workflow quality is included through two independent targets: `comments_agent_benchmark` and `changelog_agent_benchmark` pass-rate proxies.

8. Re-run comprehensive suite with the calibrated profile:

```bash
python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest --metric-profile evals/output/calibrated_metric_profile.json
```

Model specification capture for reporting:
- set `OPENROUTER_MODEL` for generator model
- set `OPENROUTER_EVAL_MODEL` for primary judge
- optionally set `EVAL_JUDGE_MODELS` with a comma-separated model list

## Existing code anchors

Deterministic runtime evaluator and artifact plumbing:

- [evals/run_evals.py](../../evals/run_evals.py)
- [evals/loaders.py](../../evals/loaders.py)
- [evals/metrics.py](../../evals/metrics.py)

Separate LLM benchmark lane (pytest + RAGAS):

- [tests/test_api_agent_ragas.py](../../tests/test_api_agent_ragas.py)
- [tests/readme_agent/test_evaluation.py](../../tests/readme_agent/test_evaluation.py)
- [tests/uml_agent/test_evaluation.py](../../tests/uml_agent/test_evaluation.py)
- [tests/test_agent_workflow_ragas.py](../../tests/test_agent_workflow_ragas.py)
- [tests/conftest.py](../../tests/conftest.py)

Shared runtime/pipeline artifacts:

- [app/protos/documentation_service.proto](../../app/protos/documentation_service.proto)
- [app/agents/orchestrator/nodes.py](../../app/agents/orchestrator/nodes.py)
- [app/infrastructure/persistence/relational_db/document_store.py](../../app/infrastructure/persistence/relational_db/document_store.py)
