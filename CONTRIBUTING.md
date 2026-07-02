# Contributing Guidelines

Contribution standards, development setup, and testing procedures for the Multi-AI-Agents-System.

The Multi-AI-Agents-System is a Python-based multi-agent framework for automated documentation generation. It uses LangGraph workflows to coordinate specialized agents — including README, API, UML diagram, comment, and changelog agents — backed by a Neo4j knowledge graph, vector stores, and message broker infrastructure. Contributors can extend agents, improve evaluation lanes, or enhance the orchestration pipeline. For a detailed architectural overview, see [System Architecture](ARCHITECTURE.md).

## Overview

The system is organized around a core orchestrator that dispatches documentation tasks to sub-agents within the `DocSynthesizer` module. Each agent (CommentAgent, UMLDiagramAgent, apiAgent, readmeAgent, changelogComposer) follows a LangGraph-based workflow pattern with defined state schemas, node functions, and tools. A multi-tier QA verifier (`QAVerifier`) validates generated documentation against the knowledge graph.

Key architectural components:

<!-- diagram_key: architecture_system_architecture -->
```mermaid
flowchart TB
    %% Client tier
    client([Client]) -->|HTTP| api_gateway{{API Gateway}}
    %% source: context 4 (Dockerfile, requirements.txt - FastAPI entry point)

    subgraph Orchestration_Tier [Orchestration Tier]
        api_gateway --> orchestrator[Orchestrator]
        %% source: context 2 (Cluster_0 - orchestrator workflow)
    end

    subgraph Agent_Tier [Agent Tier]
        orchestrator --> doc_synthesizer[DocSynthesizer]
        orchestrator --> qa_verifier[QAVerifier]
        orchestrator --> changelog_composer[ChangelogComposer]
        %% source: context 2 (Cluster_0 - orchestrator coordinates agents)
        
        %% DocSynthesizer sub-agents
        doc_synthesizer --> comment_agent[CommentAgent]
        doc_synthesizer --> uml_agent[UMLDiagramAgent]
        doc_synthesizer --> api_agent[apiAgent]
        doc_synthesizer --> readme_agent[readmeAgent]
        %% source: context 2 (Cluster_3 - CommentAgent, Cluster_13 - UMLDiagramAgent, Cluster_9 - apiAgent, Cluster_4 - readmeAgent)
        %% source: context 3 (DocSynthesizer submodules)
    end

    subgraph Infrastructure_Tier [Infrastructure Tier]
        %% Messaging (RabbitMQ)
        orchestrator -.->|Messaging| rabbitmq{{RabbitMQ}}
        doc_synthesizer -.->|Messaging| rabbitmq
        qa_verifier -.->|Messaging| rabbitmq
        changelog_composer -.->|Messaging| rabbitmq
        %% source: context 2 (Cluster_16 - RabbitMQ service)

        %% Knowledge Graph
        doc_synthesizer -->|KG Queries| knowledge_graph[(Knowledge Graph)]
        qa_verifier -->|KG Queries| knowledge_graph
        changelog_composer -->|KG Queries| knowledge_graph
        %% source: context 2 (Cluster_12, Cluster_23 - knowledge graph, Cluster_39 - KG optimization)
        knowledge_graph --> neo4j[(Neo4j)]
        %% source: context 2 (Cluster_12 - Neo4j implementation)

        %% Persistence
        rabbitmq --> persistence[(Persistence)]
        %% source: context 2 (Cluster_5 - persistence via Supabase, Cluster_41 - checkpointers)

        %% LLM Provider
        doc_synthesizer -->|LLM Calls| llm_provider[LLM Provider]
        qa_verifier -->|LLM Calls| llm_provider
        changelog_composer -->|LLM Calls| llm_provider
        %% source: context 2 (Cluster_0 - LLM provider setup)
        %% source: context 4 (requirements.txt - langchain, langgraph, etc.)
    end

    subgraph Evaluation_Tier [Evaluation Tier]
        evals[Evals] -.->|Evaluation| doc_synthesizer
        evals -.->|Evaluation| qa_verifier
        evals -.->|Evaluation| changelog_composer
        %% source: context 2 (Cluster_1 - evaluation system, Cluster_6 - evaluation lanes)
        %% source: context 3 (evals module hierarchy)
    end

    %% Legend
    %% Solid arrow: Direct call or data flow
    %% Dotted arrow: Asynchronous messaging or evaluation
```

<!-- diagram_key: class_agent_hierarchy_and_relationships -->
```mermaid
classDiagram
    direction TB

    namespace base {
        class BaseAgent {
            <<Abstract>>
            +build_workflow()* : StateGraph
            +execute()* : AgentResult
            +estimate_tokens()* : int
            +calculate_cost()* : float
        }
    }

    namespace DocSynthesizer {
        class DocSynthesizerAgent {
            +build_workflow() : StateGraph
            +execute() : AgentResult
        }

        class CommentAgent {
            +build_workflow() : StateGraph
            +execute() : AgentResult
        }

        class UMLDiagramAgent {
            +build_workflow() : StateGraph
            +execute() : AgentResult
        }

        class apiAgent {
            +build_workflow() : StateGraph
            +execute() : AgentResult
        }

        class readmeAgent {
            +build_workflow() : StateGraph
            +execute() : AgentResult
        }

        class DocSynthesizerState {
            <<State>>
        }

        class CommentAgentState {
            <<State>>
        }

        class UMLDiagramAgentState {
            <<State>>
        }

        class apiAgentState {
            <<State>>
        }

        class readmeAgentState {
            <<State>>
        }

        class CommentAgentTools {
            <<Tools>>
        }

        class UMLDiagramAgentTools {
            <<Tools>>
        }

        class apiAgentTools {
            <<Tools>>
        }

        class readmeAgentTools {
            <<Tools>>
        }

        class DiffApplicator {
            +apply_diff(original_content: str, diff_str: str) : Optional[str]
        }
    }

    namespace UMLDiagramAgent_generators {
        class BaseGenerator {
            <<Abstract>>
        }

        class ClassGenerator {
            +generate()* : str
        }

        class ArchitectureGenerator {
            +generate()* : str
        }

        class SequenceGenerator {
            +generate()* : str
        }

        class MermaidGenerator {
            +generate()* : str
        }

        class PlantUMLGenerator {
            +generate()* : str
        }
    }

    namespace orchestrator {
        class OrchestratorAgent {
            +build_workflow() : StateGraph
            +execute() : AgentResult
        }

        class OrchestratorState {
            <<State>>
        }
    }

    namespace domain {
        class FileChangeStatus {
            <<Enumeration>>
            ADDED
            MODIFIED
            DELETED
            RENAMED
            COPIED
        }

        class Node {
            <<PydanticModel>>
            uri: str
        }

        class AgentType {
            <<Enumeration>>
        }

        class TaskType {
            <<Enumeration>>
        }
    }

    %% Relationships - Inheritance
    BaseAgent <|-- DocSynthesizerAgent : inherits
    BaseAgent <|-- OrchestratorAgent : inherits

    %% DocSynthesizerAgent inherits from BaseAgent (already shown above)
    DocSynthesizerAgent <|-- CommentAgent : inherits
    DocSynthesizerAgent <|-- UMLDiagramAgent : inherits
    DocSynthesizerAgent <|-- apiAgent : inherits
    DocSynthesizerAgent <|-- readmeAgent : inherits

    %% Relationships - Composition (agents have states)
    DocSynthesizerAgent *-- DocSynthesizerState : has
    CommentAgent *-- CommentAgentState : has
    UMLDiagramAgent *-- UMLDiagramAgentState : has
    apiAgent *-- apiAgentState : has
    readmeAgent *-- readmeAgentState : has
    OrchestratorAgent *-- OrchestratorState : has

    %% Relationships - Composition (agents have tools)
    CommentAgent *-- CommentAgentTools : has
    UMLDiagramAgent *-- UMLDiagramAgentTools : has
    apiAgent *-- apiAgentTools : has
    readmeAgent *-- readmeAgentTools : has

    %% Relationships - Association (agents use tools)
    CommentAgentTools --> DiffApplicator : uses

    %% Relationships - Composition (UMLDiagramAgent uses generators)
    UMLDiagramAgent *-- BaseGenerator : has

    %% Relationships - Inheritance (generators)
    BaseGenerator <|-- ClassGenerator : inherits
    BaseGenerator <|-- ArchitectureGenerator : inherits
    BaseGenerator <|-- SequenceGenerator : inherits
    BaseGenerator <|-- MermaidGenerator : inherits
    BaseGenerator <|-- PlantUMLGenerator : inherits

    %% Relationships - Association (Orchestrator uses DocSynthesizer)
    OrchestratorAgent --> DocSynthesizerAgent : orchestrates

    %% Relationships - Association (agents use domain entities)
    CommentAgent ..> FileChangeStatus : uses
    UMLDiagramAgent ..> Node : uses
    apiAgent ..> Node : uses
    readmeAgent ..> Node : uses
    DocSynthesizerAgent ..> AgentType : uses
    DocSynthesizerAgent ..> TaskType : uses
```

The orchestrator coordinates sub-agents through a structured workflow:

<!-- diagram_key: sequence_core_orchestrator_workflow -->
```mermaid
sequenceDiagram
    %% Core Orchestrator Workflow Sequence Diagram
    %% Based on Cluster_0: Orchestrator module and DocSynthesizer interactions
    participant TaskSource as "Task Source"
    participant Orch as "OrchestratorAgent"
    participant Intent as "IntentClassifier"
    participant Doc as "DocSynthesizer"
    participant QA as "QAVerifier"
    participant Metrics as "CLEARMetricsEmitter"
    
    Note over Orch: source: Cluster_0 - Orchestrator workflow
    TaskSource->>+Orch: receiveTask(task)
    Orch->>+Intent: classifyIntent(task)
    Intent-->>-Orch: intent_type
    
    alt intent_type == "doc_synthesis"
        Orch->>+Doc: executeSynthesis(task)
        Doc->>Doc: retrieveKnowledgeGraphContext()
        Doc->>Doc: processWithSubAgents()
        Doc-->>-Orch: synthesisResult
        
        Orch->>+QA: verifyDocumentation(synthesisResult)
        QA->>QA: runVerificationStrategies()
        QA-->>-Orch: verificationReport
        
        Orch->>+Metrics: emitMetrics(synthesisResult, verificationReport)
        Metrics-->>-Orch: metricsSent
    else
        Orch->>Orch: handleOtherIntent()
    end
    
    Orch-->>-TaskSource: finalResult
```

Individual agents follow their own LangGraph workflows:

<!-- diagram_key: sequence_commentagent_workflow -->
```mermaid
sequenceDiagram
    autonumber
    %% Participants grounded in Cluster_3 (CommentAgent system)
    participant CommentAgent as "CommentAgent" %% source: cluster_3
    participant KG as "KnowledgeGraph" %% source: cluster_3, graph_tools.py
    participant MemoryManager as "MemoryManager" %% source: cluster_3, memory_manager.py
    participant LLM as "LLMProvider" %% source: infrastructure/llm/provider.py
    participant DiffApplicator as "DiffApplicator" %% source: commentAgent/tools.py

    Note over CommentAgent: Workflow: node resolution#59; memory retrieval#59; batch processing#59; comment generation#59; quality assurance %% source: cluster_3

    %% Node resolution & context retrieval
    CommentAgent->>+KG: retrieve_context(nodes)
    KG-->>-CommentAgent: context_data

    %% Memory retrieval
    CommentAgent->>+MemoryManager: retrieve_memory(context)
    MemoryManager-->>-CommentAgent: memory_data

    %% Batch processing & comment generation
    loop Batch Processing
        CommentAgent->>+LLM: generate_comments(batch_context)
        Note over LLM: Generate code comments %% source: cluster_3
        LLM-->>-CommentAgent: comments
    end

    %% Quality assurance & diff application
    loop For each file
        CommentAgent->>+DiffApplicator: apply_diff(original, comment_diff)
        DiffApplicator-->>-CommentAgent: patched_content
    end

    Note over CommentAgent: Returns final documentation with comments %% source: cluster_3
```

<!-- diagram_key: sequence_umldiagramagent_workflow -->
```mermaid
sequenceDiagram
    %% UMLDiagramAgent Workflow Sequence Diagram
    %% Based on repository context: Clusters 13, 14, 20, 35-38

    box "Client"
        actor User as "User/Orchestrator"
    end
    box "Orchestrator"
        participant UMLAgent as "UMLDiagramAgent"
    end
    box "Processing"
        participant ContextProc as "ContextProcessing"
        participant Generator as "DiagramGenerator"
        participant Validator as "Checker"
        participant Fixer as "Sanitize"
        participant Renderer as "Renderer"
    end

    %% Step 1: Context Retrieval
    User->>+UMLAgent: generate_diagram(spec)
    UMLAgent->>+ContextProc: retrieve_context(spec)
    %% Source: Cluster_13 - Knowledge graph retrieval
    %% Source: Cluster_20 - Context retrieval functions
    ContextProc-->>-UMLAgent: context_data

    %% Step 2: Diagram Generation
    UMLAgent->>+Generator: generate_diagram(context, diagram_type)
    %% Source: Cluster_14 - Mermaid/PlantUML syntax generation
    %% Source: Cluster_36-38 - Architecture/Sequence/Class strategies
    alt diagram_type == "mermaid"
        Generator->>Generator: build_mermaid_prompt(context)
        Generator-->>UMLAgent: mermaid_diagram
    else diagram_type == "plantuml"
        Generator->>Generator: build_plantuml_prompt(context)
        Generator-->>UMLAgent: plantuml_diagram
    end

    %% Step 3: Validation
    UMLAgent->>+Validator: validate_diagram(diagram)
    %% Source: Cluster_14 - Syntax checking via Kroki
    %% Source: Cluster_20 - Validation functions
    Validator-->>-UMLAgent: validation_result

    %% Step 4: Syntax Fixing (if needed)
    alt validation_result == "invalid"
        UMLAgent->>+Fixer: fix_syntax(diagram)
        %% Source: Cluster_14 - Sanitization and syntax fixing
        %% Source: Cluster_18 - Mermaid diagram syntax fixing
        Fixer-->>-UMLAgent: fixed_diagram

        %% Re-validate after fixing
        UMLAgent->>+Validator: validate_diagram(fixed_diagram)
        Validator-->>-UMLAgent: validation_result
    end

    %% Step 5: Rendering Check
    UMLAgent->>+Renderer: check_rendering(diagram)
    %% Source: Cluster_14 - Syntax checking via Kroki
    Renderer-->>-UMLAgent: render_result

    %% Step 6: Return Result
    UMLAgent-->>-User: diagram_result

    %% Note about strategies
    note over UMLAgent,Generator: Strategies: Architecture (Cluster_36), Sequence (Cluster_37), Class (Cluster_38)
    note over UMLAgent,Validator: Validation includes syntax checks and rendering verification
```

## Development

### Prerequisites

- Python 3.11
- Docker (for containerized deployment)
- Neo4j instance (for knowledge graph)
- RabbitMQ instance (for message broker)
- ChromaDB (for vector store)
- PostgreSQL (for persistence, optional)

### Environment Setup

Clone the repository and install dependencies:

```bash
git clone https://github.com/Audoclyphia/Multi-AI-Agents-System.git
cd Multi-AI-Agents-System

# Create virtual environment
python -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
```

The project uses `uv` for dependency management in Docker builds. To build the Docker image:

```bash
docker build -t multi-ai-agents-system .
```

The Dockerfile uses a multi-stage build with `python:3.11-slim` as the base image. The application runs as a non-root user and is started via `python -m app.main`.

### Project Structure

The codebase follows a layered architecture:

| Layer | Path | Purpose |
|-------|------|---------|
| Agents | `app/agents/` | LangGraph-based agent implementations |
| Domain | `app/domain/` | Entities, enums, and value objects |
| Infrastructure | `app/infrastructure/` | Knowledge graph, LLM, messaging, persistence |
| Config | `app/config/` | Settings and logging |
| Evaluation | `evals/` | Quality evaluation lanes and metrics |

The agent hierarchy is organized as follows:

- **Orchestrator** (`app/agents/orchestrator/`) — Top-level coordinator
- **DocSynthesizer** (`app/agents/DocSynthesizer/`) — Sub-orchestrator for documentation agents
  - **CommentAgent** — Policy-based code comment generation
  - **UMLDiagramAgent** — UML diagram generation (Mermaid/PlantUML)
  - **apiAgent** — API documentation generation (OpenAPI)
  - **readmeAgent** — README documentation generation
- **QAVerifier** (`app/agents/QAVerifier/`) — Multi-tier quality assurance
- **changelogComposer** (`app/agents/changelogComposer/`) — Changelog generation

### Code Style

- Python 3.11 compatible code
- Pydantic models for data structures and state schemas
- Type hints required for all public functions and classes
- LangGraph node functions should be pure and stateless where possible

### Dependencies

Key dependencies from `requirements.txt`:

- **LangChain/LangGraph**: `langchain`, `langgraph`, `langchain-openai`, `langchain-huggingface`
- **Knowledge Graph**: `neo4j`, `langchain_neo4j`
- **Vector Store**: `chromadb`
- **Messaging**: `pika`, `aio-pika`
- **ML/Embeddings**: `sentence-transformers`, `transformers`
- **Serialization**: `protobuf`
- **Web Framework**: `fastapi`, `uvicorn`
- **Testing**: `pytest`, `pytest-cov`, `pytest-xdist`, `pytest-asyncio`

## Testing

### Running Tests

The project uses `pytest` as the test framework. Tests are located in the `evals/` directory and follow a lane-based evaluation structure.

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov=evals

# Run specific test file
pytest evals/lanes/test_readme_quality.py

# Run tests in parallel
pytest -n auto
```

### Test Structure

Tests are organized in `evals/lanes/` and cover quality evaluation for each documentation type:

| Test File | Coverage Area |
|-----------|---------------|
| `test_readme_quality.py` | README documentation quality |
| `test_api_quality.py` | API documentation quality |
| `test_uml_quality.py` | UML diagram quality |
| `test_changelog_quality.py` | Changelog quality |
| `test_comments_quality.py` | Code comment quality |
| `test_clear_metrics.py` | CLEAR metrics evaluation |

### Evaluation Lanes

The evaluation system uses lane-based validators:

- **Section Validator** (`section_validator.py`) — Validates section quality
- **Actionability Validator** (`actionability_validator.py`) — Evaluates actionable tasks
- **Example Validator** (`example_validator.py`) — Validates code examples
- **LLM Judge** (`llm_judge.py`) — LLM-based evaluation
- **KG Coverage** (`kg_coverage.py`) — Knowledge graph coverage analysis

### Writing New Tests

When adding tests, follow these conventions:

1. Place tests in `evals/lanes/` with the `test_` prefix
2. Use `conftest.py` for shared fixtures (including LLM health checks and OpenRouter configuration)
3. Use `pytest-asyncio` for async test cases
4. Leverage `pytest-xdist` for parallel execution

```python
import pytest

def test_section_quality():
    """Test that generated sections meet quality standards."""
    # Arrange
    section_content = "..."

    # Act
    result = validate_section(section_content)

    # Assert
    assert result.is_valid
    assert result.score >= 0.7
```

## Contributing

### Workflow

1. Fork the repository
2. Create a feature branch from `main`
3. Implement changes with appropriate tests
4. Ensure all tests pass before submitting
5. Submit a pull request with a clear description

### Branch Naming

Use descriptive branch names:

- `feature/add-new-agent-type`
- `fix/uml-diagram-sanitization`
- `refactor/orchestrator-state-management`

### Commit Messages

Follow conventional commit format:

```
<type>(<scope>): <description>

Types: feat, fix, refactor, docs, test, chore
Scope: orchestrator, DocSynthesizer, QAVerifier, evals, etc.
```

Examples:

```
feat(UMLDiagramAgent): add PlantUML support
fix(CommentAgent): handle empty code snippets
refactor(orchestrator): improve intent classification
test(evals): add coverage for changelog quality
```

### Pull Request Guidelines

- Include a description of changes and motivation
- Reference related issues if applicable
- Ensure CI passes (tests, linting)
- Add tests for new functionality
- Update documentation if behavior changes

### Code Review

All contributions require review before merging. Reviewers will check:

- Code quality and consistency
- Test coverage for new features
- Documentation completeness
- Compatibility with existing architecture

### Reporting Issues

Report issues via the repository's issue tracker. Include:

- Reproduction steps
- Expected vs. actual behavior
- Environment details (Python version, OS)
- Relevant logs or error messages

### Architecture Reference

For detailed architectural information, including component relationships and integration points, refer to the [System Architecture](ARCHITECTURE.md) documentation.