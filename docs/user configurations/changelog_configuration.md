# Changelog Composer Agent Configuration

The Changelog Agent configuration allows customization of how changelog entries are categorized and formatted into the project's markdown file. It supports the following properties:

### 1. `format_style` (Format Standard)
*   **Options:** `keepachangelog`, `conventional`, `simple`
*   **Description:** Defines the structural standard used to output the changelog. `keepachangelog` follows standard categorical headers (e.g., Added, Changed, Removed), `conventional` follows the Conventional Commits style (e.g., feat, fix, chore), and `simple` uses a basic flat list approach.

### 2. `version` (Target Version)
*   **Options:** A string matching semver (e.g., `1.2.0`, `Unreleased`)
*   **Description:** The version header under which the new commit summaries and change groups will be appended to the current `changelog.md` file.