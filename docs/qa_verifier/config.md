# Configuration

All runtime configuration for the QA Verifier is centralized in `verifier_config.py`. This file contains thresholds, model names, timeouts, and weights used across all tiers.

## Configuration File

**File**: `app/agents/QAVerifier/verifier_config.py`

```python
"""Runtime configuration for the QA Verifier tiers."""

# Tier 1: Deterministic checks
TIER1_ENTITY_HALLUCINATION_THRESHOLD = 0.25  # fail if >25% entities unknown to KG
TIER1_STRUCTURAL_RULES_ENABLED = True

# Tier 2: Embedding + NLI
TIER2_ENTAILMENT_THRESHOLD = 0.65              # claim is supported if score >= this
TIER2_MIN_CLAIMS = 5                           # decompose at least this many claims
TIER2_MAX_CLAIMS = 15                          # cap to control latency
TIER2_PASS_SCORE = 0.70                        # overall Tier 2 pass threshold
TIER2_HIGH_CONFIDENCE = 0.90                   # above this, skip Tier 3

# Tier 3: LLM judge
TIER3_PERIPHERAL_HOP = 2                       # how many hops to sample peripheral nodes
TIER3_PERIPHERAL_LIMIT = 15                    # max peripheral nodes to send to judge
TIER3_LLM_PASS_SCORE = 6                       # judge score (out of 10) to approve

# LLM timeouts
LLM_TIMEOUT_SECONDS = 30.0  # max time to wait for any LLM call

# Overall score weights
OVERALL_WEIGHTS = {1: 0.20, 2: 0.45, 3: 0.35}  # tier contribution to overall_score
```

## Tier 1 Configuration

### `TIER1_ENTITY_HALLUCINATION_THRESHOLD`

**Default**: `0.25` (25%)

The maximum allowed hallucination rate for entity existence checks. If more than 25% of extracted entity tokens are not found in the KG, Tier 1 fails.

**Usage**:
```python
passed = hallucination_rate <= TIER1_ENTITY_HALLUCINATION_THRESHOLD
```

**Tuning Guidelines**:
- **Lower (0.10–0.20)**: Stricter verification, more false positives for legitimate variations
- **Higher (0.30–0.40)**: More lenient, may miss hallucinations
- **Default (0.25)**: Balanced for most codebases

### `TIER1_STRUCTURAL_RULES_ENABLED`

**Default**: `True`

Enables or disables structural rule checks (e.g., README must have H1 heading, API must have paths).

**Usage**:
```python
if not TIER1_STRUCTURAL_RULES_ENABLED:
    return {}  # Skip structural rules
```

**When to Disable**:
- Testing Tier 2 and Tier 3 in isolation
- Verifying documents with non-standard formats
- Performance optimization (skip deterministic checks)

## Tier 2 Configuration

### `TIER2_ENTAILMENT_THRESHOLD`

**Default**: `0.65`

The minimum NLI confidence score for a claim to be considered "entailed" (supported by the KG).

**Usage**:
```python
label = labels[scores[0].argmax()]
confidence = float(scores[0][label_idx])
if confidence >= TIER2_ENTAILMENT_THRESHOLD and label == "entailment":
    # Claim is supported
```

**Tuning Guidelines**:
- **Lower (0.50–0.60)**: More lenient, may accept weak entailments
- **Higher (0.70–0.80)**: Stricter, requires high confidence
- **Default (0.65)**: Balanced for cross-encoder models

### `TIER2_MIN_CLAIMS` / `TIER2_MAX_CLAIMS`

**Defaults**: `5` / `15`

The minimum and maximum number of atomic claims to extract from each document section.

**Usage**:
```python
per_section_max = max(2, TIER2_MAX_CLAIMS // 3)
per_section_min = 2
```

**Tuning Guidelines**:
- **Lower max (5–10)**: Faster verification, less comprehensive
- **Higher max (20–30)**: More comprehensive, slower verification
- **Default (15)**: Balanced for typical READMEs

### `TIER2_PASS_SCORE`

**Default**: `0.70`

The minimum overall Tier 2 score (entailment rate) to pass Tier 2.

**Usage**:
```python
passed = entailment_rate >= TIER2_PASS_SCORE
```

**Tuning Guidelines**:
- **Lower (0.50–0.60)**: More lenient, allows more contradictions
- **Higher (0.80–0.90)**: Stricter, requires high entailment rate
- **Default (0.70)**: Balanced for most use cases

### `TIER2_HIGH_CONFIDENCE`

**Default**: `0.90`

The threshold above which Tier 2 skips Tier 3 (short-circuit optimization).

**Usage**:
```python
skip_tier3 = entailment_rate >= TIER2_HIGH_CONFIDENCE
```

**Tuning Guidelines**:
- **Lower (0.80–0.85)**: More aggressive Tier 3 skipping, faster verification
- **Higher (0.95–1.00)**: Less aggressive, more thorough verification
- **Default (0.90)**: Balanced for most use cases

## Tier 3 Configuration

### `TIER3_PERIPHERAL_HOP`

**Default**: `2`

The number of relationship hops to traverse when sampling peripheral KG nodes.

**Usage**:
```python
peripheral_nodes = kg.get_peripheral_nodes(
    used_uris=generated_node_uris,
    hop=TIER3_PERIPHERAL_HOP,
    limit=TIER3_PERIPHERAL_LIMIT,
)
```

**Tuning Guidelines**:
- **Lower (1)**: Nodes closer to generator's context, less fresh ground truth
- **Higher (3–4)**: More distant nodes, more fresh ground truth, potentially less relevant
- **Default (2)**: Balanced for relevance and freshness

### `TIER3_PERIPHERAL_LIMIT`

**Default**: `15`

The maximum number of peripheral nodes to send to the LLM judge.

**Usage**:
```python
peripheral_nodes = kg.get_peripheral_nodes(
    used_uris=generated_node_uris,
    hop=TIER3_PERIPHERAL_HOP,
    limit=TIER3_PERIPHERAL_LIMIT,
)
```

**Tuning Guidelines**:
- **Lower (5–10)**: Faster LLM calls, less context for judgment
- **Higher (20–30)**: More context, slower LLM calls, may hit token limits
- **Default (15)**: Balanced for most LLMs (fits within context window)

### `TIER3_LLM_PASS_SCORE`

**Default**: `6` (out of 10)

The minimum LLM judge score (1–10) to pass Tier 3.

**Usage**:
```python
passed = score_10 >= TIER3_LLM_PASS_SCORE and verdict in ("pass", "partial")
```

**Tuning Guidelines**:
- **Lower (4–5)**: More lenient, accepts lower-quality documentation
- **Higher (7–8)**: Stricter, requires high-quality documentation
- **Default (6)**: Balanced for most use cases

## LLM Timeout Configuration

### `LLM_TIMEOUT_SECONDS`

**Default**: `30.0`

The maximum time to wait for any LLM call (claim extraction or judgment) before timing out.

**Usage**:
```python
response = await asyncio.wait_for(
    llm.ainvoke([...]),
    timeout=LLM_TIMEOUT_SECONDS,
)
```

**Tuning Guidelines**:
- **Lower (10–20)**: Faster failure, may timeout on slow LLMs
- **Higher (45–60)**: More tolerance for slow LLMs, longer wait times
- **Default (30)**: Balanced for most LLM providers

**Behavior on Timeout**:
- Returns a vacuous pass with `score=0.75`
- Adds issue message: "LLM call timed out after {timeout}s"
- Workflow continues rather than blocking

## Overall Score Weights

### `OVERALL_WEIGHTS`

**Default**: `{1: 0.20, 2: 0.45, 3: 0.35}`

The relative contribution of each tier to the overall score.

**Usage**:
```python
overall_score = (
    tier1_score * OVERALL_WEIGHTS[1] +
    tier2_score * OVERALL_WEIGHTS[2] +
    tier3_score * OVERALL_WEIGHTS[3]
)
```

**Tuning Guidelines**:
- **Tier 1 heavy (0.40, 0.30, 0.30)**: Prioritize deterministic checks
- **Tier 2 heavy (0.15, 0.50, 0.35)**: Prioritize NLI verification
- **Tier 3 heavy (0.15, 0.35, 0.50)**: Prioritize LLM judgment
- **Default (0.20, 0.45, 0.35)**: Balanced, Tier 2 has highest weight

**Note**: Weights must sum to 1.0 for proper normalization.

## Configuration by Use Case

### Strict Verification (High-Stakes Documentation)
```python
TIER1_ENTITY_HALLUCINATION_THRESHOLD = 0.15
TIER2_ENTAILMENT_THRESHOLD = 0.75
TIER2_PASS_SCORE = 0.80
TIER2_HIGH_CONFIDENCE = 0.95
TIER3_LLM_PASS_SCORE = 7
OVERALL_WEIGHTS = {1: 0.25, 2: 0.40, 3: 0.35}
```

### Fast Verification (CI/CD Pipeline)
```python
TIER1_ENTITY_HALLUCINATION_THRESHOLD = 0.30
TIER2_ENTAILMENT_THRESHOLD = 0.60
TIER2_PASS_SCORE = 0.65
TIER2_HIGH_CONFIDENCE = 0.85
TIER3_LLM_PASS_SCORE = 5
TIER2_MAX_CLAIMS = 10
TIER3_PERIPHERAL_LIMIT = 10
LLM_TIMEOUT_SECONDS = 20.0
```

### Lenient Verification (Draft Documentation)
```python
TIER1_ENTITY_HALLUCINATION_THRESHOLD = 0.40
TIER2_ENTAILMENT_THRESHOLD = 0.55
TIER2_PASS_SCORE = 0.60
TIER2_HIGH_CONFIDENCE = 0.80
TIER3_LLM_PASS_SCORE = 4
OVERALL_WEIGHTS = {1: 0.15, 2: 0.50, 3: 0.35}
```

## Environment-Based Configuration

Configuration can be loaded from environment variables for different environments:

```python
import os

TIER1_ENTITY_HALLUCINATION_THRESHOLD = float(
    os.getenv("QA_TIER1_HALLUCINATION_THRESHOLD", "0.25")
)
TIER2_PASS_SCORE = float(
    os.getenv("QA_TIER2_PASS_SCORE", "0.70")
)
TIER3_LLM_PASS_SCORE = int(
    os.getenv("QA_TIER3_PASS_SCORE", "6")
)
LLM_TIMEOUT_SECONDS = float(
    os.getenv("QA_LLM_TIMEOUT_SECONDS", "30.0")
)
```

## Testing Configuration

For unit tests, use a separate test configuration file:

```python
# tests/qa_verifier/test_config.py
from app.agents.QAVerifier.verifier_config import (
    TIER1_ENTITY_HALLUCINATION_THRESHOLD,
    TIER2_PASS_SCORE,
    TIER3_LLM_PASS_SCORE,
)

def test_thresholds_are_sane():
    assert 0.0 <= TIER1_ENTITY_HALLUCINATION_THRESHOLD <= 1.0
    assert 0.0 <= TIER2_PASS_SCORE <= 1.0
    assert 1 <= TIER3_LLM_PASS_SCORE <= 10
```

## Configuration Validation

Add validation at module load time to catch misconfigurations early:

```python
def _validate_config():
    assert 0.0 <= TIER1_ENTITY_HALLUCINATION_THRESHOLD <= 1.0
    assert 0.0 <= TIER2_ENTAILMENT_THRESHOLD <= 1.0
    assert 0.0 <= TIER2_PASS_SCORE <= 1.0
    assert 0.0 <= TIER2_HIGH_CONFIDENCE <= 1.0
    assert TIER2_PASS_SCORE <= TIER2_HIGH_CONFIDENCE
    assert 1 <= TIER3_LLM_PASS_SCORE <= 10
    assert TIER3_PERIPHERAL_HOP >= 1
    assert TIER3_PERIPHERAL_LIMIT >= 1
    assert LLM_TIMEOUT_SECONDS > 0
    assert abs(sum(OVERALL_WEIGHTS.values()) - 1.0) < 0.01

_validate_config()
```

## Model Configuration

While not in `verifier_config.py`, the following models are used and can be configured:

### NLI Model
**File**: `strategies/_nli.py`
**Default**: `cross-encoder/nli-deberta-v3-small` (~85MB)

```python
NLI_MODEL = os.getenv("QA_NLI_MODEL", "cross-encoder/nli-deberta-v3-small")
```

### Embedding Model
**File**: `strategies/chunked_claim.py`
**Default**: `all-MiniLM-L6-v2` (~22MB)

```python
EMBEDDING_MODEL = os.getenv("QA_EMBEDDING_MODEL", "all-MiniLM-L6-v2")
```

## Monitoring and Observability

Configuration values should be logged at agent initialization for debugging:

```python
logger.info(
    "QA Verifier config: TIER1_THRESHOLD=%s, TIER2_PASS=%s, TIER3_PASS=%s",
    TIER1_ENTITY_HALLUCINATION_THRESHOLD,
    TIER2_PASS_SCORE,
    TIER3_LLM_PASS_SCORE,
)
```

This helps diagnose configuration-related issues in production logs.
