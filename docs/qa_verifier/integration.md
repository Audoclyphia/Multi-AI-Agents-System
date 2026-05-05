# Integration

The QA Verifier Agent integrates with two main systems: the DocSynthesizer (for sub-agent verification) and the Orchestrator (for changelog verification).

## DocSynthesizer Integration

The DocSynthesizer is a sub-orchestrator that coordinates documentation sub-agents (readme, diagrams, api, comments). It includes its own QA verification workflow for each sub-agent.

### Registration

The DocSynthesizer registers a QA verifier instance during initialization:

```python
# In DocSynthesizerAgent
from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent

doc_synthesizer.register_qa_verifier(
    QAVerifierAgent(
        llm=llm,
        requesting_agent=AgentType.DOC_SYNTHESIZER,
        knowledge_graph=kg
    )
)
```

The verifier is stored as an instance variable and injected into node configurations.

### Workflow Integration

The DocSynthesizer's LangGraph workflow includes QA verification nodes:

```python
wf.add_node("qa_verify", qa_verify_node)
wf.add_node("retry_dispatch", retry_dispatch_node)
```

The workflow routes to QA verification after sub-agent execution:
```python
wf.add_conditional_edges("sub_agent_dispatch", _route_after_sub_agent, {
    "qa_verify": "qa_verify",
    "assemble": "assemble"
})
```

### `qa_verify_node`

**File**: `app/agents/DocSynthesizer/nodes.py`

Executes the QA verifier on a sub-agent's output.

#### Logic
1. Extract the sub-agent's result from state
2. Extract document content and metadata
3. Call the QA verifier's `execute()` method
4. Process the verification result
5. Update state with QA metadata

#### State Update
```python
state.update({
    "qa_verified": verification_passed,
    "qa_retry_count": state.get("qa_retry_count", 0) + 1,
    "qa_result": result.metadata,
})
```

### `retry_dispatch_node`

**File**: `app/agents/DocSynthesizer/nodes.py`

Handles retry logic when QA verification fails.

#### Logic
1. Check if verification passed
2. If passed: route to assembly
3. If failed and retry count < max: route back to sub-agent for regeneration
4. If failed and retry count >= max: route to assembly with failure flag

#### Retry Configuration
```python
MAX_QA_RETRIES = 2  # Maximum number of retries per sub-agent
```

### Sub-Agent Coverage

The DocSynthesizer runs QA verification on all its sub-agents:

| Sub-Agent | Doc Type | Strategy Used |
|-----------|----------|---------------|
| ReadmeAgent | `readme` | ChunkedClaimStrategy |
| UMLDiagramAgent | `uml` | UMLRelationalStrategy |
| ApiDocumentationAgent | `api` | StructuralApiStrategy |
| CommentAgent | `comments` | ChunkedClaimStrategy (fallback) |

### Anti-Contamination in DocSynthesizer

The DocSynthesizer passes the following to the QA verifier:
- `document_content`: The generated documentation
- `generated_node_uris`: URIs the sub-agent retrieved
- `doc_type`: The document type for strategy dispatch
- `repository_id`: Repository identifier

The verifier retrieves fresh KG nodes independently, ensuring no contamination from the sub-agent's retrieval context.

## Orchestrator Integration

The Orchestrator registers a separate QA verifier instance for changelog verification.

### Registration

The Orchestrator registers a QA verifier during initialization:

```python
# In OrchestratorAgent
from app.agents.QAVerifier.qa_verifier_agent import QAVerifierAgent

orchestrator.register_qa_verifier(
    QAVerifierAgent(
        llm=llm,
        requesting_agent=AgentType.CHANGELOG_GENERATOR,
        knowledge_graph=kg
    )
)
```

### Changelog-Only Scope

**Important**: The Orchestrator's QA verifier only verifies changelog content, not DocSynthesizer outputs.

**Rationale**: The DocSynthesizer is a sub-orchestrator, not a generator itself. It already handles QA internally for each of its sub-agents (readme, diagrams, api, comments) via `qa_verify_node` and `retry_dispatch_node`. Running orchestrator-level QA on DocSynthesizer outputs would be redundant because those outputs are exactly the already-verified results of its sub-agents.

The Orchestrator only needs separate QA for the ChangelogComposer, which is not part of the DocSynthesizer pipeline.

### `_run_qa_verifier`

**File**: `app/agents/orchestrator/nodes.py`

Executes the QA verifier on changelog output.

#### Logic
1. Extract changelog content from the ChangelogComposer result
2. Call the QA verifier's `execute()` method with `doc_type="changelog"`
3. Process the verification result
4. Update orchestrator state with QA metadata

#### Implementation
```python
async def _run_qa_verifier(state, config):
    qa_verifier = config["configurable"].get("qa_verifier")
    changelog_result = state.get("changelog_result")

    if not qa_verifier or not changelog_result:
        return {"qa_verification": {"passed": True, "score": 1.0}}

    content = changelog_result.get("content", "")
    generated_uris = changelog_result.get("generated_node_uris", [])

    result = await qa_verifier.execute(
        document_content=content,
        doc_type="changelog",
        repository_id=state.get("repository_id"),
        generated_node_uris=generated_uris,
    )

    verification_passed = result.metadata.get("verification_passed", True)
    overall_score = result.metadata.get("overall_score", 1.0)

    return {
        "qa_verification": {
            "passed": verification_passed,
            "score": overall_score,
            "issues": result.metadata.get("feedback", {}).get("issues", []),
        }
    }
```

### Orchestrator Workflow Integration

The QA verifier is called in the Orchestrator's workflow after changelog generation:

```python
wf.add_node("changelog_qa", _run_qa_verifier)
wf.add_edge("changelog_compose", "changelog_qa")
wf.add_edge("changelog_qa", "status")
```

## Main Wiring

**File**: `app/main.py`

The main entry point wires up all agents and their QA verifiers.

### Agent Initialization

```python
# Initialize LLM and KG
llm = get_chat_model()
kg = Neo4jKG(repo_id=repo_id)

# Create DocSynthesizer with QA verifier
doc_synthesizer = DocSynthesizerAgent(llm=llm, kg=kg)
doc_synthesizer.register_qa_verifier(
    QAVerifierAgent(llm=llm, requesting_agent=AgentType.DOC_SYNTHESIZER, knowledge_graph=kg)
)

# Create Orchestrator with QA verifier
orchestrator = OrchestratorAgent(llm=llm, kg=kg)
orchestrator.register_qa_verifier(
    QAVerifierAgent(llm=llm, requesting_agent=AgentType.CHANGELOG_GENERATOR, knowledge_graph=kg)
)
```

### Shared Resources

Both QA verifier instances share:
- **Same LLM**: The same chat model instance (acceptable for most use cases)
- **Same KG**: The same Neo4jKG instance (critical for consistency)
- **Different state**: Each verifier maintains its own state (no cross-contamination)

### Caching Considerations

The NLI model and embedding model are cached per process via module-level singletons:
- `_nli.py`: NLI cross-encoder cached in `_nli_model`
- `chunked_claim.py`: SentenceTransformer cached in `_embedding_model`

Since both verifier instances run in the same process, they share these cached models, improving performance.

## State Flow Diagram

```
┌─────────────────────────────────────────────────────────────┐
│ DocSynthesizer Workflow                                     │
│                                                             │
│  sub_agent_dispatch → [ReadmeAgent] → qa_verify → assemble │
│                      → [UMLAgent]    → qa_verify → assemble │
│                      → [ApiAgent]    → qa_verify → assemble │
│                      → [CommentAgent]→ qa_verify → assemble │
│                                                             │
│  Each qa_verify uses the same QAVerifierAgent instance     │
└─────────────────────────────────────────────────────────────┘
                              ↓
┌─────────────────────────────────────────────────────────────┐
│ Orchestrator Workflow                                       │
│                                                             │
│  changelog_compose → changelog_qa → status → persist       │
│                                                             │
│  changelog_qa uses a separate QAVerifierAgent instance     │
└─────────────────────────────────────────────────────────────┘
```

## Error Handling

### DocSynthesizer QA Failures

When a sub-agent fails QA verification:
1. `retry_dispatch_node` increments the retry count
2. If retry count < `MAX_QA_RETRIES`: re-invoke the sub-agent
3. If retry count >= `MAX_QA_RETRIES`: proceed to assembly with failure flag
4. The final result includes QA metadata for downstream consumers

### Orchestrator QA Failures

When changelog fails QA verification:
1. The workflow continues to `status` and `persist` nodes
2. The orchestrator state includes QA failure metadata
3. Downstream consumers can check `qa_verification.passed` before using the changelog

### KG Unavailability

If the KG is unavailable:
- DocSynthesizer QA: Returns vacuous pass with `score=0.75`
- Orchestrator QA: Returns vacuous pass with `score=0.75`
- Workflow continues rather than blocking

### LLM Timeouts

If LLM calls timeout:
- Returns vacuous pass with timeout-specific issue message
- Workflow continues rather than blocking
- Timeout is configurable via `LLM_TIMEOUT_SECONDS`

## Configuration

### DocSynthesizer QA Configuration

```python
# In DocSynthesizerAgent
MAX_QA_RETRIES = 2  # Maximum retries per sub-agent
```

### Orchestrator QA Configuration

No Orchestrator-specific configuration. Uses the same `verifier_config.py` thresholds.

## Testing Integration

### DocSynthesizer Integration Tests

```python
async def test_doc_synthesizer_with_qa():
    doc_synthesizer = DocSynthesizerAgent(llm=mock_llm, kg=mock_kg)
    doc_synthesizer.register_qa_verifier(
        QAVerifierAgent(llm=mock_llm, requesting_agent=AgentType.DOC_SYNTHESIZER, knowledge_graph=mock_kg)
    )

    result = await doc_synthesizer.execute(
        repository_id="repo://test",
        task="Generate README",
    )

    assert result.metadata.get("qa_verified") is True
```

### Orchestrator Integration Tests

```python
async def test_orchestrator_changelog_qa():
    orchestrator = OrchestratorAgent(llm=mock_llm, kg=mock_kg)
    orchestrator.register_qa_verifier(
        QAVerifierAgent(llm=mock_llm, requesting_agent=AgentType.CHANGELOG_GENERATOR, knowledge_graph=mock_kg)
    )

    result = await orchestrator.execute(
        repository_id="repo://test",
        task="Generate changelog for commit abc123",
    )

    assert result.metadata.get("qa_verification", {}).get("passed") is True
```

## Monitoring and Observability

### Logging

Key log points:
- QA verifier registration: `"Registered QA Verifier for {requesting_agent}"`
- QA verification start: `"Starting QA verification for {doc_type}"`
- QA verification result: `"QA verification {passed} with score {score}"`

### Metrics

Recommended metrics to track:
- `qa_verification_duration_seconds`: Time spent in QA verification
- `qa_verification_pass_rate`: Percentage of verifications that pass
- `qa_verification_tier1_pass_rate`: Tier 1 pass rate
- `qa_verification_tier2_pass_rate`: Tier 2 pass rate
- `qa_verification_tier3_pass_rate`: Tier 3 pass rate
- `qa_verification_retry_count`: Number of retries per sub-agent

### Tracing

Use distributed tracing to track the full verification flow:
- DocSynthesizer sub-agent execution
- QA verification invocation
- Tier routing and execution
- Retry loops

## Best Practices

### 1. Separate Verifier Instances

Use separate QAVerifierAgent instances for DocSynthesizer and Orchestrator to:
- Maintain independent state
- Allow different configurations per use case
- Enable per-agent monitoring and debugging

### 2. Shared KG and LLM

Share the same KG and LLM instances across verifiers to:
- Ensure consistency in verification results
- Reduce resource usage (model caching)
- Simplify configuration management

### 3. Configurable Timeouts

Configure LLM timeouts based on your LLM provider's typical latency:
- Fast LLMs: 10–20 seconds
- Standard LLMs: 30 seconds (default)
- Slow LLMs: 45–60 seconds

### 4. Retry Limits

Set appropriate retry limits to balance thoroughness and latency:
- CI/CD pipelines: 1–2 retries (fast feedback)
- Interactive sessions: 2–3 retries (better quality)
- Batch processing: 3–5 retries (maximum quality)

### 5. Threshold Tuning

Tune thresholds based on your use case:
- **Strict**: Lower hallucination thresholds, higher pass scores
- **Fast**: Higher thresholds, more aggressive Tier 3 skipping
- **Lenient**: Higher hallucination thresholds, lower pass scores

## Troubleshooting

### Issue: QA Verification Always Fails

**Possible Causes**:
- KG is empty or inaccessible
- Entity extraction is too strict
- Thresholds are too aggressive

**Solutions**:
- Check KG connectivity and data
- Review `TIER1_ENTITY_HALLUCINATION_THRESHOLD`
- Review `TIER2_PASS_SCORE` and `TIER3_LLM_PASS_SCORE`

### Issue: QA Verification Always Passes

**Possible Causes**:
- Vacuous pass conditions (no KG, empty doc)
- Thresholds are too lenient
- Strategy not registered (fallback to readme)

**Solutions**:
- Check logs for vacuous pass messages
- Review threshold values
- Verify strategy registration in `strategies/__init__.py`

### Issue: High Latency

**Possible Causes**:
- Too many claims extracted (`TIER2_MAX_CLAIMS` too high)
- LLM timeout too high
- Too many peripheral nodes (`TIER3_PERIPHERAL_LIMIT` too high)

**Solutions**:
- Reduce `TIER2_MAX_CLAIMS`
- Reduce `LLM_TIMEOUT_SECONDS`
- Reduce `TIER3_PERIPHERAL_LIMIT`

### Issue: DocSynthesizer Retries Exhausted

**Possible Causes**:
- Sub-agent consistently generates low-quality output
- QA thresholds too strict
- KG data is incomplete

**Solutions**:
- Review sub-agent prompts and logic
- Relax QA thresholds temporarily
- Improve KG data coverage
