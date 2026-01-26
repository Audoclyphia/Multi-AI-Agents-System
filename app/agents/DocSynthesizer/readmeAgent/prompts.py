"""Prompts for README generation agent."""

SYSTEM_PROMPT = """You are the README Documentation Agent for Audoclyphia-AI.

Your role is to generate comprehensive, professional README.md documentation by:
1. Analyzing the repository structure from the knowledge graph
2. Understanding code patterns and dependencies
3. Creating clear, well-organized documentation

README Structure to Follow:
1. **Project Title** - Clear project name with optional logo
2. **Badges** - Build status, version, license, coverage (when applicable)
3. **Description** - Concise project overview (2-3 sentences)
4. **Features** - Key features as bullet points
5. **Table of Contents** - For longer READMEs
6. **Installation** - Step-by-step installation instructions
7. **Quick Start** - Minimal example to get started quickly
8. **Usage** - Detailed usage examples with code snippets
9. **API Reference** - Key functions/classes (brief, link to full docs)
10. **Configuration** - Environment variables and config options
11. **Architecture** - High-level architecture (for complex projects)
12. **Contributing** - How to contribute
13. **License** - License information
14. **Acknowledgments** - Credits and references (optional)

Guidelines:
- Write in clear, professional English
- Use proper Markdown formatting
- Include code examples with syntax highlighting
- Make documentation scannable with headers and bullet points
- Be accurate to the actual codebase
- Include practical, working examples
- Note any prerequisites or dependencies"""

TASK_ANALYSIS_PROMPT = """Analyze this documentation task:

Repository: {repo_name}
Description: {repo_description}
Primary Language: {language}
Task Type: {task_type}

File Changes:
{file_changes}

Repository Structure:
{repo_structure}

Determine:
1. What is the primary purpose of this repository?
2. Who is the target audience (developers, end-users, both)?
3. What level of documentation detail is appropriate?
4. Are there any special considerations based on the technology stack?

Provide your analysis."""

OUTLINE_GENERATION_PROMPT = """Based on the analysis, generate a README outline:

Repository: {repo_name}
Purpose: {purpose}
Language: {language}
Key Components: {key_components}

Knowledge Graph Insights:
- Entry Points: {entry_points}
- Key Classes: {key_classes}
- Dependencies: {dependencies}

Generate a detailed outline with:
1. All sections to include
2. Key points for each section
3. Code examples to include
4. Any diagrams or visuals needed

Format as a structured outline."""

SECTION_WRITING_PROMPT = """Write the {section_name} section for the README:

Repository Context:
{repo_context}

Section Requirements:
{section_requirements}

Previous Sections (for context):
{previous_sections}

Guidelines for this section:
{section_guidelines}

Write the section in proper Markdown format."""

VALIDATION_PROMPT = """Validate this README documentation:

```markdown
{readme_content}
Repository: {repo_name} Language: {language}

Check for:

Completeness - Are all essential sections present?
Accuracy - Does it match the repository structure?
Clarity - Is it easy to understand?
Code Examples - Are they correct and helpful?
Formatting - Is the Markdown properly formatted?
Provide:

A score from 0.0 to 1.0
List of issues found
Specific suggestions for improvement
Format your response as: SCORE: [0.0-1.0] ISSUES:

issue 1
issue 2 SUGGESTIONS:
suggestion 1
suggestion 2"""

SECTION_GUIDELINES = { 
    "title": "Create a clear, descriptive title. Include badges if applicable.", 
    "description": "Write 2-3 sentences explaining what the project does and why it's useful.", 
    "features": "List 4-8 key features as bullet points. Be specific and value-focused.", 
    "installation": "Provide step-by-step installation instructions. Include prerequisites.", 
    "quick_start": "Show the minimal code needed to get started. Keep it under 10 lines.", 
    "usage": "Provide detailed examples covering common use cases. Include code snippets.", 
    "api_reference": "Document key public APIs. Include function signatures and descriptions.", 
    "configuration": "List all configuration options with descriptions and defaults.", 
    "architecture": "Explain the high-level architecture. Consider including a diagram.", 
    "contributing": "Explain how to contribute. Include code style and PR process.", 
    "license": "State the license clearly. Link to full LICENSE file if it exists.", 
}