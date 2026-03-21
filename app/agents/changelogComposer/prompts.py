"""Prompts for Changelog Composer Agent.

LLM is used for:
1. Evaluating if a commit is worth logging
2. Categorizing commits (Added, Changed, Fixed, etc.)
3. Generating human-readable descriptions
4. Checking for semantic duplicates
"""

SYSTEM_PROMPT = """You are an expert changelog writer following the Keep a Changelog format (https://keepachangelog.com).

Your task is to analyze commits and generate clear, user-focused changelog entries.

Categories (in order of precedence):
- Added: New features
- Changed: Changes in existing functionality
- Removed: Removed features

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
    file_changes: list,
    kg_context: dict,
    memory_context: str = "",
) -> str:
    """Build prompt to evaluate if a commit is worth logging."""
    
    files_info = "\n".join([
        f"- {f.get('filename', 'unknown')} ({f.get('status', 'MODIFIED')}): "
        f"+{f.get('additions', 0)}/-{f.get('deletions', 0)} lines"
        for f in file_changes[:10]  # Limit to 10 files
    ])
    
    context_info = ""
    if kg_context:
        context_items = []
        for path, ctx in list(kg_context.items())[:5]:
            purpose = ctx.get('summary_purpose', 'No description')
            domain = ctx.get('feature_domain', 'Unknown')
            context_items.append(f"- {path}: {purpose} (Domain: {domain})")
        context_info = "\n".join(context_items)
    
    memory_block = f"\nPAST EXPERIENCE FOR THIS REPOSITORY:\n{memory_context}\n" if memory_context else ""

    return f"""Evaluate if this commit is worth adding to a user-facing changelog.
{memory_block}
COMMIT MESSAGE:
{commit_message}

FILES CHANGED:
{files_info if files_info else "No file information available"}

CODE CONTEXT (from Knowledge Graph):
{context_info if context_info else "No context available"}

A commit is worth logging if it:
- Adds/removes/changes user-visible functionality
- Fixes a bug that affects users
- Changes APIs or interfaces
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
    file_changes: list,
    kg_context: dict
) -> str:
    """Build prompt to categorize a commit."""
    
    files_info = "\n".join([
        f"- {f.get('filename', 'unknown')} ({f.get('status', 'MODIFIED')})"
        for f in file_changes[:10]
    ])
    
    affected_domains = set()
    if kg_context:
        for ctx in kg_context.values():
            if ctx.get('feature_domain'):
                affected_domains.add(ctx['feature_domain'])
    
    return f"""Identify ALL distinct types of changes present in this commit.

A single commit can contain multiple kinds of changes at once — for example,
it may add a new feature, update an existing one, AND remove deprecated code.
Return a separate group for each distinct change type you detect.

COMMIT MESSAGE:
{commit_message}

FILES CHANGED:
{files_info if files_info else "No file information available"}

AFFECTED DOMAINS:
{', '.join(affected_domains) if affected_domains else "Unknown"}

Categories:
- Added: New features for the user
- Changed: Changes in existing functionality
- Removed: Removed features

Rules:
- Include a group for EVERY distinct change type present in the commit.
- Do NOT merge unrelated change types into a single group.
- A commit that adds new files AND deletes old files should produce BOTH an
  "Added" group AND a "Removed" group.
- Order groups by importance (most impactful type first).

Respond with this exact JSON (one or more groups):
{{
    "change_groups": [
        {{
            "category": "Added|Changed|Removed",
            "affected_areas": ["list", "of", "affected", "feature", "domains"],
            "reasoning": "Brief explanation of why this change type is present"
        }}
    ]
}}"""


# ============================================================================
# DESCRIPTION GENERATION PROMPT
# ============================================================================

def build_description_prompt(
    commit_message: str,
    category: str,
    file_changes: list,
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
    
    files_summary = ", ".join([
        f.get('filename', '').split('/')[-1] 
        for f in file_changes[:5]
    ])
    
    memory_block = f"\nGOOD DESCRIPTION EXAMPLES FROM THIS REPOSITORY:\n{memory_context}\n" if memory_context else ""

    return f"""Generate a clear, user-friendly changelog description for this commit.
{memory_block}
COMMIT MESSAGE:
{commit_message}

CATEGORY: {category}
AFFECTED AREAS: {', '.join(affected_areas) if affected_areas else 'General'}

FILES CHANGED: {files_summary if files_summary else 'Multiple files'}

CODE PURPOSE (from analysis):
{chr(10).join(purposes[:3]) if purposes else 'No additional context'}

Requirements:
1. Write for end-users, not developers
2. Explain WHAT changed, not implementation details
3. Use present tense verbs
4. Be concise (1-2 sentences max)
5. Mention affected feature if relevant
6. Don't include commit hashes or technical references

Example good descriptions:
- "Add dark mode toggle to user preferences"
- "Fix login failing when password contains special characters"
- "Improve search performance for large datasets"

Respond with this exact JSON:
{{
    "description": "The user-friendly changelog entry description",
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
{"- Group by category (Added, Changed, Fixed, etc.)" if format_style == "keepachangelog" else ""}
{"- Use conventional commit style" if format_style == "conventional" else ""}
{"- Use simple bullet list format" if format_style == "simple" else ""}

Respond with this exact JSON:
{{
    "formatted_section": "The formatted changelog section for this version",
    "full_changelog": "The complete updated changelog content"
}}"""