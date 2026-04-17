# Evaluation Artifacts & Reports

This directory contains the outputs of the deterministic evaluator and the LLM-as-a-judge benchmark suites.

## Canonical Files

The following files represent the current "ground truth" outputs of the evaluation framework and are the only files that should be parsed by secondary scripts (e.g. `calibrate_metric_profile.py` or LaTeX generators).

- `latest_comprehensive_evaluation.json`: The fully populated pipeline report containing both the deterministic metrics and the LLM-as-a-judge benchmark targets.
- `latest_deterministic_evaluation.json`: The deterministic-only metrics computed across the local artifact repository without external calls.
- `calibration_report.json`: The diagnostic output from the `calibrate_metric_profile.py` script showing the parameter search results.
- `multi_model_benchmark_summary.json`: The aggregated summary of performance metrics across requested external models.

## Archiving

Historical or exploratory runs not intended for direct publication should be stored in the `archive/` subdirectory to avoid cluttering the primary report space.
