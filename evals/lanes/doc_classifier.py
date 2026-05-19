"""
Classifies a documentation artifact into one of the supported doc types.
This determines which rubric is applied during evaluation.
Uses exact filename matching first, fast regex heuristics second, 
and zero-shot LLM classification as a fallback.
"""
from __future__ import annotations
import re
from pathlib import Path
from enum import Enum
from typing import Any
from langchain_core.messages import HumanMessage

class DocType(Enum):
    README = "readme"
    API_REFERENCE = "api_reference"
    ARCHITECTURE = "architecture"
    MODULE_GUIDE = "module_guide"
    CHANGELOG = "changelog"
    TUTORIAL = "tutorial"
    UNKNOWN = "unknown"

async def classify_doc(path: Path, content: str, llm: Any = None) -> DocType:
    """
    Classify a documentation file based on filename + content signals, 
    with LLM fallback for edge cases.
    """
    name = path.name.lower()
    stem = path.stem.lower()
    
    # Filename-first classification
    if name in ("readme.md", "readme.rst", "readme.txt", "readme"):
        return DocType.README
    if name in ("changelog.md", "changelog.rst", "history.md", "changes.md"):
        return DocType.CHANGELOG
    
    # Fast regex heuristics (first 1000 chars)
    head = content[:1000].lower()
    if any(kw in stem for kw in ("api", "endpoint", "swagger", "openapi")):
        return DocType.API_REFERENCE
    if re.search(r'(get|post|put|delete|patch)\s+/\w+', head):
        return DocType.API_REFERENCE
        
    if any(kw in stem for kw in ("architecture", "arch", "design", "system")):
        return DocType.ARCHITECTURE
    if re.search(r'##\s+(architecture|system design)', head):
        return DocType.ARCHITECTURE
        
    if any(kw in stem for kw in ("tutorial", "getting-started", "quickstart")):
        return DocType.TUTORIAL
        
    # If llm is provided and type is ambiguous, use LLM fallback
    if llm is not None:
        prompt = f"""Classify the following documentation snippet into EXACTLY ONE of these categories:
- readme (General project landing page)
- api_reference (API endpoints, schemas, parameters)
- architecture (System design, services, architecture diagrams)
- module_guide (Deep dive into a specific code module)
- changelog (Version history, release notes)
- tutorial (Step-by-step how-to guide)
- unknown (None of the above)

DOCUMENT SNIPPET:
{content[:2000]}

Respond ONLY with the category name from the list above, nothing else."""
        try:
            response = await llm.ainvoke([HumanMessage(content=prompt)])
            res_text = getattr(response, "content", "").strip().lower()
            for doc_type in DocType:
                if doc_type.value == res_text:
                    return doc_type
        except Exception:
            pass # Fallback to unknown if LLM fails

    return DocType.UNKNOWN
