# RAGAS Evaluation Rubrics for Audoclyphia Benchmarking

In order to enhance the accuracy and reliability of the LLM-as-a-judge approach in our RAGAS-based evaluation suite, we map traditional Likert-scale qualitative assessments to precise floating-point ranges (0.0 to 1.0). This prevents ambiguous answers from the judge model and aligns with evaluation best practices (such as explicitly defined grading criteria).

## 1. Comments Quality Metrics

When evaluating generated inline code comments or docstrings, the system uses the following three metrics:

### Semantic Accuracy (0.0 - 1.0)
Measures whether the docstring correctly describes what the code does. This acts as our "Answer Correctness" equivalent.
- **1.0 (Perfect):** The docstring accurately and comprehensively describes the functionality, inputs, and outputs shown in the code.
- **0.8 (Good):** The docstring is mostly accurate but misses minor details or nuances of the implementation.
- **0.5 (Partial):** The docstring correctly identifies the general purpose but misrepresents some logic or arguments.
- **0.0 (Poor):** The docstring is completely inaccurate or contradicts what the code actually does.

### Added Value (0.0 - 1.0)
Measures the information density and relevance. Does the comment provide context not immediately obvious from reading the raw code?
- **1.0 (High):** Explains *why* the code exists, outlines business logic, highlights edge cases, or clarifies non-obvious algorithms.
- **0.5 (Moderate):** Rephrases the function name or parameters in a slightly more readable way but lacks deeper context.
- **0.0 (Low/None):** Purely tautological (e.g., `def calculate_sum(a, b):` -> `"""Calculates sum of a and b."""`), adding zero value.

### Hallucination-Free (0.0 or 1.0)
A boolean constraint representing "Faithfulness" to the provided source code.
- **1.0 (Faithful):** Everything mentioned in the docstring is substantiated by the visible code or its signature.
- **0.0 (Hallucinated):** The docstring invents features, side-effects, variables, or contexts that are explicitly absent from the source code.

## 2. Changelog Quality Metrics

Evaluating project changelogs requires analyzing the structural and semantic quality of the update logs.

### Entry Clarity (0.0 - 1.0)
Measures the readability and professional tone of the changelog entries.
- **1.0 (Clear):** Entries use active voice, are concise, grammatically correct, and easily understandable by stakeholders.
- **0.8 (Minor Issues):** Mostly clear, with slight grammatical errors or awkward phrasing that doesn't impede understanding.
- **0.5 (Confusing):** Hard to read, overly technical jargon mixed poorly, or structurally inconsistent.
- **0.0 (Incomprehensible):** Fragments of text, completely unreadable, or unrelated strings.

### Appropriate Scope (0.0 - 1.0)
Evaluates whether the entries strike the right balance between being too vague ("fixed things") and too verbose ("changed variable x to y on line 42").
- **1.0 (Perfect Scope):** Summarizes the impact of the change at a feature or systemic level useful for developers and managers.
- **0.5 (Marginal Scope):** Either slightly too low-level (polluting the changelog with pure commit-log details) or slightly too high-level.
- **0.0 (Poor Scope):** Trivial code changes logged as major features, or massive system shifts logged as "updates".

### Correct Categorization (0.0, 0.5, 1.0)
Verifies adherence to standard changelog formats (e.g., Keep a Changelog: `Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`).
- **1.0 (Correct):** Entries are correctly bucketed into their appropriate categories.
- **0.5 (Uncategorized but valid):** The changelog lacks formal categories, but the list of changes is still grouped logically or is perfectly readable.
- **0.0 (Incorrect):** Entries are placed under blatantly wrong categories (e.g., a bug fix placed under `Added`).

## Methodological Sources
- **RAGAS (Retrieval Augmented Generation Assessment):** Adopted concepts from Answer Correctness and Faithfulness.
- **LLM-as-a-Judge Techniques:** Derived from MT-Bench and similar research emphasizing step-by-step reasoning and explicit Likert-to-float mappings to reduce model variance.
- **Keep a Changelog (keepachangelog.com):** Standardized parameters for what makes an acceptable changelog representation.
