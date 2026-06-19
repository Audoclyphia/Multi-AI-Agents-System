# UML Diagram Agent - Presentation Slides

## Slide 1: UML Diagram Agent Overview

**Purpose**: Generates UML diagrams from code repositories using knowledge graph-driven retrieval and parallel processing.

**Key Architecture**:
- **Shared Bulk Retrieval**: Deterministic context gathering (0 LLM calls) for repository overview, cluster summaries, and changed-file details
- **Fan-Out Pattern**: Routes to N parallel diagram lanes, one per requested diagram specification
- **Parallel Execution**: Each diagram runs independently through the full pipeline simultaneously

**Supported Diagram Types**:
- Architecture diagrams (system-level structure)
- Class diagrams (object-oriented design)
- Sequence diagrams (interaction flows)
- Component diagrams (modular organization)

**Input**: Repository ID, diagram specifications (type, scope, description)
**Output**: Mermaid/PlantUML code for each requested diagram

---

## Slide 2: UML Agent Technical Workflow

**Diagram Lane Pipeline** (runs in parallel for each diagram spec):

1. **Type Retrieval**: Fetch diagram-specific context from knowledge graph
2. **Gap Fill**: LLM identifies missing information and retrieves additional context
3. **Generate**: LLM creates initial diagram code using retrieved context
4. **Validate**: Syntax and structure validation against diagram type rules
5. **Sanitize**: Remove invalid elements and ensure compliance with standards
6. **Render Check**: Attempt to render the diagram to detect visual issues
7. **Conditional Fix**: If rendering fails → Render Fix node applies corrections
8. **Collect Result**: Store final diagram code in state

**Key Design Decisions**:
- **Hybrid Architecture**: Combines deterministic retrieval (fast) with LLM generation (flexible)
- **Parallel Processing**: All diagrams generated simultaneously, not sequentially
- **Self-Healing**: Automatic render checking and fixing loop ensures valid output
- **Context Grounded**: All generation based on actual KG data, not hallucination

**Performance**: Shared retrieval + parallel lanes = efficient multi-diagram generation
