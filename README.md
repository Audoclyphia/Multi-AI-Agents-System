# Multi-AI-Agents-System

A multi-agent documentation generation system powered by LangGraph, orchestrating specialized AI agents to produce README, API, UML, comment, and changelog documentation from code repositories.

![Tests](https://img.shields.io/badge/tests-passing-brightgreen.svg)
![Python](https://img.shields.io/badge/python-3.11+-3776AB.svg?logo=python&logoColor=white)
![LangGraph](https://img.shields.io/badge/LangGraph-0.4+-blue.svg?logo=langchain&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-5.0+-008CC1.svg?logo=neo4j&logoColor=white)
![RabbitMQ](https://img.shields.io/badge/RabbitMQ-3.x-FF6600.svg?logo=rabbitmq&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED.svg?logo=docker&logoColor=white)

## Project Overview

The Multi-AI-Agents-System is a coordinated pipeline of specialized AI agents that generate, validate, and refine software documentation from source code repositories. It leverages a knowledge graph (Neo4j) to maintain structured context about code entities, relationships, and semantics, enabling agents to produce accurate and contextually grounded documentation.

The system is organized around a core orchestrator that dispatches work to domain-specific sub-agents, each responsible for a documentation artifact. A multi-tier QA verification agent evaluates generated output against the knowledge graph, and an evaluation framework provides deterministic quality metrics.

### Main Components

- **Orchestrator** (`app/agents/orchestrator/`) — Core workflow coordinator that classifies intent, schedules agents, and manages state transitions via LangGraph.
- **DocSynthesizer** (`app/agents/DocSynthesizer/`) — Sub-orchestrator that coordinates four documentation sub-agents:
  - **CommentAgent** — Policy-based code comment generation with KG-aware context retrieval.
  - **UMLDiagramAgent** — UML diagram generation (architecture, class, sequence) in Mermaid and PlantUML syntax.
  - **ApiDocumentationAgent** — OpenAPI specification generation for endpoints.
  - **ReadmeAgent** — README documentation generation with incremental update support.
- **QAVerifier** (`app/agents/QAVerifier/`) — Multi-tier quality assurance agent combining deterministic checks and LLM-based judging.
- **ChangelogComposer** (`app/agents/changelogComposer/`) — Generates changelog entries from GitHub commits.
- **Knowledge Graph** (`app/infrastructure/knowledge_graph/`) — Neo4j-backed graph storing code entities, relationships, and semantic summaries.
- **Messaging** (`app/infrastructure/messaging/`) — RabbitMQ service with protobuf serialization for inter-agent communication.
- **Evaluation Framework** (`evals/`) — Deterministic evaluation of documentation quality with metric computation and coverage analysis.

## Features

- **Multi-agent orchestration** — LangGraph-based workflow coordinating specialized agents for different documentation types (README, API, UML, comments, changelogs).
- **Knowledge graph integration** — Neo4j-backed graph stores code entities, relationships, and semantics; agents query it for context during generation.
- **Multi-tier QA verification** — Deterministic checks (entity existence, structural rules, security scanning) combined with LLM-based judging against knowledge graph context, routed through tiers based on scores.
- **UML diagram generation** — Supports architecture, class, and sequence diagrams in Mermaid and PlantUML syntax with syntax validation via Kroki.
- **Incremental documentation** — ReadmeAgent supports patch-based updates using diff application for targeted modifications.
- **Evaluation framework** — Deterministic quality metrics for README, API, UML, changelog, and orchestration results, with coverage analysis against the knowledge graph.
- **Message-based inter-agent communication** — RabbitMQ service with protobuf serialization and reconnection logic for distributed agent coordination.
- **Code example validation** — Dynamic extraction and syntax validation of code snippets across Python, JavaScript, JSON, and shell.
- **Memory management** — Episodic, semantic, and procedural memory support via LangMem for agent learning across runs.
- **Docker deployment** — Multi-stage Dockerfile with dependency caching, non-root user, and health checks.

## Requirements

- **Python 3.11** or higher
- **pip** (Python package manager)
- **Git**
- **Docker** (optional, for containerized deployment)
- **Neo4j 5.0+** — Knowledge graph database (required at runtime)
- **RabbitMQ 3.x** — Message broker (required for inter-agent messaging)
- **PostgreSQL** (optional) — For LangGraph checkpoint persistence and Supabase memory store

### System Dependencies

- `libpq-dev` (build-time) / `libpq5` (runtime) — PostgreSQL client library
- `build-essential`, `gcc` — Native build dependencies (for Docker)

## Installation

### From Source

```bash
# Clone the repository
git clone https://github.com/Audoclyphia/Multi-AI-Agents-System.git
cd Multi-AI-Agents-System

# Install dependencies
pip install -r requirements.txt
```

### Using Docker

```bash
# Build the Docker image
docker build -t multi-ai-agents-system .

# Run the container
docker run -d multi-ai-agents-system
```

The Dockerfile uses a multi-stage build with `uv` for dependency management and runs as a non-root user. The container entry point is `python -m app.main`.

### Verify Installation

```bash
# Run the test suite
pytest
```

## Quick Start

1. **Install dependencies** as described in the [Installation](#installation) section.
2. **Ensure infrastructure services are running** (Neo4j, RabbitMQ).
3. **Run the application**:

```bash
python -m app.main
```

The entry point is `app/main.py`. The system expects a task (typically a protobuf-encoded message) describing the repository and documentation requirements. The orchestrator classifies the intent, dispatches to the appropriate sub-agents, and produces documentation artifacts.

## Usage

### Running the System

The application is started via the module entry point:

```bash
python -m app.main
```

### Core Workflow

The orchestrator processes incoming tasks through the following pipeline:

1. **Intent Classification** — The `intent_classifier` module determines the type of documentation requested.
2. **Agent Scheduling** — The orchestrator dispatches work to the appropriate sub-agent(s) (e.g., `DocSynthesizer`, `ChangelogComposer`).
3. **Documentation Generation** — Sub-agents query the knowledge graph for context and generate documentation using LLM-powered workflows.
4. **QA Verification** — The `QAVerifier` agent validates generated documentation through multi-tier checks.
5. **Metrics Emission** — The `clear_metrics_emitter` tracks latency, cost, reliability, and QA outcomes.

### Evaluation

The evaluation framework provides deterministic quality checks:

```bash
# Run evaluation suite
python -m evals.run_evals
```

Evaluation lanes cover README, API, UML, changelog, and comment quality. Reports are aggregated via `evals/aggregate_reports.py`.

## Additional Documentation

- [System Architecture](ARCHITECTURE.md) - Provides a high-level understanding of the multi-agent system's structure, components, and integration points, essential for developers and users to grasp the system's design and scalability.
- [Contributing Guidelines](CONTRIBUTING.md) - Guidelines for developers to contribute to the project, including setup, testing, code standards, and workflow, which is crucial for open-source collaboration and maintaining code quality in this complex system.