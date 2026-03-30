# Code Traceability Map

This map shows where each evaluation dimension comes from in the current codebase and where it is implemented in the new evals package.

| Dimension | Existing Source in Project | New Evaluator Implementation |
|---|---|---|
| API completeness/accuracy/clarity/compliance | [tests/test_api_agent_ragas.py](../../tests/test_api_agent_ragas.py), [tests/conftest.py](../../tests/conftest.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_api_document`) |
| API truthfulness (entity existence-ratio) | [app/infrastructure/knowledge_graph](../../app/infrastructure/knowledge_graph), [tests/test_api_agent_ragas.py](../../tests/test_api_agent_ragas.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_api_document`, `_compute_existence_ratio`) |
| README completeness/markdown/relevance/readability | [tests/test_readme_agent_ragas.py](../../tests/test_readme_agent_ragas.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_readme_document`) |
| README truthfulness (entity existence-ratio) | [tests/test_readme_agent_ragas.py](../../tests/test_readme_agent_ragas.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_readme_document`, `_compute_existence_ratio`) |
| UML syntax/grounding/rubric/numeric quality | [tests/uml_agent/test_ragas_eval.py](../../tests/uml_agent/test_ragas_eval.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_uml_documents`) |
| UML truthfulness (entity existence-ratio) | [tests/uml_agent/test_ragas_eval.py](../../tests/uml_agent/test_ragas_eval.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_uml_documents`, `_compute_existence_ratio`) |
| Lifecycle task type and orchestration flow | [app/agents/orchestrator/orchestrator_agent.py](../../app/agents/orchestrator/orchestrator_agent.py), [app/agents/orchestrator/nodes.py](../../app/agents/orchestrator/nodes.py) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_orchestrator_result`) |
| Retrieval/context quality (file-symbol-span) | [tests/orchestrator/test_integration.py](../../tests/orchestrator/test_integration.py), [papers/2507.19942v2.pdf](../../papers/2507.19942v2.pdf) | [evals/metrics.py](../../evals/metrics.py) (`evaluate_retrieval_context_quality`) |
| Message contract fields for result reporting | [app/protos/documentation_service.proto](../../app/protos/documentation_service.proto), [app/infrastructure/messaging/protobuf/mapper.py](../../app/infrastructure/messaging/protobuf/mapper.py) | [docs/evaluation/criteria.md](criteria.md), [evals/metrics.py](../../evals/metrics.py) |
| Persistence signals for generated documents | [app/infrastructure/persistence/relational_db/document_store.py](../../app/infrastructure/persistence/relational_db/document_store.py), [app/agents/orchestrator/nodes.py](../../app/agents/orchestrator/nodes.py) | [docs/evaluation/criteria.md](criteria.md), [evals/run_evals.py](../../evals/run_evals.py) |
| Artifact discovery from smoke outputs | [scripts/run_smoke_pipeline.py](../../scripts/run_smoke_pipeline.py), [tests/artifacts/orchestrator](../../tests/artifacts/orchestrator) | [evals/loaders.py](../../evals/loaders.py) |
| Optional KG and retrieval payload loading | [app/infrastructure/knowledge_graph](../../app/infrastructure/knowledge_graph), [tests/artifacts/orchestrator](../../tests/artifacts/orchestrator) | [evals/loaders.py](../../evals/loaders.py) (`load_repo_artifacts`) |

## Notes

- The new evals package does not modify any existing test files.
- The evaluator is deterministic and file-based, so it can run offline on saved artifacts.
- LLM-judge style checks in tests remain the authoritative high-fidelity benchmark; this package adds a reproducible baseline layer.
