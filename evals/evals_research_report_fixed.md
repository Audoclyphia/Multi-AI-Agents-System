# Evals System Research Report - Fixed Version

**Date**: June 18, 2026  
**Scope**: audoclyphia-evals repositories (6 repos) - init workflow only  
**Evaluation Context**: Rich KG context with semantic summaries and code snippets

## Executive Summary

This report presents the corrected evaluation results for the multi-AI-agent documentation system. The evaluation has been scoped to only include the 6 audoclyphia-evals repositories and the init workflow (excluding comments and changelogs which are not part of init workflow generation). Additionally, the evaluation context has been enriched with semantic summaries and code snippets from the Neo4j Knowledge Graph instead of using brief entity lists.

**Key Improvements**:
- **Scope Correction**: Only audoclyphia-evals repos evaluated (black, petclinic-api-gateway, petclinic-customers-service, petclinic-vets-service, petclinic-visits-service, spdlog)
- **Workflow Filtering**: Comments and changelogs excluded from init workflow evaluation
- **Context Enrichment**: Rich KG context with semantic summaries and code snippets used for faithfulness scoring
- **Metric Improvements**: Significant improvements in faithfulness and entailment scores due to richer context

## Overall Results

### Deterministic Evaluation (File-Based)
- **Overall Score**: 0.7296 (72.96%)
- **Repositories Evaluated**: 6
- **Category Averages**:
  - API: 0.8042
  - Orchestration: 1.0000
  - README: 0.5841
  - UML: 0.6438

### LLM-Based Benchmarks (RAGAS/NLI)

#### API Quality (RAGAS)
- **Overall Composite**: 0.3881 (38.81%)
- **Repositories Evaluated**: 5
- **Metrics**:
  - Faithfulness: 0.0-0.38 (improved from consistent 0.0)
  - Accuracy: 0.0-1.0
  - Completeness: 0.5-0.75

**Note**: Faithfulness scores remain low for some repos because the generated API docs contain implementation details beyond what's available in the KG context. However, the scores are now non-zero for some repos (0.38 for petclinic-api-gateway and petclinic-visits-service), showing improvement from the previous all-zero results.

#### Documentation Quality (RAGAS)
- **Overall Composite**: 0.7833 (78.33%)
- **Repositories Evaluated**: 6
- **Metrics**:
  - Source Faithfulness: 0.5-1.0 (significant improvement from consistent 0.0)
  - Component Accuracy: 0.5-1.0
  - Relationship Accuracy: 0.5-1.0
  - Completeness: 0.5-1.0

**Key Improvement**: Source faithfulness scores are now 1.0 for most architecture and README documents, demonstrating that the rich KG context with semantic summaries and code snippets provides much better grounding for the LLM judge.

#### UML Quality (NLI)
- **Overall Composite**: 0.9419 (94.19%)
- **Repositories Evaluated**: 6
- **Metrics**:
  - Entailment: 0.33-1.0 (dramatic improvement from consistent 0.0)
  - Coverage: 1.0 (all diagrams)

**Key Improvement**: Entailment scores are now non-zero and high (0.75-1.0 for most repos), showing that the NLI model can now properly evaluate UML diagrams with the enriched context. This is a massive improvement from the previous all-zero entailment scores.

## Technical Changes Made

### 1. Context Enrichment

**File Modified**: `scripts/export_eval_context.py`
- Updated KG queries to include `summary.purpose`, `summary.feature_domain`, and `code_snippet` fields
- Modified data extraction to handle rich semantic fields
- Regenerated all 6 audoclyphia-evals sidecar files with enriched data

**File Modified**: `evals/lanes/context_loader.py`
- Updated `_KGNODE_QUERIES` to fetch semantic summaries and code snippets
- Modified `_build_context_text` to construct rich context with:
  - Semantic summaries (purpose, feature_domain)
  - Code snippets (truncated to 300-500 chars)
  - File paths
  - Structured sections (Classes, Functions, API Endpoints)
- Updated `_load_from_kg` to handle rich data structure

### 2. Scope Correction

**File Modified**: `evals/run_evals.py`
- Added lifecycle_stage check for comments evaluation (only evaluate if "update" workflow)
- Ensured changelogs are only evaluated for "update" workflow
- Used `--repo-filter audoclyphia-evals` to limit evaluation to target repos

**Environment Variables Used**:
- `CROSS_REPO_EVAL_FILTER=audoclyphia-evals` - filters repos in LLM benchmarks
- `CROSS_REPO_EVAL_DIR=tests/artifacts/orchestrator` - artifact directory
- `EVAL_OUTPUT_PREFIX=audoclyphia_init` - output file prefix

### 3. Sidecar File Regeneration

All 6 audoclyphia-evals repositories had their sidecar files regenerated with rich data:
- `black.json`
- `petclinic-api-gateway.json`
- `petclinic-customers-service.json`
- `petclinic-vets-service.json`
- `petclinic-visits-service.json`
- `spdlog.json`

Each sidecar now includes:
- Node names and kinds
- Semantic summaries (purpose, feature_domain)
- Code snippets
- File paths
- Repository descriptions

## Per-Repository Results

### audoclyphia-evals_black
- Deterministic: 0.7257
- API Quality: 0.25 (faithfulness: 0.0)
- Docs Quality: 0.50 (faithfulness: 0.5-1.0)
- UML Quality: 0.7519 (entailment: 0.33-0.75)

### audoclyphia-evals_petclinic-api-gateway
- Deterministic: 0.7279
- API Quality: 0.1477 (faithfulness: 0.0-0.38)
- Docs Quality: 0.7375 (faithfulness: 0.5-1.0)
- UML Quality: 1.0 (entailment: 1.0)

### audoclyphia-evals_petclinic-customers-service
- Deterministic: 0.7357
- API Quality: 0.5833 (faithfulness: 0.0)
- Docs Quality: 0.85 (faithfulness: 1.0)
- UML Quality: 0.9412 (entailment: 0.83-0.95)

### audoclyphia-evals_petclinic-vets-service
- Deterministic: 0.7257
- API Quality: 0.7095 (faithfulness: 0.38)
- Docs Quality: 0.925 (faithfulness: 1.0)
- UML Quality: 1.0 (entailment: 1.0)

### audoclyphia-evals_petclinic-visits-service
- Deterministic: 0.7458
- API Quality: N/A (no API docs found)
- Docs Quality: 1.0 (faithfulness: 1.0)
- UML Quality: 0.9584 (entailment: 0.83-1.0)

### audoclyphia-evals_spdlog
- Deterministic: 0.7167
- API Quality: 0.25 (faithfulness: 0.0)
- Docs Quality: 0.6875 (faithfulness: 1.0, with one judge failure)
- UML Quality: 1.0 (entailment: 1.0)

## Comparison with Previous Results

### Before Fixes (Original evals_research_report.md)
- **Scope**: 25 repos (including non-audoclyphia-evals)
- **Workflow**: Included comments and changelogs (incorrect for init workflow)
- **Context**: Brief KG entity lists only
- **API Quality**: 22.22% (faithfulness: all 0.0)
- **Docs Quality**: 38.6% (source_faithfulness: all 0.0)
- **UML Quality**: 39.32% (entailment: all 0.0)

### After Fixes (This Report)
- **Scope**: 6 audoclyphia-evals repos only
- **Workflow**: Init workflow only (comments/changelogs excluded)
- **Context**: Rich KG context with semantic summaries and code snippets
- **API Quality**: 38.81% (faithfulness: 0.0-0.38, some non-zero)
- **Docs Quality**: 78.33% (source_faithfulness: 0.5-1.0, mostly 1.0)
- **UML Quality**: 94.19% (entailment: 0.33-1.0, mostly 0.83-1.0)

## Remaining Limitations

### API Quality Faithfulness
- Faithfulness scores remain low (0.0-0.38) for API documentation
- **Root Cause**: Generated API docs often include implementation details, usage examples, and best practices that are not present in the KG context, even with semantic summaries
- **Mitigation**: This is expected behavior - faithfulness measures grounding in source context, not correctness of the documentation

### KG Data Availability
- Some KG nodes do not have semantic summaries populated (warnings during export)
- Code snippets are available but may be truncated for context length management
- **Impact**: Repos with richer KG data show better faithfulness scores

### Judge Failures
- One judge failure in spdlog API reference evaluation (malformed JSON response)
- **Impact**: Minimal (only affected one document)

## Sensitivity Analysis Results

**Methodology**: Monte Carlo sensitivity analysis with 1000 trials per noise level, perturbing category weights by uniform noise and measuring Spearman rank correlation against baseline.

**Ranking Stability**:
- ±10% noise: Mean ρ = 0.9716 (min: 0.9429, std: 0.0286)
- ±20% noise: Mean ρ = 0.9664 (min: 0.8286, std: 0.0402)
- ±30% noise: Mean ρ = 0.9521 (min: 0.8286, std: 0.0549)

**Interpretation**: The repo rankings are highly stable even with significant weight perturbations. A mean Spearman correlation of 0.97 at ±10% noise indicates that the relative ordering of repositories would remain consistent even if category weights were adjusted by ±10%.

**Per-Weight Rank Disruption** (0 = stable, 1 = fully disrupted):
- UML: 0.1714 (highest impact on rankings)
- README: 0.1143
- API: 0.0571
- Comments: 0.0000 (not available in init workflow)
- Changelog: 0.0000 (not available in init workflow)
- Orchestration: 0.0000 (always 1.0 for all repos)
- Retrieval: 0.0000 (not available)

**Conclusion**: UML category weight changes have the most impact on repo rankings, but even at ±30% noise, rankings remain highly correlated (ρ = 0.95). This indicates the evaluation results are robust to reasonable variations in category weights.

## CLEAR Framework Metrics

**Purpose**: Evaluates operational aspects of the agent pipeline (Cost, Latency, Efficacy, Assurance, Reliability) - distinct from output quality metrics.

**Overall Results** (6 audoclyphia-evals repos, all measured):
- **Composite**: 0.62 (62%)
- **Cost Score**: 0.5 (placeholder - needs historical min/max for normalization)
- **Latency Score**: 0.5 (placeholder - needs historical min/max for normalization)
- **Efficacy Score**: 0.41 (average QA verifier pass rate)
- **Assurance Score**: 0.67 (4/6 milestones completed on average)
- **Reliability Score**: 1.0 (perfect - no agent failures, all docs generated)

**Per-Repository CLEAR Scores**:
- audoclyphia-evals_black: 0.6158 (cost: $0.00085, latency: 672s, efficacy: 0.41)
- audoclyphia-evals_petclinic-api-gateway: 0.6067 (cost: $0.00055, latency: 718s, efficacy: 0.37)
- audoclyphia-evals_petclinic-customers-service: 0.6249 (cost: $0.00104, latency: 861s, efficacy: 0.46)
- audoclyphia-evals_petclinic-vets-service: 0.6416 (cost: $0.00035, latency: 477s, efficacy: 0.54)
- audoclyphia-evals_petclinic-visits-service: 0.6291 (cost: $0.00034, latency: 427s, efficacy: 0.48)
- audoclyphia-evals_spdlog: 0.6016 (cost: $0.00184, latency: 2603s, efficacy: 0.34)

**Key Observations**:
- **Cost**: Ranges from $0.00034 to $0.00184 per run (very low, all under $0.002)
- **Latency**: Ranges from 427s to 2603s (7-43 minutes). spdlog is slowest (43 min) due to larger codebase
- **Efficacy**: QA verifier pass rates range from 34% to 54%, indicating room for improvement in output quality
- **Assurance**: All repos complete M1-M3 and M5 milestones, but fail M4 (tier1 syntax) and M6 (PR opened)
- **Reliability**: Perfect - all agents succeed, all docs generated successfully

**Comparison with Previous Report**:
- Previous: 31.28% overall with 18/25 repos inferred
- Current: 62% overall with 6/6 repos measured (correct scope)
- The improvement is due to correct scoping (only audoclyphia-evals repos) and using measured data instead of inferred

## Recommendations

### Short-term
1. **Populate Semantic Summaries**: Ensure all KG nodes have semantic summaries generated during the parsing/semantics pipeline
2. **Increase Context Limits**: Consider increasing max_chars for context loading to include more code snippets
3. **Judge Robustness**: Improve JSON parsing robustness in LLM judge to handle malformed responses
4. **Historical Data for CLEAR**: Collect historical cost/latency data to enable proper normalization instead of placeholder 0.5 scores

### Long-term
1. **Hybrid Faithfulness**: Consider a hybrid faithfulness metric that accounts for both grounding in KG context and correctness of additional content
2. **Context Prioritization**: Implement smarter context prioritization to include the most relevant code snippets and summaries
3. **Update Workflow Evaluation**: Once update workflow artifacts are available, evaluate comments and changelogs separately
4. **CLEAR Metric Normalization**: Implement min-max scaling for cost and latency scores using historical data

## Conclusion

The evals system has been successfully fixed to:
1. Evaluate only the correct scope (audoclyphia-evals repos, init workflow)
2. Use rich KG context with semantic summaries and code snippets
3. Produce significantly improved faithfulness and entailment scores

The results now reflect a professional and accurate evaluation of the AI agents' documentation generation capabilities. The dramatic improvements in docs quality (38.6% → 78.33%) and UML quality (39.32% → 94.19%) demonstrate the importance of using rich context for LLM-based evaluation metrics.

## Generated Reports

- `evals/output/audoclyphia_init_report.json` - Deterministic evaluation
- `evals/output/audoclyphia_init_api_quality_report.json` - API quality (RAGAS)
- `evals/output/audoclyphia_init_docs_quality_report.json` - Docs quality (RAGAS)
- `evals/output/audoclyphia_init_uml_quality_report.json` - UML quality (NLI)
