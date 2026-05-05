# Prompts

The QA Verifier uses LLM prompts for two main purposes: claim decomposition in Tier 2 and judgment in Tier 3. All prompts are centralized in `prompts.py`.

## Claim Decomposition Prompts

Used by Tier 2 strategies (primarily `ChunkedClaimStrategy`) to break down documentation into atomic verifiable claims.

### `CLAIM_DECOMPOSITION_SYSTEM`

The system prompt that defines the LLM's role and output format.

```python
CLAIM_DECOMPOSITION_SYSTEM = """
You are a claim extractor. Given a generated documentation section,
extract {min_claims}–{max_claims} atomic, verifiable factual claims.

Rules:
- Each claim must be a single, self-contained statement about the codebase.
- Focus on behavioral claims: what a class/function/module DOES.
- Do NOT include formatting observations, style comments, or meta-statements.
- Output ONLY a JSON array of strings. No preamble, no markdown fences.

Example output:
["AuthService validates JWT tokens on every request.",
 "UserController exposes a GET /users/{id} endpoint.",
 "The PaymentModule depends on StripeClient for payment processing."]
"""
```

### `CLAIM_DECOMPOSITION_USER`

The user prompt that provides the document content to analyze.

```python
CLAIM_DECOMPOSITION_USER = """
Documentation to analyze:
---
{document_content}
---

Extract {min_claims}–{max_claims} atomic factual claims about the codebase.
"""
```

### Usage

```python
# In ChunkedClaimStrategy._extract_claims_for_section
system_content = CLAIM_DECOMPOSITION_SYSTEM.format(
    min_claims=per_section_min,
    max_claims=per_section_max,
)
user_content = CLAIM_DECOMPOSITION_USER.format(
    document_content=section[:2000],  # Cap to avoid token overflow
    min_claims=per_section_min,
    max_claims=per_section_max,
)

response = await llm.ainvoke([
    SystemMessage(content=system_content),
    HumanMessage(content=user_content),
])
```

### Claim Quality Criteria

The prompt emphasizes:
- **Atomicity**: Each claim should be a single, self-contained statement
- **Behavioral focus**: Claims should describe what code DOES, not how it's formatted
- **Verifiability**: Claims should be checkable against the KG
- **No meta-statements**: Avoid claims like "This section describes..." or "The following code shows..."

### Example Output

**Input**:
```
The AuthService class handles user authentication. It validates JWT tokens
on every request and checks user credentials against the database.
```

**Output**:
```json
[
  "AuthService handles user authentication.",
  "AuthService validates JWT tokens on every request.",
  "AuthService checks user credentials against the database."
]
```

### Fences Handling

The LLM may wrap the JSON in markdown fences. The strategy strips these:
```python
if raw.startswith("```json"):
    raw = raw[7:]
elif raw.startswith("```"):
    raw = raw[3:]
if raw.endswith("```"):
    raw = raw[:-3]
```

## LLM Judge Prompts

Used by Tier 3 to evaluate the document against peripheral KG nodes.

### `LLM_JUDGE_SYSTEM`

The system prompt that defines the LLM judge's role and output schema.

```python
LLM_JUDGE_SYSTEM = """
You are a strict documentation quality judge for software repositories.
You receive a generated documentation artifact and a set of GROUND TRUTH
knowledge graph nodes that represent the actual codebase facts.

IMPORTANT: These KG nodes were NOT available to the documentation generator.
They are independent ground truth. Use them to detect hallucinations and gaps.

Score the documentation on a scale of 1–10 and identify specific issues.

Respond ONLY with a JSON object. No preamble. No markdown.
Schema:
{
  "score": <int 1–10>,
  "verdict": "pass" | "fail" | "partial",
  "claims": [{"claim": <string>, "verdict": "PASS" | "FAIL"}],
  "hallucinated_claims": [<string>, ...],
  "missing_entities": [<string>, ...],
  "contradicted_facts": [<string>, ...],
  "rationale": <string, ≤ 200 chars>
}
"""
```

### `LLM_JUDGE_USER`

The user prompt that provides the document and peripheral nodes.

```python
LLM_JUDGE_USER = """
Documentation to judge:
---
{document_content}
---

Ground truth KG nodes (NOT seen by the generator):
---
{peripheral_nodes_text}
---

Judge the documentation. Return only JSON.
"""
```

### Usage

```python
# In llm_judge_node
peripheral_text = _format_peripheral_nodes(peripheral_nodes)

response = await asyncio.wait_for(
    llm.ainvoke([
        SystemMessage(content=LLM_JUDGE_SYSTEM),
        HumanMessage(content=LLM_JUDGE_USER.format(
            document_content=document_content[:7000],
            peripheral_nodes_text=peripheral_text,
        )),
    ]),
    timeout=LLM_TIMEOUT_SECONDS,
)
```

### Output Schema

| Field | Type | Description |
|-------|------|-------------|
| `score` | int (1–10) | Overall quality score |
| `verdict` | string | `"pass"`, `"fail"`, or `"partial"` |
| `claims` | array | Per-claim verdicts (optional) |
| `hallucinated_claims` | array | Claims not supported by KG |
| `missing_entities` | array | Entities mentioned but not in KG |
| `contradicted_facts` | array | Claims that contradict KG facts |
| `rationale` | string | Brief explanation (≤200 chars) |

### Example Output

**Input Document**:
```
The AuthService validates JWT tokens on every request. It uses the
SuperFastAuth library for performance.
```

**Peripheral Nodes**:
```
- [CLASS] AuthService (src/auth/service.py): Handles user authentication and JWT validation
- [CLASS] JwtValidator (src/auth/validator.py): Validates JWT tokens
```

**Output**:
```json
{
  "score": 7,
  "verdict": "partial",
  "claims": [
    {"claim": "AuthService validates JWT tokens on every request.", "verdict": "PASS"},
    {"claim": "AuthService uses SuperFastAuth library.", "verdict": "FAIL"}
  ],
  "hallucinated_claims": ["AuthService uses SuperFastAuth library."],
  "missing_entities": [],
  "contradicted_facts": [],
  "rationale": "Most claims are accurate, but SuperFastAuth is not in the codebase."
}
```

### Score Interpretation

| Score Range | Verdict | Meaning |
|-------------|---------|---------|
| 8–10 | pass | High quality, minimal issues |
| 5–7 | partial | Acceptable with some issues |
| 1–4 | fail | Poor quality, significant issues |

The `TIER3_LLM_PASS_SCORE` threshold (default 6) determines the minimum score for a pass.

## Prompt Design Principles

### Anti-Contamination Emphasis

Both prompts explicitly state that the KG nodes were NOT available to the generator:
- "IMPORTANT: These KG nodes were NOT available to the documentation generator."
- "They are independent ground truth."

This reinforces the anti-contamination guarantee and guides the LLM to use the provided nodes as fresh evidence.

### Structured Output Enforcement

Both prompts demand JSON output with no preamble:
- "Output ONLY a JSON array of strings. No preamble, no markdown fences."
- "Respond ONLY with a JSON object. No preamble. No markdown."

This reduces parsing complexity and ensures consistent output format.

### Task-Specific Instructions

#### Claim Decomposition
- Focus on behavioral claims (what code DOES)
- Avoid formatting observations
- Enforce atomicity (single, self-contained statements)

#### LLM Judge
- Score on a 1–10 scale
- Identify specific issue types (hallucinations, missing entities, contradictions)
- Provide brief rationale (≤200 chars)

### Fallback Handling

The strategy includes fallback parsing for when the LLM doesn't follow instructions exactly:
```python
try:
    parsed = json.loads(raw)
except json.JSONDecodeError:
    m = re.search(r'\{.*\}', raw, re.DOTALL)
    parsed = json.loads(m.group(0)) if m else {}
```

This handles cases where the LLM adds explanatory text before/after the JSON.

## Configuration

Prompt parameters are configurable via `verifier_config.py`:

```python
TIER2_MIN_CLAIMS = 5   # Minimum claims to extract per section
TIER2_MAX_CLAIMS = 15  # Maximum claims to extract per section
TIER3_LLM_PASS_SCORE = 6  # Minimum score for Tier 3 pass
LLM_TIMEOUT_SECONDS = 30.0  # Timeout for LLM calls
```

## Testing Prompts

### Unit Tests

```python
def test_claim_decomposition_prompt_formatting():
    system = CLAIM_DECOMPOSITION_SYSTEM.format(min_claims=2, max_claims=5)
    assert "{min_claims}" not in system  # Should be replaced
    assert "2–5" in system

def test_llm_judge_prompt_formatting():
    user = LLM_JUDGE_USER.format(
        document_content="Test doc",
        peripheral_nodes_text="Test nodes"
    )
    assert "{document_content}" not in user
    assert "Test doc" in user
```

### Integration Tests

```python
async def test_claim_extraction_with_mock_llm():
    llm = MagicMock()
    llm.ainvoke.return_value = AIMessage(content='["Claim 1", "Claim 2"]')
    claims = await _extract_claims_for_section("Test section", llm)
    assert claims == ["Claim 1", "Claim 2"]
```

## Future Enhancements

### Few-Shot Examples

Add few-shot examples to prompts to improve LLM adherence:
```python
CLAIM_DECOMPOSITION_SYSTEM = """
Example 1:
Input: "The UserService manages user data."
Output: ["UserService manages user data."]

Example 2:
Input: "The API exposes endpoints for CRUD operations."
Output: ["API exposes endpoints for CRUD operations."]

Now extract claims for the following:
...
"""
```

### Chain-of-Thought

Add chain-of-thought reasoning for complex judgments:
```python
LLM_JUDGE_SYSTEM = """
First, analyze the documentation against the KG nodes step by step:
1. Identify claims in the documentation
2. For each claim, check if it's supported by KG nodes
3. Identify hallucinations (claims not in KG)
4. Identify missing entities (KG nodes not mentioned)
5. Compute overall score

Then output your final JSON.
"""
```

### Dynamic Prompting

Adjust prompt complexity based on document length or doc_type:
```python
if len(document_content) > 5000:
    # Use simpler prompt for long documents
    system = CLAIM_DECOMPOSITION_SYSTEM_SIMPLE
else:
    # Use detailed prompt for short documents
    system = CLAIM_DECOMPOSITION_SYSTEM_DETAILED
```
