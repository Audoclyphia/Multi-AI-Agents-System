# Audoclyphia Multi-Agent System: System Evaluation Scorecard

**Generated**: 2026-06-26T00:11:50.221776+00:00  
**Data sources**: deterministic `update_report.json` + RAGAS/LLM-judge lane reports

> This report is generated programmatically from the JSON outputs. 
> Edit `evals/aggregate_reports.py`, not this file — regenerating overwrites it.

## Headline System Scores

| Workflow | Score | Label | Repos |
|---|---|---|---|
| Initialization | 0.7938 | good | 7 |
| Update | 0.7101 | good | 6 |
| Overall | 0.7552 | good | 13 |

## Per-Agent Scorecard

| Agent | Deterministic mean | Repos | Available | RAGAS lane score | Headline | Label |
|---|---|---|---|---|---|---|
| readme | 0.6963 | 13 | 1.0000 | 0.7573 | 0.6963 | acceptable |
| api | 0.8024 | 12 | 0.9231 | 0.5171 | 0.8024 | good |
| uml | 0.7729 | 12 | 0.9231 | 0.7204 | 0.7729 | good |
| orchestration | 0.9397 | 13 | 1.0000 | — | 0.9397 | excellent |
| retrieval | 0.0000 | 0 | 0.0000 | — | 0.0000 | critical |
| comments | 0.3844 | 5 | 0.8333 | 0.6926 | 0.3844 | very_poor |
| changelog | 0.6965 | 6 | 1.0000 | 0.8167 | 0.6965 | acceptable |

**Reading the table**: Deterministic mean is the heuristic score over repos where the agent ran. 
RAGAS lane score is the LLM-judge score for the same agent. Comments/changelog are update-only agents. 
Available = fraction of candidate repos where the agent produced output (low available_ratio means the agent failed to run or produced no output).

## Cohort Category Averages

### Initialize (7 repos, overall 0.7938)

| Category | Average |
|---|---|
| api | 0.8080 |
| orchestration | 0.9881 |
| readme | 0.6970 |
| uml | 0.7727 |

### Update (6 repos, overall 0.7101)

| Category | Average |
|---|---|
| api | 0.7969 |
| changelog | 0.6965 |
| comments | 0.3844 |
| orchestration | 0.8833 |
| readme | 0.6955 |
| uml | 0.7732 |

## CLEAR Framework

| Metric | Value |
|---|---|
| Repositories | 13 |
| Measured | 13 |
| Inferred | 0 |
| Composite average | 0.6580 |
