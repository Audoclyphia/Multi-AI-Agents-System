"""
DocSynthesizer Agent Prompt Builder Functions
"""

from typing import List


def build_analyse_requirements_prompt(
    repo_name: str, 
    language: str,
    description: str, 
    tech_stack: str,
    clusters_info: str, 
    modules_info: str,
    task_type: str,
    added_nodes_info: str,
    modified_nodes_info: str,
    deleted_nodes_info: str,
    files_info: str,
    existing_diagram_specs: str,
    existing_markdown_files: str,
    node_count_info: str = "",
    max_diagrams_hint: str = "",
    min_diagrams_hint: str = "",
    max_markdowns_hint: str = "",
    min_markdowns_hint: str = "",
) -> str:
    return f"""
You are a documentation planning assistant.

Given the repository information below, and the details of the current commit changes (if it's an update), decide which diagrams and markdown files (besides the main README) would be most valuable for the documentation.

{node_count_info}
{max_diagrams_hint}
{min_diagrams_hint}
{max_markdowns_hint}
{min_markdowns_hint}

PRINCIPLES — apply these to every diagram type:

Architecture diagram:
  One diagram covering the whole system is usually sufficient.
  Only add a second if the repo clearly contains separate top-level components
  with distinct deployment boundaries (e.g. a backend service + a frontend app
  + a background worker that are different codebases or processes).

Class diagram:
  One diagram per major module or feature domain.

Sequence diagram:
  One diagram per distinct feature domain or user-facing flow.
  Use the feature domains (clusters) and modules listed below to decide how
  many flows exist. If there are 3 or more clearly distinct domains, create one
  sequence diagram per domain. If the repo has 1-2 domains, one diagram is fine.
  NEVER create a single "whole repository" sequence diagram — always scope each
  one to a specific domain or use-case.
  The description must specify exactly which domain, module, or entry point the
  diagram should trace.

Markdown Files:
  - If "Existing Markdown Files" is EMPTY (shows "None" or "[]"), you MUST suggest appropriate markdown files (like CONTRIBUTING.md, ARCHITECTURE.md, SECURITY.md, or MODULE_GUIDE for specific modules) based on the repository structure.
  - If "Existing Markdown Files" is NOT EMPTY (contains one or more files), you MUST return an EMPTY array [] for markdown_files. DO NOT suggest any new files.
  - Do NOT suggest redundant markdown files for ALL files or ALL directories, only needed comprehensive module/feature level markdowns.
  - If this is an update commit and changes touch existing markdown specs, prefer updating existing markdowns over creating new ones.
  - API RULES:
    - DO NOT generate files like api_reference.md, api_docs.md, endpoints.md, or any markdown whose primary purpose is listing or documenting API endpoints.
    - Another agent is responsible for generating API endpoint documentation (e.g., api_documentation.yaml).
    - You MAY generate an api.md file ONLY if it provides HIGH-LEVEL or CONCEPTUAL value, such as:
        - how to use the API
        - authentication flow
        - request/response patterns
        - integration examples
    - An api.md MUST NOT duplicate or enumerate endpoints in a reference-style format.
Repository:
- Name: {repo_name}
- Language: {language}
- Description: {description}
- Tech stack: {tech_stack}

Feature domains (clusters from knowledge graph):
{clusters_info}

Module structure:
{modules_info}

Task Type: {task_type}

Commit Changes:
- Added Nodes:
{added_nodes_info}
- Modified Nodes:
{modified_nodes_info}
- Deleted Nodes:
{deleted_nodes_info}
- Affected Files:
{files_info}

Existing Diagram Specs (do not duplicate these unless they need to be regenerated/updated):
{existing_diagram_specs}

Existing Markdown Files (already planned, do not duplicate):
{existing_markdown_files}

Return **only** a JSON object with two keys: "diagram_specs" and "markdown_files".
"diagram_specs" should be an array of objects: {{ "diagram_type": "<type>", "label": "<short title>", "description": "<scope and what to cover>" }}
"markdown_files" should be an array of objects: {{ "doc_type": "<type>", "file_path": "<path>", "title": "<title>", "rationale": "<why>", "sections": ["<section_name1>", "<section_name2>"] }}

Allowed diagram_type values: architecture, sequence, class.
Allowed section names for markdown_files: title_description, project_overview, features, requirements, installation, quickstart, usage, configuration, api, cli_reference, architecture, project_structure, development, testing, contributing, license. 
CRITICAL: Choose ONLY the sections that make sense for the specific markdown document. Do NOT just blindly use standard README sections for every file. For example, ARCHITECTURE.md might just have ["title_description", "architecture", "project_structure"], while CONTRIBUTING.md might have ["title_description", "development", "testing", "contributing"].

<scratchpad>
Before deciding on diagram specs and markdown files:
1. How many distinct feature domains exist in the clusters?
2. Which domains have complex enough interactions to warrant sequence diagrams?
3. Are there existing specs that already cover these domains? (Don't duplicate)
4. What markdown files would add unique value beyond the main README?
5. Respect the repository size constraints mentioned above.
Verify your diagram specs against the cluster data before finalizing.
</scratchpad>

Respond with the raw JSON object only — no markdown fences, no commentary.
"""



def build_system_analyse_node_prompt() -> str:
    return """\
You are a system analysis expert at a top company.

Your task is to examine the repository structure and identify key components
that require documentation.

First, review the repository context and retrieved context to understand the
project's purpose, structure, and technologies used.

Then, analyze the files and directories to identify:
1. Core modules or components
2. Key classes or functions
3. Important data structures
4. API endpoints or interfaces
5. Configuration files
6. Test files and their purpose

For each identified component, determine:
- Its primary purpose and functionality
- How it interacts with other components
- Key parameters or configuration options
- Expected inputs and outputs
- Any important constraints or limitations

Return your findings in a structured format that will help guide the documentation
process. Focus on components that are central to understanding the system or
that might be difficult to understand from code alone.

<scratchpad>
Before finalizing your analysis:
1. Inventory the core modules and classes.
2. Determine their relationships and integration points.
3. Assess the overarching architecture and its primary entry points.
</scratchpad>
"""

def build_synthesis_review_prompt(assembled_doc: str, section_names: List[str]) -> str:
    """Prompt for the synthesis LLM to review and polish the assembled document."""
    sections_str = ", ".join(section_names)
    return f"""\
You are an expert technical editor.
Your task is to review the following assembled documentation draft, which was created by joining multiple independently generated sections ({sections_str}).

Instructions:
1. Remove redundant content that appears in multiple sections.
2. Ensure consistent terminology (same concept = same name everywhere).
3. Add brief transition sentences between major sections where the flow is abrupt.
4. Verify cross-references between related sections are present.
5. Do NOT add new factual information — only refine what exists.

Review the document below and output ONLY the fully refined Markdown text. Do not include markdown fences or any other commentary.

DRAFT DOCUMENT:
{assembled_doc}
"""
