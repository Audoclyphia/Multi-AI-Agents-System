"""Prompts for Changelog Composer Agent.

LLM is used for:
1. Evaluating if a commit is worth logging
2. Categorizing commits into one or more groups (Added, Changed, Removed)
3. Generating human-readable descriptions
4. Checking for semantic duplicates
"""

SYSTEM_PROMPT = """You are an expert changelog writer following the Keep a Changelog format (https://keepachangelog.com).

Your task is to analyze commits and generate clear, user-focused changelog entries.

Supported categories:
- Added: New features
- Changed: Changes in existing functionality
- Removed: Removed features
- Fixed: Bug fixes

A single commit may contain multiple change groups. When asked to categorize,
return all applicable groups rather than forcing a single category.

Guidelines:
- Write for end-users, not developers
- Focus on WHAT changed, not HOW
- Use present tense ("Add" not "Added")
- Be concise but informative
- Group related changes
- Avoid technical jargon unless necessary

Always respond with valid JSON matching the exact schema requested."""


# ============================================================================
# WORTH EVALUATION PROMPT
# ============================================================================

def build_worth_evaluation_prompt(
    commit_message: str,
    kg_context: dict,
    memory_context: str = "",
) -> str:
    """Build prompt to evaluate if a commit is worth logging."""
    
    added = [f.get('uri', 'unknown') for f in kg_context.values() if f.get('status') == 'ADDED']
    modified = [f.get('uri', 'unknown') for f in kg_context.values() if f.get('status') == 'MODIFIED']
    deleted = [f.get('uri', 'unknown') for f in kg_context.values() if f.get('status') == 'DELETED']

    files_info = ""
    if added:
        files_info += "ADDED:\n" + "\n".join([f"- {uri}" for uri in added[:10]]) + "\n"
    if modified:
        files_info += "MODIFIED:\n" + "\n".join([f"- {uri}" for uri in modified[:10]]) + "\n"
    if deleted:
        files_info += "DELETED:\n" + "\n".join([f"- {uri}" for uri in deleted[:10]]) + "\n"
    
    context_info = ""
    if kg_context:
        context_items = []
        for path, ctx in list(kg_context.items())[:5]:
            purpose = ctx.get('summary_purpose', 'No description')
            kind = ctx.get('kind', 'Unknown')
            context_items.append(f"- {path} ({kind}): {purpose}")
        context_info = "\n".join(context_items)
    
    memory_block = f"\nPAST EXPERIENCE FOR THIS REPOSITORY:\n{memory_context}\n" if memory_context else ""

    return f"""Evaluate if this commit is worth adding to a user-facing changelog.
{memory_block}
COMMIT MESSAGE:
{commit_message}

CHANGES:
{files_info if files_info else "No file information available"}

CODE CONTEXT (from Knowledge Graph):
{context_info if context_info else "No context available"}

A commit is worth logging if it:
- Adds/removes/changes user-visible functionality
- Fixes a bug that affects users
- Changes APIs or interfaces (even if not directly user-facing)
- Has security implications
- Changes configuration or behavior

A commit is NOT worth logging if it:
- Only refactors code without functional changes
- Updates documentation only (unless user-facing docs)
- Fixes typos or formatting
- Updates dependencies without functional impact
- Is a merge commit with no unique changes
- Updates tests only

Respond with this exact JSON:
{{
    "is_worth_logging": true/false,
    "reason": "Brief explanation of why this commit should/shouldn't be logged",
    "confidence": 0.0-1.0
}}"""


# ============================================================================
# CATEGORIZATION PROMPT
# ============================================================================

def build_categorization_prompt(
    commit_message: str,
    kg_context: dict
) -> str:
    """Build prompt to categorize a commit."""
    
    added = [f.get('uri', 'unknown') for f in kg_context.values() if f.get('status') == 'ADDED']
    modified = [f.get('uri', 'unknown') for f in kg_context.values() if f.get('status') == 'MODIFIED']
    deleted = [f.get('uri', 'unknown') for f in kg_context.values() if f.get('status') == 'DELETED']

    files_info = ""
    if added:
        files_info += "ADDED:\n" + "\n".join([f"- {uri}" for uri in added[:10]]) + "\n"
    if modified:
        files_info += "MODIFIED:\n" + "\n".join([f"- {uri}" for uri in modified[:10]]) + "\n"
    if deleted:
        files_info += "DELETED:\n" + "\n".join([f"- {uri}" for uri in deleted[:10]]) + "\n"
    
    return f"""Identify ALL distinct types of changes present in this commit.

A single commit can contain multiple kinds of changes at once — for example,
it may add a new feature, update an existing one, AND remove deprecated code.
Return a separate group for each distinct change type you detect.

For commits that affect SINGLE FILES with MULTIPLE internal changes:
- If a file removes one class and adds another, that's TWO changes (Removed + Added)
- If a file changes multiple functions/classes, consider if these are conceptually related
- Group related changes together, separate unrelated ones
- Example: A file that converts Shape classes to FastAPI routes is a major refactor (Changed)

COMMIT MESSAGE:
{commit_message}

FILES CHANGED:
{files_info if files_info else "No file information available"}

Categories:
- Added: New features, classes, functions, endpoints, or models for the user
- Changed: Changes in existing functionality, refactors, behavior updates, migrations
- Removed: Removed features, deprecated classes, old endpoints, obsolete code
- Fixed: Any bug fixes, performance issue resolutions, or error corrections

Rules:
- Include a group for EVERY distinct change type present in the commit.
- Do NOT merge unrelated change types into a single group.
- A commit that adds new files AND deletes old files should produce BOTH an
  "Added" group AND a "Removed" group.
- Order groups by importance (most impactful type first).

IMPORTANT: Generate more specific reasoning that explains WHAT is being added/changed/removed/fixed.

Respond with this exact JSON (one or more groups):
{{
    "change_groups": [
        {{
            "category": "Added|Changed|Removed|Fixed",
            "affected_areas": ["list", "of", "specific", "classes/functions/routes", "affected"],
            "reasoning": "Specific explanation of what is being added/changed/removed/fixed and why it matters"
        }}
    ]
}}"""


# ============================================================================
# DESCRIPTION GENERATION PROMPT
# ============================================================================

def build_description_prompt(
    commit_message: str,
    category: str,
    kg_context: dict,
    affected_areas: list,
    memory_context: str = "",
) -> str:
    """Build prompt to generate a user-friendly description."""
    
    # Extract meaningful context
    purposes = []
    if kg_context:
        for ctx in kg_context.values():
            if ctx.get('summary_purpose'):
                purposes.append(ctx['summary_purpose'])
    
    added = [f.get('uri', 'unknown').split('/')[-1] for f in kg_context.values() if f.get('status') == 'ADDED']
    modified = [f.get('uri', 'unknown').split('/')[-1] for f in kg_context.values() if f.get('status') == 'MODIFIED']
    deleted = [f.get('uri', 'unknown').split('/')[-1] for f in kg_context.values() if f.get('status') == 'DELETED']

    files_summary = ""
    if added:
        files_summary += f"Added: {', '.join(added[:3])}. "
    if modified:
        files_summary += f"Modified: {', '.join(modified[:3])}. "
    if deleted:
        files_summary += f"Deleted: {', '.join(deleted[:3])}."
    
    memory_block = f"\nGOOD DESCRIPTION EXAMPLES FROM THIS REPOSITORY:\n{memory_context}\n" if memory_context else ""

    return f"""Generate a clear, specific, user-friendly changelog description for ONE change group in this commit.
{memory_block}
COMMIT MESSAGE:
{commit_message}

CATEGORY: {category}
AFFECTED AREAS: {', '.join(affected_areas) if affected_areas else 'General'}

FILES CHANGED: {files_summary if files_summary else 'Multiple changes'}

COMPONENT DETAILS (from analysis):
{chr(10).join(purposes[:5]) if purposes else 'See files changed above'}

Instructions for high-quality descriptions:
- Be SPECIFIC: mention class names, function names, API routes, or feature names when relevant.
- Ensure the description is a complete, readable sentence starting with a capital letter.
- For ADDED: explicitly name the newly added classes, routes, or modules.
- For REMOVED: explicitly name the removed or deprecated components.
- For CHANGED: clearly explain what logic was modified.
- For FIXED: explain what bug or error was resolved.
- Write for end-users who care about what functionality changed.
- Use clear, action-oriented language (Add, Remove, Change, Update, Rename, Fix).
- Be concise (1-2 sentences max)
- Don't include commit hashes or technical implementation details
- DO list specific component/class/function/route names when relevant

Example good descriptions:
- "Add dark mode toggle to user preferences"
- "Add FastAPI router with /time, /info, and /echo endpoints"
- "Remove Circle class and replace with NotCircle implementation"
- "Update Shape.area() exception handling from NotImplementedError to ValueError"
- "Add EchoRequest Pydantic model for request validation"

Respond with this exact JSON:
{{
    "description": "The specific, detailed user-friendly changelog entry description",
    "alternative": "An alternative phrasing if available"
}}"""


# ============================================================================
# DUPLICATE DETECTION PROMPT
# ============================================================================

def build_duplicate_check_prompt(
    new_entry: dict,
    existing_changelog: str
) -> str:
    """Build prompt to check if an entry already exists in changelog."""
    
    # Truncate changelog if too long (keep recent entries)
    max_length = 3000
    if len(existing_changelog) > max_length:
        existing_changelog = existing_changelog[:max_length] + "\n... (truncated)"
    
    return f"""Check if this changelog entry is semantically duplicate of any existing entry.

NEW ENTRY:
Category: {new_entry.get('category', 'Unknown')}
Description: {new_entry.get('description', '')}
Commit SHA: {new_entry.get('sha', '')[:8]}

EXISTING CHANGELOG:
{existing_changelog if existing_changelog else "[Empty changelog]"}

A duplicate exists if:
- The same change is already documented (even with different wording)
- The same commit SHA is already referenced
- The same functionality change is described

Respond with this exact JSON:
{{
    "is_duplicate": true/false,
    "matching_entry": "The existing entry that matches (if any)",
    "similarity": 0.0-1.0,
    "reason": "Brief explanation"
}}"""


# ============================================================================
# CHANGELOG FORMATTING PROMPT  
# ============================================================================

def build_changelog_format_prompt(
    entries: list,
    version: str,
    format_style: str,
    existing_content: str = ""
) -> str:
    """Build prompt to format entries into changelog section."""
    
    entries_json = "\n".join([
        f"- [{e.get('category', 'Changed')}] {e.get('description', '')}"
        for e in entries
    ])
    
    return f"""Format these changelog entries into a proper changelog section.

VERSION: {version if version else "Unreleased"}
FORMAT STYLE: {format_style}

NEW ENTRIES:
{entries_json}

EXISTING CHANGELOG (to append to):
{existing_content[:2000] if existing_content else "[New changelog]"}

Format requirements for {format_style}:
{"- Follow keepachangelog.com format" if format_style == "keepachangelog" else ""}
{"- Group by category (Added, Changed, Removed)" if format_style == "keepachangelog" else ""}
{"- Use conventional commit style" if format_style == "conventional" else ""}
{"- Use simple bullet list format" if format_style == "simple" else ""}

Respond with this exact JSON:
{{
    "formatted_section": "The formatted changelog section for this version",
    "full_changelog": "The complete updated changelog content"
}}"""