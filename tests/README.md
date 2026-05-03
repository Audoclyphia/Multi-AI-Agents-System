# API Documentation Agent Tests

This directory contains comprehensive tests for the API Documentation Agent using the **Ragas** evaluation framework.

## Overview

The tests evaluate the API Documentation Agent's ability to generate high-quality OpenAPI documentation from endpoint paths and summaries. We use Ragas metrics to objectively measure:

- **Completeness**: Are all required OpenAPI fields present?
- **Accuracy**: Is the inferred HTTP method correct? Are parameters and responses accurate?
- **Clarity**: Are descriptions clear and informative?
- **OpenAPI Compliance**: Does the output follow OpenAPI 3.0 standards?
- **Semantic Similarity**: How similar is the output to reference documentation?

## Setup

### 1. Install Test Dependencies

```bash
pip install -r tests/requirements-tests.txt
```

### 2. Configure Environment

Ensure your `.env` file contains the OpenRouter API key:

```env
OPENROUTER_API_KEY=sk-or-v1-your-key-here
OPENROUTER_MODEL=arcee-ai/trinity-large-preview:free
OPENROUTER_EVAL_MODEL=meta-llama/llama-3.3-70b-instruct:free
```

### 3. Verify Setup

```bash
python tests/run_tests.py --check
```

## Running Tests

### Run Unified Comprehensive Evaluation + Benchmark Suite (Recommended)

```bash
python scripts/run_evaluation_suite.py --mode comprehensive --output-prefix latest
```

This orchestrates deterministic evaluation and benchmark lanes together (API/README/UML/comments/changelog) and writes merged reports for research reporting.

### Run All Tests

```bash
python tests/run_tests.py
```

### Run with Verbose Output

```bash
python tests/run_tests.py --verbose
```

### Run Quick Evaluation (No Pytest)

```bash
python tests/run_tests.py --eval
```

### Run Only Metrics Tests

```bash
python tests/run_tests.py --metrics-only
```

### Run Only Agent Tests

```bash
python tests/run_tests.py --agent-only
```

### Using Pytest Directly

```bash
# From project root
pytest tests/test_api_agent_ragas.py -v -s

# Run specific test
pytest tests/test_api_agent_ragas.py::TestApiAgentWithRagas::test_login_endpoint_documentation -v
```

### Workflow Agent Benchmark Lanes

Run comments-agent benchmark subset:

```bash
pytest tests/doc_synthesizer/test_unit.py -q --tb=short -k "TestInvokeComments or test_bug2_comment_agent_receives_file_changes"
```

Run changelog-agent benchmark subset:

```bash
pytest tests/orchestrator/test_unit.py -q --tb=short -k "TestRunChangelog or test_both_agents_called_for_update_with_commits or test_changelog_comes_from_changelog_content_key"
```

## Test Structure

```
tests/
├── __init__.py                 # Package marker
├── conftest.py                 # Pytest fixtures and configuration
├── pytest.ini                  # Pytest configuration with markers
├── ragas_llm_setup.py          # OpenRouter LLM setup for Ragas
├── run_tests.py                # Test runner script
├── requirements-tests.txt      # Test-specific dependencies
├── README.md                   # This file
├── orchestrator/               # Orchestrator agent tests
│   ├── conftest.py
│   ├── test_unit.py           # Unit tests (no LLM)
│   └── test_integration.py    # Integration tests
├── doc_synthesizer/           # DocSynthesizer agent tests
│   ├── conftest.py
│   ├── test_unit.py           # Unit tests
│   └── test_smoke.py          # Smoke tests (real LLM/KG)
├── readme_agent/               # README Agent tests (NEW)
│   ├── conftest.py
│   ├── test_unit.py           # Unit tests (from test_readme_agent.py)
│   ├── test_integration.py    # Integration tests (from test_readme_agent_local_llm.py)
│   └── test_evaluation.py     # Evaluation tests (from test_readme_agent_ragas.py)
├── uml_agent/                  # UML Diagram Agent tests
│   ├── conftest.py
│   ├── test_nodes.py          # Unit tests
│   ├── test_generators.py     # Unit tests
│   ├── test_integration.py    # Integration tests
│   ├── test_evaluation.py     # Evaluation tests (Ragas)
│   └── test_smoke.py          # Smoke tests
├── utils/                      # Shared utility tests (NEW)
│   ├── conftest.py
│   ├── test_context_processing.py
│   └── test_memory_hierarchy.py
└── infrastructure/             # Infrastructure tests (NEW)
    ├── conftest.py
    ├── test_neo4j_provider_p0.py
    ├── test_neo4j_provider_p1.py
    └── test_rabbitmq_taskresult_ingest.py
```

### Test Markers (Pytest)

Tests are categorized using pytest markers for easy selection:

- **`unit`**: Deterministic unit tests (no external deps, fast)
- **`integration`**: Integration tests (may use mocks, no real LLM)
- **`smoke`**: Smoke tests (real LLM/KG, costly)
- **`evaluation`**: Evaluation tests (Ragas, costly LLM calls)

### Running Tests by Marker

```bash
# Run only deterministic unit tests (fast, no LLM) - RECOMMENDED for CI
pytest tests/ -m "not smoke and not evaluation" -v

# Run unit tests for specific agent
pytest tests/readme_agent/test_unit.py -v
pytest tests/orchestrator/test_unit.py -v
pytest tests/doc_synthesizer/test_unit.py -v

# Run all tests for a specific agent
pytest tests/readme_agent/ -v
pytest tests/uml_agent/ -v

# Run integration tests (may use mocks, no real LLM)
pytest tests/ -m "integration and not smoke" -v

# Run evaluation tests (costly, requires LLM)
pytest tests/ -m "evaluation" -v

# Run smoke tests (real LLM/KG)
pytest tests/ -m "smoke" -v

# Run all tests except smoke and evaluation (CI-friendly)
pytest tests/ -m "not smoke and not evaluation" -v --tb=short
```

## Ragas Metrics Used

### 1. RubricsScore (Completeness)
Evaluates documentation completeness using rubric-based scoring (1-5 scale):
- Score 1: Missing essential fields
- Score 5: Fully complete with all OpenAPI fields

### 2. AspectCritic (Accuracy & Compliance)
Binary evaluation for specific aspects:
- Accuracy: Correct HTTP method inference
- OpenAPI Compliance: Valid structure and field naming

### 3. AspectCritic (Clarity)
Binary evaluation (0 or 1) of documentation clarity based on:
- Description quality
- Parameter documentation
- Response documentation

### 4. SemanticSimilarity
Measures how semantically similar generated documentation is to reference documentation using sentence embeddings.

## Evaluation Thresholds

Current minimum thresholds for tests to pass:

| Metric | Threshold |
|--------|-----------|
| Completeness | 0.4 (40%) |
| Accuracy | 0.5 (50%) |
| Overall Average | 0.4 (40%) |

## Example Output

```
BATCH EVALUATION SUMMARY
============================================================

/auth/login (POST):
  Average Score: 0.70
  - completeness: 0.80
  - accuracy: 1.00
  - clarity: 1.00
  - openapi_compliance: 1.00

/users/{id} (GET):
  Average Score: 0.60
  - completeness: 0.60
  - accuracy: 1.00
  - clarity: 0.00
  - openapi_compliance: 0.80

Overall Average: 0.65
```

## Writing New Tests

### Testing a New Endpoint

```python
@pytest.mark.asyncio
async def test_new_endpoint(self, api_agent):
    endpoint = "/my/new/endpoint"
    summary = "Description of what this endpoint does"
    
    result = await run_agent_for_endpoint(api_agent, endpoint, summary)
    docs = parse_generated_docs(result)
    
    eval_results = await self.evaluator.evaluate_all(
        endpoint=endpoint,
        generated_docs=docs,
        expected_method="POST",  # Expected HTTP method
    )
    
    # Assert quality thresholds
    assert eval_results["accuracy"].score >= 0.5
```

### Adding Custom Metrics

```python
async def evaluate_custom_aspect(self, endpoint, docs):
    from ragas.metrics import AspectCritic
    
    scorer = AspectCritic(
        name="my_custom_aspect",
        definition="My custom evaluation criteria...",
        llm=self.llm
    )
    
    sample = SingleTurnSample(
        user_input=f"Generate docs for {endpoint}",
        response=json.dumps(docs),
    )
    
    return await scorer.single_turn_ascore(sample)
```

## Troubleshooting

### LiteLLM Connection Issues

If you see connection errors, ensure:
1. OpenRouter API key is valid
2. Model name is correct (check OpenRouter dashboard)
3. Network allows HTTPS to api.openrouter.ai

### Import Errors

Ensure project root is in Python path:
```python
import sys
sys.path.insert(0, "/path/to/Multi-AI-Agents-System")
```

### Slow Tests

- Use `--quick` flag for faster subset
- Consider caching with `DiskCacheBackend` for repeated runs
- Use a faster eval model

## References

- [Ragas Documentation](https://docs.ragas.io/)
- [OpenRouter API](https://openrouter.ai/docs)
- [OpenAPI 3.0 Specification](https://swagger.io/specification/)
