# Complete Evaluation Workflow Guide

## Overview

You have two distinct workflows for running your Multi-AI-Agents System:

1. **Production Mode**: Full system with GitHub integration, RabbitMQ, microservices → Real-time agent execution
2. **Evaluation Mode**: Offline evaluation of already-generated artifacts → No agent execution, just scoring

## Architecture Understanding

### Production Flow (Live System)
```
GitHub Webhook → Indexing Service → Neo4j KG → RabbitMQ → Multi-Agent System → Generated Docs
                                                    ↓
                                            app/main.py (consumer)
                                                    ↓
                                            Orchestrator → DocSynthesizer/Changelog
```

### Evaluation Flow (Offline Scoring)
```
Neo4j KG (already populated) → export_eval_context.py → kg_entities.json
Generated Artifacts (already exist) → run_evals.py → Evaluation Reports
```

---

## Workflow 1: Production Mode (GitHub Integration + Live Agents)

### Prerequisites
- Neo4j running and accessible
- RabbitMQ running
- LLM provider configured (OpenRouter/local)
- GitHub webhook configured (if using GitHub integration)
- All environment variables in `.env` configured

### Step-by-Step

#### 1. Start Infrastructure Services

**Neo4j:**
```bash
# Ensure Neo4j is running on bolt://localhost:7687
# Check connection
# (Your setup script or docker container)
```

**RabbitMQ:**
```bash
# Start RabbitMQ service
# Default: localhost:5672
```

#### 2. Run Indexing Pipeline

**Option A: Via GitHub Webhook (if configured)**
- Push to GitHub → Webhook triggers indexing
- Indexing service analyzes code → Populates Neo4j KG
- Upon completion → Task message sent to RabbitMQ

**Option B: Manual Trigger (if you have a manual indexing script)**
```bash
# If you have a separate indexing script, run it here
python scripts/index_repository.py --repo <repo_name>
```

#### 3. Start Multi-Agent Consumer

```bash
python app/main.py
```

This starts the RabbitMQ consumer that:
- Listens for documentation generation tasks
- Instantiates OrchestratorAgent
- Executes DocSynthesizer (README/API/UML/Comments)
- Executes ChangelogComposer
- Persists generated artifacts to Supabase (if configured) or local files

#### 4. Monitor Execution

Logs will show:
```
INFO: Starting workflow service consumer (async mode)
INFO: Knowledge graph ready for <repo_name>
INFO: Task received: <task_id>
...
```

#### 5. Artifacts Generated

After successful execution, you'll have:
- `README.md`
- `api_documentation.yaml`
- `*.mmd` diagram files
- `CHANGELOG.md` (if update task)
- Commented source files (optional)

These are either:
- Committed to GitHub via PR (if GitHub integration enabled)
- Stored in Supabase DocumentStore
- Written to local artifact directory

---

## Workflow 2: Offline Evaluation Mode (Recommended for KG Evals)

This is what you should use for your **KG coverage evaluation** that you just implemented.

### Prerequisites
- Neo4j populated with KG data (from previous indexing)
- Generated artifacts already exist in `tests/artifacts/orchestrator/<repo_folder>`

### Step-by-Step

#### 1. Populate Neo4j KG (One-Time Setup per Repo)

If not already done, run your indexing pipeline to populate Neo4j:

```bash
# This step should have already happened via your indexing service
# The KG should contain KGNode entities with kinds: CLASS, FUNCTION, ENDPOINT, MODULE, etc.
```

Verify KG population:
```cypher
// In Neo4j Browser
MATCH (n:KGNode {repo_id: 'your-repo-name'})
RETURN n.kind, count(n)
ORDER BY n.kind
```

You should see counts for:
- `REPOSITORY`, `MODULE`, `CLUSTER`, `CLASS`, `FUNCTION`, `ENDPOINT`, `INTERFACE`

#### 2. Export KG Ground Truth

This creates the `kg_entities.json` file needed for evaluation:

```bash
python scripts/export_eval_context.py --repo-name <repo_id> --artifact-dir tests/artifacts/orchestrator/<repo_folder>
```

**Example:**
```bash
python scripts/export_eval_context.py --repo-name "owner/my-repo" --artifact-dir tests/artifacts/orchestrator/my-repo
```

**What this does:**
- Queries Neo4j for all KGNode entities for the repo
- Exports nodes, relations, and document-type cohorts
- Writes `tests/artifacts/context/<repo_name>.json` (context sidecar)
- Writes `tests/artifacts/orchestrator/<repo_folder>/kg_entities.json` (ground truth)

**kg_entities.json structure:**
```json
{
  "repo_id": "owner/my-repo",
  "nodes": [
    {"name": "UserService", "kind": "CLASS"},
    {"name": "login", "kind": "FUNCTION"}
  ],
  "relations": [
    {"src": "UserController", "dst": "UserService", "type": "USES"}
  ],
  "entities_by_document_type": {
    "readme": ["UserService", "AuthModule"],
    "api": ["/api/users GET", "login"],
    "uml": ["UserService", "AuthModule"]
  },
  "relations_by_document_type": {
    "uml": [{"src": "UserController", "dst": "UserService", "type": "USES"}]
  }
}
```

#### 3. Ensure Generated Artifacts Exist

Your artifact directory should look like:

```
tests/artifacts/orchestrator/<repo_folder>/
├── README.md                      # Generated README
├── api_documentation.yaml         # Generated API docs
├── architecture.mmd               # UML diagram source
├── architecture.svg               # (optional) rendered diagram
├── kg_entities.json              # ← From step 2
├── orch_init_full_result.json    # (optional) orchestrator metadata
└── context_quality.json          # (optional) retrieval metrics
```

**Important:** If you don't have these artifacts yet, you need to:

**Option A:** Run the multi-agent system once in production mode (Workflow 1) to generate them

**Option B:** Use an existing generation script if you have one:
```bash
# Example - if you have a generate script
python scripts/generate_docs.py --repo <repo_name> --output tests/artifacts/orchestrator/<repo_folder>
```

#### 4. Run Offline Evaluation

Now you can run evaluation **without** triggering any agents:

**Run full comprehensive evaluation:**
```bash
python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest --artifacts-root tests/artifacts/orchestrator
```

**Run only deterministic evaluation (no LLM judge):**
```bash
python -m evals.run_evals --artifacts-root tests/artifacts/orchestrator --output evals/output/latest_report.json
```

**Run for specific repo:**
```bash
python -m evals.run_evals --repo-filter my-repo --output evals/output/my_repo_report.json
```

**Run with custom metric profile:**
```bash
python -m evals.run_evals --metric-profile evals/output/calibrated_metric_profile.json
```

#### 5. View Evaluation Results

**Output files:**
- `evals/output/latest_deterministic_report.json` - Deterministic metrics
- `evals/output/latest_benchmark_report.json` - RAGAS/LLM judge metrics
- `evals/output/latest_comprehensive_evaluation.json` - Combined report

**Key metrics in the report:**

```json
{
  "repositories": [
    {
      "repo_name": "my-repo",
      "overall": {
        "score": 0.7850,
        "rubric_level": 4,
        "rubric_label": "High Quality"
      },
      "categories": {
        "api": {"score": 0.82, "available": true},
        "readme": {"score": 0.75, "available": true},
        "uml": {"score": 0.79, "available": true}
      },
      "kg_documentation_coverage": {
        "by_document_type": {
          "readme": {
            "entity_recall": 0.21,        // ← YOUR NEW METRIC
            "existence_ratio": 0.95,
            "undocumented_entities": ["ClassA", "functionB"]
          },
          "api": {
            "entity_recall": 0.35,
            "existence_ratio": 0.98
          },
          "uml": {
            "entity_recall": 0.18,
            "existence_ratio": 0.92
          }
        },
        "portfolio": {
          "entity_recall": 0.25,          // ← PORTFOLIO AVERAGE
          "total_kg_entities": 150
        },
        "relations": {
          "relation_recall": 0.15,        // ← UML RELATION RECALL
          "total_kg_relations": 45
        }
      }
    }
  ]
}
```

---

## Common Scenarios

### Scenario 1: First-Time Setup

```bash
# 1. Ensure infrastructure is running
# Neo4j on bolt://localhost:7687
# RabbitMQ on localhost:5672

# 2. Run indexing for your repo (via your indexing pipeline)
# This populates Neo4j

# 3. Trigger documentation generation (one of):
#    a) Push to GitHub (webhook)
#    b) Manually trigger via RabbitMQ message
#    c) Run app/main.py with test task

# 4. Once artifacts are generated, export KG ground truth
python scripts/export_eval_context.py --repo-name "owner/repo" --artifact-dir tests/artifacts/orchestrator/repo

# 5. Run evaluation
python -m evals.run_evals --repo-filter repo
```

### Scenario 2: You Want to Iterate on KG Coverage Metrics

```bash
# Artifacts and KG already exist from previous runs

# 1. Make changes to evals/kg_coverage.py or evals/metrics.py

# 2. Re-export KG ground truth if KG schema changed
python scripts/export_eval_context.py --repo-name "owner/repo" --artifact-dir tests/artifacts/orchestrator/repo

# 3. Run evaluation (no agent execution needed!)
python -m evals.run_evals --repo-filter repo --output evals/output/test_report.json

# 4. Check results
cat evals/output/test_report.json | grep -A 20 kg_documentation_coverage
```

### Scenario 3: Batch Evaluation of Multiple Repos

```bash
# 1. Export KG for all repos
for repo in repo1 repo2 repo3; do
  python scripts/export_eval_context.py --repo-name "owner/$repo" --artifact-dir tests/artifacts/orchestrator/$repo
done

# 2. Run batch evaluation
python -m evals.run_evals --artifacts-root tests/artifacts/orchestrator --output evals/output/batch_report.json

# 3. View summary
cat evals/output/batch_report.json | jq '.summary'
```

---

## Key Differences: Production vs Evaluation

| Aspect | Production Mode | Evaluation Mode |
|--------|----------------|-----------------|
| **Purpose** | Generate documentation | Score existing artifacts |
| **Triggers** | GitHub webhook / RabbitMQ | Manual script execution |
| **Agents** | Execute (LLM calls) | Never execute |
| **Neo4j** | Must be populated first | Must be populated (read-only) |
| **RabbitMQ** | Required | NOT required |
| **Output** | New docs generated | JSON evaluation report |
| **Cost** | LLM API costs | Free (deterministic) |
| **Speed** | Minutes (agent execution) | Seconds (file parsing) |

---

## Checklist: Are You Ready?

### For Production Mode (Live Agents)
- [ ] Neo4j running and accessible
- [ ] RabbitMQ running and accessible
- [ ] `.env` configured with all required variables
- [ ] LLM provider API keys configured
- [ ] Indexing pipeline ready to populate KG
- [ ] `app/main.py` starts without errors

### For Evaluation Mode (Offline KG Evals)
- [ ] Neo4j populated with KGNode data for your repo
- [ ] Generated artifacts exist in `tests/artifacts/orchestrator/<repo>/`
  - [ ] README.md
  - [ ] api_documentation.yaml (if API exists)
  - [ ] *.mmd diagram files (if applicable)
- [ ] `kg_entities.json` exported via `export_eval_context.py`
- [ ] `python -m evals.run_evals` runs without errors

---

## Troubleshooting

### "No repository artifacts found"
```bash
# Check artifact directory structure
ls -la "tests/artifacts/orchestrator/"

# Ensure at least one folder with README.md or api_documentation.yaml
```

### "Failed to load kg_entities.json"
```bash
# Re-export from Neo4j
python scripts/export_eval_context.py --repo-name <repo_id> --artifact-dir tests/artifacts/orchestrator/<repo_folder>

# Verify file exists
cat "tests/artifacts/orchestrator/<repo_folder>/kg_entities.json"
```

### "Knowledge graph unavailable"
```bash
# Check Neo4j connection in .env
echo $NEO4J_URI
echo $NEO4J_USERNAME
echo $NEO4J_PASSWORD

# Test connection
python -c "from neo4j import GraphDatabase; driver = GraphDatabase.driver('bolt://localhost:7687', auth=('neo4j', 'password')); driver.verify_connectivity(); print('OK')"
```

### "entity_recall is 0.0"
- Ensure `kg_entities.json` is present and correctly formatted
- Verify entities exist in the file: `cat kg_entities.json | jq '.nodes | length'`
- Check that document-type cohorts are populated: `cat kg_entities.json | jq '.entities_by_document_type'`

---

## Recommended Workflow for Your Use Case

Based on your description, here's what I recommend:

### Initial Setup (Once)
1. Run indexing pipeline to populate Neo4j with your repo's KG
2. Run production mode once to generate initial documentation artifacts
3. Export KG ground truth: `python scripts/export_eval_context.py --repo-name <repo> --artifact-dir tests/artifacts/orchestrator/<repo>`

### Evaluation Iteration (Repeatedly)
1. Make changes to evaluation metrics (e.g., `evals/kg_coverage.py`)
2. Run **offline evaluation** only: `python -m evals.run_evals --repo-filter <repo>`
3. Analyze results: `cat evals/output/latest_report.json | jq '.repositories[0].kg_documentation_coverage'`
4. Iterate on metrics
5. Re-run evaluation (no agent execution needed!)

### When to Re-Run Production Mode
- When you want to test changes to agent behavior
- When you add a new repository
- When the source code changes significantly

---

## Summary

**Answer to your question:** 

> "should I first run the indexing pipeline independently to populate the KG and then run the export_eval_context.py to have all of the kg data in the json and then run the multi-agent offline?"

**YES!** For your KG coverage evaluation work, you should:

1. ✅ Run indexing pipeline → Populate Neo4j KG
2. ✅ Run multi-agent system ONCE → Generate artifacts (README, API, UML)
3. ✅ Run `export_eval_context.py` → Create `kg_entities.json`
4. ✅ Run `python -m evals.run_evals` → Evaluate offline (no RabbitMQ, no agents)

This way you can **iterate on evaluation metrics** without re-running expensive agent executions.

The evaluation is **fully deterministic** and **offline** - it only reads files, never executes agents or makes LLM calls.
