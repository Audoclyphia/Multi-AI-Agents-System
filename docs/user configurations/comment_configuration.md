# Comment Generation Agent Configuration

The Comment Agent configuration allows users to customize the behavior, style, and rules applied when automatically generating and injecting code comments. It supports the following properties:

### 1. `comment_style` (Comment Format)
*   **Options:** `docstring`, `inline`, `block`, `auto`
*   **Description:** Determines the stylistic format of the generated comment. Using `auto` allows the agent to decide the appropriate style based on the programming language and the node kind (e.g., function vs. variable).

### 2. `verbosity` (Comment Detail Level)
*   **Options:** `minimal`, `standard`, `detailed`
*   **Description:** Controls how extensive the generated comment should be. `minimal` produces one-liners, `standard` includes purpose and basic parameters, while `detailed` extends further to include examples and edge cases.

### 3. `comment_public_only` (Visibility Filter)
*   **Options:** `True` or `False`
*   **Description:** When set to `True`, the agent ignores private/internal nodes and only generates comments for public APIs, classes, and exported methods.