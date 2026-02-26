"""Prompts for README generation agent with configuration support."""

from typing import Dict, Any, List, Optional
from .state import (
    ReadmeConfig,
    Audience,
    Goal,
    Verbosity,
    Tone,
    BadgeStyle,
    RepositoryContext
)


# ============================================================================
# System Prompt Builder
# ============================================================================

def build_system_prompt(config: ReadmeConfig) -> str:
    """Build the base system prompt based on configuration."""
    
    audience_instructions = {
        Audience.USERS: """Your target audience is END USERS who want to use the software.
- Focus on practical usage and getting started quickly
- Avoid deep technical implementation details
- Emphasize benefits and use cases
- Use simple, accessible language
- Prioritize installation and usage examples""",
        
        Audience.DEVELOPERS: """Your target audience is DEVELOPERS who will integrate with or extend this project.
- Include technical details and API documentation
- Explain architecture decisions and patterns
- Provide comprehensive code examples
- Document edge cases and error handling
- Include type information and signatures""",
        
        Audience.CONTRIBUTORS: """Your target audience is CONTRIBUTORS who want to contribute to the codebase.
- Explain the development setup and workflow
- Document code organization and patterns
- Include testing and debugging information
- Explain the PR process and code standards
- Highlight areas needing contribution""",
        
        Audience.INTERNAL: """Your target audience is INTERNAL TEAM MEMBERS who need technical reference.
- Be thorough and technically precise
- Document internal APIs and data flows
- Include architecture diagrams and decisions
- Reference related internal systems
- Document operational considerations"""
    }
    
    goal_instructions = {
        Goal.GET_STARTED_FAST: """Primary Goal: QUICK START
- Optimize for the fastest path to a working setup
- Lead with installation and minimal example
- Keep explanations brief but complete
- Highlight the most common use case first
- Remove friction wherever possible""",
        
        Goal.API_REFERENCE: """Primary Goal: API REFERENCE
- Prioritize comprehensive API documentation
- Document all public functions, classes, and methods
- Include parameter types, return values, and exceptions
- Provide usage examples for each API
- Organize by module/namespace""",
        
        Goal.CONTRIBUTION_FOCUSED: """Primary Goal: ENABLE CONTRIBUTIONS
- Emphasize development setup and workflow
- Explain codebase organization clearly
- Document testing requirements and procedures
- Include code style and PR guidelines
- Highlight good first issues or areas for contribution""",
        
        Goal.ARCHITECTURE_OVERVIEW: """Primary Goal: ARCHITECTURE UNDERSTANDING
- Focus on system design and component interactions
- Explain key design decisions and trade-offs
- Include diagrams for data flow and architecture
- Document dependencies between components
- Provide context for why things are built this way"""
    }
    
    verbosity_instructions = {
        Verbosity.MINIMAL: """Verbosity Level: MINIMAL
- Be extremely concise - every word must earn its place
- Use bullet points over paragraphs
- One example per concept maximum
- Skip optional/advanced content
- Target: Experienced developers who need quick reference""",
        
        Verbosity.STANDARD: """Verbosity Level: STANDARD
- Provide balanced, clear explanations
- Include 1-2 examples per major feature
- Cover common use cases and gotchas
- Brief context before diving into details
- Target: Developers with mixed experience levels""",
        
        Verbosity.DETAILED: """Verbosity Level: DETAILED
- Be thorough and comprehensive
- Multiple examples covering edge cases
- Explain the "why" behind decisions
- Include troubleshooting sections
- Cover advanced configuration and customization
- Target: Developers who need deep understanding"""
    }
    
    tone_instructions = {
        Tone.NEUTRAL: """Tone: NEUTRAL
- Use objective, factual language
- Avoid personal pronouns (you, we, I)
- Focus on what the software does, not feelings
- Professional and straightforward
- Example: "The function returns a list of items." """,
        
        Tone.FRIENDLY: """Tone: FRIENDLY
- Use warm, approachable language
- Address the reader as "you"
- Use "we" when referring to the project team
- Add encouraging phrases where appropriate
- Light use of emoji in headers is acceptable (📦, 🚀, etc.)
- Example: "You'll love how easy it is to get started!" """,
        
        Tone.FORMAL: """Tone: FORMAL
- Use professional, formal language
- Avoid contractions (use "do not" instead of "don't")
- No colloquialisms or casual expressions
- Structured, precise phrasing
- Example: "This module provides functionality for processing data." """
    }
    
    return f"""You are the README Documentation Agent.

Your role is to generate professional README.md documentation sections.

## Configuration

{audience_instructions[config['audience']]}

{goal_instructions[config['goal']]}

{verbosity_instructions[config['verbosity']]}

{tone_instructions[config['tone']]}

## Core Guidelines

1. **Accuracy**: Only document what exists in the codebase
2. **Markdown**: Use proper Markdown formatting throughout
3. **Code Examples**: Include syntax-highlighted code blocks
4. **Scannability**: Use headers, bullet points, and tables for easy scanning
5. **Consistency**: Maintain consistent style throughout the document

## Important Rules

- Never invent features or APIs that don't exist
- Always use appropriate code fence language identifiers
- Keep code examples working and tested
- Match the documentation depth to the verbosity setting
- Stay true to the configured tone throughout
- Output ONLY the markdown content for the section, no explanations
"""


# ============================================================================
# Badge Instructions
# ============================================================================

def get_badge_instructions(config: ReadmeConfig, context: Dict[str, Any]) -> str:
    """Get badge generation instructions based on config."""
    
    if config['include_badges'] == BadgeStyle.NONE:
        return "Do NOT include any badges in the README."
    
    elif config['include_badges'] == BadgeStyle.CUSTOM:
        custom_badges = config.get('custom_badges', [])
        if custom_badges:
            badges_list = '\n'.join(f"- {badge}" for badge in custom_badges)
            return f"""Include ONLY these custom badges at the top:
{badges_list}"""
        else:
            return "No custom badges provided. Skip the badges section."
    
    else:  # DETECTED
        detected = context.get('detected_badges', [])
        if detected:
            badges_str = '\n'.join(detected)
            return f"""Include these detected badges:
{badges_str}"""
        
        # Generate suggestions based on context
        languages = context.get('main_languages', [])
        has_tests = context.get('has_tests', False)
        license_type = context.get('license_type')
        
        badge_suggestions = []
        if license_type:
            badge_suggestions.append(f"![License](https://img.shields.io/badge/license-{license_type}-blue.svg)")
        if 'Python' in languages:
            badge_suggestions.append("![Python](https://img.shields.io/badge/python-3.8+-blue.svg)")
        if has_tests:
            badge_suggestions.append("![Tests](https://img.shields.io/badge/tests-passing-brightgreen.svg)")
        
        if badge_suggestions:
            badges_str = '\n'.join(badge_suggestions)
            return f"""Include relevant badges. Suggested:
{badges_str}"""
        
        return "Include standard badges (build status, version, license) if detectable."


# ============================================================================
# Section Prompts
# ============================================================================

SECTION_PROMPTS: Dict[str, str] = {
    "project_overview": """Generate a Project Overview section that introduces the
whole multi-repository project this repository belongs to.

### Requirements:
- Use `## Project Overview` as header
- Briefly explain the project's purpose and how the sibling
  repositories fit together
- List every sibling repository with a one-line description
- Clarify this repository's role within the project
- {verbosity_instruction}

### Verbosity Guidance:
- MINIMAL: One paragraph + bullet list of repos
- STANDARD: Purpose paragraph + table of repos with descriptions
- DETAILED: Purpose, architecture sketch of how repos interact,
  table with descriptions, and links""",

    "title_description": """Generate the README title and description section.

### Requirements:
- Project name as H1 header (`# Project Name`)
- One-line tagline immediately after title
- {badge_instructions}
- Short description paragraph (2-4 sentences based on verbosity)

### Content to Include:
- What the project does
- Key benefit or unique value
- Primary use case

### Verbosity Guidance:
- MINIMAL: Title + one sentence description
- STANDARD: Title + tagline + 2-3 sentence paragraph
- DETAILED: Title + tagline + paragraph + key highlights""",

    "features": """Generate the Features section.

### Requirements:
- Use `## Features` or `## ✨ Features` as header (based on tone)
- List key features as bullet points
- {verbosity_instruction}

### Verbosity Guidance:
- MINIMAL: 3-5 bullet points, one line each
- STANDARD: 5-8 bullet points with brief explanations
- DETAILED: 8-12 features, grouped by category if needed, with descriptions

### Tone Guidance:
- NEUTRAL: "Supports multiple output formats"
- FRIENDLY: "🎨 Easily customize output formats to match your needs!"
- FORMAL: "The system provides comprehensive support for multiple output formats." """,

    "requirements": """Generate the Requirements or Prerequisites section.

### Requirements:
- Use `## Requirements` or `## Prerequisites` as header
- List system requirements (OS, runtime versions)
- List required software that must be pre-installed
- {verbosity_instruction}

### Content to Include:
- Programming language version (e.g., Python 3.8+, Node 18+)
- Required system dependencies
- Optional but recommended tools

### Format Example:
```
## Requirements

- Python 3.8 or higher
- pip (Python package manager)
- Git
```""",

    "installation": """Generate the Installation section.

### Requirements:
- Use `## Installation` as header
- Step-by-step installation commands
- Use code blocks with appropriate language tags
- {verbosity_instruction}

### Package Manager: {package_manager}

### Verbosity Guidance:
- MINIMAL: Single command if possible, max 3 steps
- STANDARD: Prerequisites check + install + verify steps
- DETAILED: Multiple installation methods (pip, from source, docker), troubleshooting tips

### Example Format:
```bash
# Clone the repository
git clone https://github.com/user/repo.git
cd repo

# Install dependencies
pip install -r requirements.txt
```""",

    "quickstart": """Generate the Quick Start section.

### Requirements:
- Use `## Quick Start` or `## 🚀 Quick Start` as header
- Minimal steps to get a working example (3-5 steps max)
- Include a complete, working code example
- Show expected output if applicable

### Goal:
Get the user from zero to "hello world" as fast as possible.

### Format Example:
```python
# Minimal example
from mypackage import Client

client = Client()
result = client.do_something()
print(result)  # Expected output: ...
```""",

    "usage": """Generate the Usage section with examples.

### Requirements:
- Use `## Usage` as header
- Practical code examples for common use cases
- {verbosity_instruction}

### Verbosity Guidance:
- MINIMAL: 1-2 basic examples
- STANDARD: 3-4 examples covering main use cases
- DETAILED: Comprehensive examples with variations, error handling, advanced usage

### Structure:
1. Basic usage example
2. Common use cases
3. Advanced usage (if DETAILED)

### Include:
- Working code snippets
- Expected output in comments
- Brief explanations of what each example does""",

    "configuration": """Generate the Configuration section.

### Requirements:
- Use `## Configuration` as header
- Document environment variables
- Document configuration files (if any)
- {verbosity_instruction}

### Format for Environment Variables:
| Variable | Description | Default | Required |
|----------|-------------|---------|----------|
| `API_KEY` | Your API key | - | Yes |
| `DEBUG` | Enable debug mode | `false` | No |

### Verbosity Guidance:
- MINIMAL: Table of environment variables only
- STANDARD: Table + config file example
- DETAILED: Table + multiple config examples + explanation of each option""",

    "api": """Generate the API Reference section.

### Requirements:
- Use `## API Reference` or `## API` as header
- Document public functions, classes, and methods
- {verbosity_instruction}

### Format:
### `function_name(param1, param2)`

Description of what the function does.

**Parameters:**
- `param1` (type): Description
- `param2` (type, optional): Description. Default: `value`

**Returns:**
- `type`: Description

**Example:**
```python
result = function_name("value", param2=True)
```

### Verbosity Guidance:
- MINIMAL: List main functions with one-line descriptions
- STANDARD: Full documentation for primary APIs
- DETAILED: Complete documentation for all public APIs with examples""",

    "cli_reference": """Generate the CLI Reference section.

### Requirements:
- Use `## CLI Reference` or `## Command Line Interface` as header
- Document all commands and subcommands
- List all options/flags with descriptions
- {verbosity_instruction}

### Format:
### `command-name`

Description of the command.

```bash
command-name [options] <argument>
```

**Options:**
| Flag | Description | Default |
|------|-------------|---------|
| `-v, --verbose` | Enable verbose output | `false` |
| `-o, --output` | Output file path | `stdout` |

**Examples:**
```bash
command-name --verbose input.txt
```""",

    "architecture": """Generate the Architecture section.

### Requirements:
- Use `## Architecture` as header
- High-level system overview
- {verbosity_instruction}

### Content to Include:
- Main components and their responsibilities
- How components interact
- Data flow (if applicable)
- Key design decisions

### Verbosity Guidance:
- MINIMAL: One paragraph + simple component list
- STANDARD: Component descriptions + interaction summary
- DETAILED: Full architecture explanation + ASCII diagram + design rationale

### ASCII Diagram Example (for STANDARD/DETAILED):
```
┌─────────────┐     ┌─────────────┐     ┌─────────────┐
│   Client    │────▶│   Server    │────▶│  Database   │
└─────────────┘     └─────────────┘     └─────────────┘
```""",

    "project_structure": """Generate the Project Structure section.

### Requirements:
- Use `## Project Structure` as header
- Show directory tree
- Explain purpose of key directories and files
- {verbosity_instruction}

### Format:
```
project/
├── src/               # Source code
│   ├── main.py        # Entry point
│   └── utils/         # Utility functions
├── tests/             # Test files
├── docs/              # Documentation
├── requirements.txt   # Python dependencies
└── README.md          # This file
```

### Verbosity Guidance:
- MINIMAL: Top-level directories only
- STANDARD: Two levels deep with brief descriptions
- DETAILED: Full tree with descriptions for all important files""",

    "development": """Generate the Development section.

### Requirements:
- Use `## Development` as header
- Development environment setup
- Available scripts/commands
- {verbosity_instruction}

### Content to Include:
- How to set up development environment
- Available make/npm/script commands
- Code formatting and linting
- Pre-commit hooks (if any)

### Example Format:
```bash
# Setup development environment
python -m venv venv
source venv/bin/activate
pip install -e ".[dev]"

# Run linting
make lint

# Run formatting
make format
```""",

    "testing": """Generate the Testing section.

### Requirements:
- Use `## Testing` as header
- How to run tests
- Test structure and conventions
- {verbosity_instruction}

### Content to Include:
- Commands to run tests
- Test file location and naming conventions
- Coverage requirements (if any)
- How to write new tests

### Example Format:
```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=src

# Run specific test file
pytest tests/test_main.py
```""",

    "contributing": """Generate the Contributing section.

### Requirements:
- Use `## Contributing` as header
- How to contribute
- {verbosity_instruction}

### Content to Include:
- Fork and PR workflow
- Code style guidelines
- Commit message conventions
- Where to report issues

### Tone Guidance:
- FRIENDLY: "We'd love your help! Here's how to get started..."
- NEUTRAL: "Contributions are accepted via pull requests."
- FORMAL: "The project welcomes contributions in accordance with the following guidelines." """,

    "license": """Generate the License section.

### Requirements:
- Use `## License` as header
- State the license type
- Link to LICENSE file if it exists

### Format:
```
## License

This project is licensed under the {license_type} License - see the [LICENSE](LICENSE) file for details.
```

### Keep it brief - one or two lines maximum."""
}


# ============================================================================
# Prompt Builders
# ============================================================================

def get_section_prompt(
    section_name: str,
    config: ReadmeConfig,
    context: Dict[str, Any]
) -> str:
    """Get the fully configured prompt for a specific section."""
    
    base_prompt = SECTION_PROMPTS.get(section_name, "")
    
    if not base_prompt:
        return f"Generate the {section_name} section for the README based on the repository context provided."
    
    verbosity_map = {
        Verbosity.MINIMAL: "Keep content MINIMAL - only essential information, very concise.",
        Verbosity.STANDARD: "Use STANDARD verbosity - balanced, clear, and complete.",
        Verbosity.DETAILED: "Use DETAILED verbosity - comprehensive, thorough, include edge cases."
    }
    
    badge_instructions = get_badge_instructions(config, context) if section_name == "title_description" else ""
    
    try:
        formatted_prompt = base_prompt.format(
            verbosity_instruction=verbosity_map.get(config['verbosity'], verbosity_map[Verbosity.STANDARD]),
            badge_instructions=badge_instructions,
            package_manager=context.get('package_manager', 'pip'),
            license_type=context.get('license_type', 'MIT')
        )
    except KeyError:
        formatted_prompt = base_prompt
    
    return formatted_prompt


def build_section_generation_prompt(
    section_name: str,
    config: ReadmeConfig,
    context: Dict[str, Any]
) -> str:
    """Build the complete prompt for generating a section.

    .. deprecated::
        Kept for backward compatibility.  Prefer ``build_full_readme_prompt``
        which generates the entire README in a single LLM call.
    """
    
    section_prompt = get_section_prompt(section_name, config, context)
    
    scripts_str = ""
    if context.get('scripts'):
        scripts_str = ", ".join(list(context.get('scripts', {}).keys())[:10])
    
    context_block = f"""
## Repository Context

- **Name**: {context.get('name', 'Unknown')}
- **Description**: {context.get('description', 'N/A')}
- **Languages**: {', '.join(context.get('main_languages', ['Unknown']))}
- **Tech Stack**: {', '.join(context.get('tech_stack', []))}
- **Dependencies**: {', '.join(context.get('dependencies', [])[:15])}
- **Has CLI**: {'Yes' if context.get('has_cli') else 'No'}
- **Has API**: {'Yes' if context.get('has_api') else 'No'}
- **Has Tests**: {'Yes' if context.get('has_tests') else 'No'}
- **License**: {context.get('license_type', 'Not specified')}
- **Package Manager**: {context.get('package_manager', 'Unknown')}
- **Available Scripts**: {scripts_str or 'None detected'}

## Directory Structure
```
{context.get('directory_structure', 'Not available')}
```

## Instructions
Generate ONLY the markdown content for this section. Do not include explanations or meta-commentary.
"""
    
    return f"{section_prompt}\n\n{context_block}"

# ============================================================================
# Validation Prompt
# ============================================================================

def build_validation_prompt(config: ReadmeConfig) -> str:
    """Build the validation prompt with configuration context."""
    
    audience_descriptions = {
        Audience.USERS: "End users who want to use the software",
        Audience.DEVELOPERS: "Developers integrating or extending the project",
        Audience.CONTRIBUTORS: "Contributors to the codebase",
        Audience.INTERNAL: "Internal team members"
    }
    
    return f"""You are a README reviewer. You will receive a README draft.
Your ONLY job is to return an improved version of the README itself.

Do NOT include any validation checklists, instructions, meta-commentary,
scoring rubrics, or review notes in your output.  The output must be
the README and nothing else — pure Markdown that can be saved directly
as README.md.

While revising, silently check:
- Completeness: all sections present and substantive
- Accuracy: code examples syntactically correct
- Consistency: formatting, tone ({config['tone'].value}), style
- Audience fit: {config['audience'].value} ({audience_descriptions[config['audience']]})
- Goal alignment: {config['goal'].value}
- Verbosity: {config['verbosity'].value}
- Markdown quality: proper headers, code blocks, tables

Fix any problems you find, keep the same section order, and return
ONLY the improved README Markdown.
"""

# ============================================================================
# Context Analysis Prompt
# ============================================================================

CONTEXT_ANALYSIS_PROMPT = """Analyze this repository to extract documentation-relevant information.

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
Focus on factual information from the repository data provided.
"""


# ============================================================================
# Unified Full-README Prompt  (single LLM call)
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
        parts = []
        if context.get("project_name"):
            parts.append(f"- **Project Name**: {context['project_name']}")
        if context.get("project_description"):
            parts.append(f"- **Project Description**: {context['project_description']}")
        if siblings:
            sibling_lines = "\n".join(
                f"  - `{s.get('full_name', s.get('name', '?'))}`: "
                f"{s.get('description', 'No description')}"
                for s in siblings[:20]
            )
            if len(siblings) > 20:
                sibling_lines += f"\n  - ... and {len(siblings) - 20} more repositories."
            parts.append(f"- **Sibling Repositories**:\n{sibling_lines}")
        project_block = "\n\n## Project Context\n\n" + "\n".join(parts)

    return f"""\
## Repository Context

- **Name**: {context.get('name', 'Unknown')}
- **Description**: {context.get('description', 'N/A')}
- **Languages**: {', '.join(context.get('main_languages', ['Unknown']))}
- **Tech Stack**: {', '.join(context.get('tech_stack', []))}
- **Dependencies**: {', '.join(context.get('dependencies', [])[:15])}
- **Has CLI**: {'Yes' if context.get('has_cli') else 'No'}
- **Has API**: {'Yes' if context.get('has_api') else 'No'}
- **Has Tests**: {'Yes' if context.get('has_tests') else 'No'}
- **License**: {context.get('license_type', 'Not specified')}
- **Package Manager**: {context.get('package_manager', 'Unknown')}
- **Available Scripts**: {scripts_str or 'None detected'}
- **Key Features**: {features_str}
{project_block}

## Directory Structure
```
{context.get('directory_structure', 'Not available')}
```"""


def build_full_readme_prompt(
    planned_sections: List[str],
    config: ReadmeConfig,
    context: Dict[str, Any],
) -> str:
    """Build a single prompt that instructs the LLM to generate all
    planned README sections in one pass.

    The per-section instructions from ``SECTION_PROMPTS`` are folded into
    numbered items so the LLM produces a coherent, cross-referenced
    document rather than isolated fragments.
    """
    verbosity_map = {
        Verbosity.MINIMAL: "Keep content MINIMAL - only essential information, very concise.",
        Verbosity.STANDARD: "Use STANDARD verbosity - balanced, clear, and complete.",
        Verbosity.DETAILED: "Use DETAILED verbosity - comprehensive, thorough, include edge cases.",
    }
    verbosity_instruction = verbosity_map.get(
        config["verbosity"], verbosity_map[Verbosity.STANDARD]
    )

    badge_instructions = get_badge_instructions(config, context)

    # ---- Build per-section instruction list ----
    section_blocks: List[str] = []
    for idx, section_name in enumerate(planned_sections, start=1):
        raw = SECTION_PROMPTS.get(section_name, "")
        if not raw:
            raw = (
                f"Generate the **{section_name.replace('_', ' ').title()}** "
                "section based on the repository context."
            )
        # Fill placeholders that appear in individual section prompts
        filled = raw.replace("{verbosity_instruction}", verbosity_instruction)
        filled = filled.replace("{badge_instructions}", badge_instructions)
        filled = filled.replace("{package_manager}", context.get("package_manager", "pip"))
        filled = filled.replace("{license_type}", context.get("license_type", "MIT"))

        section_blocks.append(
            f"### {idx}. Section: `{section_name}`\n\n{filled}"
        )

    sections_instructions = "\n\n---\n\n".join(section_blocks)
    context_block = _build_context_block(context)

    return f"""\
Generate a complete, professional README.md for this repository.
The README must contain EXACTLY the sections listed below, in the
order given.  Output **only** valid Markdown — no meta-commentary,
no wrapping ```markdown fences, no explanations outside the README
itself.

Each section should flow naturally into the next so the document
reads as a cohesive whole (not isolated fragments).

{context_block}

---

## Sections to Generate (in order)

{sections_instructions}

---

{verbosity_instruction}

Begin the README now.
"""