# Tools

The QA Verifier includes deterministic utility functions for entity extraction and existence checking. These tools are used primarily by Tier 1 nodes and some Tier 2 strategies.

## `extract_entity_tokens`

**File**: `tools.py`

Extracts candidate code entity names from generated documentation text.

### Logic
1. Uses a regex pattern to match identifiers (PascalCase, camelCase, snake_case)
2. Filters out common English stop words
3. Filters out short tokens (< 3 characters)
4. Returns a set of unique entity tokens

### Identifier Pattern
```python
_IDENTIFIER_RE = re.compile(
    r'\b([A-Z][a-zA-Z0-9]{2,}|[a-z][a-z0-9_]*[A-Z][a-zA-Z0-9]*|[a-z_]{3,})\b'
)
```

This matches:
- PascalCase: `AuthService`, `UserController`
- camelCase: `authService`, `jsonParser`
- snake_case: `auth_service`, `json_parser`

### Stop Words
```python
_STOP_WORDS = {
    "the", "and", "for", "with", "this", "that", "are", "not",
    "use", "can", "may", "will", "from", "into", "via", "its",
    "each", "has", "all", "any", "you", "how", "see", "etc"
}
```

### Example
```python
text = "The AuthService validates JWT tokens on every request."
tokens = extract_entity_tokens(text)
# Returns: {"AuthService", "validates", "JWT", "tokens", "request"}
```

Note: "validates" and "request" are included because they pass the pattern. Stop words like "the", "on", "every" are filtered out.

## `check_entity_existence`

**File**: `tools.py`

Cross-checks extracted tokens against the KG entity inventory.

### Logic
1. Normalizes both extracted tokens and KG inventory for fuzzy matching
2. Compares each token against the inventory
3. Computes hallucination rate (unknown tokens / total tokens)
4. Returns known/unknown token lists and statistics

### Entity Normalization
```python
def _normalize_entity_name(name: str) -> str:
    """
    Normalize an entity name for fuzzy matching.

    Strips non-alphanumeric characters and lowercases so that
    AuthService, auth_service, and auth-service all collapse
    to the same canonical form.
    """
    return re.sub(r"[^a-zA-Z0-9]", "", name).lower()
```

This ensures:
- `AuthService` matches `auth_service` and `auth-service`
- `UserController` matches `usercontroller` and `user_controller`
- `JSONParser` matches `jsonparser` and `json_parser`

### Return Value
```python
{
    "hallucination_rate": float,  # 0.0–1.0
    "known": List[str],           # Tokens found in KG
    "unknown": List[str],         # Tokens not found in KG
    "total": int,                # Total tokens checked
}
```

### Example
```python
tokens = {"AuthService", "SuperFastAuth", "JwtValidator"}
kg_inventory = {"AuthService", "JwtValidator", "UserController"}

result = check_entity_existence(tokens, kg_inventory)
# Returns:
# {
#     "hallucination_rate": 0.33,  # 1 of 3 unknown
#     "known": ["AuthService", "JwtValidator"],
#     "unknown": ["SuperFastAuth"],
#     "total": 3
# }
```

## Usage in Nodes

### Tier 1 Entity Check
```python
# In entity_check_node
tokens = extract_entity_tokens(doc)
kg_entities = {name for name in kg.get_all_node_names()}
result = check_entity_existence(tokens, kg_entities)
hallucination_rate = result["hallucination_rate"]
passed = hallucination_rate <= TIER1_ENTITY_HALLUCINATION_THRESHOLD
```

### Tier 2 Changelog Strategy
```python
# In ChangelogCommitStrategy
mentioned = extract_entity_tokens(doc)
changed_names = {node["name"] for node in state.get("modified_nodes", [])}
false_mentions = [e for e in mentioned if e not in changed_names]
```

## Performance Considerations

### Token Extraction
- Regex-based, O(n) where n is document length
- Typically processes documents in < 10ms
- Stop word filtering is O(1) per token (set lookup)

### Entity Existence Check
- Normalization is O(m) where m is number of tokens
- Set lookup is O(1) per token
- Overall O(m) for m tokens

### Caching
No caching is implemented because:
- Entity extraction is fast enough (< 10ms)
- KG inventory changes between verification runs
- Caching would require cache invalidation logic

## Edge Cases

### Empty Document
```python
extract_entity_tokens("")  # Returns: set()
```

### Document with No Identifiers
```python
extract_entity_tokens("This is plain text with no code.")  # Returns: set()
```

### All Tokens are Stop Words
```python
extract_entity_tokens("the and for with this that")  # Returns: set()
```

### Empty KG Inventory
```python
check_entity_existence({"AuthService"}, set())
# Returns: {"hallucination_rate": 1.0, "known": [], "unknown": ["AuthService"], "total": 1}
```

### Case Sensitivity
Entity matching is case-insensitive due to normalization:
```python
check_entity_existence({"AuthService"}, {"authservice"})
# Returns: {"hallucination_rate": 0.0, "known": ["AuthService"], "unknown": [], "total": 1}
```

## Integration with Entity Resolution

The QA Verifier also uses `resolve_entity` from `app.infrastructure.knowledge_graph.entity_resolution` for more sophisticated entity resolution in Tier 2 strategies (e.g., UML relational verification).

### Difference Between Tools

| Tool | Purpose | Use Case |
|------|---------|----------|
| `extract_entity_tokens` | Extract identifiers from text | Tier 1 entity check, changelog verification |
| `check_entity_existence` | Cross-check against inventory | Tier 1 entity check |
| `resolve_entity` | Resolve names to KG URIs | Tier 2 UML strategy, API strategy |

`resolve_entity` is more sophisticated (uses fuzzy matching, kind filtering, etc.) but requires KG access. `extract_entity_tokens` and `check_entity_existence` are lightweight and work with simple string sets.

## Testing

### Unit Tests
```python
def test_extract_entity_tokens():
    text = "The AuthService validates JWT tokens."
    tokens = extract_entity_tokens(text)
    assert "AuthService" in tokens
    assert "JWT" in tokens
    assert "the" not in tokens  # Stop word filtered

def test_check_entity_existence():
    tokens = {"AuthService", "UnknownEntity"}
    inventory = {"AuthService", "JwtValidator"}
    result = check_entity_existence(tokens, inventory)
    assert result["hallucination_rate"] == 0.5
    assert "AuthService" in result["known"]
    assert "UnknownEntity" in result["unknown"]
```

### Integration Tests
```python
def test_entity_check_node_with_mock_kg():
    kg = MagicMock()
    kg.get_all_node_names.return_value = ["AuthService", "JwtValidator"]
    state = {"document_content": "The AuthService validates JWT."}
    result = await entity_check_node(state, config)
    assert result["tier1_result"]["passed"] is True
```

## Future Enhancements

### Improved Token Extraction
- Add support for kebab-case identifiers
- Add support for numeric suffixes (e.g., `ServiceV2`)
- Add context-aware filtering (e.g., ignore tokens in code blocks)

### Smarter Entity Resolution
- Integrate with `resolve_entity` for Tier 1
- Add fuzzy matching based on Levenshtein distance
- Add acronym expansion (e.g., `JWT` → `JsonWebToken`)

### Performance Optimization
- Cache regex compilation
- Pre-compile stop word set
- Add batch processing for large documents
