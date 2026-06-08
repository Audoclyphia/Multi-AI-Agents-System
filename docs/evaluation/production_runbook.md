# Production Evaluation Runbook

Use this guide when running Audoclyphia against **real open-source repositories** and collecting **CLEAR** + **RAGAS** evidence for thesis / production sign-off.

---

## 1. Readiness checklist

| Requirement | Why |
|-------------|-----|
| `.env` configured (`OPENROUTER_API_KEY`, `OPENROUTER_EVAL_MODEL`, Neo4j, Supabase, RabbitMQ) | Generation + judge + KG grounding |
| Neo4j populated for target repo | RAGAS Faithfulness lanes need KG context |
| RabbitMQ + worker (`app/main.py`) running | Production microservice path |
| Artifact harvest folder prepared | Evals are file-based — you need outputs on disk |

**Minimum env vars for eval runs:**

```bash
OPENROUTER_API_KEY=...
OPENROUTER_EVAL_MODEL=deepseek/deepseek-v3.2   # fixed judge model
EVAL_OUTPUT_PREFIX=latest                       # optional; prefixes JSON under evals/output/
```

---

## 2. Two ways to produce artifacts

### A. Production path (microservices)

1. Start dependencies: Neo4j, RabbitMQ, Supabase/Postgres, Audoclyphia worker.
2. Publish a `TaskResult` message (via your gateway / webhook) for the target repo push event.
3. Worker runs Orchestrator → DocSynthesizer + ChangelogComposer → QAVerifier (changelog).
4. Harvest outputs from DocumentStore **and** export to eval folder layout (see §3).

> **Gap today:** the RabbitMQ worker persists to DB but does not auto-write `tests/artifacts/` trees. For evals, export README, OpenAPI, UML `.mmd`, changelog, diffs, and `orchestrator_output.json` into the scenario folder before running evals.

### B. Dev / smoke path (fastest for eval iteration)

```bash
python scripts/run_smoke_pipeline.py
```

Writes under `tests/artifacts/orchestrator/<repo>/` including `orchestrator_output.json`, `README.md`, `openapi.json`, diagrams, and **`clear_metrics.json`** (when emitter is wired).

---

## 3. Artifact layout (required for RAGAS lanes)

Point the suite at a **scenario root** (not only orchestrator):

```text
tests/artifacts/<scenario>/
├── orchestrator/<repo>/README.md, openapi.json, *.mmd, orchestrator_output.json, clear_metrics.json
├── api/<repo>/*.json
├── changelog_composer/<repo>/*_changelog.md
├── commits/<repo>_<sha>.diff
├── comments/<repo>/*.py
└── uml_agent/<repo>/*.mmd
```

Export KG context sidecars to `tests/artifacts/context/<repo>.json` when Neo4j is unavailable offline.

---

## 4. Run the full evaluation suite

### Comprehensive (deterministic + RAGAS + CLEAR + workflow)

```bash
python scripts/run_evaluation_suite.py \
  --mode comprehensive \
  --artifacts-dir tests/artifacts/orchestrator \
  --output-prefix latest \
  --pass-k 1 \
  --lane all
```

### Benchmarks only (RAGAS + CLEAR; no deterministic file scoring)

```bash
python scripts/run_evaluation_suite.py --mode benchmarks-only --lane all --output-prefix latest
```

### Deterministic only (fast, no LLM cost)

```bash
python -m evals.run_evals --artifacts-root tests/artifacts/orchestrator --root-only \
  --output evals/output/latest_deterministic_report.json
```

---

## 5. Where to find results

After a run, check **`evals/output/`**:

| File | Contents |
|------|----------|
| `{prefix}_deterministic_report.json` | API/README/UML/orchestration/retrieval scores + **`clear_summary`** |
| `{prefix}_api_quality_report.json` | RAGAS API faithfulness / rubric composites |
| `{prefix}_docs_quality_report.json` | README quality |
| `{prefix}_uml_quality_report.json` | UML NLI + rubric scores |
| `{prefix}_changelog_quality_report.json` | Changelog faithfulness vs diff |
| `{prefix}_comments_quality_report.json` | Comment doc faithfulness |
| `{prefix}_clear_metrics_report.json` | CLEAR composite (measured sidecar or inferred) |
| `{prefix}_benchmark_report.json` | All lane statuses + pytest summaries |
| `{prefix}_comprehensive_evaluation.json` | Merged deterministic + benchmark metadata |

The suite prints a **console summary** block with headline CLEAR and RAGAS composites and file paths.

---

## 6. Interpreting pass/fail

### Deterministic track
- **`overall_average_score`** ∈ [0, 1]; rubric mapped in report.
- Category breakdown: `api`, `readme`, `uml`, `orchestration`, `retrieval`.

### CLEAR
- **`clear_summary.composite_score`** in deterministic report.
- Per-repo **`clear_metrics.json`** sidecar = measured; absent sidecar → inferred (lower confidence).
- Lane report: `{prefix}_clear_metrics_report.json`.

### RAGAS lanes
- Each lane writes **`overall_composite`** (0–1). Pytest asserts `>= 0.0` (informational, not a hard gate).
- **`Faithfulness`** = claims grounded in KG/diff context.
- Use **`--pass-k 3`** to measure judge variance (`variance` dict in lane JSON when supported).

### Workflow benchmarks
- **`comments_agent_benchmark`** / **`changelog_agent_benchmark`**: unit-test pass rates proxying orchestration wiring.

---

## 7. Multi-model comparison

```bash
python scripts/run_multi_model_benchmarks.py \
  --models "google/gemini-2.5-flash-lite,deepseek/deepseek-v3.2" \
  --mode comprehensive \
  --output-prefix-base model_comparison
```

Aggregate: `evals/output/model_comparison_multi_model_benchmark_summary.json`.

---

## 8. Sign-off before thesis / production demo

- [ ] Artifacts exported for ≥1 real OSS repo (init + update scenario)
- [ ] `run_evaluation_suite.py --mode comprehensive` completes; review console summary
- [ ] `{prefix}_comprehensive_evaluation.json` archived with date stamp
- [ ] CLEAR sidecars present for at least one repo (not all-inferred)
- [ ] RAGAS lanes ran with `OPENROUTER_EVAL_MODEL` documented in report `model_spec`
- [ ] Microservice path tested end-to-end once (RabbitMQ → worker → DB → manual artifact export)

---

## Related docs

- [running_evals_guide.md](running_evals_guide.md) — multi-version scenario strategy
- [metrics.md](metrics.md) — equations
- [code-traceability.md](code-traceability.md) — metric → code map
- [README.md](README.md) — evaluation folder index
