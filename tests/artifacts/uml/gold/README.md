# Curated UML Gold Labels

This directory stores manually curated Mermaid diagrams used as high-quality labels
for offline DSPy optimization.

## Naming
- Preferred: `<timestamp>_class.md`, `<timestamp>_sequence.md`, `<timestamp>_architecture.md`
- Also supported by loader: `class.md`, `sequence.md`, `architecture.md`

## Curation Rules
- Keep only code that is supported by retrieved context.
- Remove invented classes, calls, and architecture components.
- Output must remain a fenced Mermaid block.

## Typical flow
1. Run `--init-gold-dir` once to copy latest candidates here.
2. Manually edit the copied files until factually correct.
3. Run optimization with `--run-optimize --gold-dir <this_dir>`.

## Multi-project scaling
- Keep one artifacts+gold directory pair per project.
- Use a manifest JSON file (see `tests/uml_agent/dspy_projects.example.json`) to list all projects.
- Run:
	- Build dataset: `python tests/uml_agent/offline_dspy_optimize.py --build-only --projects-manifest <manifest.json>`
	- Optimize with project holdout: `python tests/uml_agent/offline_dspy_optimize.py --run-optimize --projects-manifest <manifest.json> --dev-project-id <project_id>`
- The optimizer holds out one full project as dev by default when multiple projects are present.