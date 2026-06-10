# Complete Documentation Generation & Evaluation Workflow

## 🎯 Overview

This guide shows you how to:
1. **Generate documentation artifacts** using the multi-agent system
2. **Export KG ground truth** from Neo4j
3. **Run evaluations** on the generated artifacts

**Important**: You need artifacts BEFORE you can evaluate them!

---

## 📋 Prerequisites

✅ Your system is ready (validated):
- Neo4j Aura connected: `neo4j+s://1cc4f6ec.databases.neo4j.io`
- RabbitMQ CloudAMQP connected: `amqps://axgjfadd:...@shark.rmq.cloudamqp.com`
- LLM providers configured (OpenRouter with Llama 3.3)
- All dependencies installed

---

## 🏗️ Architecture Understanding

```
┌─────────────────┐
│ Your GitHub     │
│ Repository      │
│ (Codebase)      │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Indexing        │  ← You need this first (separate service)
│ Pipeline        │    Analyzes code → Populates Neo4j KG
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Neo4j KG        │  ← Contains: Classes, Functions, Endpoints, Modules
│ (Knowledge      │
│  Graph)         │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ RabbitMQ Queue  │  ← You publish a task message here
│ (audoc_         │
│  generation)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Multi-Agent     │  ← app/main.py (this service!)
│ System          │    Orchestrator → DocSynthesizer
│ (THIS REPO)     │    Generates: README, API, UML, Comments
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Generated       │  ← Output: README.md, api_documentation.yaml, *.mmd
│ Artifacts       │    Stored in: tests/artifacts/orchestrator/<repo>/
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Evaluation      │  ← python -m evals.run_evals
│ System          │    Scores the artifacts (offline, no LLM calls)
└─────────────────┘
```

---

## 🚀 Complete Workflow

### Phase 1: Repository Indexing (Pre-requisite)

**⚠️ You MUST have the indexing pipeline running separately!**

The indexing pipeline:
1. Clones your GitHub repository
2. Analyzes the code structure
3. Populates Neo4j with KGNode entities (CLASS, FUNCTION, ENDPOINT, etc.)
4. Publishes a task message to RabbitMQ when done

**Verify KG is populated:**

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
    ''', repo_id='AbanobEssam19/Test_LMS')  # Change to your repo
    
    print('KG Node Counts:')
    for record in result:
        print(f'  {record[\"kind\"]}: {record[\"count\"]}')

driver.close()
"
```

**Expected output:**
```
KG Node Counts:
  CLASS: 15
  ENDPOINT: 8
  FUNCTION: 45
  MODULE: 12
  REPOSITORY: 1
```

If you see `0` counts or an error, your indexing pipeline hasn't run yet!

---

### Phase 2: Generate Documentation Artifacts

Now that Neo4j has KG data, generate documentation using the multi-agent system.

#### Option A: Via RabbitMQ Message (Production Way)

**1. Start the Multi-Agent Consumer:**

```bash
# In terminal 1
python app/main.py
```

You should see:
```
INFO: Starting workflow service consumer (async mode)
✅ Connected to RabbitMQ
   📥 Listening on: audoc_generation
   📤 Publishing to: audoc_results
📥 Waiting for tasks on audoc_generation (async)...
```

**2. Publish a Task Message (in another terminal):**

Create a script to publish a test task:

```python
# scripts/trigger_generation.py
#!/usr/bin/env python3
"""Trigger documentation generation for a repository."""

import asyncio
import sys
import os
from pathlib import Path
from uuid import uuid4
from datetime import datetime, timezone

# Add project root
PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv()

from app.infrastructure.messaging.rabbitmq.service import get_mq_service
from app.infrastructure.protobuf.generated import documentation_service_pb2 as pb
from app.infrastructure.protobuf.mapper import ProtobufMapper


async def trigger_generation(repo_owner: str, repo_name: str, task_type: str = "initialize"):
    """
    Trigger documentation generation by publishing a task to RabbitMQ.
    
    Args:
        repo_owner: GitHub repo owner (e.g., 'AbanobEssam19')
        repo_name: GitHub repo name (e.g., 'Test_LMS')
        task_type: 'initialize' or 'update'
    """
    mq = get_mq_service()
    mq.connect()
    
    task_id = str(uuid4())
    repo_full_name = f"{repo_owner}/{repo_name}"
    
    print(f"🚀 Triggering {task_type} generation for: {repo_full_name}")
    print(f"   Task ID: {task_id}")
    
    # Create task metadata
    metadata = pb.TaskMetadata(
        task_id=task_id,
        correlation_id=f"manual-trigger-{task_id[:8]}",
        task_type=pb.TaskMetadata.TaskType.INITIALIZE if task_type == "initialize" else pb.TaskMetadata.TaskType.UPDATE,
        source_service="manual-script",
        created_at=int(datetime.now(timezone.utc).timestamp()),
        priority=5,
    )
    
    # Create repository info
    repository = pb.Repository(
        owner=repo_owner,
        name=repo_name,
        full_name=repo_full_name,
        description=f"Documentation generation for {repo_name}",
        default_branch="main",
        clone_url=f"https://github.com/{repo_full_name}.git",
        html_url=f"https://github.com/{repo_full_name}",
    )
    
    # Create config
    config = {
        "repo_id": repo_full_name,
        "has_api": True,  # Adjust based on your repo
        "has_cli": False,
        "has_tests": True,
        "agent_configs": {
            "readme": {"enabled": True},
            "api": {"enabled": True},
            "uml": {"enabled": True},
            "comments": {"enabled": False},  # Disable for faster generation
        }
    }
    
    # Create the task based on type
    if task_type == "initialize":
        task = pb.InitializeTask(
            metadata=metadata,
            repository=repository,
            installation_id="manual-installation",
            config=config,
        )
        wrapper = pb.TaskWrapper(initialize_task=task)
    else:
        task = pb.UpdateTask(
            metadata=metadata,
            repository=repository,
            installation_id="manual-installation",
            commit_message=["Manual update trigger"],
            config=config,
        )
        wrapper = pb.TaskWrapper(update_task=task)
    
    # Serialize and publish
    try:
        payload = wrapper.SerializeToString()
        
        import pika
        mq._ensure_connected()
        mq.publish_channel.basic_publish(
            exchange='',
            routing_key=mq.settings.input_queue,
            body=payload,
            properties=pika.BasicProperties(
                delivery_mode=2,  # Persistent
                content_type='application/x-protobuf',
                correlation_id=metadata.correlation_id,
            )
        )
        
        print(f"✅ Task published successfully!")
        print(f"   Watch app/main.py logs for progress")
        print(f"   Artifacts will be in: tests/artifacts/orchestrator/{repo_owner}__{repo_name}/")
        
    except Exception as e:
        print(f"❌ Failed to publish task: {e}")
        return 1
    finally:
        mq.disconnect()
    
    return 0


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Trigger documentation generation")
    parser.add_argument("--owner", required=True, help="GitHub repo owner")
    parser.add_argument("--repo", required=True, help="GitHub repo name")
    parser.add_argument("--type", default="initialize", choices=["initialize", "update"])
    
    args = parser.parse_args()
    
    exit_code = asyncio.run(trigger_generation(args.owner, args.repo, args.type))
    sys.exit(exit_code)
```

**Run it:**

```bash
# Trigger generation for Test_LMS
python scripts/trigger_generation.py --owner AbanobEssam19 --repo Test_LMS --type initialize
```

**Watch the logs in terminal 1:**
```
⚡ Received task: <task_id> (type: initialize)
   Repository: AbanobEssam19/Test_LMS
INFO: Knowledge graph ready for AbanobEssam19/Test_LMS
...
✅ Task <task_id> processed and result published (status=COMPLETED)
```

#### Option B: Direct Script (Bypass RabbitMQ)

If you want to bypass RabbitMQ for testing:

```python
# scripts/generate_artifacts_direct.py
#!/usr/bin/env python3
"""Generate documentation artifacts directly without RabbitMQ."""

import asyncio
import sys
import os
from pathlib import Path
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from dotenv import load_dotenv
load_dotenv()

from app.agents.orchestrator.orchestrator_agent import OrchestratorAgent
from app.agents.DocSynthesizer.doc_synthesizer_agent import DocSynthesizerAgent
from app.agents.DocSynthesizer.readmeAgent.readme_agent import ReadmeAgent
from app.agents.DocSynthesizer.UMLDiagramAgent.uml_agent import UMLDiagramAgent
from app.agents.DocSynthesizer.apiAgent.api_agent import ApiDocumentationAgent
from app.agents.changelogComposer.changelog_agent import ChangelogComposerAgent
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.infrastructure.llm.provider import get_chat_model
from app.infrastructure.persistence.memory_store import get_store


async def generate_docs(repo_id: str, task_type: str = "initialize"):
    """Generate documentation directly."""
    print(f"🚀 Generating documentation for: {repo_id}")
    print(f"   Task type: {task_type}")
    
    # Initialize components
    llm = get_chat_model()
    kg = Neo4jKG(repo_id=repo_id)
    store = await get_store()
    
    # Create agents
    readme_agent = ReadmeAgent(llm=llm, knowledge_graph=kg)
    uml_agent = UMLDiagramAgent(llm=llm, knowledge_graph=kg)
    api_agent = ApiDocumentationAgent(llm=llm, knowledge_graph=kg)
    
    doc_synthesizer = DocSynthesizerAgent(
        llm=llm,
        sub_agents={
            "readme": readme_agent,
            "diagrams": uml_agent,
            "api": api_agent,
        }
    )
    
    changelog_agent = ChangelogComposerAgent(llm=llm, knowledge_graph=kg)
    
    orchestrator = OrchestratorAgent(
        llm=llm,
        doc_synthesizer=doc_synthesizer,
        changelog_agent=changelog_agent,
        store=store,
    )
    
    # Build task data
    task_data = {
        "repository": {
            "name": repo_id.split("/")[-1],
            "owner": repo_id.split("/")[0],
            "full_name": repo_id,
            "description": "",
            "language": "python",
            "default_branch": "main",
        },
        "commits": [],
        "added": [],
        "modified": [],
        "deleted": [],
        "files": [],
    }
    
    # Run orchestrator
    try:
        result = await orchestrator.run(
            task_id=str(uuid4()),
            repository_id=repo_id,
            task_type=task_type,
            task_data=task_data,
        )
        
        # Save artifacts
        artifact_dir = PROJECT_ROOT / "tests" / "artifacts" / "orchestrator" / repo_id.replace("/", "__")
        artifact_dir.mkdir(parents=True, exist_ok=True)
        
        # Save README
        if result.get("documentation"):
            (artifact_dir / "README.md").write_text(result["documentation"], encoding="utf-8")
            print(f"✅ Saved: README.md")
        
        # Save API docs
        agent_results = result.get("agent_results", {})
        doc_result = agent_results.get("doc_synthesizer", {})
        metadata = doc_result.get("metadata", {})
        
        if metadata.get("api_documentation"):
            (artifact_dir / "api_documentation.yaml").write_text(metadata["api_documentation"], encoding="utf-8")
            print(f"✅ Saved: api_documentation.yaml")
        
        # Save diagrams
        diagrams = metadata.get("generated_diagrams", {})
        for name, path in diagrams.items():
            diagram_path = artifact_dir / path
            # Get diagram content from result
            sub_results = metadata.get("sub_agent_results", {})
            diagram_result = sub_results.get("diagrams", {})
            if diagram_result.get("content"):
                import json
                diagram_content = json.loads(diagram_result["content"])
                if name in diagram_content:
                    diagram_path.write_text(diagram_content[name], encoding="utf-8")
                    print(f"✅ Saved: {path}")
        
        print(f"\n📁 Artifacts saved to: {artifact_dir}")
        return 0
        
    except Exception as e:
        print(f"❌ Generation failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        kg.close()


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo-id", required=True, help="Repository ID (owner/name)")
    parser.add_argument("--type", default="initialize", choices=["initialize", "update"])
    
    args = parser.parse_args()
    
    exit_code = asyncio.run(generate_docs(args.repo_id, args.type))
    sys.exit(exit_code)
```

**Run it:**

```bash
python scripts/generate_artifacts_direct.py --repo-id AbanobEssam19/Test_LMS --type initialize
```

---

### Phase 3: Export KG Ground Truth

After artifacts are generated, export the KG entities for evaluation:

```bash
python scripts/export_eval_context.py \
  --repo-name "AbanobEssam19/Test_LMS" \
  --artifact-dir "tests/artifacts/orchestrator/AbanobEssam19__Test_LMS"
```

**This creates:**
- `tests/artifacts/context/AbanobEssam19__Test_LMS.json` (context sidecar)
- `tests/artifacts/orchestrator/AbanobEssam19__Test_LMS/kg_entities.json` (ground truth)

**Verify:**

```bash
# Check kg_entities.json was created
cat "tests/artifacts/orchestrator/AbanobEssam19__Test_LMS/kg_entities.json" | python -m json.tool | head -30
```

---

### Phase 4: Run Evaluation

Now you can evaluate the generated artifacts:

```bash
# Evaluate single repo
python -m evals.run_evals --repo-filter Test_LMS

# Evaluate all repos
python -m evals.run_evals --output evals/output/batch_report.json

# View results
cat evals/output/latest_report.json | python -m json.tool | grep -A 30 "kg_documentation_coverage"
```

---

## 📂 Directory Structure

After complete workflow, you should have:

```
tests/artifacts/orchestrator/AbanobEssam19__Test_LMS/
├── README.md                      # ← Generated by README agent
├── api_documentation.yaml         # ← Generated by API agent
├── architecture.mmd               # ← Generated by UML agent
├── class_diagram.mmd              # ← Generated by UML agent
├── kg_entities.json              # ← Exported from Neo4j (for eval)
└── orch_init_full_result.json    # ← (optional) orchestrator metadata
```

---

## 🔄 Complete Example: Start to Finish

```bash
# STEP 1: Verify Neo4j has KG data
python -c "from neo4j import GraphDatabase; import os; from dotenv import load_dotenv; load_dotenv(); driver = GraphDatabase.driver(os.getenv('NEO4J_URI'), auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))); session = driver.session(); result = session.run('MATCH (n:KGNode {repo_id: \$repo}) RETURN count(n)', repo='AbanobEssam19/Test_LMS'); print(f'KG Nodes: {result.single()[0]}'); driver.close()"

# STEP 2: Start multi-agent consumer (Terminal 1)
python app/main.py

# STEP 3: Trigger generation (Terminal 2)
python scripts/trigger_generation.py --owner AbanobEssam19 --repo Test_LMS --type initialize

# STEP 4: Wait for completion (watch Terminal 1 logs)
# Look for: "✅ Task <id> processed and result published"

# STEP 5: Verify artifacts were created
ls -la "tests/artifacts/orchestrator/AbanobEssam19__Test_LMS/"

# STEP 6: Export KG ground truth
python scripts/export_eval_context.py \
  --repo-name "AbanobEssam19/Test_LMS" \
  --artifact-dir "tests/artifacts/orchestrator/AbanobEssam19__Test_LMS"

# STEP 7: Run evaluation
python -m evals.run_evals --repo-filter Test_LMS

# STEP 8: View results
cat evals/output/latest_report.json | python -m json.tool | less
```

---

## ⚠️ Important Notes

### About Neo4j and RabbitMQ

Your `.env` shows:
- **Neo4j**: `neo4j+s://1cc4f6ec.databases.neo4j.io` (Neo4j Aura - cloud hosted)
- **RabbitMQ**: `amqps://axgjfadd:...@shark.rmq.cloudamqp.com` (CloudAMQP - cloud hosted)

**These are NOT localhost!** They are cloud-hosted services, which is correct.

The guide mentions "localhost" only as a common default. Your setup is already using cloud services, which is even better!

### About Repository Codebases

**Q: Should I add repo codebases offline here?**

**A: NO!** The codebase analysis happens in the **indexing pipeline** (separate service), which:
1. Clones repositories from GitHub
2. Analyzes code structure
3. Populates Neo4j

The **multi-agent system** (this repo) only:
1. Reads from Neo4j KG
2. Generates documentation
3. Never touches the actual code files

**You only need:**
- ✅ Neo4j populated with KG data (from indexing pipeline)
- ✅ Multi-agent system running (`app/main.py`)
- ❌ No local code files needed

---

## 🆘 Troubleshooting

### "Knowledge graph unavailable"
```bash
# Test Neo4j connection
python scripts/validate_setup.py

# Check if repo_id exists in KG
python -c "from neo4j import GraphDatabase; import os; from dotenv import load_dotenv; load_dotenv(); driver = GraphDatabase.driver(os.getenv('NEO4J_URI'), auth=(os.getenv('NEO4J_USERNAME'), os.getenv('NEO4J_PASSWORD'))); session = driver.session(); result = session.run('MATCH (n:KGNode) RETURN DISTINCT n.repo_id LIMIT 10'); print('Repos in KG:'); [print(f'  - {r[0]}') for r in result]; driver.close()"
```

### "No artifacts generated"
```bash
# Check orchestrator logs
# Look for errors in app/main.py output

# Verify task was received
# Look for: "⚡ Received task: <id>"

# Check if agents are enabled in config
# Ensure agent_configs in task message enables the agents you want
```

### "entity_recall is 0.0"
```bash
# Ensure kg_entities.json exists
ls "tests/artifacts/orchestrator/<repo>/kg_entities.json"

# Verify it has content
cat "tests/artifacts/orchestrator/<repo>/kg_entities.json" | python -c "import sys, json; data=json.load(sys.stdin); print(f'Nodes: {len(data.get(\"nodes\", []))}'); print(f'Relations: {len(data.get(\"relations\", []))}')"

# Re-export if needed
python scripts/export_eval_context.py --repo-name "<repo_id>" --artifact-dir "tests/artifacts/orchestrator/<repo>"
```

---

## 📚 Related Documentation

- **Quick Start Guide**: `QUICK_START_EVAL.md`
- **Complete Workflow Guide**: `docs/evaluation/EVALUATION_WORKFLOW_GUIDE.md`
- **Evaluation README**: `evals/README.md`
- **System Validation**: Run `python scripts/validate_setup.py`

---

## ✅ Checklist

Before running evaluation, ensure:

- [ ] Indexing pipeline has run and populated Neo4j
- [ ] Neo4j contains KGNode data for your repository
- [ ] Multi-agent system has generated artifacts (README, API, UML)
- [ ] Artifacts exist in `tests/artifacts/orchestrator/<repo>/`
- [ ] `kg_entities.json` has been exported
- [ ] Artifacts directory has at minimum: README.md and kg_entities.json

Then you're ready to run: `python -m evals.run_evals`
