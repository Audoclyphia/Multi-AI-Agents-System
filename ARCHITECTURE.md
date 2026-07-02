# System Architecture

Multi-AI-Agent documentation generation platform built on LangGraph, Neo4j, and RabbitMQ — orchestrating specialized agents to produce README, API, UML, comment, and changelog documentation from repository knowledge graphs.

The Multi-AI-Agents-System coordinates multiple AI agents through a LangGraph-based orchestration layer to generate, validate, and quality-check documentation artifacts. It leverages a Neo4j knowledge graph for repository context, RabbitMQ for inter-agent messaging, and a multi-tier QA verification pipeline to ensure documentation accuracy. The system is designed for deterministic, reproducible documentation generation with structured evaluation and metrics.

## Architecture

The system follows a layered architecture with four primary tiers: **Orchestration**, **Agent Synthesis**, **Infrastructure**, and **Evaluation**. Each tier has distinct responsibilities and communicates through well-defined state schemas and message protocols.

### High-Level System Design

The orchestrator receives documentation tasks, classifies intent, and delegates work to specialized sub-agents via the `DocSynthesizer`. Each sub-agent operates within a LangGraph workflow, retrieving context from the Neo4j knowledge graph, invoking LLMs for generation, and producing structured output. A QA verifier agent performs multi-tier validation before final output is emitted. Metrics are tracked throughout via the CLEAR metrics emitter.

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

### Core Components

| Component | Responsibility | Key Files |
|-----------|---------------|-----------|
| **Orchestrator** | Task intake, intent classification, agent coordination, and pipeline execution | `app/agents/orchestrator/` |
| **DocSynthesizer** | Sub-orchestrator coordinating documentation sub-agents (README, API, UML, Comment, Changelog) | `app/agents/DocSynthesizer/` |
| **QAVerifier** | Multi-tier verification combining deterministic checks and LLM-based judging | `app/agents/QAVerifier/` |
| **Knowledge Graph** | Neo4j-backed repository context store with entity resolution and vector search | `app/infrastructure/knowledge_graph/` |
| **Messaging** | RabbitMQ message broker with protobuf serialization for inter-agent communication | `app/infrastructure/messaging/` |
| **Persistence** | Checkpointing, memory stores, relational DB, and vector store (ChromaDB) | `app/infrastructure/persistence/` |
| **Evaluation** | Deterministic quality metrics, coverage analysis, and LLM-based evaluation lanes | `evals/` |

### Orchestrator Workflow

The orchestrator follows a planner → scheduler → execute pattern. It classifies incoming task intent, builds a plan, schedules sub-agent invocations, and collects results.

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

### Agent Hierarchy

All documentation agents inherit from a common base agent class (`app/agents/base/agent.py`) that provides workflow building, execution with retry logic, token estimation, and cost calculation. The `DocSynthesizerAgent` acts as a sub-orchestrator coordinating the specialized agents.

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

### Specialized Sub-Agents

**CommentAgent** — Policy-based code comment generator using a LangGraph workflow. It retrieves code nodes from the knowledge graph, decides whether comments are needed, resolves comment style, and applies patches via `DiffApplicator`. The workflow supports retry handling and semantic relevance checking.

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

**UMLDiagramAgent** — Generates UML diagrams (architecture, class, sequence) using knowledge graph retrieval and LangGraph workflows. Supports Mermaid and PlantUML syntax with configurable diagram specs. Handles triage, bulk retrieval, fan-out to diagram lanes, syntax checking via Kroki, and sanitization.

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

**ApiDocumentationAgent** — Generates OpenAPI documentation for endpoints using a LangGraph workflow with tools for KG queries, YAML management, and output formatting. Supports add, modify, and delete operations.

**ReadmeAgent** — Generates and updates README documentation using knowledge graph retrieval, structured prompts for full or incremental generation, and applies patches to markdown content.

**ChangelogComposer** — Processes GitHub commits to generate changelog entries with categorization, description generation, and formatting.

### Data Flow

```
Task (protobuf) → Orchestrator → Intent Classification → DocSynthesizer
    ↓
Sub-Agent (e.g., UMLDiagramAgent) → KG Context Retrieval → LLM Generation
    ↓
Output → QAVerifier (multi-tier) → Metrics Emitter → Final Result
```

### Key Design Decisions

- **LangGraph workflows**: Each agent uses a state-machine graph with typed state schemas, enabling deterministic execution and checkpointing.
- **Knowledge graph as single source of truth**: All agents retrieve context from Neo4j, ensuring consistency across documentation types.
- **Multi-tier QA**: Verification combines deterministic checks (entity existence, structural rules, security scanning) with LLM-based judging, routing through tiers based on scores.
- **Protobuf messaging**: Inter-agent communication uses Protocol Buffers for structured serialization, with RabbitMQ as the message broker.
- **Strategy pattern for diagram generation**: UML diagram generation uses abstract base classes (`DiagramPromptBuilder`) with concrete implementations for Mermaid and PlantUML, enabling extensible syntax support.

## Project Structure

```
Multi-AI-Agents-System/
├── app/                              # Application source code
│   ├── agents/                       # All agent implementations
│   │   ├── orchestrator/             # Core orchestrator: intent classification, planning, scheduling
│   │   │   ├── orchestrator_agent.py # Orchestrator agent class
│   │   │   ├── nodes.py              # LangGraph node definitions (planner, scheduler, execute)
│   │   │   ├── state.py              # Orchestrator state schema
│   │   │   ├── intent_classifier.py  # Intent classification logic
│   │   │   ├── clear_metrics_emitter.py # Pipeline metrics tracking
│   │   │   └── prompts.py            # Prompt templates
│   │   ├── DocSynthesizer/           # Sub-orchestrator for documentation generation
│   │   │   ├── doc_synthesizer_agent.py # Sub-orchestrator class
│   │   │   ├── nodes.py              # Core pipeline nodes
│   │   │   ├── state.py              # Shared state definitions (ContextChunk, RepositoryContext, etc.)
│   │   │   ├── graph_tools.py        # KGContext and graph interaction utilities
│   │   │   ├── context_utils.py      # Shared context helpers
│   │   │   ├── kg_optimization_utils.py # KG query optimization
│   │   │   ├── memory_manager.py     # Shared memory manager for hierarchical memories
│   │   │   ├── langmem_manager.py    # LangMem operations (episodic, semantic, procedural)
│   │   │   ├── protobuf_utils.py     # Protobuf task analysis utilities
│   │   │   ├── prompts.py            # Prompt builder functions
│   │   │   ├── tool_utils.py         # Shared tool utilities
│   │   │   ├── user_prompt_handler.py # User prompt handling
│   │   │   ├── CommentAgent/         # Code comment generation agent
│   │   │   │   ├── commentAgent.py   # Agent class and routing
│   │   │   │   ├── nodes.py          # Workflow node functions
│   │   │   │   ├── state.py          # State schema (CommentConfig, CommentAgentState, etc.)
│   │   │   │   └── tools.py          # KG tools, decision engine, patch applicator
│   │   │   ├── UMLDiagramAgent/      # UML diagram generation agent
│   │   │   │   ├── uml_agent.py      # Agent class definition
│   │   │   │   ├── nodes.py          # Pipeline node functions
│   │   │   │   ├── state.py          # State schema (DiagramSpec, UMLDiagramAgentState, etc.)
│   │   │   │   ├── checker.py        # Mermaid syntax checking (mmdc, Kroki, heuristics)
│   │   │   │   ├── sanitize.py       # Mermaid diagram sanitization
│   │   │   │   ├── tracer.py         # Pipeline tracing and observability
│   │   │   │   ├── context_processing.py # Context digest utilities
│   │   │   │   ├── generators/       # Diagram generation strategies
│   │   │   │   │   ├── base.py       # Abstract DiagramPromptBuilder
│   │   │   │   │   ├── mermaid.py    # Mermaid syntax generator
│   │   │   │   │   ├── plantuml.py   # PlantUML syntax generator
│   │   │   │   │   ├── architecture.py # Architecture diagram strategy
│   │   │   │   │   ├── class_.py     # Class diagram strategy
│   │   │   │   │   ├── sequence.py   # Sequence diagram strategy
│   │   │   │   │   └── lane_graph.py # Per-diagram lane subgraph
│   │   │   │   └── prompts/          # Prompt templates for UML generation
│   │   │   ├── apiAgent/             # API documentation agent
│   │   │   │   ├── api_agent.py      # Agent class
│   │   │   │   ├── nodes.py          # Workflow nodes (process_deletes, query_kg, llm_processing, reflector, output)
│   │   │   │   ├── state.py          # State schema (ApiAgentState, EndpointData, etc.)
│   │   │   │   ├── tools.py          # YAML, KG, output formatter tools
│   │   │   │   └── prompts.py        # System and generation prompts
│   │   │   └── readmeAgent/          # README generation agent
│   │   │       ├── readme_agent.py   # Agent class
│   │   │       ├── nodes.py          # Workflow nodes
│   │   │       ├── state.py          # State schema (ReadmeConfig, ReadmeAgentState, etc.)
│   │   │       ├── context_processing.py # Context processing
│   │   │       ├── patch_utils.py    # Patch application utilities
│   │   │       ├── prompts.py        # Prompt templates
│   │   │       └── schemas.py        # Data schemas
│   │   ├── QAVerifier/               # Multi-tier QA verification agent
│   │   │   ├── qa_verifier_agent.py  # Agent class
│   │   │   ├── nodes.py              # Main node definitions
│   │   │   ├── nodes_tier1.py        # Tier 1: deterministic checks
│   │   │   ├── nodes_tier2.py        # Tier 2: structural validation
│   │   │   ├── nodes_tier3.py        # Tier 3: LLM-based judging
│   │   │   ├── state.py              # State schema
│   │   │   ├── tools.py              # Verification tools
│   │   │   ├── verifier_config.py    # Configuration
│   │   │   ├── prompts.py            # Prompt templates
│   │   │   └── strategies/           # Verification strategies
│   │   │       ├── base.py           # Abstract strategy base
│   │   │       ├── api.py            # API doc verification
│   │   │       ├── changelog.py      # Changelog verification
│   │   │       ├── uml_relational.py # UML relational verification
│   │   │       ├── chunked_claim.py  # Chunked claim verification
│   │   │       ├── _nli.py           # NLI-based verification
│   │   │       └── registry.py       # Strategy registry
│   │   ├── changelogComposer/        # Changelog generation agent
│   │   ├── base/                     # Base agent abstract class
│   │   │   └── agent.py              # BaseAgent with workflow building, retry, cost calculation
│   │   └── common/                   # Shared utilities
│   │       └── heuristics.py         # Common heuristics
│   ├── config/                       # Application configuration
│   │   ├── settings.py               # Application settings
│   │   └── logging.py                # Structured logging
│   ├── domain/                       # Domain models and enums
│   │   ├── entities/                 # Core entities (Documentation, File, Repository, Task)
│   │   ├── enums/                    # Enumerations
│   │   │   ├── agent_type.py         # AgentType enum
│   │   │   ├── doc_type.py           # DocumentationType, OutputFormat enums
│   │   │   ├── task_type.py          # TaskType, TaskStatus, DocumentationSection enums
│   │   │   └── KG_Schema/            # Knowledge graph schema (Node, Relation models)
│   │   └── value_objects/            # Value objects (FileChange)
│   ├── infrastructure/               # Infrastructure layer
│   │   ├── knowledge_graph/          # Neo4j knowledge graph implementation
│   │   │   ├── neo4j.py              # Connection, schema, Cypher queries
│   │   │   ├── provider.py           # KG provider
│   │   │   ├── queries.py            # Query definitions
│   │   │   └── entity_resolution.py  # Entity resolution
│   │   ├── llm/                      # LLM provider abstraction
│   │   │   ├── provider.py           # LLM provider setup
│   │   │   └── models.py             # Model definitions
│   │   ├── messaging/                # Inter-agent messaging
│   │   │   ├── rabbitmq/             # RabbitMQ broker service
│   │   │   │   └── service.py        # Connection, publish, consumer loops
│   │   │   └── protobuf/             # Protobuf serialization
│   │   │       ├── mapper.py         # Bidirectional mapping (protobuf ↔ domain)
│   │   │       └── generated/        # Generated protobuf code
│   │   └── persistence/              # Data persistence
│   │       ├── knowledge_graph/      # KG persistence service
│   │       │   └── neo4j_service.py  # Neo4j service implementation
│   │       ├── relational_db/        # Relational database services
│   │       │   ├── database_service.py
│   │       │   ├── document_store.py
│   │       │   └── repository_store.py
│   │       ├── vectorstore/          # ChromaDB vector store
│   │       │   └── chroma_store.py   # CRUD, similarity search
│   │       ├── checkpoint.py         # Checkpointing (memory, Postgres)
│   │       ├── memory_store.py       # Memory store
│   │       ├── store_wiring.py       # Store factory and wiring
│   │       └── supabase_memory_store.py # Supabase-backed memory store
│   └── main.py                       # Application entry point
├── evals/                            # Evaluation and metrics
│   ├── lanes/                        # Evaluation lanes
│   │   ├── base_lane.py              # Base lane class
│   │   ├── section_validator.py      # Section quality checks
│   │   ├── actionability_validator.py # Actionability evaluation
│   │   ├── example_validator.py      # Code example validation
│   │   ├── llm_judge.py             # LLM-based evaluation
│   │   ├── doc_rubrics.py           # Documentation rubrics
│   │   ├── doc_classifier.py        # Document type classification
│   │   ├── test_readme_quality.py   # README quality tests
│   │   ├── test_api_quality.py      # API doc quality tests
│   │   ├── test_uml_quality.py      # UML diagram quality tests
│   │   ├── test_changelog_quality.py # Changelog quality tests
│   │   └── test_comments_quality.py # Comment quality tests
│   ├── schemas/                      # Evaluation schemas
│   │   └── clear_metrics_schema.py  # CLEAR metrics schema
│   ├── metrics.py                    # Metric computations
│   ├── rubrics.py                    # Scoring rubrics
│   ├── kg_coverage.py               # Knowledge graph coverage analysis
│   ├── run_evals.py                 # CLI entry point for evaluation
│   ├── aggregate_reports.py         # Report aggregation
│   └── sensitivity_analysis.py      # Monte Carlo sensitivity analysis
├── Dockerfile                        # Container build (Python 3.11, uv, multi-stage)
└── requirements.txt                  # Python dependencies
```

### Key Architectural Patterns

- **LangGraph state machines**: Each agent defines a typed state schema and a graph of nodes. Nodes are Python functions that transform state, enabling deterministic execution and checkpointing.
- **Strategy pattern**: Diagram generation uses `DiagramPromptBuilder` (abstract base) with concrete implementations (`MermaidGenerator`, `PlantUMLGenerator`), registered via `STRATEGY_REGISTRY` and `PROMPT_BUILDER_REGISTRY`.
- **Multi-tier QA**: Verification routes through tiers based on scores — Tier 1 (deterministic checks), Tier 2 (structural validation), Tier 3 (LLM-based judging) — merging results into a weighted verdict.
- **Memory hierarchy**: The memory manager supports episodic, semantic, and procedural memory via LangMem, with hierarchical read/write operations and user preference storage.
- **Protobuf messaging**: RabbitMQ handles inter-agent communication with protobuf serialization, supporting both synchronous and asynchronous consumer loops with reconnection logic.