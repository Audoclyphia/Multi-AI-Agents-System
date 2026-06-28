# Evaluation Results — Multi-Agent Documentation System

*Final evaluation report for the Audoclyphia multi-agent documentation system.
Part of the graduation project final documentation.*

---

## 1. Overview

This report presents the quantitative evaluation of the multi-agent system that
generates and maintains software documentation over a multi-repository knowledge
graph. The system operates in two workflows: an **initialization** workflow that
produces a documentation baseline, and an **update** workflow that regenerates
documentation in response to source changes (and additionally produces inline
code comments and a changelog).

Evaluation covers thirteen repository artifacts drawn from the
`audoclyphia-evals` organization, spanning both workflows and four languages
(Python, Java, C++, Go). Two complementary evaluation tracks are combined:

- a **deterministic artifact evaluator** that scores structural, coverage, and
  knowledge-graph-grounded metrics without external calls; and
- **LLM-as-a-judge benchmark lanes** that score semantic quality (accuracy,
  usefulness, faithfulness) along explicit rubric axes.

## 2. Methodology

### 2.1 Deterministic track

For each repository, seven documentation categories are scored on a [0, 1]
scale: API documentation, README, UML diagrams, inline comments, changelog,
orchestration result, and retrieval context. Category scores blend a structural
base score with two knowledge-graph-grounded signals: **truthfulness** (the
fraction of entities a document references that exist in the graph) and
**recall** (the fraction of graph entities of the relevant type that the
document covers). Truthfulness and recall are only applied when an external
knowledge-graph inventory is present, so that repositories without one are not
penalized.

A weighted mean over the available categories yields the per-repository overall
score. Repositories are then grouped into cohorts by lifecycle stage
(initialize / update), and three headline scores are reported: the
initialization score, the update score, and an overall combined score. The
category weights are given in Table 1.

**Table 1 — Category weights**

| Category | Weight | Applies to |
|---|---|---|
| API | 0.20 | both |
| README | 0.20 | both |
| UML | 0.15 | both |
| Comments | 0.15 | update only |
| Changelog | 0.10 | update only |
| Orchestration | 0.10 | both |
| Retrieval | 0.10 | both |

### 2.2 LLM-as-a-judge track

The comments and changelog lanes employ a structured LLM judge that returns
strict JSON scores along named rubric axes. The changelog lane scores
*structure*, *plausibility*, *specificity*, and *coverage*; the comments lane
scores *accuracy*, *usefulness*, and *concordance*. Each axis is graded on a
[0, 1] scale and the per-artifact score is the arithmetic mean of the axes.
The changelog lane additionally applies a deterministic structure floor so that
an empty or malformed changelog cannot score well on judge fluency alone. The
comments lane evaluates only the source files actually modified in the update,
determined by diffing the upstream repository history against the
initialization boundary.

### 2.3 Robustness

Score stability was verified by Monte Carlo perturbation of the category
weights (1000 trials). At ±30% weight noise the mean Spearman rank correlation
between perturbed and baseline orderings is 0.998, indicating that the headline
scores are not an artifact of weight selection.

## 3. Results

### 3.1 Headline scores

**Table 2 — Workflow scores**

| Workflow | Score | Rubric | Repositories |
|---|---|---|---|
| Initialization | 0.794 | good | 7 |
| Update | 0.710 | acceptable | 6 |
| Overall | **0.755** | good | 13 |

### 3.2 Per-agent scorecard

**Table 3 — Per-agent performance (deterministic mean)**

| Agent | Score | Range (min–max) | Coverage |
|---|---|---|---|
| Orchestration | 0.940 | 0.80–1.00 | 13/13 |
| API | 0.802 | 0.75–0.82 | 12/13 |
| UML | 0.773 | 0.70–0.83 | 12/13 |
| README | 0.696 | 0.63–0.76 | 13/13 |
| Changelog | 0.697 | 0.62–0.76 | 6/6 |
| Comments | 0.384 | 0.31–0.55 | 5/6 |
| Retrieval | — | — | 0/13 |

**Table 4 — LLM-judge semantic quality (update-only agents)**

| Agent | LLM-judge score | Strongest axis | Weakest axis |
|---|---|---|---|
| Changelog | 0.817 | structure / plausibility / specificity (0.9–1.0) | coverage (0.1–0.8) |
| Comments | 0.693 | accuracy (median ≈ 0.90) | usefulness (median ≈ 0.75) |

### 3.3 Cohort category averages

**Table 5 — Initialization cohort (n = 7)**

| Category | Average |
|---|---|
| Orchestration | 0.988 |
| API | 0.808 |
| UML | 0.773 |
| README | 0.697 |

**Table 6 — Update cohort (n = 6)**

| Category | Average |
|---|---|
| Orchestration | 0.883 |
| API | 0.797 |
| UML | 0.773 |
| README | 0.696 |
| Changelog | 0.697 |
| Comments | 0.384 |

### 3.4 Per-repository scores

| Repository | Score | Rubric |
|---|---|---|
| petclinic-visits-service | 0.816 | good |
| petclinic-vets-service | 0.809 | good |
| code | 0.798 | good |
| petclinic-customers-service | 0.795 | good |
| petclinic-api-gateway | 0.789 | good |
| black | 0.776 | good |
| spdlog | 0.773 | good |
| code_update | 0.741 | acceptable |
| petclinic-customers-service_update | 0.744 | acceptable |
| petclinic-visits-service_update | 0.712 | acceptable |
| spdlog_update | 0.691 | acceptable |
| petclinic-vets-service_update | 0.699 | acceptable |
| petclinic-api-gateway_update | 0.674 | acceptable |

## 4. Discussion

The system produces documentation of **good** overall quality (0.755), with the
initialization workflow (0.794) outperforming the update workflow (0.710). The
gap between the two workflows is attributable almost entirely to the comments
agent, discussed below.

**Orchestration, API, and UML** are the strongest subsystems. Orchestration
scoring reflects reliable pipeline health and consistent artifact production
across all repositories. API documentation achieves high structural compliance
(OpenAPI version validity, endpoint and response coverage). UML diagrams score
well on syntactic validity and structural depth, though knowledge-graph entity
recall is moderate, indicating that diagrams capture architectural structure
while naming a subset of the available entities.

**README** documentation is structurally sound — all repositories present the
expected overview, features, requirements, installation, quickstart, and usage
sections — and is held back principally by the absence of a dedicated
configuration section and by moderate entity recall.

**Changelog** generation is the higher of the two update-only agents. The
LLM judge confirms that changelogs are well-structured, plausible, and
specific (structure / plausibility / specificity all 0.9–1.0). The
differentiating axis is *coverage*: the degree to which each changelog
references the entities the knowledge graph records as changed. This ranges
from 0.1 to 0.8 across repositories and represents the most actionable
improvement target for this agent.

**Comments** exhibit the largest divergence between the two evaluation tracks.
The LLM judge rates the *quality of the comments produced* at 0.693, with
accuracy (median ≈ 0.90) and concordance (median ≈ 0.90) confirming that the
comments correctly describe the adjacent code. The deterministic track rates
*coverage and density* at 0.384. The two figures are complementary rather than
contradictory: the former measures semantic quality of comments that exist,
while the latter measures how comprehensively the codebase is commented.
Specifically, the deterministic score reflects a coverage gap — a small number
of comment patches relative to the number of functions in the knowledge graph
(function-coverage proxy ≈ 0.33). One repository
(`petclinic-customers-service_update`) produced no comments in its update run
and is scored accordingly.

**Retrieval** is reported as a data gap. The retrieval category requires a
per-run context-quality payload recording which document chunks each agent
retrieved and their ground-truth relevance. No such payload is currently
emitted by the orchestration pipeline, so the category is unscored rather than
penalized. This is a limitation of the current dataset, not of the generation
system.

## 5. Threats to validity

- **Dataset size.** Thirteen repositories is a small sample; per-agent
  averages should be read as indicative rather than statistically conclusive.
- **LLM-judge variance.** Judge scores are subject to model-level variance;
  pass@k replication (k = 3) is recommended for the final benchmark figures.
- **Deterministic heuristics.** Structural metrics (section coverage, comment
  density) are heuristic approximations of quality and may under- or
  over-count in edge cases; they are intended to complement, not replace, the
  LLM-judge track.
- **Single-language comment heuristic.** The deterministic comment
  standard-compliance detector recognizes Python (PEP 257) and JSDoc tag
  conventions literally; Java and C++ doc comments score 0.0 on this
  sub-metric by construction, which depresses the deterministic comment score
  for non-Python repositories. The LLM-judge score is the reliable semantic
  signal for these languages.

## 6. Conclusion

Across thirteen repositories and both workflows, the multi-agent documentation
system achieves an overall quality score of **0.755 (good)**, with
initialization at 0.794 and update at 0.710. The strongest subsystems are
orchestration, API documentation, and UML generation. The principal
improvement target is comment coverage in the update workflow: the comments
that are produced are of high semantic quality, but a smaller fraction of the
codebase is commented than the knowledge graph would suggest is desirable.
Changelog coverage is a secondary target. These findings are robust to
perturbation of the scoring weights.

---

## Appendix A — Reproducibility

The evaluation is fully reproducible from the repository. The commands below
regenerate all figures reported above.

```
# 1. Touched-file manifests (diffs upstream repo history)
python -m evals.diff_source

# 2. Deterministic evaluation
python -m evals.run_evals --output evals/output/update_report.json

# 3. LLM-judge lanes (requires OPENROUTER_API_KEY)
EVAL_OUTPUT_PREFIX=audoclyphia python -m pytest evals/lanes/test_changelog_quality.py
EVAL_OUTPUT_PREFIX=audoclyphia python -m pytest evals/lanes/test_comments_quality.py

# 4. Aggregate into the system scorecard
python -m evals.aggregate_reports

# 5. Sensitivity analysis
python -m evals.sensitivity_analysis --report evals/output/update_report.json
```

## Appendix B — Artifacts produced

| Artifact | Contents |
|---|---|
| `update_report.json` | Deterministic per-repository and cohort scores |
| `audoclyphia_changelog_quality_report.json` | Changelog LLM-judge scores (4 axes) |
| `audoclyphia_comments_quality_report.json` | Comments LLM-judge scores (3 axes) |
| `system_score.json` | Aggregated machine-readable scorecard |
| `COMPREHENSIVE_EVALUATION_REPORT.md` | Data-generated scorecard tables |
| `sensitivity_analysis_results.json` | Monte Carlo weight-stability results |
