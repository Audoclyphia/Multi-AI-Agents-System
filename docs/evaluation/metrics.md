# Metrics and Equations

All category scores are normalized to [0, 1].

## API documentation metrics

Sub-metrics:
- top_level_presence: fraction of {openapi, info, paths} present
- openapi_version_valid: 1 if version starts with 3.
- endpoint_coverage: 1 if at least one endpoint exists
- operation_density: operations / endpoints
- summary_ratio: operations with summary / total operations
- description_ratio: operations with description / total operations
- responses_ratio: operations with responses / total operations
- existence_ratio: matched mentioned entities / mentioned entities (when KG inventory exists)

Base score:

$$
B_{api} = 0.20T + 0.10V + 0.15E + 0.15D + 0.15S + 0.10R + 0.15P
$$

Truthfulness-adjusted score (when validated):

$$
S_{api} = 0.88B_{api} + 0.12X_{api}
$$

Fallback without KG validation:

$$
S_{api} = B_{api}
$$

Where:
- $T$ = top_level_presence
- $V$ = openapi_version_valid
- $E$ = endpoint_coverage
- $D$ = operation_density
- $S$ = summary_ratio
- $R$ = description_ratio
- $P$ = responses_ratio
- $X_{api}$ = existence_ratio

## README metrics

Sub-metrics:
- section_coverage: matched expected README sections / expected sections
- code_block_presence: 1 if fenced code block exists
- heading_count_score: min(1, heading_count / 8)
- readability_proxy: distance from target average sentence length
- length_score: min(1, word_count / 350)
- existence_ratio: matched mentioned entities / mentioned entities (when KG inventory exists)

Base score:

$$
B_{readme} = 0.45C + 0.15B + 0.15H + 0.15R + 0.10L
$$

Truthfulness-adjusted score (when validated):

$$
S_{readme} = 0.90B_{readme} + 0.10X_{readme}
$$

Fallback without KG validation:

$$
S_{readme} = B_{readme}
$$

Where:
- $C$ = section_coverage
- $B$ = code_block_presence
- $H$ = heading_count_score
- $R$ = readability_proxy
- $L$ = length_score
- $X_{readme}$ = existence_ratio

## UML/Mermaid metrics

Sub-metrics:
- syntax_ratio: diagrams with recognized Mermaid type prefix / diagram count
- non_empty_ratio: non-empty diagrams / diagram count
- error_free_ratio: diagrams without known error markers / diagram count
- relation_ratio: diagrams containing relation signals / diagram count
- existence_ratio: matched mentioned entities / mentioned entities (when KG inventory exists)

Base score:

$$
B_{uml} = 0.35Y + 0.25N + 0.20F + 0.20Q
$$

Truthfulness-adjusted score (when validated):

$$
S_{uml} = 0.85B_{uml} + 0.15X_{uml}
$$

Fallback without KG validation:

$$
S_{uml} = B_{uml}
$$

Where:
- $Y$ = syntax_ratio
- $N$ = non_empty_ratio
- $F$ = error_free_ratio
- $Q$ = relation_ratio
- $X_{uml}$ = existence_ratio

## Orchestrator metadata metrics

Sub-metrics:
- field_presence: fraction of required fields present
- task_type_valid: initialize/update flag correctness
- documentation_present: top-level documentation exists
- doc_synth_status: status signal from DocSynthesizer
- metadata_presence: metadata object is present
- confidence_proxy: reliability proxy derived from evaluator notes

Category score:

$$
S_{orch} = 0.25F + 0.15T + 0.25D + 0.20S + 0.15M
$$

Where:
- $F$ = field_presence
- $T$ = task_type_valid
- $D$ = documentation_present
- $S$ = doc_synth_status
- $M$ = metadata_presence

## Retrieval/context-quality metrics

Sub-metrics:
- file_hit_rate
- symbol_hit_rate
- span_hit_rate
- coverage_ratio
- precision_ratio

Category score:

$$
S_{retrieval} = 0.30F + 0.25Y + 0.25S + 0.10C + 0.10P
$$

Where:
- $F$ = file_hit_rate
- $Y$ = symbol_hit_rate
- $S$ = span_hit_rate
- $C$ = coverage_ratio
- $P$ = precision_ratio

## Overall repository score

Only available categories are included:

$$
S_{overall} = \frac{\sum_i w_i S_i}{\sum_i w_i}
$$

Default weights:
- API: 0.35
- README: 0.30
- UML: 0.20
- Orchestration metadata: 0.15
- Retrieval/context quality: 0.15

Methodological notes:
- Existence-ratio terms are only blended into scores when KG inventory is present.
- Retrieval category contributes when retrieval payload is present and valid.
- Confidence proxy is reported for diagnostics; it is not a direct weighted component of the overall score.

Implementation reference:
- [evals/metrics.py](../../evals/metrics.py)
