# Code Traceability Map

This map shows where each evaluation dimension comes from in the current codebase and where it is implemented in the new evals package.

| Dimension | Existing Source in Project | New Evaluator Implementation |
|---|---|---|
| API completeness/accuracy/clarity/compliance | [tests/test_api_agent_ragas.py](../../tests/test_api_agent_ragas.py), [tests/conftest.py](../../tests/conftest.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_api_document`) |
| API truthfulness (entity existence-ratio / precision) | [app/infrastructure/knowledge_graph](../../app/infrastructure/knowledge_graph), [evals/lanes/test_api_quality.py](../../evals/lanes/test_api_quality.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_api_document`, `_compute_entity_truthfulness`) |
| API KG coverage (entity recall) | [app/domain/enums/KG_Schema/node.py](../../app/domain/enums/KG_Schema/node.py) | [evals/kg_coverage.py](../../evals/kg_coverage.py) (`compute_entity_coverage`, doc-type API cohort) |
| README completeness/markdown/relevance/readability | [tests/readme_agent/test_evaluation.py](../../tests/readme_agent/test_evaluation.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_readme_document`) |
| README truthfulness (entity existence-ratio / precision) | [tests/readme_agent/test_evaluation.py](../../tests/readme_agent/test_evaluation.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_readme_document`, `_compute_entity_truthfulness`) |
| README KG coverage (entity recall) | [app/domain/enums/KG_Schema/node.py](../../app/domain/enums/KG_Schema/node.py) | [evals/kg_coverage.py](../../evals/kg_coverage.py) (README cohort: REPOSITORY, MODULE, CLUSTER, CLASS) |
| UML syntax/grounding/rubric/numeric quality | [tests/uml_agent/test_evaluation.py](../../tests/uml_agent/test_evaluation.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_uml_documents`) |
| UML truthfulness (entity existence-ratio / precision) | [tests/uml_agent/test_evaluation.py](../../tests/uml_agent/test_evaluation.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_uml_documents`, `_compute_entity_truthfulness`) |
| UML relation recall | [app/domain/enums/KG_Schema/relation.py](../../app/domain/enums/KG_Schema/relation.py) | [evals/kg_coverage.py](../../evals/kg_coverage.py) (`compute_relation_recall`) |
| Portfolio KG coverage | [evals/loaders.py](../../evals/loaders.py) (`kg_entities.json`) | [evals/kg_coverage.py](../../evals/kg_coverage.py) (`evaluate_kg_documentation_coverage`) |
| KG ground truth export | [app/infrastructure/knowledge_graph/neo4j.py](../../app/infrastructure/knowledge_graph/neo4j.py) | [scripts/export_eval_context.py](../../scripts/export_eval_context.py), [evals/lanes/context_loader.py](../../evals/lanes/context_loader.py) |
| CLEAR Efficacy + KG recall | [evals/schemas/clear_metrics_schema.py](../../evals/schemas/clear_metrics_schema.py) | [evals/clear_metrics_integration.py](../../evals/clear_metrics_integration.py) |
| Lifecycle task type and orchestration flow | [app/agents/orchestrator/orchestrator_agent.py](../../app/agents/orchestrator/orchestrator_agent.py), [app/agents/orchestrator/nodes.py](../../app/agents/orchestrator/nodes.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_orchestrator_result`) |
| Retrieval/context quality (file-symbol-span) | [tests/orchestrator/test_integration.py](../../tests/orchestrator/test_integration.py), [papers/2507.19942v2.pdf](../../papers/2507.19942v2.pdf) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_retrieval_context_quality`) |
| Workflow benchmark quality (comments and changelog agents) | [tests/doc_synthesizer/test_unit.py](../../tests/doc_synthesizer/test_unit.py), [tests/orchestrator/test_unit.py](../../tests/orchestrator/test_unit.py) | [scripts/run_evaluation_suite.py](../../scripts/run_evaluation_suite.py) (workflow lane orchestration/summary), [scripts/calibrate_metric_profile.py](../../scripts/calibrate_metric_profile.py) (separate `orchestration_comments` and `orchestration_changelog` targets) |
| Coefficient profile, derivation metadata, and calibration outputs | [docs/evaluation/metrics.md](metrics.md), benchmark artifacts under [evals/output](../../evals/output) | [evals/metric_profile.py](../../evals/metric_profile.py), [scripts/calibrate_metric_profile.py](../../scripts/calibrate_metric_profile.py), [evals/run_evals.py](../../evals/run_evals.py) |
| Message contract fields for result reporting | [app/protos/documentation_service.proto](../../app/protos/documentation_service.proto), [app/infrastructure/messaging/protobuf/mapper.py](../../app/infrastructure/messaging/protobuf/mapper.py) | [docs/evaluation/criteria.md](criteria.md), [evals/metrics.py](../../evals/metrics.py) |
| Persistence signals for generated documents | [app/infrastructure/persistence/relational_db/document_store.py](../../app/infrastructure/persistence/relational_db/document_store.py), [app/agents/orchestrator/nodes.py](../../app/agents/orchestrator/nodes.py) | [docs/evaluation/criteria.md](criteria.md), [evals/run_evals.py](../../evals/run_evals.py) |
| Artifact discovery from smoke outputs | [scripts/run_smoke_pipeline.py](../../scripts/run_smoke_pipeline.py), [tests/artifacts/orchestrator](../../tests/artifacts/orchestrator) | [evals/loaders.py](../../evals/loaders.py) |
| Optional KG and retrieval payload loading | [app/infrastructure/knowledge_graph](../../app/infrastructure/knowledge_graph), [tests/artifacts/orchestrator](../../tests/artifacts/orchestrator) | [evals/loaders.py](../../evals/loaders.py) (`load_repo_artifacts`) |
| Runtime execution track marker | [evals/run_evals.py](../../evals/run_evals.py) | report top-level `evaluation_track` and methodology runtime flags |
| LLM-as-judge benchmark lane (separate from runtime evaluator) | [tests/test_api_agent_ragas.py](../../tests/test_api_agent_ragas.py), [tests/readme_agent/test_evaluation.py](../../tests/readme_agent/test_evaluation.py), [tests/uml_agent/test_evaluation.py](../../tests/uml_agent/test_evaluation.py), [tests/test_agent_workflow_ragas.py](../../tests/test_agent_workflow_ragas.py) | intentionally outside `python -m evals.run_evals` path |

## Notes

- The new evals package does not modify any existing test files.
- The evaluator is deterministic and file-based, so it can run offline on saved artifacts.
- LLM-judge style checks in tests remain the authoritative high-fidelity benchmark lane; this package adds a reproducible deterministic baseline layer.
