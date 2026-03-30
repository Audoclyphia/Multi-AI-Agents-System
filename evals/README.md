# Evals Package

This folder contains new evaluation code that is separate from pytest test files.

Principles:
- no modification of existing tests
- small readable modules
- deterministic scoring over saved artifacts

## Files

- [loaders.py](loaders.py): reads README/API/UML/orchestrator artifacts
- [metrics.py](metrics.py): computes normalized category scores and paper-aligned truthfulness/retrieval signals
- [rubrics.py](rubrics.py): maps score to 1-5 quality level
- [run_evals.py](run_evals.py): CLI entry point and JSON report writer

## Input assumption

By default, the evaluator reads repository folders under:
- [tests/artifacts/orchestrator](../tests/artifacts/orchestrator)

Each repository folder may contain:
- README.md
- api_documentation.json or api_documentation.yaml or openapi.json
- *.mmd diagrams
- orch_init_full_result.json or orchestrator_output.json

Optional research-aligned inputs:
- kg_entities.json or knowledge_graph_entities.json or graph_entities.json
	- used for entity existence-ratio (truthfulness) checks in API/README/UML categories
- context_quality.json or retrieval_quality.json or context_retrieval_quality.json
	- used for retrieval/context-quality category scoring

## Run

From project root:

```bash
python -m evals.run_evals
```

Filter one repo:

```bash
python -m evals.run_evals --repo-filter Test_LMS
```

Limit number of repos:

```bash
python -m evals.run_evals --max-repos 5
```

Custom artifacts root and output:

```bash
python -m evals.run_evals --artifacts-root tests/artifacts/orchestrator --output evals/output/report.json
```

## Output

JSON report includes:
- per-repository category scores and rubric levels
- weighted overall score
- global summary averages
- additive methodology metadata and optional input diagnostics

Default categories:
- api
- readme
- uml
- orchestration
- retrieval (enabled by default; contributes only when retrieval payload is available)

Default output file:
- [evals/output/latest_report.json](output/latest_report.json)
