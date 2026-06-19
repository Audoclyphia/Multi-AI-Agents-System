"""Prompts for the agentic README generation workflow.

Organised into sections:

1.  **System prompt builder** — audience / goal / verbosity / tone aware.
2.  **Agentic retrieval prompt** — instructs the LLM on how to use the
    KG tools (relational + semantic channels).
3.  **Context verification prompt** — checks whether collected context
    is sufficient for each planned section.
4.  **Section generation prompts** — per-section instructions (preserved
    from the original implementation).
5.  **Grounded validation prompt** — reviewer that sees both the draft
    *and* the source context.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from .state import (
    Audience,
    BadgeStyle,
    Goal,
    ReadmeConfig,
    RepositoryContext,
    Tone,
    Verbosity,
)


# ============================================================================
# 1.  System Prompt Builder
# ============================================================================

def build_system_prompt(config: ReadmeConfig) -> str:
    """Build the base system prompt based on configuration."""

    audience_instructions = {
        Audience.USERS: (
            "Your target audience is END USERS who want to use the software.\n"
            "- Focus on practical usage and getting started quickly\n"
            "- Avoid deep technical implementation details\n"
            "- Emphasize benefits and use cases\n"
            "- Use simple, accessible language\n"
            "- Prioritize installation and usage examples"
        ),
        Audience.DEVELOPERS: (
            "Your target audience is DEVELOPERS who will integrate with or extend this project.\n"
            "- Include technical details and API documentation\n"
            "- Explain architecture decisions and patterns\n"
            "- Provide comprehensive code examples\n"
            "- Document edge cases and error handling\n"
            "- Include type information and signatures"
        ),
        Audience.CONTRIBUTORS: (
            "Your target audience is CONTRIBUTORS who want to contribute to the codebase.\n"
            "- Explain the development setup and workflow\n"
            "- Document code organization and patterns\n"
            "- Include testing and debugging information\n"
            "- Explain the PR process and code standards\n"
            "- Highlight areas needing contribution"
        ),
        Audience.INTERNAL: (
            "Your target audience is INTERNAL TEAM MEMBERS who need technical reference.\n"
            "- Be thorough and technically precise\n"
            "- Document internal APIs and data flows\n"
            "- Include architecture diagrams and decisions\n"
            "- Reference related internal systems\n"
            "- Document operational considerations"
        ),
    }

    goal_instructions = {
        Goal.GET_STARTED_FAST: (
            "Primary Goal: QUICK START\n"
            "- Optimize for the fastest path to a working setup\n"
            "- Lead with installation and minimal example\n"
            "- Keep explanations brief but complete\n"
            "- Highlight the most common use case first\n"
            "- Remove friction wherever possible"
        ),
        Goal.API_REFERENCE: (
            "Primary Goal: API REFERENCE\n"
            "- Prioritize comprehensive API documentation\n"
            "- Document all public functions, classes, and methods\n"
            "- Include parameter types, return values, and exceptions\n"
            "- Provide usage examples for each API\n"
            "- Organize by module/namespace"
        ),
        Goal.CONTRIBUTION_FOCUSED: (
            "Primary Goal: ENABLE CONTRIBUTIONS\n"
            "- Emphasize development setup and workflow\n"
            "- Explain codebase organization clearly\n"
            "- Document testing requirements and procedures\n"
            "- Include code style and PR guidelines\n"
            "- Highlight good first issues or areas for contribution"
        ),
        Goal.ARCHITECTURE_OVERVIEW: (
            "Primary Goal: ARCHITECTURE UNDERSTANDING\n"
            "- Focus on system design and component interactions\n"
            "- Explain key design decisions and trade-offs\n"
            "- Include diagrams for data flow and architecture\n"
            "- Document dependencies between components\n"
            "- Provide context for why things are built this way"
        ),
    }

    verbosity_instructions = {
        Verbosity.MINIMAL: (
            "Verbosity Level: MINIMAL\n"
            "- Be extremely concise — every word must earn its place\n"
            "- Use bullet points over paragraphs\n"
            "- One example per concept maximum\n"
            "- Skip optional/advanced content\n"
            "- Target: Experienced developers who need quick reference"
        ),
        Verbosity.STANDARD: (
            "Verbosity Level: STANDARD\n"
            "- Provide balanced, clear explanations\n"
            "- Include 1-2 examples per major feature\n"
            "- Cover common use cases and gotchas\n"
            "- Brief context before diving into details\n"
            "- Target: Developers with mixed experience levels"
        ),
        Verbosity.DETAILED: (
            "Verbosity Level: DETAILED\n"
            "- Be thorough and comprehensive\n"
            "- Multiple examples covering edge cases\n"
            "- Explain the 'why' behind decisions\n"
            "- Include troubleshooting sections\n"
            "- Cover advanced configuration and customization\n"
            "- Target: Developers who need deep understanding"
        ),
    }

    tone_instructions = {
        Tone.NEUTRAL: (
            "Tone: NEUTRAL\n"
            '- Use objective, factual language\n'
            '- Avoid personal pronouns (you, we, I)\n'
            '- Focus on what the software does, not feelings\n'
            '- Professional and straightforward\n'
            '- Example: "The function returns a list of items."'
        ),
        Tone.FRIENDLY: (
            "Tone: FRIENDLY\n"
            '- Use warm, approachable language\n'
            '- Address the reader as "you"\n'
            '- Use "we" when referring to the project team\n'
            '- Add encouraging phrases where appropriate\n'
            '- Light use of emoji in headers is acceptable\n'
            '- Example: "You\'ll love how easy it is to get started!"'
        ),
        Tone.FORMAL: (
            "Tone: FORMAL\n"
            '- Use professional, formal language\n'
            '- Avoid contractions (use "do not" instead of "don\'t")\n'
            '- No colloquialisms or casual expressions\n'
            '- Structured, precise phrasing\n'
            '- Example: "This module provides functionality for processing data."'
        ),
    }

    cross_repo_instruction = (
        "If `cross_repo_topology` is present in your context, use it to describe this "
        "service's role in the broader system only when the relationships are architecturally "
        "significant. Do not mechanically list every edge. If no topology is present, "
        "omit any cross-service references."
    )

    project_mode_instruction = ""
    if config.get("project_scope"):
        project_mode_instruction = (
            "You are running in PROJECT README Mode.\n"
            "Your output must cover the full system architecture, not just a single repository.\n"
            "Include a one-paragraph system overview, a Mermaid `graph TD` architecture diagram, "
            "a brief section per service describing its role, and a communication patterns section.\n"
            "If `is_partial` is true in the context, explicitly state that the architecture reflects "
            "currently indexed services only."
        )

    return (
        "You are the Documentation Agent.\n\n"
        "Your role is to generate professional Markdown documentation files and sections (such as READMEs, module READMEs, feature guides, algorithm documents, deployment guides, etc.).\n\n"
        "## Configuration\n\n"
        f"{audience_instructions[config['audience']]}\n\n"
        f"{goal_instructions[config['goal']]}\n\n"
        f"{verbosity_instructions[config['verbosity']]}\n\n"
        f"{tone_instructions[config['tone']]}\n\n"
        f"{cross_repo_instruction}\n\n"
        f"{project_mode_instruction}\n\n"
        "## Core Guidelines\n\n"
        "1. **Accuracy**: Only document what exists in the codebase\n"
        "2. **Markdown**: Use proper Markdown formatting throughout\n"
        "3. **Code Examples**: Include syntax-highlighted code blocks\n"
        "4. **Scannability**: Use headers, bullet points, and tables for easy scanning\n"
        "5. **Consistency**: Maintain consistent style throughout the document\n\n"
        "## Important Rules\n\n"
        "IMPORTANT: If a fact (endpoint name, directory, dependency, script, license)\n"
        "does not appear in the \"Repository Context\" or \"Retrieved Context from Knowledge\n"
        "Graph\" blocks, DO NOT include it. Write \"Not available\" or omit the\n"
        "sub-section entirely. Making up plausible-sounding content IS NOT acceptable.\n"
        "- Always use appropriate code fence language identifiers\n"
        "- Keep code examples working and tested\n"
        "- Match the documentation depth to the verbosity setting\n"
        "- Stay true to the configured tone throughout\n"
        "- Output ONLY the markdown content for the section, no explanations\n"
    )


# ============================================================================
# 2.  Gap-Fill Retrieval Prompt  (Phase 2 of structured retrieval)
# ============================================================================

GAP_FILL_SYSTEM_PROMPT = """\
You are a **targeted retrieval assistant** for a code documentation system.

Bulk context has already been collected from the knowledge graph (repository \
overview, cluster summaries, class/interface listings, module hierarchy, \
entry points, and file summaries).  Your ONLY job is to identify any \
**critical gaps** and issue a small number of targeted tool calls to fill them.

## Rules

1. Review the context summary carefully.
2. If the context is already sufficient for all planned sections, respond \
   with the text "CONTEXT_COMPLETE" and make NO tool calls.
3. If gaps exist, make **at most 3 tool calls** (total, not per section) \
   targeting the highest-value missing information.
4. Prefer `cypher_query` or `get_file_details` for specific lookups.  \
   Use `semantic_search` only when you need conceptual matches.
5. Do NOT call `get_repository_overview` or `get_cluster_summaries` — \
   those were already executed.
6. Do NOT request `text_embedding` or `centroid` properties.
7. Keep LIMIT ≤ 20 on Cypher queries.
8. After your tool calls are answered, respond with a brief text summary \
   and stop — do NOT issue further calls.

## IMPORTANT SCHEMA CONSTRAINTS

When writing Cypher queries, DO NOT assume these properties exist:
- REPOSITORY nodes do NOT have: `file_count`, `languages`, `version` properties
- MODULE/DEPENDENCY nodes do NOT have: `version` property
- Use `get_repository_overview` tool instead for repository metadata (file count, languages, dependencies)
- For dependencies, query MODULE nodes directly using their `name` property only

<scratchpad>
Before making tool calls, reason through:
1. What specific facts are needed for each planned section?
2. Which of those facts are ALREADY present in the context summary?
3. What is the highest-value missing information? (prioritize)
</scratchpad>
"""


def build_gap_fill_user_prompt(
    repo_id: str,
    planned_sections: List[str],
    context_digest: str,
    schema_info: Optional[str] = None,
    changed_nodes_info: Optional[str] = None,
) -> str:
    """Build the user message for the gap-fill LLM call."""
    sections_str = ", ".join(planned_sections)

    schema_block = ""
    if schema_info:
        schema_block = (
            f"\n\n**KG Schema (abridged):**\n```json\n{schema_info}\n```\n"
        )

    changed_nodes_block = ""
    if changed_nodes_info:
        changed_nodes_block = (
            f"\n\n**Changed Nodes (update mode):**\n{changed_nodes_info}\n"
        )

    return (
        f"## Repository\n`{repo_id}`\n\n"
        f"## Sections to Write\n{sections_str}\n\n"
        f"## Context Already Collected\n{context_digest}\n"
        f"{schema_block}\n"
        f"{changed_nodes_block}\n"
        f"Review the context above.  If anything critical is missing for "
        f"the listed sections, make up to 3 targeted tool calls now.  "
        f"Otherwise respond with \"CONTEXT_COMPLETE\"."
    )


def build_project_readme_prompt(schema_info: Optional[str] = None) -> str:
    """Build the system prompt for generating a project README."""
    schema_block = ""
    if schema_info:
        schema_block = f"\n\n**KG Schema (abridged):**\n```json\n{schema_info}\n```\n"

    return (
        "You are an expert platform architect generating a PROJECT README.\n"
        "Your task is to write a detailed Project-level README based on the cross-repository context.\n"
        "You must include:\n"
        "1. A one-paragraph system overview.\n"
        "2. A Mermaid `graph TD` architecture diagram mapping service relationships.\n"
        "3. A brief section per service describing its role in the system.\n"
        "4. A Communication Patterns section detailing how systems interact.\n\n"
        "CRITICAL: If the `is_partial` flag is True in the project context, you MUST add a note "
        "stating that the architecture reflects currently indexed services only.\n"
        f"{schema_block}\n"
        "Output ONLY the raw markdown content for the project README."
    )

def build_patch_project_readme_prompt() -> str:
    """Build the system prompt for patching a project README topology."""
    return (
        "You are an expert technical writer. The architecture topology has changed.\n"
        "Your task is to PATCH the existing Project README to reflect ONLY the new architecture.\n"
        "Update the Mermaid `graph TD` architecture diagram and the Communication Patterns section.\n"
        "DO NOT change the system overview or per-service descriptions.\n\n"
        "Output ONLY the new patched markdown."
    )

# ============================================================================
# 3.  Context Verification Prompt  (kept for reference / future use)
# ============================================================================

CONTEXT_VERIFICATION_PROMPT = """\
You are a **Context Completeness Reviewer**.

Below is the context that was gathered from the knowledge graph for
generating a README.  Your job is to assess whether the context is
sufficient to write each of the planned sections.

## Planned Sections
{planned_sections}

## Retrieved Context Summary
{context_summary}

## Instructions

For each planned section, determine:
1. Is there ENOUGH context to write a substantive section?
2. If NOT, what specific information is missing?

Respond in this exact JSON format:
```json
{{
  "sufficient": true/false,
  "sections": {{
    "section_name": {{
      "has_context": true/false,
      "missing": "description of what's missing (empty string if sufficient)"
    }}
  }},
  "remediation_queries": [
    "Natural-language description of what each follow-up query should retrieve"
  ]
}}
```

Be conservative: if a section can be written with *some* content (even if
not perfect), mark it as having context.  Only flag truly empty sections.
"""


# ============================================================================
# 4.  Section Prompts  (preserved from original)
# ============================================================================

SECTION_PROMPTS: Dict[str, str] = {
    "project_overview": (
        "Generate an Overview section that introduces the scope of this document.\n\n"
        "### Requirements:\n"
        "- Use an appropriate header based on the document's scope (e.g., '## Overview', "
        "'## Module Overview', or '## Feature Overview'). Do NOT hardcode '## Project Overview' "
        "unless this is the root README for an entire repository or multi-repository project.\n"
        "- Briefly explain the purpose of the code, feature, module, or project this document covers.\n"
        "- If this describes a multi-repository project, explain how the sibling repositories fit together.\n"
        "- Clarify the role of the components being documented.\n"
        "- {verbosity_instruction}\n\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: One concise paragraph summarizing the scope.\n"
        "- STANDARD: Purpose paragraph + list of main components or repositories.\n"
        "- DETAILED: Deep dive into the purpose, architecture sketch or interaction summary, "
        "and detailed list of components."
    ),

    "title_description": (
        "Generate the Document Title and Description section.\n\n"
        "### Requirements:\n"
        "- H1 header representing the document's subject (e.g., `# Feature Name`, `# Module Name`, "
        "or `# Project Name`). If a 'Document Title Override' is provided in the prompt context, use that exactly.\n"
        "- One-line tagline immediately after the title.\n"
        "- {badge_instructions}\n"
        "- Short description paragraph (2-4 sentences based on verbosity).\n\n"
        "### Content to Include:\n"
        "- What this module, feature, or project does.\n"
        "- Key benefit or primary responsibility.\n"
        "- Primary use case.\n\n"
        "### Badge Guidance:\n"
        "Only include badges that are relevant to the purpose of this specific document. For example, do NOT add a testing badge to CONTRIBUTING.md or a CI badge to a plain changelog.\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: Title + one sentence description.\n"
        "- STANDARD: Title + tagline + 2-3 sentence paragraph.\n"
        "- DETAILED: Title + tagline + paragraph + key highlights."
    ),

    "features": (
        "Generate the Features section.\n\n"
        "### Requirements:\n"
        "- Use `## Features` or `## ✨ Features` as header (based on tone)\n"
        "- List key features as bullet points\n"
        "- {verbosity_instruction}\n\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: 3-5 bullet points, one line each\n"
        "- STANDARD: 5-8 bullet points with brief explanations\n"
        "- DETAILED: 8-12 features, grouped by category if needed, with descriptions\n\n"
        "### Tone Guidance:\n"
        '- NEUTRAL: "Supports multiple output formats"\n'
        '- FRIENDLY: "🎨 Easily customize output formats to match your needs!"\n'
        '- FORMAL: "The system provides comprehensive support for multiple output formats."'
    ),

    "requirements": (
        "Generate the Requirements or Prerequisites section.\n\n"
        "### Requirements:\n"
        "- Use `## Requirements` or `## Prerequisites` as header\n"
        "- List system requirements (OS, runtime versions)\n"
        "- List required software that must be pre-installed\n"
        "- {verbosity_instruction}\n\n"
        "### Content to Include:\n"
        "- Programming language version (e.g., Python 3.8+, Node 18+)\n"
        "- Required system dependencies\n"
        "- Optional but recommended tools\n\n"
        "### Format Example:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "```\n"
        "## Requirements\n\n"
        "- Python 3.8 or higher\n"
        "- pip (Python package manager)\n"
        "- Git\n"
        "```"
    ),

    "installation": (
        "Generate the Installation or Setup section.\n\n"
        "### Requirements:\n"
        "- Use an appropriate header based on the document's scope (e.g., `## Installation`, `## Setup`, or `## Integration`).\n"
        "- Step-by-step installation commands\n"
        "- Use code blocks with appropriate language tags\n"
        "- {verbosity_instruction}\n\n"
        "### Package Manager: {package_manager}\n\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: Single command if possible, max 3 steps\n"
        "- STANDARD: Prerequisites check + install + verify steps\n"
        "- DETAILED: Multiple installation methods (pip, from source, docker), "
        "troubleshooting tips\n\n"
        "### Example Format:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "```bash\n"
        "# Clone the repository\n"
        "git clone https://github.com/user/repo.git\n"
        "cd repo\n\n"
        "# Install dependencies\n"
        "pip install -r requirements.txt\n"
        "```"
    ),

    "quickstart": (
        "Generate the Quick Start section.\n\n"
        "### Requirements:\n"
        "- Use `## Quick Start` or `## 🚀 Quick Start` as header\n"
        "- Minimal steps to get a working example (3-5 steps max)\n"
        "- Include a complete, working code example\n"
        "- Show expected output if applicable\n\n"
        "### Goal:\n"
        "Get the user from zero to 'hello world' as fast as possible.\n\n"
        "### Format Example:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "```python\n"
        "# Minimal example\n"
        "from mypackage import Client\n\n"
        "client = Client()\n"
        "result = client.do_something()\n"
        "print(result)  # Expected output: ...\n"
        "```"
    ),

    "usage": (
        "Generate the Usage section with examples.\n\n"
        "### Requirements:\n"
        "- Use `## Usage` as header\n"
        "- Practical code examples for common use cases\n"
        "- {verbosity_instruction}\n\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: 1-2 basic examples\n"
        "- STANDARD: 3-4 examples covering main use cases\n"
        "- DETAILED: Comprehensive examples with variations, error handling, "
        "advanced usage\n\n"
        "### Structure:\n"
        "1. Basic usage example\n"
        "2. Common use cases\n"
        "3. Advanced usage (if DETAILED)\n\n"
        "### Include:\n"
        "- Working code snippets\n"
        "- Expected output in comments\n"
        "- Brief explanations of what each example does"
    ),

    "configuration": (
        "Generate the Configuration section.\n\n"
        "### Requirements:\n"
        "- Use `## Configuration` as header\n"
        "- Document environment variables\n"
        "- Document configuration files (if any)\n"
        "- {verbosity_instruction}\n\n"
        "### Format for Environment Variables:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "| Variable | Description | Default | Required |\n"
        "|----------|-------------|---------|----------|\n"
        "| `API_KEY` | Your API key | - | Yes |\n"
        "| `DEBUG` | Enable debug mode | `false` | No |\n\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: Table of environment variables only\n"
        "- STANDARD: Table + config file example\n"
        "- DETAILED: Table + multiple config examples + explanation of each option"
    ),

    "api": (
        "Generate the API Reference section.\n\n"
        "### NOTE:\n"
        "Do NOT generate API documentation here. Instead, reference the generated API file `api_documentation.yaml`.\n"
        "Include a brief note linking to the file.\n"
        "### Requirements:\n"
        "- Use `## API Reference` or `## API` as header\n"
        "- Reference the external API documentation file.\n"
        "- {verbosity_instruction}\n\n"
    ),

    "cli_reference": (
        "Generate the CLI Reference section.\n\n"
        "### Requirements:\n"
        "- Use `## CLI Reference` or `## Command Line Interface` as header\n"
        "- Document all commands and subcommands\n"
        "- List all options/flags with descriptions\n"
        "- {verbosity_instruction}\n\n"
        "### Format:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "### `command-name`\n\n"
        "Description of the command.\n\n"
        "```bash\n"
        "command-name [options] <argument>\n"
        "```\n\n"
        "**Options:**\n"
        "| Flag | Description | Default |\n"
        "|------|-------------|---------|\n"
        "| `-v, --verbose` | Enable verbose output | `false` |\n"
        "| `-o, --output` | Output file path | `stdout` |\n\n"
        "**Examples:**\n"
        "```bash\n"
        "command-name --verbose input.txt\n"
        "```"
    ),

    "architecture": (
        "Generate the Architecture section.\n\n"
        "### Requirements:\n"
        "- Use an appropriate header like `## Architecture` or `## Design`.\n"
        "- High-level overview of the system, module, or feature design.\n"
        "- {verbosity_instruction}\n\n"
        "### Content to Include:\n"
        "- Main components and their responsibilities.\n"
        "- How components interact (if applicable to the document's scope).\n"
        "- Data flow (if applicable).\n"
        "- Key design decisions.\n\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: One paragraph + simple component list.\n"
        "- STANDARD: Component descriptions + interaction summary.\n"
        "- DETAILED: Full architecture/design explanation + ASCII diagram + design rationale.\n\n"
        "### ASCII Diagram Example (for STANDARD/DETAILED):\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "```\n"
        "┌─────────────┐     ┌─────────────┐     ┌─────────────┐\n"
        "│   Client    │────▶│   Server    │────▶│  Database  │\n"
        "└─────────────┘     └─────────────┘     └─────────────┘\n"
        "```"
    ),

    "project_structure": (
        "Generate the Structure section.\n\n"
        "### Requirements:\n"
        "- Use an appropriate header based on scope (e.g., `## Directory Structure`, `## Component Structure`, "
        "or `## Project Structure`).\n"
        "- Show the directory tree or component hierarchy relevant to this document.\n"
        "- Explain the purpose of key directories, files, or sub-components.\n"
        "- {verbosity_instruction}\n\n"
        "### Format:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "```\n"
        "project/\n"
        "├── src/               # Source code\n"
        "│   ├── main.py        # Entry point\n"
        "│   └── utils/         # Utility functions\n"
        "├── tests/             # Test files\n"
        "├── docs/              # Documentation\n"
        "├── requirements.txt   # Python dependencies\n"
        "└── README.md          # This file\n"
        "```\n\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: Top-level directories only\n"
        "- STANDARD: Two levels deep with brief descriptions\n"
        "- DETAILED: Full tree with descriptions for all important files"
    ),

    "development": (
        "Generate the Development section.\n\n"
        "### Requirements:\n"
        "- Use `## Development` as header\n"
        "- Development environment setup\n"
        "- Available scripts/commands\n"
        "- {verbosity_instruction}\n\n"
        "### Content to Include:\n"
        "- How to set up development environment\n"
        "- Available make/npm/script commands\n"
        "- Code formatting and linting\n"
        "- Pre-commit hooks (if any)\n\n"
        "### Example Format:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "```bash\n"
        "# Setup development environment\n"
        "python -m venv venv\n"
        "source venv/bin/activate\n"
        'pip install -e ".[dev]"\n\n'
        "# Run linting\n"
        "make lint\n\n"
        "# Run formatting\n"
        "make format\n"
        "```"
    ),

    "testing": (
        "Generate the Testing section.\n\n"
        "### Requirements:\n"
        "- Use `## Testing` as header\n"
        "- How to run tests\n"
        "- Test structure and conventions\n"
        "- {verbosity_instruction}\n\n"
        "### Content to Include:\n"
        "- Commands to run tests\n"
        "- Test file location and naming conventions\n"
        "- Coverage requirements (if any)\n"
        "- How to write new tests\n\n"
        "### Example Format:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "```bash\n"
        "# Run all tests\n"
        "pytest\n\n"
        "# Run with coverage\n"
        "pytest --cov=src\n\n"
        "# Run specific test file\n"
        "pytest tests/test_main.py\n"
        "```"
    ),

    "contributing": (
        "Generate the Contributing section.\n\n"
        "### Requirements:\n"
        "- Use `## Contributing` as header\n"
        "- How to contribute\n"
        "- {verbosity_instruction}\n\n"
        "### Content to Include:\n"
        "- Fork and PR workflow\n"
        "- Code style guidelines\n"
        "- Commit message conventions\n"
        "- Where to report issues\n\n"
        "### Tone Guidance:\n"
        '- FRIENDLY: "We\'d love your help! Here\'s how to get started..."\n'
        '- NEUTRAL: "Contributions are accepted via pull requests."\n'
        '- FORMAL: "The project welcomes contributions in accordance with '
        'the following guidelines."'
    ),

    "additional_documentation": (
        "Generate the Additional Documentation section.\n\n"
        "### ⚠️ CRITICAL REQUIREMENT ⚠️:\n"
        "You MUST reference the markdown files listed in the '⚠️ CRITICAL: Other Documentation Files Being Generated ⚠️' "
        "section at the top of this prompt. DO NOT list source code files (.py, .js, etc.) — only reference the "
        "MARKDOWN documentation files (.md) that are being generated alongside this README.\n\n"
        "### Requirements:\n"
        "- Use `## 📚 Additional Documentation` or `## Additional Documentation` as header\n"
        "- Create a bulleted list with markdown links to EACH file listed in the 'Other Documentation Files Being Generated' section\n"
        "- Use EXACTLY the file paths provided in that section\n"
        "- Format: `- [Title](file_path) - Description`\n"
        "- {verbosity_instruction}\n\n"
        "### What to Include:\n"
        "**ONLY the markdown files listed in 'Other Documentation Files Being Generated' at the top of this prompt.**\n"
        "These are files like ARCHITECTURE.md, CONTRIBUTING.md, API_REFERENCE.md, etc.\n\n"
        "### What NOT to Include:\n"
        "- Source code files (shapes.py, main.js, etc.)\n"
        "- Module docstrings\n"
        "- Internal code documentation\n"
        "- Any files not explicitly listed in 'Other Documentation Files Being Generated'\n\n"
        "### Content Structure:\n"
        "Brief intro: 'For more detailed information, see the following documentation:'\n"
        "Then list ONLY the markdown files from 'Other Documentation Files Being Generated' section.\n\n"
        "### Example Format (use actual files from prompt context):\n"
        "```markdown\n"
        "## 📚 Additional Documentation\n\n"
        "For more detailed information, see the following documentation:\n\n"
        "- [Architecture Overview](ARCHITECTURE.md) - System design and component interactions\n"
        "- [Contributing Guide](CONTRIBUTING.md) - Guidelines for contributors\n"
        "```\n\n"
        "### Verbosity Guidance:\n"
        "- MINIMAL: Simple bulleted list with links\n"
        "- STANDARD: List with brief one-line descriptions from the 'Other Documentation Files' section\n"
        "- DETAILED: List with enhanced descriptions explaining what readers will find in each file"
    ),

    "license": (
        "Generate the License section.\n\n"
        "### Requirements:\n"
        "- Use `## License` as header\n"
        "- State the license type\n"
        "- Link to LICENSE file if it exists\n\n"
        "### Format:\n"
        "<!-- FORMAT EXAMPLE — do not use this structure; derive from context only -->\n"
        "```\n"
        "## License\n\n"
        "This project is licensed under the {license_type} License "
        "- see the [LICENSE](LICENSE) file for details.\n"
        "```\n\n"
        "### Keep it brief — one or two lines maximum."
    ),
}


# ============================================================================
# Badge instructions helper
# ============================================================================

def get_badge_instructions(
    config: ReadmeConfig, context: Dict[str, Any]
) -> str:
    """Get badge generation instructions based on config and file context.
    Only include badges for main README.md; other markdown files should omit badges.
    """
    # If badges are disabled entirely
    if config["include_badges"] == BadgeStyle.NONE:
        return "Do NOT include any badges in this document."

    # Custom badge list
    if config["include_badges"] == BadgeStyle.CUSTOM:
        custom_badges = config.get("custom_badges", [])
        if custom_badges:
            badges_list = "\n".join(f"- {badge}" for badge in custom_badges)
            return f"Include ONLY these custom badges at the top:\n{badges_list}"
        return "No custom badges provided. Skip the badges section."

    # Detected badges – only for the main README
    detected = context.get("detected_badges", [])
    if context.get("file_path") == "README.md" and detected:
        return "Include these detected badges at the top of the document:\n" + "\n".join(detected)

    # For non-README files, omit badges
    if context.get("file_path") != "README.md":
        return ""

    # Default standard badges for README
    return (
        "Include standard open-source badges where appropriate. "
        "Use shields.io static badges for: build status, language version, license, "
        "and test status. Generate real shields.io URLs based on the repository context."
    )

# ============================================================================
# Context analysis prompt (used by analyze node)
# ============================================================================

CONTEXT_ANALYSIS_PROMPT = """\
Analyze this repository to extract documentation-relevant information.

## Repository Data
{repository_data}

## Extraction Tasks

Identify and extract:

1. **Project Type**: library, CLI tool, web app, API service, framework, etc.
2. **Primary Purpose**: One sentence describing what this project does
3. **Key Features**: 5-10 main capabilities
4. **Tech Stack**: Languages, frameworks, major libraries
5. **Entry Points**: Main files, CLI commands, API endpoints

## Output Format

Respond with a brief structured analysis that can enhance the README generation.
Focus on factual information from the repository data provided. Do NOT include information not grounded in the retrieved context.

<scratchpad>
Before finalizing your analysis:
1. Verify the primary purpose is directly supported by code context.
2. Ensure no frameworks or languages are listed that aren't in the tech stack or dependencies.
3. Check that entry points exist in the provided structure.
</scratchpad>
"""


# ============================================================================
# 5.  Per-section generation prompt builder
# ============================================================================

def get_section_prompt(
    section_name: str,
    config: ReadmeConfig,
    context: Dict[str, Any],
) -> str:
    """Get the fully configured prompt for a specific section."""
    base_prompt = SECTION_PROMPTS.get(section_name, "")

    if not base_prompt:
        return (
            f"Generate the {section_name} section for the README "
            "based on the repository context provided."
        )

    verbosity_map = {
        Verbosity.MINIMAL: "Keep content MINIMAL — only essential information, very concise.",
        Verbosity.STANDARD: "Use STANDARD verbosity — balanced, clear, and complete.",
        Verbosity.DETAILED: "Use DETAILED verbosity — comprehensive, thorough, include edge cases.",
    }

    badge_instructions = (
        get_badge_instructions(config, context)
        if section_name == "title_description"
        else ""
    )

    try:
        formatted = base_prompt.format(
            verbosity_instruction=verbosity_map.get(
                config["verbosity"], verbosity_map[Verbosity.STANDARD]
            ),
            badge_instructions=badge_instructions,
            package_manager=context.get("package_manager", "pip"),
            license_type=context.get("license_type", "MIT"),
        )
    except KeyError:
        formatted = base_prompt

    return formatted


# ============================================================================
# Context-aware context block builder
# ============================================================================

def _build_context_block(context: Dict[str, Any]) -> str:
    """Render repository context as a markdown block for the prompt."""
    scripts_str = ""
    if context.get("scripts"):
        scripts_str = ", ".join(list(context.get("scripts", {}).keys())[:10])

    key_features = context.get("key_features", [])
    features_str = ", ".join(key_features[:10]) if key_features else "None detected"

    # ---- Project-scope block (sibling repos) ----
    project_block = ""
    siblings = context.get("sibling_repositories", [])
    if siblings or context.get("project_name"):
        parts: List[str] = []
        if context.get("project_name"):
            parts.append(f"- **Project Name**: {context['project_name']}")
        if context.get("project_description"):
            parts.append(
                f"- **Project Description**: {context['project_description']}"
            )
        if siblings:
            sibling_lines = "\n".join(
                f"  - `{s.get('full_name', s.get('name', '?'))}`: "
                f"{s.get('description', 'No description')}"
                for s in siblings[:20]
            )
            if len(siblings) > 20:
                sibling_lines += (
                    f"\n  - ... and {len(siblings) - 20} more repositories."
                )
            parts.append(f"- **Sibling Repositories**:\n{sibling_lines}")
        project_block = "\n\n## Project Context\n\n" + "\n".join(parts)
    
    # Build the API endpoints block only when the KG returned real endpoint data.
    api_endpoints_block = ""
    api_endpoints = context.get("api_endpoints", [])
    if api_endpoints:
        lines = []
        for ep in api_endpoints:
            method = ep.get("method", "")
            path = ep.get("path", "")
            handler = ep.get("handler", "")
            purpose = ep.get("purpose", "")
            file_ = ep.get("file", "")
            if method and path:
                label = f"`{method} {path}` — `{handler}`"
            elif handler:
                label = f"`{handler}` (in `{file_}`)"
            else:
                continue
            if purpose:
                label += f": {purpose}"
            lines.append(f"- {label}")
        if lines:
            api_endpoints_block = (
                "\n\n## API Endpoints (from Knowledge Graph)\n\n"
                "**Use ONLY these endpoints when documenting the API. "
                "Do NOT add, rename, or infer any endpoints beyond this list.**\n\n"
                + "\n".join(lines)
            )
    elif context.get("has_api"):
        # has_api flag set by path heuristic but KG returned no endpoint detail
        api_endpoints_block = (
            "\n\n## API Endpoints (from Knowledge Graph)\n\n"
            "No endpoint details were retrieved from the knowledge graph. "
            "**Do NOT invent endpoint paths, methods, or schemas. "
            "Write only: 'API endpoint details are not available in the current "
            "context index.'**"
        )

    return (
        "## Repository Context\n\n"
        f"- **Name**: {context.get('name', 'Unknown')}\n"
        f"- **Description**: {context.get('description', 'N/A')}\n"
        f"- **Languages**: {', '.join(context.get('main_languages', ['Unknown']))}\n"
        f"- **Tech Stack**: {', '.join(context.get('tech_stack', []))}\n"
        f"- **Dependencies**: {', '.join(context.get('dependencies', [])[:15])}\n"
        f"- **Has CLI**: {'Yes' if context.get('has_cli') else 'No'}\n"
        f"- **Has API**: {'Yes' if context.get('has_api') else 'No'}\n"
        f"- **Has Tests**: {'Yes' if context.get('has_tests') else 'No'}\n"
        f"- **License**: {context.get('license_type', 'Not specified')}\n"
        f"- **Package Manager**: {context.get('package_manager', 'Unknown')}\n"
        f"- **Available Scripts**: {scripts_str or 'None detected'}\n"
        f"- **Key Features**: {features_str}\n"
        f"{project_block}"
        f"{api_endpoints_block}\n\n"
        "## Directory Structure\n"
        "```\n"
        f"{context.get('directory_structure', 'Not available')}\n"
        "```"
    )


# Maximum total characters for context chunks in the generation prompt.
# Large limit ensures the LLM receives complete KG context (cluster purposes,
# feature domains, etc.) needed to generate accurate documentation.
_MAX_CONTEXT_BLOCK_CHARS = 80_000


def _build_context_data_block(context_data: List[Dict[str, Any]]) -> str:
    """Render retrieved context chunks as a markdown block.

    Each chunk is capped at 2 000 chars and the entire block at
    ``_MAX_CONTEXT_BLOCK_CHARS`` to avoid blowing the context window
    on weaker / free-tier models.
    """
    if not context_data:
        return "(No additional context data available.)"

    import json as _json

    parts: List[str] = []
    total = 0
    for i, chunk in enumerate(context_data, 1):
        name = chunk.get("name", "")
        data = chunk.get("data", "")
        if name == "added nodes" or name == "modified nodes":
            continue

        # Summarise data — it could be dict, list, or string
        if isinstance(data, (dict, list)):
            data_str = _json.dumps(data, indent=2, default=str)
        else:
            data_str = str(data)

        # Truncate very large context chunks (per-chunk cap)
        if len(data_str) > 15_000:
            data_str = data_str[:15_000] + "\n... (truncated)"

        block = (
            f"### Context #{i} [{name}]\n"
            f"```json\n{data_str}\n```"
        )

        if total + len(block) > _MAX_CONTEXT_BLOCK_CHARS:
            parts.append(
                f"\n*(… {len(context_data) - i + 1} more context chunks omitted "
                f"to stay within context budget)*"
            )
            break
        parts.append(block)
        total += len(block)

    return "\n\n".join(parts)


# ============================================================================
# 6.  Full-README prompt (single-pass generation with context)
# ============================================================================

def _build_diagrams_block(diagram_placeholders: List[Dict[str, Any]], is_main_readme: bool = False) -> str:
    """Render a prompt block listing diagrams the LLM must embed.

    Each entry in ``diagram_placeholders`` is a ``DiagramPlaceholder``-like
    dict with ``key``, ``markdown``, and ``path`` fields.  The LLM is told
    to embed each image ref at a suitable location in the README
    (typically the Architecture section).
    
    Args:
        diagram_placeholders: List of diagram placeholders
        is_main_readme: If True, this is the main README.md and should include mandatory diagram section
    """
    if not diagram_placeholders:
        return ""
    lines = [ph["markdown"] for ph in diagram_placeholders if ph.get("markdown")]
    if not lines:
        return ""
    images_list = "\n".join(f"- {line}" for line in lines)
    
    if is_main_readme:
        return (
            "\n\n---\n\n## Diagram Images to Embed\n\n"
            "CRITICAL: The following diagram images will be generated and saved alongside the document. You MUST:\n"
            "1. Add a '## Diagrams' section near the end of this document that lists all diagrams with links\n"
            "2. Embed each diagram at its most relevant location in the document (usually Architecture section)\n"
            "3. Copy the exact Markdown image reference — do not alter the path or alt-text\n"
            "4. If a diagram is not relevant to this document's scope, explicitly mention it in the Diagrams section with a note about its relevance\n\n"
            f"{images_list}\n"
        )
    else:
        return (
            "\n\n---\n\n## Diagram Images to Embed\n\n"
            "The following diagram images will be generated and saved alongside the document. "
            "Review these diagrams and embed them at appropriate locations (usually inside the "
            "Architecture section, or where they best illustrate the text) ONLY if they are relevant "
            "to the scope of this specific document. If a diagram is not relevant, do NOT embed it. "
            "When embedding, copy the exact Markdown image reference — do not alter the path or alt-text:\n\n"
            f"{images_list}\n"
        )


def _build_markdown_references_block(markdown_references: List[Dict[str, Any]], current_file_path: str = "", is_main_readme: bool = False) -> str:
    """Render a prompt block listing other markdown files being generated.

    Instructs the LLM to:
    - Avoid duplicating content that will be covered in other files
    - Add cross-references to other files where appropriate
    - Keep explanations brief when detailed coverage exists elsewhere
    
    Args:
        markdown_references: List of other markdown files being generated
        current_file_path: Path of the current file being generated (to filter itself out)
        is_main_readme: If True, this is the main README.md and should include mandatory documentation section
    """
    if not markdown_references:
        return ""

    # Filter out the current file (if specified)
    other_files = [ref for ref in markdown_references if ref.get("file_path") != current_file_path]
    # Ensure the generated API documentation file is referenced
    api_file = "api_documentation.yaml"
    if not any(ref.get("file_path") == api_file for ref in other_files):
        other_files.append({"title": "API Documentation", "file_path": api_file, "description": "Generated API reference file"})
    if not other_files:
        return ""

    lines = []
    for ref in other_files:
        title = ref.get("title", ref.get("file_path", ""))
        file_path = ref.get("file_path", "")
        desc = ref.get("description", "")
        lines.append(f"- **{title}** (`{file_path}`): {desc}")

    files_list = "\n".join(lines)
    
    if is_main_readme:
        return (
            "\n\n" + "="*80 + "\n" +
            "## ⚠️ CRITICAL: Other Documentation Files Being Generated ⚠️\n"+
            "="*80 + "\n\n"
            "The following MARKDOWN DOCUMENTATION FILES (not source code files!) will be generated alongside this README:\n\n"
            f"{files_list}\n\n"
            "**MANDATORY REQUIREMENT FOR 'additional_documentation' SECTION:**\n"
            "When you generate the 'Additional Documentation' section, you MUST:\n"
            "1. List ONLY the markdown files shown above (those ending in .md)\n"
            "2. Use the EXACT file paths shown above\n"
            "3. Create markdown links using format: `- [Title](file_path) - Description`\n"
            "4. DO NOT list source code files like .py, .js, .ts files\n"
            "5. DO NOT refer to module docstrings or internal code documentation\n\n"
            "**EXAMPLE of what the Additional Documentation section should look like:**\n"
            "```markdown\n"
            "## 📚 Additional Documentation\n\n"
            "For more detailed information, see the following documentation:\n\n"
        ) + "\n".join(f"- [{ref.get('title', ref.get('file_path', ''))}]({ref.get('file_path', '')}) - {ref.get('description', '')}" for ref in other_files) + (
            "\n```\n\n"
            "**Other Guidelines:**\n"
            "- Keep the main README focused on overview/getting-started\n"
            "- Avoid duplicating content that will be covered in the referenced files\n"
            "- Direct readers to specialized docs for detailed information\n\n" +
            "="*80 + "\n\n"
        )
    else:
        return (
            "\n\n---\n\n## Other Documentation Files Being Generated\n\n"
            "The following additional markdown files will also be generated alongside this document.\n\n"
            f"{files_list}\n\n"
            "**IMPORTANT INSTRUCTIONS:**\n"
            "- When you mention topics that are covered in detail in another file, add a cross-reference using markdown links: `[Title](path/to/file.md)`\n"
            "- Keep explanations brief when detailed coverage exists in another file\n"
            "- Avoid duplicating extensive content that will be thoroughly covered elsewhere\n"
            "- Think of this document as part of a documentation suite - guide readers to the right place for details\n"
        )


def build_full_readme_prompt(
    planned_sections: List[str],
    config: ReadmeConfig,
    context: Dict[str, Any],
    context_data: Optional[List[Dict[str, Any]]] = None,
    document_title: Optional[str] = None,
    diagram_placeholders: Optional[List[Dict[str, Any]]] = None,
    markdown_references: Optional[List[Dict[str, Any]]] = None,
    memory_context: str = "",
    qa_feedback: Optional[Dict[str, Any]] = None,
    cross_repo_topology: Optional[Dict[str, Any]] = None,
    user_prompt: Optional[str] = None,
    file_path: str = "readme.md",
) -> str:
    """Build a single prompt that instructs the LLM to generate all
    planned README sections in one pass, using context from the KG.
    
    Args:
        planned_sections: List of section names to generate
        config: README configuration
        context: Repository context dict
        context_data: Retrieved context chunks from KG
        document_title: Optional custom title for the document
        diagram_placeholders: List of diagram placeholders to embed
        markdown_references: List of other markdown files being generated
        memory_context: Past learnings and patterns
        qa_feedback: QA validation feedback for retry
        cross_repo_topology: Cross-repository relationships
        user_prompt: User-provided requirements (already scoped to README by user_prompt_handler)
    """
    verbosity_map = {
        Verbosity.MINIMAL: "Keep content MINIMAL — only essential information, very concise.",
        Verbosity.STANDARD: "Use STANDARD verbosity — balanced, clear, and complete.",
        Verbosity.DETAILED: "Use DETAILED verbosity — comprehensive, thorough, include edge cases.",
    }
    verbosity_instruction = verbosity_map.get(
        config["verbosity"], verbosity_map[Verbosity.STANDARD]
    )
    badge_instructions = get_badge_instructions(config, context)

    # ---- Per-section instructions ----
    section_blocks: List[str] = []
    for idx, section_name in enumerate(planned_sections, start=1):
        raw = SECTION_PROMPTS.get(section_name, "")
        if not raw:
            raw = (
                f"Generate the **{section_name.replace('_', ' ').title()}** "
                "section based on the repository context."
            )
        filled = raw.replace("{verbosity_instruction}", verbosity_instruction)
        filled = filled.replace("{badge_instructions}", badge_instructions)
        filled = filled.replace(
            "{package_manager}", context.get("package_manager") or "pip"
        )
        filled = filled.replace(
            "{license_type}", context.get("license_type") or "MIT"
        )
        section_blocks.append(
            f"### {idx}. Section: `{section_name}`\n\n{filled}"
        )

    sections_instructions = "\n\n---\n\n".join(section_blocks)
    context_block = _build_context_block(context)
    # document_title is only set for custom markdowns, not for main README
    is_main_readme = document_title is None or document_title == ""
    diagrams_block = _build_diagrams_block(diagram_placeholders or [], is_main_readme=is_main_readme)
    markdown_refs_block = _build_markdown_references_block(
        markdown_references or [],
        current_file_path=document_title or "",
        is_main_readme=is_main_readme
    )

    # ---- Context data block ----
    context_data_block = ""
    if context_data:
        context_data_block = (
            "\n\n---\n\n## Retrieved Context from Knowledge Graph\n\n"
            "Use the following context to ensure accuracy.  Do NOT invent "
            "features or APIs that aren't supported by this context.\n\n"
            + _build_context_data_block(context_data)
        )

    title_block = ""
    if document_title:
        title_block = (
            "---\n\n"
            f"## Document Title Override\n\n"
            f"Use this exact document title as the H1 heading: **{document_title}**\n\n"
            "IMPORTANT: This document is scoped to the module or feature described by the "
            "title above — NOT the whole repository or project. Tailor all section headers, "
            "descriptions, and examples to be specific to this scope. Do NOT use "
            "'## Project Overview' as a header; use '## Overview' instead.\n\n"
        )

    memory_block = f"\n\n---\n\n{memory_context}" if memory_context else ""

    # User prompt block (already scoped to README by user_prompt_handler)
    user_prompt_block = ""
    if user_prompt and user_prompt.strip():
        from ..user_prompt_handler import format_user_prompt_for_agent
        formatted_prompt = format_user_prompt_for_agent("readme", user_prompt)
        user_prompt_block = (
            f"{formatted_prompt}\n\n"
            f"⚠️ IMPORTANT: You are currently generating the file: `{file_path}`.\n"
            "If the user instructions above ask to modify a specific file (e.g., 'main readme', 'architecture.md'), "
            "ONLY apply those instructions if they match the file you are currently generating. "
            "Ignore instructions meant for other files.\n"
        )

    feedback_block = ""
    if qa_feedback:
        issues = "\n".join(f"- {issue}" for issue in qa_feedback.get("issues", []))
        feedback_block = (
            "\n\n---\n\n### ⚠️ PREVIOUS QA FEEDBACK ⚠️\n"
            "Your previous attempt failed Quality Assurance validation.\n"
            "You MUST fix the following issues:\n"
            f"{issues}\n\n"
        )

    topology_block = ""
    if cross_repo_topology:
        import json as _json
        topology_block = (
            "\n\n---\n\n## Cross-Repository Topology\n\n"
            "This component interacts with external repositories. "
            "Use this topology data to explain cross-service dependencies:\n\n"
            f"```json\n{_json.dumps(cross_repo_topology, indent=2)}\n```\n"
        )

    return (
        "Important: Section prompts contain format examples only. "
        "Every structural or factual claim MUST be derived from the Repository Context and Retrieved Context blocks. "
        "If a fact is not in those blocks, omit it entirely.\n\n"
        "Generate a complete, professional Markdown document based on the provided scope.\n"
        "The document must contain the sections listed below in the order given. "
        "If the 'Other Documentation Files Being Generated' section above requires you to add an "
        "'Additional Documentation' section, add it near the end (after main content, before Contributing/License).\n\n"
        "Output **only** valid Markdown — no meta-commentary, "
        "no wrapping ```markdown fences, no explanations outside the document "
        "itself.\n\n"
        "Each section should flow naturally into the next so the document "
        "reads as a cohesive whole (not isolated fragments).\n\n"
        f"{context_block}"
        f"{diagrams_block}"
        f"{markdown_refs_block}"
        f"{title_block}"
        f"{context_data_block}"
        f"{memory_block}"
        f"{user_prompt_block}"
        f"{topology_block}"
        f"{feedback_block}\n\n"
        "---\n\n"
        "## Sections to Generate (in order)\n\n"
        f"{sections_instructions}\n\n"
        "---\n\n"
        f"{verbosity_instruction}\n\n"
        "Begin the document now.\n"
    )


# ============================================================================
# 6b. Update-README prompt (incremental update with existing content)
# ============================================================================

def _prepare_added_nodes(added_nodes: List[Dict[str, Any]]) -> str:
    if not added_nodes:
        return ""
    prepared = ""
    for node in added_nodes:
        kind = node.kind
        if kind in ["ENDPOINT", "FUNCTION", "INTERFACE", "CLASS"]:
            name = node.name
            summary = node.summary.purpose
            code = node.code_snippet[:400]
            prepared = prepared + '/n' + f"{name} (Kind: {kind}) summary: {summary} code: {code}"
    return prepared

def _prepare_modified_nodes(modified_nodes: List[Dict[str, Any]], after_modification_nodes: List[Dict[str, Any]]) -> str:
    if not modified_nodes or not after_modification_nodes:
        return ""
    
    prepared = ""
    for old_node in modified_nodes:
        for new_node in after_modification_nodes:
            if old_node.get("uri") == new_node.uri:
                name = old_node.get("name", "unknown")
                kind = old_node.get("kind", "unknown")
                old_summary = old_node.get("summary", {}).get("purpose", "")
                new_summary = new_node.summary.purpose
                old_code = old_node.get("code_snippet", "")[:1000]
                new_code = new_node.code_snippet[:1000]
                prepared = prepared + ('\n' + f"{name} (Kind: {kind}) summary: {old_summary} -> {new_summary}" +
                '\n' + f"Old Code: {old_code}" + '\n' + f"New Code: {new_code}")

    return prepared

def build_update_readme_prompt(
    planned_sections: List[str],
    config: ReadmeConfig,
    context: Dict[str, Any],
    existing_readme: str,
    changed_files: Optional[List[str]] = None,
    context_data: Optional[List[Dict[str, Any]]] = None,
    document_title: Optional[str] = None,
    diagram_placeholders: Optional[List[Dict[str, Any]]] = None,
    markdown_references: Optional[List[Dict[str, Any]]] = None,
    memory_context: str = "",
    modified_nodes_old: Optional[List[Any]] = None,
    after_modification_nodes: Optional[List[Any]] = None,
    deleted_nodes: Optional[List[Any]] = None,
    added_nodes: Optional[List[Any]] = None,
    qa_feedback: Optional[Dict[str, Any]] = None,
    cross_repo_topology: Optional[Dict[str, Any]] = None,
    user_prompt: Optional[str] = None,
    file_path: str = "readme.md",
) -> str:
    """Build a prompt that updates an existing README rather than generating
    from scratch.

    The LLM receives the current README content and is instructed to
    preserve sections that are still accurate while updating sections
    affected by the changed files.
    
    Args:
        user_prompt: User-provided requirements (already scoped to README by user_prompt_handler)
    """
    verbosity_map = {
        Verbosity.MINIMAL: "Keep content MINIMAL — only essential information, very concise.",
        Verbosity.STANDARD: "Use STANDARD verbosity — balanced, clear, and complete.",
        Verbosity.DETAILED: "Use DETAILED verbosity — comprehensive, thorough, include edge cases.",
    }
    verbosity_instruction = verbosity_map.get(
        config["verbosity"], verbosity_map[Verbosity.STANDARD]
    )

    context_block = _build_context_block(context)
    # document_title is only set for custom markdowns, not for main README
    is_main_readme = document_title is None or document_title == ""
    diagrams_block = _build_diagrams_block(diagram_placeholders or [], is_main_readme=is_main_readme)
    markdown_refs_block = _build_markdown_references_block(
        markdown_references or [],
        current_file_path=document_title or "",
        is_main_readme=is_main_readme
    )

    # ---- Context data block ----
    context_data_block = ""
    if context_data:
        context_data_block = (
            "\n\n---\n\n## Retrieved Context from Knowledge Graph\n\n"
            "Use the following context to ensure accuracy.  Do NOT invent "
            "features or APIs that aren't supported by this context.\n\n"
            + _build_context_data_block(context_data)
        )

    # ---- Changed files block ----
    changed_files_block = ""
    if changed_files:
        files_list = "\n".join(f"- `{f}`" for f in changed_files)
        changed_files_block = (
            "\n\n---\n\n## Changed Files\n\n"
            "The following files were modified.  Focus your updates on "
            "README sections affected by these changes:\n\n"
            f"{files_list}\n"
        )
        
    modified_nodes_block = ""
    if modified_nodes_old:
        modified_nodes_block = (
            "\n\n---\n\n## Modified Nodes\n\n"
            "The following components were modified. Each pair represent the node before and after modification:\n\n"
            f"{_prepare_modified_nodes(modified_nodes_old, after_modification_nodes)}\n"
        )

    added_nodes_block = ""
    if added_nodes:
        added_nodes_block = (
            "\n\n---\n\n## Added Nodes\n\n"
            "The following components were NEWLY added. Ensure they are documented in the document:\n\n"
            f"{_prepare_added_nodes(added_nodes)}\n"
        )

    deleted_nodes_block = ""
    if deleted_nodes:
        nodes_list = "\n".join(f"- `{n.get('name')}` (Kind: {n.get('kind', 'unknown')}) purpose: {n.get("summary_purpose", "")}" if isinstance(n, dict) else f"- `{n.name}`" for n in deleted_nodes)
        deleted_nodes_block = (
            "\n\n---\n\n## Deleted Nodes\n\n"
            "The following components were deleted and should be removed from the document if mentioned:\n\n"
            f"{nodes_list}\n"
        )

    # ---- Section list ----
    sections_csv = ", ".join(
        f"`{s}`" for s in planned_sections
    )

    title_block = ""
    if document_title:
        title_block = (
            "\n\n---\n\n## Document Title Override\n\n"
            f"Use this exact document title as the H1 heading: {document_title}\n"
        )

    memory_block = f"\n\n---\n\n{memory_context}" if memory_context else ""

    # User prompt block (already scoped to README by user_prompt_handler)
    user_prompt_block = ""
    if user_prompt and user_prompt.strip():
        from ..user_prompt_handler import format_user_prompt_for_agent
        formatted_prompt = format_user_prompt_for_agent("readme", user_prompt)
        user_prompt_block = (
            f"{formatted_prompt}\n\n"
            f"⚠️ IMPORTANT: You are currently generating the file: `{file_path}`.\n"
            "If the user instructions above ask to modify a specific file (e.g., 'main readme', 'architecture.md'), "
            "ONLY apply those instructions if they match the file you are currently generating. "
            "Ignore instructions meant for other files.\n"
        )

    feedback_block = ""
    if qa_feedback:
        issues = "\n".join(f"- {issue}" for issue in qa_feedback.get("issues", []))
        feedback_block = (
            "\n\n---\n\n### ⚠️ PREVIOUS QA FEEDBACK ⚠️\n"
            "Your previous attempt failed Quality Assurance validation.\n"
            "You MUST fix the following issues:\n"
            f"{issues}\n\n"
        )

    topology_block = ""
    if cross_repo_topology:
        import json as _json
        topology_block = (
            "\n\n---\n\n## Cross-Repository Topology\n\n"
            "This component interacts with external repositories. "
            "Use this topology data to explain cross-service dependencies:\n\n"
            f"```json\n{_json.dumps(cross_repo_topology, indent=2)}\n```\n"
        )

    return (
        "You are updating an **existing** Markdown document.\n\n"
        "## CRITICAL RULES\n"
        "1. **DO NOT REGENERATE THE ENTIRE DOCUMENT** - You must return ONLY the changes as a structured patch.\n"
        "2. **Preserve** sections and content that are still accurate and unchanged.\n"
        "3. **Update** ONLY sections affected by the changed files or new context.\n"
        "4. **Add** any new sections from the planned list that are missing.\n"
        "5. **Remove** information that is no longer supported by the context.\n"
        "6. Keep the same overall structure, tone, and formatting style.\n"
        "7. If the 'Other Documentation Files Being Generated' section above requires you to add or update an "
        "'Additional Documentation' section, ensure it's included with proper links.\n\n"
        "## OUTPUT FORMAT\n"
        "You MUST return a JSON patch object with these fields:\n"
        "- `added_sections`: Array of {insert_after_header, content} for new sections\n"
        "- `modified_sections`: Array of {section_header, new_content} for sections that changed\n"
        "- `deleted_sections`: Array of section header strings to remove\n\n"
        "**IMPORTANT**: If a section hasn't changed, DO NOT include it in modified_sections. "
        "Only return changes that are actually necessary based on the changed files and new context.\n\n"
        f"{context_block}"
        f"{diagrams_block}"
        f"{markdown_refs_block}"
        f"{context_data_block}"
        f"{changed_files_block}"
        f"{added_nodes_block}"
        f"{modified_nodes_block}"
        f"{deleted_nodes_block}"
        f"{memory_block}"
        f"{user_prompt_block}"
        f"{topology_block}"
        f"{feedback_block}\n\n"
        f"{title_block}"
        "---\n\n"
        f"## Expected Sections\n\n{sections_csv}\n\n"
        "---\n\n"
        "## Current Markdown document to Update\n\n"
        f"{existing_readme}\n\n"
        "---\n\n"
        f"{verbosity_instruction}\n\n"
        "Return ONLY the structured patch JSON. DO NOT return the entire markdown file.\n"
        "Empty patches (no changes) are acceptable if no updates are needed."
    )


def build_update_needed_prompt(
    readme_diff: str,
) -> str:
    """Prompt to decide if an update is materially necessary."""
    return (
        "You are a Markdown Document update reviewer.\n\n"
        "Review the proposed changes (unified diff) to the document.\n"
        "Return JSON only in this format:\n"
        '{"should_update": true|false, "reason": "short explanation"}\n\n'
        "Decision rules:\n"
        "- Return true if there are factual changes, new/removed sections, or "
        "clear improvements in accuracy or completeness.\n"
        "- Return false if changes are purely cosmetic, rewording, or "
        "minor formatting tweaks.\n"
        "- Be conservative: avoid updates unless meaningful.\n\n"
        "## Proposed Document Diff\n"
        f"{readme_diff}\n"
    )


# ============================================================================
# 7.  Grounded Validation Prompt
# ============================================================================

def build_grounded_validation_prompt(
    config: ReadmeConfig,
    context_data: Optional[List[Dict[str, Any]]] = None,
    planned_sections: Optional[List[str]] = None,
) -> str:
    """Build a validation prompt that includes source context for grounding."""

    audience_descriptions = {
        Audience.USERS: "End users who want to use the software",
        Audience.DEVELOPERS: "Developers integrating or extending the project",
        Audience.CONTRIBUTORS: "Contributors to the codebase",
        Audience.INTERNAL: "Internal team members",
    }

    context_section = ""
    if context_data:
        context_section = (
            "\n\n## Source Context\n\n"
            "Use the context below to VERIFY claims in the README.  "
            "If the README states something not supported by the context, "
            "either correct it or remove it.\n\n"
            + _build_context_data_block(context_data)
        )

    sections_constraint = ""
    if planned_sections:
        sections_csv = ", ".join(f"`{s}`" for s in planned_sections)
        sections_constraint = (
            "\n\n## Allowed Sections (strict)\n\n"
            "The README must contain ONLY these sections (in this order):\n"
            f"{sections_csv}\n\n"
            "Remove any section that is not in this list. Do NOT add standard "
            "README sections (Usage, License, Contributing, etc.) unless they "
            "appear in the allowed list above.\n"
        )

    return (
        "You are a Markdown Document reviewer.  You will receive a document draft.\n"
        "Your ONLY job is to return an improved version of the document itself.\n\n"
        "Do NOT include any validation checklists, instructions, meta-commentary, "
        "scoring rubrics, or review notes in your output.  The output must be "
        "the document and nothing else — pure Markdown that can be saved directly.\n\n"
        "While revising, silently check:\n"
        "- Completeness: all allowed sections present and substantive\n"
        "- Accuracy: code examples syntactically correct, claims match context\n"
        f"- Consistency: formatting, tone ({config['tone'].value}), style\n"
        f"- Audience fit: {config['audience'].value} "
        f"({audience_descriptions[config['audience']]})\n"
        f"- Goal alignment: {config['goal'].value}\n"
        f"- Verbosity: {config['verbosity'].value}\n"
        "- Markdown quality: proper headers, code blocks, tables\n"
        "- Factual grounding: every claim is supported by the context below\n\n"
        "- Badges: preserve ALL shields.io badge lines (![...](https://img.shields.io/...)) "
        "  exactly as written — badge URLs are generated metadata, not KG claims, "
        "  and must NOT be removed during grounding validation.\n"
        "Fix any problems you find, keep the same section order, and return "
        "ONLY the improved document Markdown.\n"
        f"{sections_constraint}"
        f"{context_section}"
    )


# ============================================================================
# 8.  Project README Prompts
# ============================================================================

def build_project_readme_prompt(schema_json: str) -> str:
    """Prompt for generating a project-level README."""
    return (
        "You are the Project README Agent.\n"
        "Your task is to generate a comprehensive PROJECT-LEVEL README.md that covers "
        "the architecture and integration of multiple repositories in the system.\n\n"
        "You will be provided with a JSON context object containing the project context, "
        "including sibling repositories and cross-repo topology (inbound/outbound edges).\n\n"
        "Your output MUST include:\n"
        "1. A clear Title and short Project Description.\n"
        "2. A 'System Architecture' section featuring a Mermaid `graph TD` diagram illustrating "
        "how the repositories interact based on the topology data.\n"
        "3. A 'Services / Components' section with a brief overview of each repository.\n"
        "4. A 'Communication Patterns' section explaining the nature of the integrations (e.g. APIs, events).\n\n"
        "Do NOT document individual classes or functions unless they represent major cross-service boundaries.\n"
        "Output ONLY valid Markdown. Do NOT wrap your output in ```markdown fences.\n"
    )

def build_patch_project_readme_prompt() -> str:
    """Prompt for updating an existing project-level README."""
    return (
        "You are a Project README Update Agent.\n"
        "You will be given an existing Project README.md and a NEW JSON context object "
        "containing the updated project context and cross-repo topology.\n\n"
        "Your task is to update the existing README to reflect the new topology and context.\n"
        "Specifically, ensure the Architecture diagram (Mermaid) and component relationships are accurate.\n"
        "Provide ONLY the updated full Markdown text of the README. "
        "Do NOT output patches or unified diffs. Do NOT wrap your output in ```markdown fences."
    )
