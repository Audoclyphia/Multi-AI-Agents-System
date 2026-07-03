# Evals Package

This folder contains new evaluation code that is separate from pytest test files.

Principles:
- no modification of existing tests
- small readable modules
- deterministic scoring over saved artifacts

Scope boundary:
- this runtime evaluator is deterministic and does not call external LLMs during `python -m evals.run_evals`.
- no RAGAS runtime dependency is used by this CLI path.
- LLM-as-judge benchmarking remains in pytest-based tests under:
	[tests/test_api_agent_ragas.py](../tests/test_api_agent_ragas.py),
	[tests/readme_agent/test_evaluation.py](../tests/readme_agent/test_evaluation.py),
	[tests/uml_agent/test_evaluation.py](../tests/uml_agent/test_evaluation.py).

## Files

- [loaders.py](loaders.py): reads README/API/UML/orchestrator/comments/changelog artifacts
- [metric_profile.py](metric_profile.py): profile schema/defaults for coefficients, category weights, and UML renderability policy
- [metrics.py](metrics.py): computes normalized category scores for all categories (API, README, UML, comments, changelog, orchestration, retrieval) from active metric profile
- [kg_coverage.py](kg_coverage.py): KG documentation coverage (entity recall, relation recall, portfolio)
- [rubrics.py](rubrics.py): maps score to 1-5 quality level
- [run_evals.py](run_evals.py): CLI entry point and JSON report writer

## Input assumption

By default, the evaluator reads repository folders under:
- [tests/artifacts/orchestrator](../tests/artifacts/orchestrator)

Discovery supports both layouts:
- direct repository folders under `tests/artifacts/orchestrator`
- experiment batches under `tests/artifacts/orchestrator/experiments/<batch_id>/<repo_folder>`

Each repository folder may contain:
- README.md
- api_documentation.json or api_documentation.yaml or openapi.json
- *.mmd diagrams
- optional *.svg renders matching diagram stems (for example `architecture.mmd` -> `architecture.svg`)
- orch_init_full_result.json or orchestrator_output.json

Optional research-aligned inputs:
- kg_entities.json or knowledge_graph_entities.json or graph_entities.json
	- used for entity existence-ratio (precision / truthfulness) and entity_recall (coverage) in API/README/UML categories
	- supports structured `nodes` (name + kind), `relations`, `entities_by_document_type`, and `relations_by_document_type`
	- when payload contains chunk entries (`entities[]`) with `source/query/relevant_sections`, evaluator builds document-type inventories (`readme`, `api`, `uml`) for category-specific validation
	- export sidecar via [scripts/export_eval_context.py](../scripts/export_eval_context.py) from live Neo4j (KGNode schema)
- context_quality.json or retrieval_quality.json or context_retrieval_quality.json
	- used for retrieval/context-quality category scoring
	- supports either explicit hit-rate fields (`file_hit_rate`, `symbol_hit_rate`, `span_hit_rate`, `coverage_ratio`, `precision_ratio`) or chunk traces (`context_chunks`) with estimator-based derivation
- clear_metrics.json
	- used for CLEAR operational metrics (Cost, Latency, Efficacy, Assurance, Reliability)
	- automatically emitted by orchestrator during pipeline execution via [CLEARMetricsEmitter](../app/agents/orchestrator/clear_metrics_emitter.py)
	- contains measured cost (USD), latency (seconds), agent failure rates, milestone completion, and QA verifier outcomes

Retrieval metric meanings (brief):
- `file_hit_rate`: how often retrieved context references the right files.
- `symbol_hit_rate`: how often retrieved context references the right symbols (functions/classes/endpoints).
- `span_hit_rate`: how often retrieved context captures the relevant text/code regions.
- `coverage_ratio`: fraction of required topics/sections covered by retrieved context.
- `precision_ratio`: fraction of retrieved context that is relevant.

## Run

Unified comprehensive suite (deterministic + benchmark lanes + merged reporting + LaTeX section):

```bash
python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest
```

This produces:
- [output/latest_deterministic_report.json](output/latest_deterministic_report.json)
- [output/latest_benchmark_report.json](output/latest_benchmark_report.json)
- [output/latest_comprehensive_evaluation.json](output/latest_comprehensive_evaluation.json)
- [docs/evaluation/Evaluation.tex](../docs/evaluation/Evaluation.tex)

From project root:

```bash
python -m evals.run_evals
```

Run with custom metric profile:

```bash
python -m evals.run_evals --metric-profile evals/output/calibrated_metric_profile.json
```

Evaluate only direct repositories under root (exclude `experiments/*` batches):

```bash
python -m evals.run_evals --root-only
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
- `evaluation_track` to identify deterministic runtime mode
- per-repository category scores and rubric levels
- weighted overall score
- global summary averages
- cohort summary averages by lifecycle stage (`initialize`, `update`, `unknown`)
- active metric profile summary/provenance (`metric_profile`, `metric_profile_path`)
- additive methodology metadata and optional input diagnostics

Per-repository optional diagnostics include:
- `lifecycle_stage` inferred from payload/folder naming
- `experiment_batch` (when discovered under `experiments/<batch_id>`)
- KG provenance (`kg_entity_source`) and document-type provenance (`kg_document_type_source`)
- KG entity counts by document type (`kg_entity_count_by_document_type`)

Default categories:
- api
- readme
- uml
- comments
- changelog
- orchestration
- retrieval (enabled by default; contributes only when retrieval payload is available)

Orchestration category details:
- includes workflow status proxies for comments and changelog agents when available in orchestrator payloads

Comments category details:
- evaluates inline code comment generation quality
- metrics: file coverage ratio, comment density, documentation standard compliance, function coverage
- KG entity coverage: validates that documented functions/classes exist in knowledge graph

Changelog category details:
- evaluates changelog generation quality
- metrics: section coverage (Keep a Changelog format), semantic versioning, entry richness, breaking changes detection, commit coverage
- KG entity coverage: validates that mentioned entities exist in knowledge graph

UML renderability policy:
- SVG render success policy is profile-driven.
- Supported modes are `hard_cap` and `soft_penalty`.

Default output file:
- [evals/output/latest_report.json](output/latest_report.json)
