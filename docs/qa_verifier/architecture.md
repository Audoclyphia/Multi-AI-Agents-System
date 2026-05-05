# Architecture

The QA Verifier Agent is built as a LangGraph workflow with a tiered verification pipeline. Each tier progressively applies more sophisticated checks, with early exit conditions to balance thoroughness and efficiency.

## Tiered Verification Pipeline

```
Generated Document
        ↓
┌─────────────────────────────────────────────────────────────┐
│ Tier 1: Deterministic Checks (~10ms)                         │
│   - Entity existence check against KG inventory               │
│   - Doc-type structural rules (headings, code blocks, etc.)   │
└─────────────────────────────────────────────────────────────┘
        ↓
    FAIL → Return feedback immediately
        ↓
    PASS
        ↓
┌─────────────────────────────────────────────────────────────┐
│ Tier 2: Strategy-Based Verification (~200–500ms)              │
│   - Dispatch to doc_type-specific strategy                   │
│   - Claim decomposition (LLM)                                 │
│   - Fresh KG retrieval (vector search or peripheral nodes)   │
│   - NLI cross-encoder verification per claim                 │
└─────────────────────────────────────────────────────────────┘
        ↓
    FAIL → Return feedback
        ↓
    PASS (high confidence ≥90%) → Skip Tier 3
        ↓
    PASS (low confidence)
        ↓
┌─────────────────────────────────────────────────────────────┐
│ Tier 3: LLM Judge (~3–5s)                                    │
│   - Sample peripheral KG nodes (2-hop from used URIs)         │
│   - LLM evaluates document against unseen ground truth       │
│   - Returns structured verdict with specific issues          │
└─────────────────────────────────────────────────────────────┘
        ↓
    PASS/Fail → Final verdict + feedback
```

## Anti-Contamination Guarantee

The verifier operates independently of the generation process to prevent the generator's biases from influencing verification:

### What the Verifier Sees
- `document_content`: The generated document text
- `generated_node_uris`: List of URIs the generator retrieved (used to AVOID reusing them)
- `repository_id`: Repository identifier for KG scoping

### What the Verifier Does NOT See
- `kg_context`: The generator's retrieved KG nodes
- `retrieved_context`: The generator's context chunks
- Any other state from the generation process

### Fresh KG Retrieval Methods
- **`kg_vector_search(claim_text)`**: Semantic nearest-neighbor search over `KGNode.text_embedding`
- **`get_peripheral_nodes(used_uris, hop=2)`**: Sample nodes at 2-hop distance from the generator's used URIs

Both methods query the KG directly, ensuring the verifier sees ground truth the generator never accessed.

## LangGraph Workflow

The QA Verifier uses LangGraph's `StateGraph` to model the verification pipeline:

```python
wf = StateGraph(QAVerifierState)

# Add nodes
wf.add_node("tier1_entity", entity_check_node)
wf.add_node("tier1_structural", structural_rules_node)
wf.add_node("tier2", tier2_verify_node)
wf.add_node("tier3", llm_judge_node)
wf.add_node("assemble", assemble_verdict_node)

# Set entry point
wf.set_entry_point("tier1_entity")

# Routing edges
wf.add_edge("tier1_entity", "tier1_structural")
wf.add_conditional_edges("tier1_structural", _route_after_tier1, {
    "tier2": "tier2",
    "assemble": "assemble"
})
wf.add_conditional_edges("tier2", _route_after_tier2, {
    "tier3": "tier3",
    "assemble": "assemble"
})
wf.add_edge("tier3", "assemble")
wf.add_edge("assemble", END)
```

### Routing Logic

#### `_route_after_tier1`
- If Tier 1 failed hard (entity hallucination > threshold): skip to `assemble` (early exit)
- Otherwise: proceed to Tier 2

#### `_route_after_tier2`
- If Tier 2 achieved high confidence (entailment rate ≥ 90%): skip Tier 3, go to `assemble`
- Otherwise: proceed to Tier 3

## Strategy Pattern (Tier 2)

Tier 2 uses the Strategy pattern to support different document types without modifying core verification logic:

### Components

1. **`DocVerificationStrategy` (abstract base)**
   - `doc_type` property: returns the doc_type string this strategy handles
   - `verify(state, config)` method: executes verification and returns a dict with `tier2_result`

2. **`StrategyRegistry` (singleton factory)**
   - `register(class)` decorator: auto-registers strategies at import time
   - `get(doc_type)`: returns the strategy for a given doc_type, with fallback to `readme`

3. **Concrete Strategies**
   - `ChunkedClaimStrategy`: README and prose markdown (NLI-based)
   - `StructuralApiStrategy`: OpenAPI/Swagger YAML (deterministic)
   - `UMLRelationalStrategy`: Mermaid/PlantUML (relationship verification)
   - `ChangelogCommitStrategy`: Changelog (current-commit scope)
   - `SampledCommentStrategy`: Code comments (sampling-based)

### Adding a New Strategy

```python
# strategies/my_doc_type.py
from .base import DocVerificationStrategy
from .registry import StrategyRegistry

@StrategyRegistry.register
class MyDocTypeStrategy(DocVerificationStrategy):
    @property
    def doc_type(self) -> str:
        return "my_doc_type"

    async def verify(self, state, config):
        # Implementation
        return {"tier2_result": TierResult(...)}
```

No changes to `nodes_tier2.py` or other files required.

## State Management

The `QAVerifierState` TypedDict flows through the workflow, accumulating results:

```python
class QAVerifierState(TypedDict):
    # Input
    document_content: str
    generated_node_uris: List[str]
    doc_type: str
    repository_id: str

    # Tier results
    tier1_result: Optional[TierResult]
    tier2_result: Optional[TierResult]
    tier3_result: Optional[TierResult]

    # Final verdict
    verification_passed: bool
    overall_score: float
    feedback: Optional[Dict[str, Any]]

    # Routing control
    skip_tier2: bool
    skip_tier3: bool
```

Each node returns a dict that merges into the state via LangGraph's reducer pattern.

## Score Aggregation

The `assemble_verdict_node` computes a weighted overall score:

```python
overall_score = (
    tier1_score * OVERALL_WEIGHTS[1] +
    tier2_score * OVERALL_WEIGHTS[2] +
    tier3_score * OVERALL_WEIGHTS[3]
)
```

Default weights: Tier 1 (20%), Tier 2 (45%), Tier 3 (35%).

If a tier is skipped, its weight is effectively redistributed — the score is computed only from tiers that ran.

## Error Handling

### Vacuous Passes
When verification cannot proceed (e.g., no KG available, empty document), nodes return a "vacuous pass":
- `passed=True`
- `score=0.75` (neutral middle ground)
- `issues=["Reason for vacuous pass"]`

This allows the pipeline to continue without blocking on infrastructure issues.

### LLM Timeouts
All LLM calls are wrapped in `asyncio.wait_for` with a configurable timeout (default 30s). Timeouts result in a vacuous pass with a timeout-specific issue message.

### KG Failures
KG query failures are caught and logged, resulting in a vacuous pass with a KG-specific issue message.

## Performance Characteristics

| Tier | Latency | CPU | Memory | LLM Calls | KG Queries |
|------|---------|-----|--------|-----------|------------|
| Tier 1 | ~10ms | Low | Low | 0 | 1 (get_all_node_names) |
| Tier 2 | ~200–500ms | Medium | Medium | 1–N (claim extraction) | 1–N (vector search) |
| Tier 3 | ~3–5s | Low | Low | 1 (judge) | 1 (peripheral nodes) |

N varies by document length and claim extraction settings (default 5–15 claims).

## Extensibility Points

### Adding a New Tier
1. Create `nodes_tierN.py` with verification nodes
2. Add routing logic in `_route_after_tier(N-1)`
3. Update `OVERALL_WEIGHTS` in `verifier_config.py`
4. Update `QAVerifierState` to include `tierN_result`

### Adding a New Strategy
1. Create `strategies/new_strategy.py`
2. Implement `DocVerificationStrategy`
3. Decorate with `@StrategyRegistry.register`
4. Import in `strategies/__init__.py`

### Customizing Thresholds
Edit `verifier_config.py` to adjust:
- Entity hallucination thresholds
- NLI entailment thresholds
- Pass scores and confidence levels
- LLM timeouts
- Tier weights
