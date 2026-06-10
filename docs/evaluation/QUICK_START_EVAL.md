# Quick Start: Documentation Generation & Evaluation

## ✅ System Status: READY

Your system validation passed all checks!

**IMPORTANT**: You need to **generate documentation artifacts** BEFORE you can evaluate them!

---

## 📋 Prerequisites

✅ **Indexing pipeline** must have populated Neo4j with KG data for your repository
✅ **Neo4j Aura** connected (cloud-hosted, not localhost)
✅ **RabbitMQ CloudAMQP** connected (cloud-hosted, not localhost)
✅ **No local code files needed** - everything reads from Neo4j KG

---

## 🚀 Complete Workflow

### Step 1: Verify KG Data Exists

```bash
# Check if Neo4j has data for your repo
python -c "
from neo4j import GraphDatabase
import os
from dotenv import load_dotenv
load_dotenv()

driver = GraphDatabase.driver(
    os.getenv('NEO4J_URI'),
    auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))
)

with driver.session() as session:
    result = session.run('''
        MATCH (n:KGNode {repo_id: \$repo_id})
        RETURN n.kind AS kind, count(n) AS count
        ORDER BY kind
    ''', repo_id='AbanobEssam19/Test_LMS')
    
    total = 0
    print('KG Node Counts:')
    for record in result:
        count = record['count']
        total += count
        print(f'  {record[\"kind\"]}: {count}')
    print(f'Total: {total} nodes')

driver.close()
"
```

**Expected**: Should show nodes (CLASS, FUNCTION, ENDPOINT, etc.)

If you see 0 nodes, your **indexing pipeline** hasn't run yet!

---

### Step 2: Generate Documentation Artifacts

Choose one of two methods:

#### Option A: Via RabbitMQ (Production Way)

**Terminal 1 - Start Consumer:**
```bash
python app/main.py
```

**Terminal 2 - Trigger Generation:**
```bash
python scripts/trigger_generation.py --owner AbanobEssam19 --repo Test_LMS --type initialize
```

#### Option B: Direct Script (Faster for Testing)

```bash
python scripts/generate_artifacts_direct.py --repo-id AbanobEssam19/Test_LMS --type initialize
```

**Wait for completion** (can take 2-10 minutes depending on repo size)

**Verify artifacts were created:**
```bash
ls -la "tests/artifacts/orchestrator/AbanobEssam19__Test_LMS/"
# Should show: README.md, api_documentation.yaml, *.mmd files
```

---

### Step 3: Export KG Ground Truth

---

### Step 3: Export KG Ground Truth

After artifacts are generated, export KG entities for evaluation:

```bash
python scripts/export_eval_context.py \
  --repo-name "AbanobEssam19/Test_LMS" \
  --artifact-dir "tests/artifacts/orchestrator/AbanobEssam19__Test_LMS"
```

**Verify:**
```bash
cat "tests/artifacts/orchestrator/AbanobEssam19__Test_LMS/kg_entities.json" | python -m json.tool | head -30
```

---

### Step 4: Run Evaluation

Now evaluate the generated artifacts:
```bash
# Single repo
python -m evals.run_evals --repo-filter Test_LMS

# All repos
python -m evals.run_evals --output evals/output/all_repos_report.json
```

---

### Step 5: View Results

```bash
# View overall summary
cat evals/output/latest_report.json | python -m json.tool | grep -A 10 "summary"

# View KG coverage for a specific repo
cat evals/output/latest_report.json | python -m json.tool | grep -A 30 "kg_documentation_coverage"

# Extract entity recall metrics
cat evals/output/latest_report.json | python -c "import sys, json; data=json.load(sys.stdin); print(json.dumps(data['repositories'][0]['kg_documentation_coverage'], indent=2))"
```

---

## 📊 Your Current Repos

Based on validation scan, you have:

### Ready for Evaluation (Has KG data):
- ✅ `AbanobEssam19__Test_DanEvent_update` - README, API, KG
- ✅ `AbanobEssam19__Test_fuzzy_logic` - README, KG  
- ✅ `AbanobEssam19__Test_genetic_algorithm` - README, KG

### Need KG Export:
- ⚠️ `AbanobEssam19__Test_DanEvent` - empty
- ⚠️ `AbanobEssam19__Test_LMS` - empty

---

## 🔄 Typical Workflow

### Scenario: Evaluate Existing Repo

```bash
# 1. Check if kg_entities.json exists
ls "tests/artifacts/orchestrator/AbanobEssam19__Test_DanEvent_update/kg_entities.json"

# 2. If not, export it
python scripts/export_eval_context.py \
  --repo-name "AbanobEssam19/Test_DanEvent" \
  --artifact-dir "tests/artifacts/orchestrator/AbanobEssam19__Test_DanEvent_update"

# 3. Run evaluation
python -m evals.run_evals --repo-filter Test_DanEvent_update

# 4. Check results
cat evals/output/latest_report.json | python -m json.tool | head -50
```

### Scenario: Iterate on Eval Metrics

```bash
# 1. Make changes to evals/kg_coverage.py or evals/metrics.py

# 2. Run tests
pytest tests/test_kg_coverage.py -v

# 3. Re-run evaluation (no agent execution, just file parsing!)
python -m evals.run_evals --repo-filter Test_DanEvent_update --output evals/output/test.json

# 4. Compare results
diff <(jq '.repositories[0].kg_documentation_coverage' evals/output/latest_report.json) \
     <(jq '.repositories[0].kg_documentation_coverage' evals/output/test.json)
```

---

## 📈 Key Metrics You'll See

### Entity Recall (Coverage)
How many KG entities are documented in each document type:

```json
{
  "by_document_type": {
    "readme": {
      "entity_recall": 0.21,          // 21% of README-relevant entities are documented
      "existence_ratio": 0.95,        // 95% of mentioned entities exist in KG (precision)
      "undocumented_entities": ["ClassA", "functionB"],
      "total_kg_entities": 50,
      "mentioned_entities": 12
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
    "entity_recall": 0.25,           // Overall coverage across all doc types
    "total_kg_entities": 150
  }
}
```

### Relation Recall (UML)
How many KG relations appear in UML diagrams:

```json
{
  "relations": {
    "relation_recall": 0.15,         // 15% of KG relations are in UML
    "total_kg_relations": 45,
    "documented_relations": 7
  }
}
```

---

## 🧪 Run Full Test Suite

```bash
# Run KG coverage tests
pytest tests/test_kg_coverage.py -v

# Run all eval tests
pytest tests/ -k "eval" -v

# Run comprehensive evaluation suite
python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest
```

---

## 📚 Documentation

- **Complete Workflow Guide**: `docs/evaluation/EVALUATION_WORKFLOW_GUIDE.md`
- **Evaluation README**: `evals/README.md`
- **Metrics Documentation**: `docs/evaluation/metrics.md`
- **KG Coverage Documentation**: `docs/evaluation/code-traceability.md`

---

## 🆘 Troubleshooting

### "No repository artifacts found"
```bash
# Check directory structure
ls -la "tests/artifacts/orchestrator/"

# Create test folder structure
mkdir -p "tests/artifacts/orchestrator/my-repo"
echo "# Test README" > "tests/artifacts/orchestrator/my-repo/README.md"
```

### "Failed to query Neo4j"
```bash
# Test connection
python -c "from neo4j import GraphDatabase; driver = GraphDatabase.driver('neo4j+s://1cc4f6ec.databases.neo4j.io', auth=('1cc4f6ec', 'YOUR_PASSWORD')); driver.verify_connectivity(); print('OK')"

# Check environment
python scripts/validate_setup.py
```

### "entity_recall is 0.0"
```bash
# Verify kg_entities.json exists and is valid
cat "tests/artifacts/orchestrator/<repo>/kg_entities.json" | python -m json.tool | head -20

# Check node count
cat "tests/artifacts/orchestrator/<repo>/kg_entities.json" | python -c "import sys, json; print(f\"Nodes: {len(json.load(sys.stdin)['nodes'])}\")"

# Re-export from Neo4j
python scripts/export_eval_context.py --repo-name "owner/repo" --artifact-dir "tests/artifacts/orchestrator/<repo>"
```

---

## 🎯 Next Steps

1. **Validate Setup** (Already Done ✅)
   ```bash
   python scripts/validate_setup.py
   ```

2. **Export KG for Your Repos**
   ```bash
   python scripts/export_eval_context.py --repo-name "AbanobEssam19/Test_fuzzy_logic" \
     --artifact-dir "tests/artifacts/orchestrator/AbanobEssam19__Test_fuzzy_logic"
   ```

3. **Run First Evaluation**
   ```bash
   python -m evals.run_evals --repo-filter Test_fuzzy_logic
   ```

4. **Review Results**
   ```bash
   cat evals/output/latest_report.json | python -m json.tool | less
   ```

---

## 💡 Pro Tips

- **Offline Mode**: Evaluation never calls agents or LLMs → Fast and free!
- **Iterate Quickly**: Change metrics → Re-run evals in seconds
- **Batch Processing**: Run once for all repos, filter results later
- **Version Control**: Track `evals/output/*.json` to see metric evolution
- **Profile Calibration**: Use `scripts/calibrate_metric_profile.py` to tune weights

---

**You're all set! Start with the repos that already have KG data.**
