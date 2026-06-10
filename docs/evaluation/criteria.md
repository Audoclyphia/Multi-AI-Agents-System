# Evaluation Criteria

This document defines what we evaluate and why.

## Why evaluate this way

The system generates multiple artifact types, so one single metric is not enough.
We need criteria that answer five practical questions:

1. Is the generated documentation structurally complete?
2. Is it technically plausible and consistent with expected format rules?
3. Is it readable and useful to developers?
4. Is the pipeline metadata complete enough for monitoring and later research analysis?
5. Does the documentation set represent the knowledge graph (nodes and relations) appropriately for each doc type, and overall across artifacts?

Runtime execution mode:
- evaluator CLI in [evals](../../evals/README.md) is deterministic and file-based.
- LLM-as-judge/RAGAS benchmarking is a separate pytest lane and not part of runtime `python -m evals.run_evals` scoring.

## Research foundation (requested papers)

The criteria are grounded in the requested papers, but implemented in an evaluator-friendly deterministic form:

- DocAgent-inspired decomposition:
	- completeness + helpfulness + truthfulness dimensions are represented through structural checks, readability/utility proxies, entity existence-ratio (precision), and entity recall (KG coverage per doc type and portfolio).
- CodeWiki-inspired rubric framing:
	- category-level scores are aggregated with explicit weights and mapped to 1-5 rubric levels.
- Prometheus-inspired retrieval quality:
	- retrieval relevance is evaluated separately from document syntax/format quality.
- Architecture-view study inspiration:
	- UML evaluation is split into syntax, structure signal, and reliability notes rather than a single pass/fail bit.
- Notebook-metrics inspiration:
	- structural and readability signals are treated as first-class features in quality scoring.

## Criteria by artifact

## 1. API documentation

What we check:
- OpenAPI top-level structure is present
- operations exist under paths
- each operation has summary/description/responses
- HTTP methods are valid
- optional truthfulness via entity existence-ratio against KG inventory
- optional KG coverage via entity_recall against API cohort (ENDPOINT, CLASS, FUNCTION kinds)

Why:
- this matches the quality dimensions already used in the API RAGAS tests (completeness, accuracy, clarity, compliance)
- it gives a deterministic baseline that can run without external LLM calls

Code sources:
- [tests/test_api_agent_ragas.py](../../tests/test_api_agent_ragas.py)
- [tests/conftest.py](../../tests/conftest.py)

## 2. README documentation

What we check:
- expected section coverage (installation, usage, architecture, etc.)
- markdown structure (headings, code blocks)
- simple readability proxy
- minimum content length
- optional truthfulness via entity existence-ratio against KG inventory
- optional KG coverage via entity_recall against README cohort (REPOSITORY, MODULE, CLUSTER, CLASS kinds)

Why:
- README usefulness depends on discoverability, structure, and clarity for new contributors
- aligns with current README evaluation dimensions (completeness, markdown validity, relevance, readability)

Code sources:
- [tests/readme_agent/test_evaluation.py](../../tests/readme_agent/test_evaluation.py)

## 3. UML/Mermaid diagrams

What we check:
- syntax-like validity by first-line diagram type
- non-empty diagram content
- relation signal presence (edges/components)
- error marker absence
- SVG render success (matching `.svg` outputs without render-error markers) as a major requirement
- optional truthfulness via entity existence-ratio against KG inventory
- optional KG coverage via entity_recall and relation_recall against UML cohort

Why:
- diagram quality is not only syntax; it also needs meaningful structure and proven renderability
- aligns with UML evaluation checks for syntax, grounding, readability, and overall quality

Code sources:
- [tests/uml_agent/test_evaluation.py](../../tests/uml_agent/test_evaluation.py)

## 4. Orchestrator output metadata

What we check:
- required orchestration fields are present
- task type validity (initialize/update)
- top-level documentation presence
- DocSynthesizer success signal
- metadata presence for downstream analysis

Why:
- research claims about lifecycle quality need reliable metadata in outputs
- supports future work on lag/cost/feedback metrics

Code sources:
- [app/agents/orchestrator/nodes.py](../../app/agents/orchestrator/nodes.py)
- [app/protos/documentation_service.proto](../../app/protos/documentation_service.proto)
- [app/infrastructure/persistence/relational_db/document_store.py](../../app/infrastructure/persistence/relational_db/document_store.py)

## 5. Retrieval/context quality (optional artifact)

What we check:
- file-level retrieval hit rate
- symbol-level retrieval hit rate
- span-level retrieval hit rate
- retrieval coverage and precision ratios

Why:
- retrieval quality and document quality are related but not identical; separating them makes failures diagnosable.
- this follows Prometheus-style context quality analysis while keeping implementation deterministic.

Code sources:
- [evals/loaders.py](../../evals/loaders.py)
- [evals/metrics.py](../../evals/metrics.py)

## 6. KG documentation coverage (cross-artifact)

What we check:
- entity_recall per document type against doc-type KG cohorts
- portfolio entity_recall across README + API + UML union
- relation_recall for UML diagrams when KG relations are available
- undocumented_entities and undocumented_relations lists for debugging

Why:
- a README should not be penalized for omitting every FUNCTION, but the doc suite overall should represent most important KG nodes
- separates hallucination detection (precision) from omission detection (recall)

Code sources:
- [evals/kg_coverage.py](../../evals/kg_coverage.py)
- [scripts/export_eval_context.py](../../scripts/export_eval_context.py)
- [tests/test_kg_coverage.py](../../tests/test_kg_coverage.py)
