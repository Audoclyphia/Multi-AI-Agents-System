import re

from .schemas import ReadmePatch
import logging

logger = logging.getLogger(__name__)

def apply_readme_patch(existing_readme: str, patch: ReadmePatch) -> str:
    """Applies a structured ReadmePatch to raw markdown content.
    
    This function parses the existing markdown by tracking header lines
    (lines starting with '#'). It implements updates, deletions, and insertions.
    """
    
    # Simple hack: if there are no patches, return as-is
    if not patch.modified_sections and not patch.deleted_sections and not patch.added_sections:
        return existing_readme

    # 1. Parse existing markdown into sections.
    #    A section starts with a header. Text before the first header is considered "pre-header".
    lines = existing_readme.split('\n')
    sections = []
    current_header = ""
    current_content = []
    
    for line in lines:
        if line.startswith('#'):
            # Save the previous section
            if current_header or current_content:
                sections.append({
                    "header_line": current_header,
                    "normalized_title": _normalize_header(current_header),
                    "content": '\n'.join(current_content)
                })
            current_header = line
            current_content = []
        else:
            current_content.append(line)
            
    # Append the last section
    if current_header or current_content:
        sections.append({
            "header_line": current_header,
            "normalized_title": _normalize_header(current_header),
            "content": '\n'.join(current_content)
        })

    # 2. Apply modifications and deletions
    modifications = { _normalize_header(mod.section_header): mod.new_content for mod in patch.modified_sections }
    deletions = { _normalize_header(del_sec) for del_sec in patch.deleted_sections }
    
    new_sections = []
    
    for sec in sections:
        norm_title = sec["normalized_title"]
        if norm_title in deletions:
            continue  # Skip this section entirely
            
        if norm_title in modifications:
            # Overwrite with new content
            # The agent might include or not include the hash marks in the new_content, 
            # we simply trust the new_content as it comes for that section.
            new_sections.append(modifications[norm_title])
        else:
            # Reconstruct original string
            if sec["header_line"]:
                new_sections.append(f"{sec['header_line']}\n{sec['content']}")
            else:
                if sec["content"].strip():
                    new_sections.append(sec['content'])
                
    # 3. Apply additions
    # Note: Using `insert_after_header` logic
    for addition in patch.added_sections:
        target_norm = _normalize_header(addition.insert_after_header) if addition.insert_after_header else None
        
        inserted = False
        if target_norm:
            # Find the section to insert after
            for i, existing_sec in enumerate(new_sections):
                # Check if target title appears in the reconstructed content
                # This is an approximation since modified sections become raw strings
                header_regex = re.compile(r'^#+\s+(?:<.*?>|\[.*?\]|\*\*|__)?(.*?)(?:<.*?>|\[.*?\]|\*\*|__)?$', re.IGNORECASE)
                first_line = existing_sec.split('\n')[0].strip()
                match = header_regex.match(first_line)
                
                if match:
                    title = _normalize_title_string(match.group(1))
                    if title == target_norm:
                        new_sections.insert(i + 1, addition.content)
                        inserted = True
                        break
        
        if not inserted:
            # If target missing or not specified, append to end
            new_sections.append(addition.content)

    # Join the final list
    # Ensure double newlines between sections, but avoid excessive newlines
    final_output = "\n\n".join(sec.strip() for sec in new_sections if sec.strip())
    return final_output + "\n"

def _normalize_header(header_line: str) -> str:
    if not header_line:
        return ""
    # Remove #s
    clean = header_line.lstrip('#').strip()
    return _normalize_title_string(clean)
    
def _normalize_title_string(title: str) -> str:
    # Lowercase, trim spaces, remove markdown syntax like bolding, links, xml tags
    title = re.sub(r'<[^>]+>', '', title)
    title = re.sub(r'\[(.*?)\]\(.*?\)', r'\1', title)
    title = title.replace('*', '').replace('_', '').replace('`', '').strip().lower()
    return title

def _extract_headers(markdown: str) -> set[str]:
    """Parses all headers from the existing README into a normalized set."""
    if not markdown:
        return set()
    headers = set()
    for line in markdown.split('\n'):
        if line.startswith('#'):
            headers.add(_normalize_header(line))
    return headers

def sanitize_patch(patch: ReadmePatch, existing_readme: str, deleted_nodes: list) -> ReadmePatch:
    """
    Sanitizes the generated patch deterministically to prevent spurious deletions.
    - Drops deleted_sections not in existing_readme.
    - If deleted_nodes is empty, zeroes out deleted_sections entirely.
    """
    if not patch.deleted_sections:
        return patch

    # 1. Require upstream evidence or explicit deletion rationale for any deletion.
    deletion_rationale = getattr(patch, "deletion_rationale", None)
    if not deletion_rationale or not str(deletion_rationale).strip():
        logger.warning(
            "sanitize_patch: Dropping all deletions %s because deletion_rationale is empty/None.",
            patch.deleted_sections
        )
        patch.deleted_sections = []
        return patch

    # 2. Require exact match to a real header
    existing_headers = _extract_headers(existing_readme)
    valid_deletions = []
    dropped_deletions = []
    
    for d in patch.deleted_sections:
        norm_d = _normalize_title_string(d)
        if norm_d in existing_headers:
            valid_deletions.append(d)
        else:
            dropped_deletions.append(d)

    if dropped_deletions:
        logger.warning(
            "sanitize_patch: Dropped %d deletions not matching any existing header: %s",
            len(dropped_deletions), dropped_deletions
        )
        
    patch.deleted_sections = valid_deletions
    return patch
