# UML Diagram Generation Configuration

The UML Agent configuration is defined by a dictionary of diagram specifications. Each diagram to be generated requires its own configuration block with the following customizable properties:

### 1. `type` (Diagram Type)
*   **Options:** `class`, `sequence`, `architecture`

### 2. `syntax` (Output Rendering Syntax)
*   **Options:** `mermaid`, `plantuml` (Defaults to `mermaid` if absent)

### 3. `title` (Diagram Title)
*   **Options:** A string representing the display title of the diagram.

### 4. `description` (Diagram Purpose)
*   **Options:** A descriptive string explaining what the diagram should illustrate and guiding the LLM generation process.

### 5. `include_in_readme` (Readme Integration)
*   **Options:** `True` or `False` (Determines if a placeholder for this specific diagram should be rendered in the main documentation/README).

### 6. `include_legend` (Legend Generation)
*   **Options:** `True` or `False` (Instructs the generator to append a legend explaining the colors, shapes, or edge types used in the diagram).

### 7. `style` (Visual and Detail Style)
*   **Options:** A string hint guiding the visual output or detail level (e.g., `simple`, `detailed`, `include attributes`).

### 8. `scope` (Contextual Scope of the Diagram)
*   **Options:** A string defining bounds.
    *   *For Class diagrams:* Specific module level, whole repository, etc.
    *   *For Architecture diagrams:* Deployment view, logical view, etc.
    *   *For Sequence diagrams:* Specific module, specific function, etc.

### 9. `whole_project` (Multi-Repository / Global Context)
*   **Options:** `True` or `False` (Indicates whether to include contextual nodes from other microservices/sibling repositories in the diagram—primarily used in Architecture diagrams).