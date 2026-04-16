# Codebase Reading Guide

This guide is designed for new contributors who need to understand the full repository quickly and deeply.

Repository: `Multi-AI-Agents-System`

## 1. What this system is

This is a layered, multi-agent documentation generation system. It receives repository tasks, orchestrates multiple specialized agents, retrieves repository context from a Neo4j knowledge graph, and produces artifacts such as:

1. README content
2. UML diagrams
3. API documentation
4. Inline code comments
5. Changelog output

At runtime, the primary flow is:

1. inbound task arrives
2. orchestrator decides which sub-agents run
3. sub-agents retrieve context from KG and/or task payload
4. outputs are assembled and emitted

## 2. Recommended reading order (fastest path)

If you only have 60-90 minutes, read in this order:

1. `app/main.py`
2. `app/agents/orchestrator/orchestrator_agent.py`
3. `app/agents/orchestrator/nodes.py`
4. `app/agents/DocSynthesizer/doc_synthesizer_agent.py`
5. `app/agents/DocSynthesizer/readmeAgent/readme_agent.py`
6. `app/agents/DocSynthesizer/readmeAgent/nodes.py`
7. `app/infrastructure/knowledge_graph/neo4j.py`
8. `app/infrastructure/knowledge_graph/queries.py`
9. `app/config/settings.py`
10. `tests/README.md` and `evals/README.md`

If you have more time, follow the full layered walkthrough below.

## 3. Layered architecture map

## 3.1 Application entry and runtime composition

Directory: `app/`

Key file: `app/main.py`

What to learn there:

1. Runtime container (`WorkflowRuntime`) is the assembly point for dependencies.
2. LLM provider initialization occurs once and is reused.
3. Neo4j provider is created per repository context.
4. Sub-agents are wired into `DocSynthesizerAgent`.
5. `OrchestratorAgent` is created and cached.
6. Incoming task payload is transformed into internal `task_data`.

Why this matters:
- This file shows the real production wiring path and is the best high-level mental model anchor.

## 3.2 Orchestration layer

Directory: `app/agents/orchestrator/`

Key files:

1. `orchestrator_agent.py`
2. `nodes.py`
3. `state.py`

What to focus on:

1. Graph flow: planner -> scheduler -> execute -> assemble.
2. Agent fan-out and aggregation behavior.
3. Shared memory store strategy and namespace isolation conventions.
4. How update vs initialize task-type branching is enforced.

Why this matters:
- Most behavior surprises in production are orchestration decisions rather than generation model quality.

## 3.3 Documentation synthesis orchestration

Directory: `app/agents/DocSynthesizer/`

Key files:

1. `doc_synthesizer_agent.py`
2. `nodes.py`
3. `state.py`
4. `memory_manager.py`

What to focus on:

1. Sub-agent registration and invoker registry pattern.
2. Parallel fan-out lane design for README/UML/API/comments.
3. Placeholder binding for diagram references.
4. Task-type aware invocations (`initialize` vs `update`).

Why this matters:
- This layer controls cross-agent cohesion and output assembly quality.

## 3.4 Sub-agent internals

Subdirectories under `app/agents/DocSynthesizer/`:

1. `readmeAgent/`
2. `UMLDiagramAgent/`
3. `apiAgent/`
4. `CommentAgent/`

Recommended deep-dive order:

1. `readmeAgent` first (most complete retrieval+validation shape).
2. `UMLDiagramAgent` second (diagram spec and placeholder lifecycle).
3. `apiAgent` third (endpoint-targeted retrieval and response formatting).
4. `CommentAgent` fourth (rule-based policy and patch generation).

For each sub-agent, read in this sequence:

1. `state.py` (what the agent expects and returns)
2. `prompts.py` if present (what the model is told)
3. `nodes.py` (actual execution logic)
4. agent wrapper (`*_agent.py`) (workflow and public API)
5. `tools.py` (external context access and policy helpers)

## 3.5 Knowledge graph and retrieval infrastructure

Directory: `app/infrastructure/knowledge_graph/`

Key files:

1. `provider.py` (contract)
2. `neo4j.py` (implementation)
3. `queries.py` (centralized Cypher snippets)

How to read this area:

1. Read provider interface first to understand expected methods.
2. Read `neo4j.py` constructor + verification path to understand repository scoping.
3. Read query helper methods used by agents (`get_api_context`, modified file/content helpers).
4. Read `queries.py` by category (README retrieval, UML retrieval, semantic paths).

Important concept:
- The graph uses a canonical pattern centered around `:KGNode` and a `kind` property for node type.

## 3.6 Messaging and external integration

Directories:

1. `app/infrastructure/messaging/`
2. `app/infrastructure/llm/`
3. `app/infrastructure/persistence/`

Read to understand:

1. inbound task transport
2. LLM model provider abstraction
3. persistence/service wrappers for external systems

## 3.7 Domain model and contracts

Directory: `app/domain/`

Subareas:

1. `entities/` (task and payload objects)
2. `enums/` (task types, schema enums)
3. `value_objects/`

Why this matters:
- These types define the implicit contract between messaging, orchestrator, and agents.

## 3.8 Configuration and environment

Directory: `app/config/`

Key file: `settings.py`

What to learn:

1. Pydantic settings models and env aliases.
2. `.env` loading strategy.
3. LLM, Neo4j, RabbitMQ, checkpoint, and memory-store configuration surfaces.

Tip:
- Validate your env assumptions here before debugging runtime behavior.

## 4. Full runtime path (end-to-end)

## 4.1 Initialize task path

1. Task consumed by runtime.
2. Runtime builds/gets orchestrator for repository.
3. Orchestrator routes to DocSynthesizer and/or Changelog.
4. DocSynthesizer plans required sub-agents.
5. Sub-agents retrieve context from KG and/or task payload.
6. Artifacts are assembled and returned.

## 4.2 Update task path

1. Task includes file changes and optional commits.
2. Orchestrator enforces update preconditions.
3. Sub-agents receive existing docs + changed files.
4. Retrieval narrows toward changed areas where supported.
5. Output includes updated docs and optionally commented source artifacts.

## 5. How to understand retrieval behavior correctly

Use this checklist while reading retrieval logic:

1. Is query scope repository-bound (`repo://...` or equivalent)?
2. Does Cypher align with canonical KG schema (`KGNode` + `kind`)?
3. Are summary fields read from `summary_*` names?
4. Is metadata parsed from `metadata_json` safely?
5. Is there duplicate control (`DISTINCT`, deterministic ordering)?
6. Is fallback path present if vector index is unavailable?

## 6. Testing map

Test roots:

1. `tests/` (agent and pipeline tests)
2. `tests/doc_synthesizer/`
3. `tests/orchestrator/`
4. `tests/uml_agent/`
5. `evals/` (artifact-based evaluation runner)

How to approach tests:

1. Start with smoke tests to understand expected integration behavior.
2. Move to focused unit tests for one component at a time.
3. Use `evals/` when validating output quality trends and regressions.

## 7. Evaluation map

Directories/files:

1. `evals/loaders.py`
2. `evals/metrics.py`
3. `evals/run_evals.py`
4. `evals/README.md`
5. `docs/evaluation/` and `evaluation/` for reports and criteria docs

What to watch:

1. Distinguish retrieval quality from generation quality.
2. Verify report markdown summaries match raw JSON outputs.
3. Keep methodology claims aligned to measurable metrics.

## 8. Suggested onboarding plan (first week)

Day 1:

1. Read `app/main.py`.
2. Read orchestrator files.
3. Run one smoke path locally.

Day 2:

1. Read DocSynthesizer core and README agent internals.
2. Trace one task from entry to assembled output.

Day 3:

1. Read KG provider and query modules deeply.
2. Inspect graph assumptions and environment config.

Day 4:

1. Read CommentAgent and API/UML agent tooling.
2. Add one small unit test.

Day 5:

1. Run evals on a known artifact set.
2. Document one improvement and one risk with evidence.

## 9. Practical debugging checklist

When output quality drops or behavior changes unexpectedly:

1. Validate env values in `app/config/settings.py` resolution.
2. Confirm repository scoping and KG connectivity.
3. Capture the exact task payload entering runtime.
4. Verify orchestrator planned agents and execution order.
5. Inspect sub-agent intermediate metadata and errors.
6. Confirm retrieval query outputs before generation.
7. Compare final artifacts against intermediate chunks.

## 10. Contributing safely

Before opening a PR:

1. Keep query schema changes centralized in KG modules.
2. Add at least one targeted test for every logic change.
3. Document new behavior and assumptions in docs.
4. Run smoke checks for orchestrator + relevant sub-agent.
5. Update evaluation notes if claim-relevant behavior changed.

## 11. Reading guide for generated/documented artifacts

Primary locations:

1. `tests/artifacts/` for generated smoke outputs
2. `evals/output/` for latest evaluation report JSON
3. `docs/evaluation/` and `evaluation/` for scoring criteria and historical summaries

Use these to answer:

1. What did the system generate?
2. How did quality score?
3. Did grounding/retrieval quality change after edits?

## 12. Related implementation note

For the latest Neo4j provider hardening changes and exact test coverage, read:

- `docs/implementation/2026-04-03-neo4j-provider-p1.md`

For the latest evaluation/benchmarking reliability batch (document-type KG truthfulness, lifecycle cohort summaries, experiment-batch artifact discovery), read:

- `docs/implementation/2026-04-09-evaluator-document-type-kg-cohorts.md`

For the previous correctness-focused batch, read:

- `docs/implementation/2026-04-03-neo4j-provider-p0.md`

These documents contain the line-of-change rationale and regression details for the current implementation sequence.
