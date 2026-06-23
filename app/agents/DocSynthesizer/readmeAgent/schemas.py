import json
from typing import Any, List, Optional
from pydantic import BaseModel, Field, model_validator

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
    deletion_rationale: Optional[str] = Field(
        default=None,
        description=(
            "If any section is being deleted, you MUST provide a detailed explanation of why "
            "it is no longer needed (e.g. referencing deleted code files, modules, or features). "
            "If no sections are being deleted, this should be empty or None."
        )
    )

    @model_validator(mode='before')
    @classmethod
    def parse_stringified_lists(cls, data: Any) -> Any:
        if isinstance(data, dict):
            for field in ('modified_sections', 'added_sections', 'deleted_sections'):
                val = data.get(field)
                if isinstance(val, str):
                    try:
                        parsed = json.loads(val)
                        if isinstance(parsed, list):
                            data[field] = parsed
                    except Exception:
                        pass
        return data
