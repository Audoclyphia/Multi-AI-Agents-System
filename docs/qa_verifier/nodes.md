# Nodes

The QA Verifier workflow consists of several LangGraph nodes organized by tier. Each node is an async function that takes `QAVerifierState` and `RunnableConfig`, and returns a dict that merges into the state.

## Tier 1 Nodes

### `entity_check_node`

**File**: `nodes_tier1.py`

Performs deterministic entity existence checks against the KG.

#### Logic
1. Extract entity tokens from the document using `extract_entity_tokens()`
2. Fetch all node names from the KG (fresh query, not from generator's context)
3. Cross-check extracted tokens against the KG inventory using `check_entity_existence()`
4. Compute hallucination rate and compare against `TIER1_ENTITY_HALLUCINATION_THRESHOLD`
5. Return `TierResult` with pass/fail and score

#### Entity Matching
Entity names are normalized (non-alphanumeric characters stripped, lowercased) for fuzzy matching:
- `AuthService` matches `auth_service` and `auth-service`
- `UserController` matches `usercontroller` and `user_controller`

#### Vacuous Pass
If no tokens are extracted or KG is unavailable, returns a vacuous pass (`passed=True`, `score=1.0`).

#### Output
```python
{
    "tier1_result": TierResult(
        tier=1,
        passed=passed,
        score=1.0 - hallucination_rate,
        issues=[f"Entity hallucination rate {hallucination_rate:.0%} exceeds threshold"],
        used_node_uris=[],
    )
}
```

### `structural_rules_node`

**File**: `nodes_tier1.py`

Applies doc-type-specific structural rules (no LLM, no KG).

#### Logic
1. Retrieve doc_type from state
2. Fetch rules for that doc_type from `_STRUCTURAL_RULES` dict
3. Evaluate each rule (a callable that returns `True` if the rule passes)
4. Compute score as `1.0 - (failed_rules / total_rules)`
5. Merge with existing `tier1_result` (from `entity_check_node`)

#### Structural Rules by Doc Type

| Doc Type | Rules |
|----------|-------|
| `readme` | Has H1 heading, has code block, word count > 100 |
| `api` | Contains openapi/swagger version, has paths defined |
| `uml` | Non-empty, no syntax error markers |
| `comments` | Non-empty |

#### Output
```python
{
    "tier1_result": TierResult(
        tier=1,
        passed=merged_passed,  # AND of entity and structural passes
        score=min(entity_score, structural_score),
        issues=entity_issues + structural_failures,
        used_node_uris=[],
    )
}
```

## Tier 2 Node

### `tier2_verify_node`

**File**: `nodes_tier2.py`

Dispatcher node that routes to the appropriate doc_type-specific strategy.

#### Logic
1. Extract `doc_type` from state
2. Retrieve strategy from `StrategyRegistry.get(doc_type)`
3. Call `strategy.verify(state, config)`
4. Validate the strategy's return value (must be a dict with `tier2_result` key)
5. Return the result

#### Strategy Dispatch
```python
strategy = StrategyRegistry.get(doc_type)  # Falls back to "readme" for unknown types
result = await strategy.verify(state, config)
```

#### Return Shape Validation
The node validates that the strategy returns a dict with the expected shape:
- If the strategy returns a non-dict, logs an error and returns `{"tier2_result": None}`
- If the strategy returns a dict without `tier2_result`, wraps it: `{"tier2_result": result}`
- Otherwise, returns the result as-is

This defensive validation handles strategy implementation bugs gracefully.

#### Output
```python
{
    "tier2_result": TierResult(...),
    "skip_tier3": bool,  # Optional: if True, skips Tier 3
}
```

## Tier 3 Node

### `llm_judge_node`

**File**: `nodes_tier3.py`

LLM-based judge using peripheral KG nodes the generator never saw.

#### Logic
1. Retrieve peripheral KG nodes via `get_peripheral_nodes(generated_node_uris, hop=2)`
2. Format peripheral nodes into a prompt-friendly string
3. Construct LLM prompt with document content and peripheral nodes
4. Call LLM with timeout (`LLM_TIMEOUT_SECONDS`)
5. Parse JSON response (with fallback regex extraction)
6. Compute score and pass/fail based on `TIER3_LLM_PASS_SCORE`
7. Extract issues (hallucinated claims, missing entities, contradicted facts)

#### Peripheral Node Sampling
- Uses 2-hop traversal from the generator's used URIs
- Excludes the used URIs themselves (to ensure fresh ground truth)
- Limited to `TIER3_PERIPHERAL_LIMIT` nodes (default 15)
- Falls back to empty list if KG is unavailable

#### LLM Prompt Schema
The LLM must return JSON with:
```json
{
  "score": <int 1–10>,
  "verdict": "pass" | "fail" | "partial",
  "hallucinated_claims": [<string>, ...],
  "missing_entities": [<string>, ...],
  "contradicted_facts": [<string>, ...],
  "rationale": <string>
}
```

#### Output
```python
{
    "tier3_result": TierResult(
        tier=3,
        passed=score_10 >= TIER3_LLM_PASS_SCORE and verdict in ("pass", "partial"),
        score=score_10 / 10.0,
        issues=[
            f"Hallucinated claims: {hallucinated_claims[:3]}",
            f"Contradicted facts: {contradicted_facts[:3]}",
            f"Missing entities: {missing_entities[:5]}",
        ],
        used_node_uris=[n.uri for n in peripheral_nodes],
    )
}
```

#### Vacuous Pass
If LLM or document is unavailable, returns a vacuous pass with `score=0.7`.

## Aggregation Node

### `assemble_verdict_node`

**File**: `nodes.py`

Aggregates tier results into a final verdict with weighted overall score.

#### Logic
1. Collect all tier results from state
2. Compute weighted overall score:
   ```python
   overall_score = (
       tier1_score * OVERALL_WEIGHTS[1] +
       tier2_score * OVERALL_WEIGHTS[2] +
       tier3_score * OVERALL_WEIGHTS[3]
   )
   ```
3. Determine overall pass/fail based on tier passes
4. Aggregate issues from all tiers
5. Build feedback dict for retry scenarios

#### Score Computation
- If a tier is skipped (result is `None`), its weight is effectively redistributed
- If all tiers are skipped, defaults to `score=1.0` (perfect)
- Weights default to: Tier 1 (20%), Tier 2 (45%), Tier 3 (35%)

#### Pass/Fail Logic
```python
verification_passed = all(
    result.get("passed", True)
    for result in [tier1_result, tier2_result, tier3_result]
    if result is not None
)
```

#### Feedback Structure
```python
feedback = {
    "issues": combined_issues,
    "hallucinated_claims": tier2_hallucinations + tier3_hallucinations,
    "missing_entities": tier3_missing_entities,
    "rationale": tier3_rationale,
}
```

#### Output
```python
{
    "verification_passed": bool,
    "overall_score": float,
    "feedback": Dict[str, Any],
}
```

## Routing Functions

### `_route_after_tier1`

**File**: `qa_verifier_agent.py`

Determines whether to proceed to Tier 2 or skip to assembly.

#### Logic
```python
if tier1_result and not tier1_result.get("passed"):
    return "assemble"  # Hard failure, skip Tiers 2 and 3
return "tier2"
```

### `_route_after_tier2`

**File**: `qa_verifier_agent.py`

Determines whether to proceed to Tier 3 or skip to assembly.

#### Logic
```python
if state.get("skip_tier3"):
    return "assemble"  # High confidence, skip Tier 3
return "tier3"
```

The `skip_tier3` flag is set by Tier 2 strategies when entailment rate ≥ `TIER2_HIGH_CONFIDENCE` (default 90%).

## Helper Functions

### `_format_peripheral_nodes`

**File**: `nodes_tier3.py`

Serializes peripheral KG nodes into a compact prompt-friendly string.

#### Logic
```python
lines = []
for n in nodes:
    purpose = (n.summary.purpose if n.summary else None) or "unknown purpose"
    lines.append(f"- [{n.kind}] {n.name} ({n.file_path}): {purpose}")
return "\n".join(lines) if lines else "(no peripheral nodes available)"
```

### `_parse_judge_payload`

**File**: `nodes_tier3.py`

Parses the LLM judge's JSON response with fallback regex extraction.

#### Logic
1. Try `json.loads(raw)` directly
2. If that fails, use regex to extract the first JSON object: `r'\{.*\}'`
3. If that fails, return empty dict
4. Validate and coerce fields (e.g., ensure `score` is an int 1–10)

## Error Handling

### Vacuous Passes
All nodes return a "vacuous pass" when verification cannot proceed:
- `passed=True`
- `score=0.75` (neutral middle ground)
- `issues=["Reason for vacuous pass"]`

Common reasons:
- No KG available
- Empty document
- LLM timeout
- Strategy not found

### LLM Timeouts
All LLM calls are wrapped in `asyncio.wait_for` with `LLM_TIMEOUT_SECONDS` (default 30s). Timeouts result in a vacuous pass with a timeout-specific issue message.

### KG Failures
KG query failures are caught and logged, resulting in a vacuous pass with a KG-specific issue message. The workflow continues rather than blocking on infrastructure issues.

## Node Dependencies

```
tier1_entity
    ↓
tier1_structural
    ↓
_route_after_tier1 → tier2 (if pass) OR assemble (if fail)
    ↓
tier2
    ↓
_route_after_tier2 → tier3 (if low confidence) OR assemble (if high confidence)
    ↓
tier3
    ↓
assemble
    ↓
END
```

## Configuration Dependencies

All nodes read from `verifier_config.py`:
- `TIER1_ENTITY_HALLUCINATION_THRESHOLD`
- `TIER2_PASS_SCORE`, `TIER2_HIGH_CONFIDENCE`
- `TIER3_LLM_PASS_SCORE`, `TIER3_PERIPHERAL_HOP`, `TIER3_PERIPHERAL_LIMIT`
- `LLM_TIMEOUT_SECONDS`
- `OVERALL_WEIGHTS`

Changing these values affects node behavior without code changes.
