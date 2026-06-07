# Comment Agent

The `CommentAgent` is a policy-based code comment generator. It consumes a list of KG Node URIs and the raw file contents directly from the `DocSynthesizer` orchestrator. It then resolves their full data from the Knowledge Graph, and enforces documentation policy via a rule-based decision engine. The LLM is used primarily for comment text generation and batch diff generation.

## Core Capabilities
- **Targeted Commenting:** Generates inline comments or docstrings for specific Nodes (Functions, Classes, Endpoints, etc.) by referencing exact URIs.
- **Upfront Batch Generation:** Uses semantic grouping to generate comments for up to 20 nodes per LLM call, massively improving speed and reducing token exhaustion. 
- **Semantic Memory Integration:** Relies on an `embedding_checker` to pull historically accurate examples (`good_example` / `failure_pattern`) that specifically match the *purpose* of the code being documented.
- **Diff Injection:** Generates clean patches (unified diffs) that are safely returned to the orchestrator for review or commit, rather than mutating the disk directly mid-flight.
- **Quality Reflection:** Evaluates generated comments deterministically before accepting them, autonomously retrying failed outputs on a per-node basis.
