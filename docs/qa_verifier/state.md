# State Schema

The QA Verifier uses three TypedDicts to model its state and results: `QAVerifierState`, `TierResult`, and `ClaimVerdict`.

## QAVerifierState

The main state object that flows through the LangGraph workflow.

```python
class QAVerifierState(TypedDict, total=False):
    # ---- Identity ----
    requesting_agent: AgentType        # The agent that requested verification
    doc_type: str                     # "readme" | "api" | "uml" | "comments" | "changelog"
    repository_id: str                # Repository identifier for KG scoping

    # ---- Input: what we are verifying ----
    document_content: str             # The generated document text
    generated_node_uris: List[str]    # URIs the generator retrieved (to AVOID reusing)
    commit_delta: Optional[Dict[str, Any]]  # For changelog: added/modified/deleted nodes

    # ---- Tier results ----
    tier1_result: Optional[TierResult]
    tier2_result: Optional[TierResult]
    tier3_result: Optional[TierResult]

    # ---- Final verdict ----
    verification_passed: bool         # Overall pass/fail decision
    overall_score: float              # Weighted aggregate 0.0–1.0
    feedback: Optional[Dict[str, Any]]  # Structured feedback for retry

    # ---- Routing control ----
    active_tier: int                  # Which tier is currently executing
    skip_tier2: bool                 # True if Tier 1 already failed hard
    skip_tier3: bool                 # True if Tier 2 gave high confidence

    # ---- LangGraph messages ----
    messages: Annotated[list[AnyMessage], add_messages]
```

### Field Descriptions

#### Identity Fields
- **`requesting_agent`**: The agent type that initiated verification (e.g., `AgentType.DOC_SYNTHESIZER`, `AgentType.CHANGELOG_GENERATOR`). Used for logging and potential strategy selection.
- **`doc_type`**: Determines which Tier 2 strategy to dispatch to. Must match a registered strategy's `doc_type` property.
- **`repository_id`**: Scopes KG queries to a specific repository. Used in repo prefix filtering (e.g., `repo://my-repo`).

#### Input Fields
- **`document_content`**: The raw text of the generated document to verify.
- **`generated_node_uris`**: List of KG node URIs that the generating agent retrieved. The verifier uses this list to AVOID reusing the same nodes, ensuring fresh ground truth retrieval.
- **`commit_delta`**: Optional dict containing `added_nodes`, `modified_nodes`, and `deleted_nodes` for changelog verification. Used by `ChangelogCommitStrategy`.

#### Tier Results
- **`tier1_result`**: Result from Tier 1 deterministic checks. Populated by `entity_check_node` and `structural_rules_node`.
- **`tier2_result`**: Result from Tier 2 strategy-based verification. Populated by `tier2_verify_node`.
- **`tier3_result`**: Result from Tier 3 LLM judge. Populated by `llm_judge_node`.

Each is optional because tiers may be skipped (e.g., high confidence in Tier 2 skips Tier 3).

#### Final Verdict
- **`verification_passed`**: Boolean indicating whether the document passed overall verification. Computed by `assemble_verdict_node` based on tier results and thresholds.
- **`overall_score`**: Weighted aggregate score (0.0–1.0) computed from tier scores using `OVERALL_WEIGHTS`.
- **`feedback`**: Structured feedback dict for retry scenarios. Contains:
  - `issues`: List of human-readable failure reasons
  - `hallucinated_claims`: List of claims flagged as hallucinations
  - `missing_entities`: List of entities mentioned but not found in KG
  - `rationale`: High-level explanation from the LLM judge

#### Routing Control
- **`active_tier`**: Tracks which tier is currently executing. Used for debugging and logging.
- **`skip_tier2`**: Set to `True` if Tier 1 failed hard (entity hallucination > threshold). Causes `_route_after_tier1` to skip to `assemble`.
- **`skip_tier3`**: Set to `True` if Tier 2 achieved high confidence (entailment rate ≥ 90%). Causes `_route_after_tier2` to skip Tier 3.

#### Messages
- **`messages`**: LangGraph message list with `add_messages` reducer. Used to pass intermediate data between nodes (e.g., claims extracted by Tier 2 for NLI verification).

## TierResult

Represents the outcome of a single verification tier.

```python
class TierResult(TypedDict, total=False):
    tier: int                       # 1 | 2 | 3
    passed: bool                    # Whether this tier passed
    score: float                    # Aggregate score 0.0–1.0
    issues: List[str]               # Human-readable failure reasons
    claim_verdicts: List[ClaimVerdict]  # Per-claim verification results
    used_node_uris: List[str]       # KG nodes the tier queried
```

### Field Descriptions

- **`tier`**: The tier number (1, 2, or 3). Used for weighted score aggregation.
- **`passed`**: Boolean indicating whether this tier passed its verification criteria.
- **`score`**: Normalized score (0.0–1.0) representing the tier's confidence. Used in overall score computation.
- **`issues`**: List of human-readable failure reasons. Populated when `passed=False`.
- **`claim_verdicts`**: List of `ClaimVerdict` objects for Tier 2 and Tier 3. Empty for Tier 1 (which doesn't verify individual claims).
- **`used_node_uris`**: List of KG node URIs that this tier queried. Used for debugging and to ensure tiers don't reuse the same nodes.

### Score Interpretation

| Tier | Score Meaning | Computation |
|------|---------------|-------------|
| Tier 1 | 1.0 - hallucination_rate | Entity check score |
| Tier 1 | Merged score | Min of entity and structural scores |
| Tier 2 | Entailment rate | Entailed claims / total claims |
| Tier 3 | Normalized 1–10 score | LLM judge score / 10.0 |

## ClaimVerdict

Represents the result of verifying a single atomic claim.

```python
class ClaimVerdict(TypedDict, total=False):
    claim: str                      # The atomic claim text
    source_node_uri: str            # KG node used for verification
    label: str                      # "entailment" | "contradiction" | "neutral"
    score: float                    # Confidence 0.0–1.0
    rationale: str                  # Optional explanation
```

### Field Descriptions

- **`claim`**: The atomic claim text extracted from the document (Tier 2) or identified by the LLM judge (Tier 3).
- **`source_node_uri`**: The KG node URI used to verify this claim. Empty if no relevant node was found.
- **`label`**: The verification label:
  - `"entailment"`: The claim is supported by the KG node
  - `"contradiction"`: The claim contradicts the KG node
  - `"neutral"`: The KG node neither supports nor contradicts the claim
- **`score`**: Confidence score (0.0–1.0) for the label. For NLI-based verification, this is the raw model confidence. For deterministic checks, this is 1.0 (certain) or 0.0 (certain).
- **`rationale`**: Optional explanation of the verdict. Populated by the LLM judge or strategy-specific logic.

### Label Usage by Tier

| Tier | Label Source | Label Values |
|------|--------------|-------------|
| Tier 2 (NLI) | NLI cross-encoder | `entailment`, `contradiction`, `neutral` |
| Tier 2 (API) | Deterministic check | `entailment` (found), `contradiction` (not found) |
| Tier 2 (UML) | Relationship check | `entailment` (edge exists), `contradiction` (edge missing) |
| Tier 3 | LLM judge | `entailment`, `contradiction`, `neutral` |
| Tier 1 | N/A (no claim-level verification) | N/A |

## State Flow Example

```python
# Initial state
initial_state = QAVerifierState(
    requesting_agent=AgentType.DOC_SYNTHESIZER,
    doc_type="readme",
    repository_id="repo://my-repo",
    document_content="The generated README...",
    generated_node_uris=["repo://my-repo/class/AuthService"],
    messages=[],
)

# After Tier 1
state.update({
    "tier1_result": TierResult(
        tier=1,
        passed=True,
        score=0.95,
        issues=[],
        used_node_uris=["repo://my-repo/class/AuthService"],
    )
})

# After Tier 2
state.update({
    "tier2_result": TierResult(
        tier=2,
        passed=True,
        score=0.85,
        issues=[],
        claim_verdicts=[
            ClaimVerdict(
                claim="AuthService validates JWT tokens",
                source_node_uri="repo://my-repo/class/AuthService",
                label="entailment",
                score=0.92,
                rationale="NLI against AuthService purpose"
            )
        ],
        used_node_uris=["repo://my-repo/class/AuthService"],
    ),
    "skip_tier3": False,  # Confidence < 90%
})

# After Tier 3
state.update({
    "tier3_result": TierResult(
        tier=3,
        passed=True,
        score=0.8,
        issues=[],
        claim_verdicts=[],
        used_node_uris=["repo://my-repo/class/JwtValidator"],
    )
})

# Final verdict
state.update({
    "verification_passed": True,
    "overall_score": 0.87,  # Weighted: 0.95*0.2 + 0.85*0.45 + 0.8*0.35
    "feedback": {},
})
```

## Type Safety

All three TypedDicts use `total=False`, meaning fields are optional. This allows:
- Partial state updates during workflow execution
- Graceful handling of missing data (e.g., no KG available)
- Tier skipping without requiring placeholder values

Nodes should handle missing fields gracefully, typically by returning a "vacuous pass" when required data is unavailable.
