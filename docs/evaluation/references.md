# References

This document records the external methodology sources used in the evaluator design.

## Core evaluation resources

- RAGAS documentation (LLM-based evaluation framework):
  - https://docs.ragas.io/
- OpenAPI specification (API documentation structure rules):
  - https://swagger.io/specification/
- Mermaid documentation (diagram syntax and semantics):
  - https://mermaid.js.org/

## Requested paper set

- CodeWiki (arXiv:2510.24428):
  - https://arxiv.org/abs/2510.24428
- DocAgent (arXiv:2504.08725):
  - https://arxiv.org/abs/2504.08725
- Prometheus (arXiv:2507.19942):
  - https://arxiv.org/abs/2507.19942
- LLM-based Automated Architecture View Generation (arXiv:2603.21178):
  - https://arxiv.org/abs/2603.21178
- Integrating Code Metrics into Automated Documentation for Notebooks (arXiv:2602.08133):
  - https://arxiv.org/abs/2602.08133

## Additional repository-local papers

Local copies:
- [papers/2025.acl-long.1202.pdf](../../papers/2025.acl-long.1202.pdf)
- [papers/2507.17365v2.pdf](../../papers/2507.17365v2.pdf)
- [papers/2508.04118v1.pdf](../../papers/2508.04118v1.pdf)
- [papers/2508.19855v3.pdf](../../papers/2508.19855v3.pdf)
- [papers/2509.22009v1.pdf](../../papers/2509.22009v1.pdf)

Public links:
- Graph Counselor (ACL 2025):
  - https://aclanthology.org/2025.acl-long.1202/
- DynaSearcher (arXiv:2507.17365):
  - https://arxiv.org/abs/2507.17365
- AgREE (arXiv:2508.04118):
  - https://arxiv.org/abs/2508.04118
- Youtu-GraphRAG (arXiv:2508.19855):
  - https://arxiv.org/abs/2508.19855
- GraphSearch (arXiv:2509.22009):
  - https://arxiv.org/abs/2509.22009

## Paper-to-method transfer matrix

| Paper | Method in paper | Decision | Implemented in this repo now | Notes |
|---|---|---|---|---|
| CodeWiki | hierarchical rubric design, weighted aggregation, judge reliability checks | Adopt partial + adapt later | weighted category scoring, rubric-level reporting, confidence proxy notes | multi-judge reliability statistics are deferred |
| DocAgent | Completeness + Helpfulness + Truthfulness decomposition | Adopt partial | structural completeness checks + truthfulness existence-ratio + readability/helpfulness proxies | full LLM-judge pipeline is not reproduced in evaluator runtime |
| Prometheus | file/symbol/span retrieval quality and ablation framing | Adopt partial | retrieval/context-quality category with file/symbol/span hit-style metrics | benchmark-level ablation and leaderboard comparison remain reference-only |
| Architecture View Study (2603.21178) | hybrid auto+human framing, clarity/completeness/consistency dimensions | Adopt partial + adapt later | UML quality split includes syntax/structure/truthfulness signals and reliability notes | human rating protocol is deferred |
| Notebook Metrics Study (2602.08133) | structural metrics improve generated documentation quality | Adopt partial | documentation scoring includes readability/structure and optional retrieval evidence quality | BLEU/ROUGE/BERTScore protocol is not directly replicated |

## How references are used in code

- RAGAS-inspired dimensions align with existing test philosophy, while evaluator runtime remains deterministic.
- DocAgent-inspired truthfulness is implemented as entity existence-ratio when KG entities are available.
- Prometheus-inspired retrieval quality is implemented as a dedicated category using file/symbol/span hit-style metrics.
- Architecture-view and notebook-metrics papers motivate quality decomposition and confidence-aware reporting.

## Repository execution tracks

- Deterministic runtime track: `python -m evals.run_evals` (no LLM-as-judge calls in this path).
- LLM benchmark track: pytest modules such as `tests/test_api_agent_ragas.py`, `tests/readme_agent/test_evaluation.py`, and `tests/uml_agent/test_evaluation.py`.

## Scope statement

These references guide criteria and metric design. They do not imply one-to-one replication of each paper's benchmark setup, model stack, or reported leaderboard performance in this codebase.
