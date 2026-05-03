# Rubrics and Thresholds

## 1-5 rubric mapping

Normalized score -> rubric level:
- [0.00, 0.40) -> 1 (very poor)
- [0.40, 0.60) -> 2 (weak)
- [0.60, 0.75) -> 3 (acceptable)
- [0.75, 0.90) -> 4 (good)
- [0.90, 1.00] -> 5 (excellent)

Implementation reference:
- [evals/rubrics.py](../../evals/rubrics.py)

## How this maps to existing checks

The current tests already define practical quality guardrails. This evaluator preserves those ideas in a deterministic scoring form.

API baseline thresholds from existing tests:
- completeness >= 0.4
- accuracy >= 0.5
- batch overall >= 0.4

Code references:
- [tests/test_api_agent_ragas.py](../../tests/test_api_agent_ragas.py)

README baseline thresholds from existing tests:
- overall quality >= 4.0 / 10
- technical depth >= 3.0 / 10
- readability >= 3.0 / 10
- rubric >= 2 / 5

Code references:
- [tests/readme_agent/test_evaluation.py](../../tests/readme_agent/test_evaluation.py)

UML baseline thresholds from existing tests:
- syntax pass == 1
- grounding pass == 1
- rubric >= 2 / 5
- readability >= 3.0 / 10
- accuracy >= 3.0 / 10
- overall >= 3.0 / 10

Code references:
- [tests/uml_agent/test_evaluation.py](../../tests/uml_agent/test_evaluation.py)

## Why keep rubric levels

Rubrics are easier to discuss in papers and review meetings than raw decimals.
A level 1-5 label supports:
- quick quality triage
- release gates
- longitudinal comparisons across repos and runs

Scope boundary:
- These rubric levels are applied by the deterministic runtime evaluator in `evals`.
- LLM-as-judge benchmark tests can be used in parallel, but are not part of runtime rubric computation.

## Reliability and uncertainty notes

Each category now also reports:
- confidence_proxy: a deterministic reliability indicator derived from diagnostic notes
- notes: explicit reasons for low confidence or missing inputs

Interpretation rules:
- high score + high confidence_proxy: good candidate for automated acceptance
- high score + low confidence_proxy: review manually before acceptance
- low score + high confidence_proxy: likely true quality issue
- low score + low confidence_proxy: quality may be low, but input coverage may also be incomplete

Truthfulness caveat:
- existence-ratio checks are only validated when a KG entity inventory file is provided.
- if no KG inventory exists, score fallback uses the base structural formula and notes record this condition.
