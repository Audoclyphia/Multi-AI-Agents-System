# Comment Agent

The `CommentAgent` is a policy-based code comment generator. It consumes a list of KG Node URIs (or a repository for modified files), resolves their full data from the Knowledge Graph, and enforces documentation policy via a rule-based decision engine. The LLM is used primarily for comment text generation and batch diff generation.

## Core Capabilities
- **Targeted Commenting:** Generates inline comments or docstrings for specific Nodes (Functions, Classes, Endpoints, etc.) by referencing exact URIs.
- **Differential Processing:** Can be configured to only run over recently modified code.
- **Contextual Batching:** Groups nodes logically by class, file, or cluster to ensure the LLM has sufficient context without blowing up the token window.
- **Diff Injection:** Generates clean patches that can be applied safely back to the source code without destroying un-targeted lines.
- **Memory Integration:** Remembers good examples and failure patterns (e.g., hallucinated parameters) across runs using the `retrieve_memories` and `update_memories` pathways.
