from typing import List, Optional
from pydantic import BaseModel, Field

class ModifiedSection(BaseModel):
    section_header: str = Field(description="The exact title of the section being modified (without '#' hashes).")
    new_content: str = Field(description="The entirely new markdown content for this section, replacing the old content block.")

class AddedSection(BaseModel):
    insert_after_header: Optional[str] = Field(description="The exact title of the section to insert this new section after (without '#' hashes). If None or empty, append to the end.")
    content: str = Field(description="The full markdown content for the new section, including its heading (# or ##).")

class ReadmePatch(BaseModel):
    """Structured output for incremental updates to a README."""
    modified_sections: List[ModifiedSection] = Field(default_factory=list, description="Sections to replace.")
    added_sections: List[AddedSection] = Field(default_factory=list, description="New sections to add.")
    deleted_sections: List[str] = Field(
        default_factory=list,
        description=(
            "Exact display titles of sections to remove completely "
            "(as they appear in the document's ## headers, WITHOUT '#' characters). "
            "IMPORTANT: Deletions are VERY RARE. Do NOT use this to reconcile canonical keys. "
            "Only include a section here if its entire subject has been explicitly removed from the codebase, "
            "and you can justify it with a specific line in the <changes> block. "
            "Use the human-readable heading text (e.g. 'Features', 'Project Overview'), "
            "NOT internal section keys."
        )
    )
