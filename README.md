# Multi-AI-Agents-System

This repository implements a multi-agent documentation workflow that consumes repository tasks and generates project artifacts such as README content, UML diagrams, API documentation, inline comments, and changelog output.

## Documentation index

1. Full codebase reading guide:
	- [docs/codebase-reading-guide.md](docs/codebase-reading-guide.md)
2. Orchestrator Agent documentation:
	- [docs/orchestrator/README.md](docs/orchestrator/README.md)
	- [docs/orchestrator/architecture.md](docs/orchestrator/architecture.md)
	- [docs/orchestrator/state.md](docs/orchestrator/state.md)
	- [docs/orchestrator/nodes.md](docs/orchestrator/nodes.md)
3. DocSynthesizer Agent documentation:
	- [docs/docsynthesizer/README.md](docs/docsynthesizer/README.md)
	- [docs/docsynthesizer/architecture.md](docs/docsynthesizer/architecture.md)
	- [docs/docsynthesizer/state.md](docs/docsynthesizer/state.md)
	- [docs/docsynthesizer/nodes.md](docs/docsynthesizer/nodes.md)
4. UML Diagram Agent documentation:
	- [docs/docsynthesizer/uml_agent/README.md](docs/docsynthesizer/uml_agent/README.md)
	- [docs/docsynthesizer/uml_agent/architecture.md](docs/docsynthesizer/uml_agent/architecture.md)
5. Comment Agent documentation:
	- [docs/docsynthesizer/comment_agent/README.md](docs/docsynthesizer/comment_agent/README.md)
6. Latest implementation changelog (Neo4j provider P1 hardening):
	- [docs/implementation/2026-04-03-neo4j-provider-p1.md](docs/implementation/2026-04-03-neo4j-provider-p1.md)
7. Latest evaluation implementation batch (document-type KG truthfulness + cohort reporting):
	- [docs/implementation/2026-04-09-evaluator-document-type-kg-cohorts.md](docs/implementation/2026-04-09-evaluator-document-type-kg-cohorts.md)
8. Previous implementation batch (Neo4j provider P0 correctness fixes):
	- [docs/implementation/2026-04-03-neo4j-provider-p0.md](docs/implementation/2026-04-03-neo4j-provider-p0.md)
9. Evaluation framework and usage:
	- [evals/README.md](evals/README.md)
10. Evaluation criteria and reports:
	- [docs/evaluation](docs/evaluation)
	- [evaluation](evaluation)
11. Test suite usage:
	- [tests/README.md](tests/README.md)

## Core runtime flow

1. `app/main.py` receives and normalizes inbound task payloads.
2. `app/agents/orchestrator/orchestrator_agent.py` plans and coordinates sub-agent execution.
3. `app/agents/DocSynthesizer/doc_synthesizer_agent.py` fans out to README/UML/API/Comment sub-agents.
4. `app/infrastructure/knowledge_graph/neo4j.py` and `app/infrastructure/knowledge_graph/queries.py` provide retrieval context from Neo4j.
5. Outputs are assembled and emitted as generated documentation artifacts.

## Quick start

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Configure environment values in `.env` (Neo4j, LLM, RabbitMQ, etc.).

3. Run tests:

```bash
pytest
```

4. Run unified comprehensive evaluation and benchmarks:

```bash
python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest
```

5. (Optional) Run deterministic evals only over generated artifacts:

```bash
python -m evals.run_evals
```

## Notes for contributors

1. Keep knowledge-graph schema assumptions centralized in `app/infrastructure/knowledge_graph`.
2. Add or update tests for every behavior change before merging.
3. Document each implementation batch under `docs/implementation`.
4. Use the reading guide in [docs/codebase-reading-guide.md](docs/codebase-reading-guide.md) as the canonical onboarding path.

## Research Papers Implemented

This system incorporates concepts and methodologies from the following research papers:

- **CodeWiki** (arXiv:2510.24428): Hierarchical rubric design and weighted aggregation for documentation evaluation
- **DocAgent** (arXiv:2504.08725): Multi-agent coordination patterns for documentation generation
- **Prometheus** (arXiv:2507.19942): Retrieval quality metrics and ablation framing
- **LLM-based Automated Architecture View Generation** (arXiv:2603.21178): Architecture diagram generation techniques
- **Integrating Code Metrics into Automated Documentation for Notebooks** (arXiv:2602.08133): Code metrics integration for documentation

See [docs/evaluation/references.md](docs/evaluation/references.md) for detailed paper-to-method transfer matrix and implementation details.
