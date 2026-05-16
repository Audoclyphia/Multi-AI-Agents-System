# README Generation Configuration

The following configurations are available to customize how the README is generated:

### 1. `audience` (Target Audience)
*   **Options:** `users`, `developers`, `contributors`, `internal`

### 2. `goal` (Primary Goal of the README)
*   **Options:** `get_started_fast`, `api_reference`, `contribution_focused`, `architecture_overview`

### 3. `verbosity` (Level of Detail)
*   **Options:** `minimal`, `standard`, `detailed`

### 4. `tone` (Writing Style)
*   **Options:** `neutral`, `friendly`, `formal`

### 5. `include_badges` (Badge Generation Policy)
*   **Options:** `none`, `detected`, `custom`

### 6. `custom_badges` (List of Custom Badges)
*   **Options:** A list of strings (typically markdown badge URLs or syntax).

### 7. `sections` (Included Document Sections)
*   **Options:** A list of section names. Uses values from `ALL_AVAILABLE_SECTIONS`, which include:
    *   `title_description`
    *   `project_overview`
    *   `features`
    *   `requirements`
    *   `installation`
    *   `quickstart`
    *   `usage`
    *   `configuration`
    *   `api`
    *   `cli_reference`
    *   `architecture`
    *   `project_structure`
    *   `development`
    *   `testing`
    *   `contributing`
    *   `license`

### 8. `project_scope` (Multi-Repository / Meta Scope)
*   **Options:** `True` or `False`

### 9. `markdown` (Per-file Output Overrides)
*   **Options:** A list of `MarkdownOutputConfig` objects containing overrides: `file_path`, `title`, `tone`, `sections`, `include_badges`, `include_folder_structure`, `image_path`.
