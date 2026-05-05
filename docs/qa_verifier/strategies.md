# Strategies

Tier 2 uses the Strategy pattern to support different document types. Each strategy implements `DocVerificationStrategy` and is registered in `StrategyRegistry`.

## Strategy Pattern

### `DocVerificationStrategy` (Abstract Base)

**File**: `strategies/base.py`

Abstract base class defining the contract for all Tier 2 strategies.

```python
class DocVerificationStrategy(ABC):
    @property
    @abstractmethod
    def doc_type(self) -> str:
        """The doc_type string this strategy handles."""
        pass

    @abstractmethod
    async def verify(self, state: QAVerifierState, config: RunnableConfig) -> Dict[str, Any]:
        """Execute the verification logic for this strategy."""
        pass
```

### `StrategyRegistry` (Singleton Factory)

**File**: `strategies/registry.py`

Manages strategy instances and provides doc_type-based lookup.

#### Registration
Strategies register themselves at import time via the `@StrategyRegistry.register` decorator:

```python
@StrategyRegistry.register
class MyStrategy(DocVerificationStrategy):
    @property
    def doc_type(self) -> str:
        return "my_doc_type"
```

The decorator:
1. Instantiates the strategy class
2. Stores the instance in `_instances[doc_type]`
3. Logs the registration
4. Returns the class for normal import behavior

#### Retrieval
```python
strategy = StrategyRegistry.get("readme")
result = await strategy.verify(state, config)
```

#### Fallback Behavior
If a doc_type is not registered, the registry falls back to the `readme` strategy:
- Logs a warning about the fallback
- Returns the `ChunkedClaimStrategy` instance
- Ensures graceful degradation for unknown doc types

#### Introspection
```python
StrategyRegistry.registered_types()  # Returns list of registered doc_type strings
StrategyRegistry.clear()  # Resets registry (test-only)
```

## Concrete Strategies

### `ChunkedClaimStrategy`

**File**: `strategies/chunked_claim.py`
**Doc Type**: `readme`, and fallback for unknown types

Verifies README and prose markdown documents using NLI-based claim verification.

#### Approach
1. Split document by H2 headings into sections
2. For each section, extract 2–4 atomic claims via LLM (parallel)
3. Deduplicate claims across sections by embedding cosine similarity
4. For each unique claim, retrieve the most relevant KG node via `kg_vector_search()`
5. Run NLI cross-encoder to classify: entail | contradict | neutral
6. Score = entailment rate over deduplicated claims

#### Key Features
- **Section-based processing**: Each H2 section is independently verifiable
- **Claim deduplication**: Uses SentenceTransformer embeddings with cosine similarity (threshold 0.92)
- **Model caching**: The embedding model is cached per process to avoid reloading ~22MB
- **Parallel extraction**: Claims are extracted from all sections in parallel

#### Output
```python
{
    "tier2_result": TierResult(
        tier=2,
        passed=entailment_rate >= TIER2_PASS_SCORE,
        score=entailment_rate,
        issues=[f"Only {entailment_rate:.0%} of claims verified"],
        claim_verdicts=[...],
        used_node_uris=[...],
    ),
    "skip_tier3": entailment_rate >= TIER2_HIGH_CONFIDENCE,
}
```

### `StructuralApiStrategy`

**File**: `strategies/api.py`
**Doc Type**: `api`

Verifies OpenAPI/Swagger YAML specifications using deterministic structural checks.

#### Approach
1. Parse YAML/JSON to extract `operationIds` and endpoints
2. Resolve each `operationId` against KG handler nodes
3. Compute compliance score based on found/missing handlers
4. Return deterministic TierResult with detailed claim verdicts

#### Key Features
- **Deterministic**: No LLM calls, no NLI
- **Markdown fence stripping**: Handles docs wrapped in `\`\`\`yaml` or `\`\`\`json` fences
- **Format detection**: Auto-detects YAML vs JSON based on content
- **Handler resolution**: Uses `resolve_entity()` to map operationIds to KG URIs

#### Output
```python
{
    "tier2_result": TierResult(
        tier=2,
        passed=compliance_score >= TIER2_PASS_SCORE,
        score=compliance_score,
        issues=[f"Missing handlers: {missing_operation_ids}"],
        claim_verdicts=[
            ClaimVerdict(
                claim=f"Operation {op_id} exists",
                source_node_uri=handler_uri,
                label="entailment" if found else "contradiction",
                score=1.0 if found else 0.0,
            )
        ],
        used_node_uris=[...],
    )
}
```

### `UMLRelationalStrategy`

**File**: `strategies/uml_relational.py`
**Doc Type**: `uml`

Verifies Mermaid/PlantUML diagrams using deterministic relationship verification.

#### Approach
1. Parse diagram syntax to extract claimed edges `(src, rel_type, dst)` and class attributes
2. Resolve entity names to KG URIs via `resolve_entity()`
3. For each claimed edge: call `get_related_nodes(src_uri)` and check if `dst_uri` appears
4. For each claimed class attribute: check if the KG node has a child FUNCTION node with matching name
5. Score = (verified_edges + verified_attrs) / (total_edges + total_attrs)

#### Key Features
- **Deterministic**: No LLM calls, no NLI
- **Multiple diagram types**: Supports Mermaid classDiagram, sequenceDiagram, flowchart, and PlantUML
- **Bidirectional edge checking**: Checks both forward and reverse directions (penalizes wrong direction)
- **Attribute verification**: Verifies class members (methods/fields) as child nodes

#### Edge Type Mapping

| Mermaid Syntax | KG Relation |
|----------------|--------------|
| `--|>` | `INHERITS` |
| `..|>` | `IMPLEMENTS` |
| `-->` | Any (undirected) |
| `--*` | `CONTAINS` |
| `--o` | `CONTAINS` |

#### Output
```python
{
    "tier2_result": TierResult(
        tier=2,
        passed=score >= TIER2_PASS_SCORE,
        score=score,
        issues=[f"UML relationship/attribute mismatch ({failed} of {total} checks failed)"],
        claim_verdicts=[
            ClaimVerdict(
                claim=f"{src} -[{rel}]-> {dst}",
                source_node_uri=src_uri,
                label="entailment" if edge_exists else "contradiction",
                score=1.0 if edge_exists else 0.0,
            )
        ],
        used_node_uris=[...],
    )
}
```

### `ChangelogCommitStrategy`

**File**: `strategies/changelog.py`
**Doc Type**: `changelog`

Verifies changelog entries against the current commit's node delta.

#### Approach
1. Build ground-truth set from `modified_nodes`, `added_nodes`, and `deleted_nodes` in state
2. Extract entity tokens from changelog text
3. Check if mentioned entities are in the current commit's changed nodes
4. Compute hallucination rate (false mentions / total mentions)
5. Use lenient threshold (40%) to avoid false positives

#### Key Features
- **Current-commit scope**: Only verifies entries generated for the current push, not historical entries
- **No KG query**: Uses state's commit delta directly (no external KG access)
- **Lenient threshold**: Changelog prose naturally references related context beyond directly-changed nodes
- **No LLM calls**: Purely deterministic

#### Output
```python
{
    "tier2_result": TierResult(
        tier=2,
        passed=hallucination_rate <= 0.40,
        score=1.0 - hallucination_rate,
        issues=[f"Changelog references {len(false_mentions)} entities not in current commit"],
        used_node_uris=[],
    )
}
```

## Adding a New Strategy

### Step 1: Create Strategy File

```python
# strategies/my_doc_type.py
from __future__ import annotations
import logging
from typing import Any, Dict
from langchain_core.runnables.config import RunnableConfig
from ..state import QAVerifierState, TierResult
from ..verifier_config import TIER2_PASS_SCORE
from .base import DocVerificationStrategy
from .registry import StrategyRegistry

logger = logging.getLogger(__name__)

@StrategyRegistry.register
class MyDocTypeStrategy(DocVerificationStrategy):
    @property
    def doc_type(self) -> str:
        return "my_doc_type"

    async def verify(self, state: QAVerifierState, config: RunnableConfig) -> Dict[str, Any]:
        kg = config["configurable"].get("kg")
        doc = state.get("document_content", "")

        if not doc.strip():
            return {"tier2_result": TierResult(tier=2, passed=True, score=1.0, issues=[], used_node_uris=[])}

        # Implementation here
        score = 0.85  # Computed score
        passed = score >= TIER2_PASS_SCORE

        return {
            "tier2_result": TierResult(
                tier=2, passed=passed, score=score,
                issues=[], used_node_uris=[], claim_verdicts=[],
            )
        }
```

### Step 2: Import in `__init__.py`

```python
# strategies/__init__.py
from .base import DocVerificationStrategy
from .registry import StrategyRegistry

# Import all strategies to trigger registration
from .chunked_claim import ChunkedClaimStrategy
from .api import StructuralApiStrategy
from .uml_relational import UMLRelationalStrategy
from .changelog import ChangelogCommitStrategy
from .my_doc_type import MyDocTypeStrategy  # Add your strategy

__all__ = [
    "DocVerificationStrategy",
    "StrategyRegistry",
]
```

### Step 3: Test

```python
# tests/qa_verifier/test_unit_tier2_strategies.py
class TestMyDocTypeStrategy:
    async def test_verify_passes(self):
        strategy = MyDocTypeStrategy()
        state = {"document_content": "Test content", "doc_type": "my_doc_type"}
        result = await strategy.verify(state, config)
        assert result["tier2_result"]["passed"] is True
```

## Strategy Comparison

| Strategy | Doc Type | LLM Calls | NLI | KG Queries | Deterministic |
|----------|----------|-----------|-----|------------|---------------|
| ChunkedClaimStrategy | readme | Yes (claim extraction) | Yes | Yes (vector search) | No |
| StructuralApiStrategy | api | No | No | Yes (resolve_entity) | Yes |
| UMLRelationalStrategy | uml | No | No | Yes (get_related_nodes) | Yes |
| ChangelogCommitStrategy | changelog | No | No | No (uses state delta) | Yes |

## Anti-Contamination Compliance

All strategies must follow the anti-contamination rule:
- **DO NOT** use `state['retrieved_context']` or `state['kg_context']`
- **DO** use fresh KG queries: `kg_vector_search()`, `get_peripheral_nodes()`, `get_related_nodes()`
- **DO** use state's commit delta for changelog (not historical data)

The strategy contract includes this as a documented requirement, but it's enforced by honor system (no runtime check).

## Error Handling

### Vacuous Passes
Strategies return a vacuous pass when verification cannot proceed:
```python
return {
    "tier2_result": TierResult(
        tier=2, passed=True, score=0.75,
        issues=["Reason for vacuous pass"],
        used_node_uris=[], claim_verdicts=[],
    )
}
```

Common reasons:
- Empty document
- No KG available
- Parse failure (e.g., invalid YAML)
- No claims extracted

### LLM Timeouts
Strategies that use LLM calls wrap them in `asyncio.wait_for` with `LLM_TIMEOUT_SECONDS`.

### KG Failures
KG query failures are caught and logged, resulting in a vacuous pass.

## Performance Characteristics

| Strategy | Latency | CPU | Memory | Notes |
|----------|---------|-----|--------|-------|
| ChunkedClaimStrategy | ~200–500ms | Medium | Medium | Depends on claim count |
| StructuralApiStrategy | ~50–100ms | Low | Low | Deterministic parsing |
| UMLRelationalStrategy | ~100–200ms | Low | Low | Depends on edge count |
| ChangelogCommitStrategy | ~10–20ms | Low | Low | No KG queries |

## Testing

Each strategy has dedicated test classes in `test_unit_tier2_strategies.py`:
- `TestChunkedClaimStrategy`
- `TestStructuralApiStrategy`
- `TestUMLRelationalStrategy`
- `TestChangelogCommitStrategy`

Tests cover:
- Normal verification flow
- Edge cases (empty doc, no KG, parse failures)
- Vacuous pass scenarios
- Mocked KG and LLM for reproducibility
