# QA Verifier Agent

The QA Verifier Agent is a tiered runtime verification system that validates the quality and accuracy of generated documentation against the Knowledge Graph (KG). It operates independently of the generation process to prevent contamination — the verifier retrieves its own fresh KG nodes and never uses the generator's retrieved context.

## Overview

The QA Verifier uses a three-tier verification pipeline:

- **Tier 1 (Deterministic, ~10ms)**: Entity existence checks and doc-type structural rules
- **Tier 2 (Embedding + NLI, ~200–500ms)**: Claim decomposition, fresh KG retrieval, and NLI cross-encoder verification
- **Tier 3 (LLM Judge, ~3–5s)**: LLM evaluation using peripheral KG nodes the generator never saw

Each tier can short-circuit the pipeline on hard failures or high confidence, ensuring efficient verification while maintaining thoroughness.

## Key Design Principles

### Anti-Contamination
The verifier NEVER uses the generator's `kg_context` or `retrieved_context`. It always retrieves fresh KG nodes via:
- `kg_vector_search()` for semantic nearest-neighbor queries
- `get_peripheral_nodes()` for sampling nodes at 2-hop distance from the generator's used URIs

### Strategy Pattern
Tier 2 uses the Strategy pattern to support different document types:
- `ChunkedClaimStrategy` for README and prose markdown
- `StructuralApiStrategy` for OpenAPI/Swagger YAML
- `UMLRelationalStrategy` for Mermaid/PlantUML diagrams
- `ChangelogCommitStrategy` for changelog entries
- `SampledCommentStrategy` for code comments

Adding a new doc type requires only one new strategy file and a registry line — no changes to existing code.

### Tiered Routing
- Tier 1 failures immediately return feedback (skip Tiers 2 and 3)
- Tier 2 high confidence (≥90% entailment) skips Tier 3
- Tier 3 is the final arbiter for ambiguous cases

## Quick Start

### Basic Usage

```python
from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent
from app.infrastructure.knowledge_graph.neo4j import Neo4jKG
from app.infrastructure.llm.provider import get_chat_model

# Initialize
llm = get_chat_model()
kg = Neo4jKG(repo_id="my-repo")
verifier = QAVerifierAgent(
    llm=llm,
    requesting_agent=AgentType.DOC_SYNTHESIZER,
    knowledge_graph=kg
)

# Verify a document
result = await verifier.execute(
    document_content="The generated README content...",
    doc_type="readme",
    repository_id="repo://my-repo",
    generated_node_uris=["repo://my-repo/class/AuthService", ...]
)

# Check result
if result.metadata.get("verification_passed"):
    print("✓ Document passed verification")
else:
    print(f"✗ Verification failed: {result.metadata.get('feedback', {}).get('issues')}")
```

### Integration with DocSynthesizer

The DocSynthesizer registers a QA verifier instance and runs it on its sub-agent outputs:

```python
# In DocSynthesizerAgent
doc_synthesizer.register_qa_verifier(
    QAVerifierAgent(llm=llm, requesting_agent=AgentType.DOC_SYNTHESIZER, knowledge_graph=kg)
)
```

The DocSynthesizer's workflow includes `qa_verify_node` and `retry_dispatch_node` for per-sub-agent validation.

### Integration with Orchestrator

The Orchestrator registers a separate QA verifier for changelog verification:

```python
# In OrchestratorAgent
orchestrator.register_qa_verifier(
    QAVerifierAgent(llm=llm, requesting_agent=AgentType.CHANGELOG_GENERATOR, knowledge_graph=kg)
)
```

Note: The orchestrator's QA verifier only verifies changelog content. The DocSynthesizer already handles QA internally for its sub-agents (readme, diagrams, api, comments), so orchestrator-level verification would be redundant.

## Documentation Structure

- **[architecture.md](architecture.md)** — Tiered design, workflow graph, and routing logic
- **[state.md](state.md)** — QAVerifierState, TierResult, and ClaimVerdict schemas
- **[nodes.md](nodes.md)** — Implementation details for all tier nodes
- **[tools.md](tools.md)** — Entity extraction and existence checking utilities
- **[prompts.md](prompts.md)** — LLM prompts for claim decomposition and judgment
- **[strategies.md](strategies.md)** — Strategy pattern and individual strategy implementations
- **[config.md](config.md)** — Runtime configuration and thresholds
- **[integration.md](integration.md)** — Integration with Orchestrator and DocSynthesizer

## Configuration

All thresholds and model names are centralized in `verifier_config.py`:

```python
TIER1_ENTITY_HALLUCINATION_THRESHOLD = 0.25
TIER2_ENTAILMENT_THRESHOLD = 0.65
TIER2_PASS_SCORE = 0.70
TIER2_HIGH_CONFIDENCE = 0.90
TIER3_LLM_PASS_SCORE = 6
LLM_TIMEOUT_SECONDS = 30.0
OVERALL_WEIGHTS = {1: 0.20, 2: 0.45, 3: 0.35}
```

## Testing

Run the QA Verifier test suite:

```bash
pytest tests/qa_verifier/ -v
```

Tests cover:
- Unit tests for each tier
- Strategy-specific tests
- Integration tests for end-to-end workflows
- Mocked KG and LLM for reproducible results

## Recent Improvements

- **Entity matching normalization**: Entity names are now normalized (stripping non-alphanumeric characters) for fuzzy matching across naming conventions (e.g., `AuthService` matches `auth_service`)
- **Embedding model caching**: The SentenceTransformer model for claim deduplication is cached per process to avoid reloading ~22MB on every call
- **LLM timeouts**: All LLM calls now have configurable timeouts to prevent hanging
- **Dead code removal**: Removed unreachable code in `StructuralApiStrategy._parse_api_docs`
