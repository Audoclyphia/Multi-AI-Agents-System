# Metrics and Equations

All deterministic category scores are normalized to [0, 1]. Coefficients are profile-driven (not hardcoded in paper text): the active profile comes from [evals/metric_profile.py](../../evals/metric_profile.py) or a user-supplied JSON via `--metric-profile`.

## Profile-driven notation

Let $\theta$ be the active metric profile. For each category, base and truthfulness coefficients are read from $\theta$.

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
- code_coverage: matched mentioned entities / total knowledge graph entities (when KG inventory exists)

$$
B_{api} = w_TT + w_VV + w_EE + w_DD + w_SS + w_RR + w_PP
$$

Truthfulness-adjusted score (when validated):

$$
S_{api} = (1 - \lambda_{api})B_{api} + \lambda_{api}X_{api}
$$

Fallback without KG validation:

$$
S_{api} = B_{api}
$$

## README metrics

Sub-metrics:
- section_coverage: matched expected README sections / expected sections
- code_block_presence: 1 if fenced code block exists
- heading_count_score: min(1, heading_count / 8)
- readability_proxy: Standardized Flesch Reading Ease (FRE) formula mapped to [0, 1]. Technical documentation often scores lower (e.g. 30-40, "difficult") due to short compound structures, making this a stable baseline.
- length_score: min(1, word_count / 350)
- existence_ratio: matched mentioned entities / mentioned entities (when KG inventory exists)
- code_coverage: matched mentioned entities / total knowledge graph entities (when KG inventory exists)

$$
B_{readme} = w_CC + w_BB + w_HH + w_RR + w_LL
$$

$$
S_{readme} = (1 - \lambda_{readme})B_{readme} + \lambda_{readme}X_{readme}
$$

Fallback without KG validation:

$$
S_{readme} = B_{readme}
$$

## UML/Mermaid metrics

Sub-metrics:
- syntax_ratio: diagrams with recognized Mermaid type prefix / diagram count
- non_empty_ratio: non-empty diagrams / diagram count
- error_free_ratio: diagrams without known error markers / diagram count
- relation_ratio: diagrams containing relation signals / diagram count
- svg_render_success_ratio: diagrams with matching SVG output and no render-error markers / diagram count
- structural_depth_ratio: diagrams with non-trivial entity/edge counts ($\ge 3$ nodes, $\ge 2$ edges) / diagram count
- existence_ratio: matched mentioned entities / mentioned entities (when KG inventory exists)
- code_coverage: matched mentioned entities / total knowledge graph entities (when KG inventory exists)

$$
B_{uml} = w_YY + w_NN + w_FF + w_QQ + w_VV + w_DD
$$

$$
S_{uml} = (1 - \lambda_{uml})B_{uml} + \lambda_{uml}X_{uml}
$$

Fallback without KG validation:

$$
S_{uml} = B_{uml}
$$

Renderability policy (from profile):
- hard cap mode:

$$
S_{uml}^{final} = \min(S_{uml}, c_{uml}) \quad \text{if } V < 1.0
$$

- soft penalty mode:

$$
S_{uml}^{final} = S_{uml} \cdot (1 - \alpha(1 - V))
$$

## Orchestrator metadata metrics

Sub-metrics:
- field_presence: fraction of required fields present
- task_type_valid: initialize/update flag correctness
- documentation_present: measures the richness / non-trivial length of the generated documentation.
- cross_artifact_consistency: explicitly measures alignment (e.g., UML entities mentioned in README, API paths appearing in UML).
- doc_synth_status: status signal from DocSynthesizer
- metadata_presence: metadata object is present
- sub_agent_diversity: ratio of successfully executed sub-agents relative to the expected count.
- comments_agent_status: status proxy for comments sub-agent execution quality
- changelog_agent_status: status proxy for changelog-agent execution quality (update flow)
- confidence_proxy: reliability proxy derived from evaluator notes

$$
S_{orch} = w_FF + w_TT + w_DD + w_AA + w_SS + w_MM + w_VV + w_CC + w_GG
$$

## Retrieval/context-quality metrics

**IMPORTANT LIMITATION:** The deterministic pipeline lacks explicit ground-truth query labels. As such, the variables below are computed as heuristic density proxies built off chunk counts and coverage, and function as relative signals rather than absolute retrieval precision.

Sub-metrics:
- file_hit_rate: proxy estimation derived from chunk counts (e.g., clamp(chunks/10)).
- span_hit_rate: proxy estimation based on covered planned sections.
- symbol_hit_rate: averaged proxy from file/span hit rates.
- coverage_ratio: fraction of required topics/sections covered by retrieved context.
- precision_ratio: binary density heuristic based on non-zero retrieval outputs.

$$
S_{retrieval} = w_FF + w_YY + w_SS + w_CC + w_PP
$$

## Overall repository score

Only available categories are included:

$$
S_{overall} = \frac{\sum_i \omega_i S_i}{\sum_i \omega_i}
$$

The category weights $\omega_i$ are read from the active metric profile.

## Proxy calibration without human labels

Calibration script: [scripts/calibrate_metric_profile.py](../../scripts/calibrate_metric_profile.py)

Current calibration objective (random-search over profile parameters):

$$
\mathcal{L}(\theta) = \frac{1}{|\mathcal{C}|}\sum_{c \in \mathcal{C}}(\hat{S}_c(\theta) - T_c)^2 + \lambda\lVert\theta - \theta_0\rVert_2^2
$$

Where:
- $T_c$ is category proxy target extracted from benchmark artifacts (single-model or multi-model median)
- workflow proxy targets are modeled as lifecycle-scoped orchestration metric keys: `orchestration_metric::<metric_key>::<lifecycle_scope>` (derived from workflow benchmark lane metadata)
- $\hat{S}_c(\theta)$ is deterministic category mean recomputed under candidate profile $\theta$
- workflow targets align against deterministic orchestration status metrics (for example `comments_agent_status`, `changelog_agent_status`), and lifecycle scope is applied from lane mapping rather than hardcoded agent branches
- $\theta_0$ is default profile baseline
- $\lambda$ is regularization strength

This is an interim no-human-label calibration strategy and does not replace human evaluation or significance testing.

## Methodological notes

- Runtime metrics in this file are deterministic and file-based; LLM-as-judge evaluation is handled separately in pytest benchmark modules.
- Existence-ratio terms are only blended into scores when KG inventory is present (circular derivation from orchestrator payloads is disabled).
- Retrieval category contributes when retrieval payload is present and valid.
- Confidence proxy is reported for diagnostics; it is not a direct weighted component of the overall score.
- Lifecycle cohorts (`initialize`, `update`, `unknown`) are summarized separately in report output for fair trend analysis.

Implementation references:
- [evals/metric_profile.py](../../evals/metric_profile.py)
- [evals/metrics.py](../../evals/metrics.py)
- [scripts/calibrate_metric_profile.py](../../scripts/calibrate_metric_profile.py)
