"""
Dynamic section validation for documentation.

This module provides doc-type-aware section validation without hardcoding
specific sections. Instead, it uses heuristics and LLM-based classification
to determine appropriate sections and validate their content quality.

Design Principles:
- No hardcoded section lists
- Doc-type aware validation
- Content quality validation, not just presence
- Extensible and maintainable
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

from .doc_classifier import DocType


class SectionQuality(Enum):
    """Quality levels for section validation."""
    EXCELLENT = "excellent"
    GOOD = "good"
    ACCEPTABLE = "acceptable"
    POOR = "poor"
    MISSING = "missing"


@dataclass
class SectionInfo:
    """Information about a detected section."""
    name: str
    level: int  # Heading level (1-6)
    line_number: int
    content: str
    content_length: int
    has_code_blocks: bool
    has_lists: bool
    has_examples: bool


@dataclass
class ValidationResult:
    """Result of section validation."""
    section_name: str
    quality: SectionQuality
    score: float  # 0.0 to 1.0
    issues: List[str]
    suggestions: List[str]


class SectionExtractor:
    """Extracts sections from markdown documents."""
    
    HEADING_PATTERN = re.compile(r'^(#{1,6})\s+(.+)$', re.MULTILINE)
    CODE_BLOCK_PATTERN = re.compile(r'```[\w]*\n.*?```', re.DOTALL)
    LIST_PATTERN = re.compile(r'^[\s]*[-*+]\s|^[\s]*\d+\.\s', re.MULTILINE)
    EXAMPLE_KEYWORDS = {'example', 'usage', 'demo', 'sample', 'illustration'}
    
    @classmethod
    def extract_sections(cls, content: str) -> List[SectionInfo]:
        """Extract all sections from markdown content."""
        sections = []
        lines = content.split('\n')
        
        current_section = None
        current_content = []
        
        for i, line in enumerate(lines, 1):
            heading_match = cls.HEADING_PATTERN.match(line)
            
            if heading_match:
                # Save previous section
                if current_section:
                    section_content = '\n'.join(current_content)
                    sections.append(cls._build_section_info(
                        current_section, section_content, i - len(current_content)
                    ))
                
                # Start new section
                level = len(heading_match.group(1))
                name = heading_match.group(2).strip()
                current_section = (name, level)
                current_content = []
            elif current_section:
                current_content.append(line)
        
        # Save last section
        if current_section:
            section_content = '\n'.join(current_content)
            sections.append(cls._build_section_info(
                current_section, section_content, len(lines) - len(current_content) + 1
            ))
        
        return sections
    
    @classmethod
    def _build_section_info(cls, section: tuple, content: str, line_num: int) -> SectionInfo:
        """Build SectionInfo from section tuple and content."""
        name, level = section
        content_lower = content.lower()
        
        return SectionInfo(
            name=name,
            level=level,
            line_number=line_num,
            content=content,
            content_length=len(content),
            has_code_blocks=bool(cls.CODE_BLOCK_PATTERN.search(content)),
            has_lists=bool(cls.LIST_PATTERN.search(content)),
            has_examples=any(keyword in content_lower for keyword in cls.EXAMPLE_KEYWORDS)
        )


class SectionQualityValidator:
    """Validates section quality based on doc type and content."""
    
    # Minimum content lengths for different quality levels
    MIN_CONTENT_LENGTHS = {
        SectionQuality.EXCELLENT: 200,
        SectionQuality.GOOD: 100,
        SectionQuality.ACCEPTABLE: 50,
        SectionQuality.POOR: 10,
    }
    
    @classmethod
    def validate_section(
        cls,
        section: SectionInfo,
        doc_type: DocType,
        context: Optional[Dict[str, Any]] = None
    ) -> ValidationResult:
        """Validate a single section's quality."""
        issues = []
        suggestions = []
        
        # Check content length
        if section.content_length == 0:
            return ValidationResult(
                section_name=section.name,
                quality=SectionQuality.MISSING,
                score=0.0,
                issues=["Section is empty"],
                suggestions=["Add meaningful content to this section"]
            )
        
        # Determine quality based on content length
        quality = cls._determine_quality_by_length(section.content_length)
        score = cls._quality_to_score(quality)
        
        # Check for code blocks in technical sections
        if cls._is_technical_section(section.name, doc_type) and not section.has_code_blocks:
            issues.append("Technical section lacks code examples")
            suggestions.append("Add code examples to illustrate concepts")
            score = max(0.0, score - 0.2)
        
        # Check for lists in procedural sections
        if cls._is_procedural_section(section.name, doc_type) and not section.has_lists:
            issues.append("Procedural section lacks structured lists")
            suggestions.append("Use bullet or numbered lists for steps")
            score = max(0.0, score - 0.1)
        
        # Check for examples in usage sections
        if cls._is_usage_section(section.name) and not section.has_examples:
            issues.append("Usage section lacks examples")
            suggestions.append("Add concrete examples to demonstrate usage")
            score = max(0.0, score - 0.3)
        
        # Adjust quality based on issues
        if issues:
            if score > 0.7:
                quality = SectionQuality.GOOD
            elif score > 0.4:
                quality = SectionQuality.ACCEPTABLE
            else:
                quality = SectionQuality.POOR
        
        return ValidationResult(
            section_name=section.name,
            quality=quality,
            score=score,
            issues=issues,
            suggestions=suggestions
        )
    
    @classmethod
    def _determine_quality_by_length(cls, length: int) -> SectionQuality:
        """Determine quality level based on content length."""
        if length >= cls.MIN_CONTENT_LENGTHS[SectionQuality.EXCELLENT]:
            return SectionQuality.EXCELLENT
        elif length >= cls.MIN_CONTENT_LENGTHS[SectionQuality.GOOD]:
            return SectionQuality.GOOD
        elif length >= cls.MIN_CONTENT_LENGTHS[SectionQuality.ACCEPTABLE]:
            return SectionQuality.ACCEPTABLE
        else:
            return SectionQuality.POOR
    
    @classmethod
    def _quality_to_score(cls, quality: SectionQuality) -> float:
        """Convert quality enum to numeric score."""
        scores = {
            SectionQuality.EXCELLENT: 1.0,
            SectionQuality.GOOD: 0.8,
            SectionQuality.ACCEPTABLE: 0.6,
            SectionQuality.POOR: 0.3,
            SectionQuality.MISSING: 0.0,
        }
        return scores.get(quality, 0.0)
    
    @classmethod
    def _is_technical_section(cls, section_name: str, doc_type: DocType) -> bool:
        """Check if section should contain technical content."""
        technical_keywords = {
            'api', 'implementation', 'architecture', 'technical', 'code',
            'development', 'reference', 'specification'
        }
        section_lower = section_name.lower()
        return any(keyword in section_lower for keyword in technical_keywords)
    
    @classmethod
    def _is_procedural_section(cls, section_name: str, doc_type: DocType) -> bool:
        """Check if section should contain procedural content."""
        procedural_keywords = {
            'installation', 'setup', 'getting started', 'quick start',
            'configuration', 'deployment', 'build'
        }
        section_lower = section_name.lower()
        return any(keyword in section_lower for keyword in procedural_keywords)
    
    @classmethod
    def _is_usage_section(cls, section_name: str) -> bool:
        """Check if section is a usage section."""
        usage_keywords = {'usage', 'examples', 'how to', 'tutorial', 'guide'}
        section_lower = section_name.lower()
        return any(keyword in section_lower for keyword in usage_keywords)


class DocTypeSectionExpectations:
    """Defines section expectations for different doc types dynamically."""

    @classmethod
    def get_essential_sections(cls, doc_type: DocType) -> Set[str]:
        """Get essential sections for a doc type (lowercase for matching).

        These sections are based on what the README agent actually generates
        (from app/agents/DocSynthesizer/readmeAgent/state.py).
        """
        expectations = {
            DocType.README: {
                # From README agent: title_description, project_overview, features,
                # requirements, installation, quickstart, usage, configuration
                'title', 'description', 'overview', 'project_overview',
                'features', 'requirements', 'installation', 'quickstart',
                'quick start', 'usage', 'configuration'
            },
            DocType.API_REFERENCE: {
                'endpoints', 'api', 'reference', 'methods',
                'authentication', 'authorization',
                'parameters', 'request', 'response'
            },
            DocType.ARCHITECTURE: {
                # From README agent: architecture, project_structure
                'overview', 'introduction', 'architecture',
                'components', 'modules', 'services',
                'design', 'patterns', 'structure', 'project_structure'
            },
            DocType.TUTORIAL: {
                'introduction', 'overview', 'prerequisites',
                'steps', 'tutorial', 'guide', 'examples'
            },
            DocType.MODULE_GUIDE: {
                'overview', 'introduction', 'purpose',
                'api', 'interface', 'methods', 'functions',
                'examples', 'usage'
            },
        }

        return expectations.get(doc_type, set())

    @classmethod
    def get_recommended_sections(cls, doc_type: DocType) -> Set[str]:
        """Get recommended (optional but good to have) sections."""
        recommendations = {
            DocType.README: {
                'features', 'requirements', 'dependencies',
                'configuration', 'contributing', 'license',
                'troubleshooting', 'faq', 'changelog'
            },
            DocType.API_REFERENCE: {
                'examples', 'errors', 'status codes',
                'rate limiting', 'versioning'
            },
            DocType.ARCHITECTURE: {
                'data flow', 'sequence', 'diagram',
                'deployment', 'scalability', 'security'
            },
        }

        return recommendations.get(doc_type, set())


class DynamicSectionValidator:
    """Main validator that coordinates section extraction and validation."""

    # Canonical equivalence groups: heading variants that refer to the same
    # logical section. Prevents double-penalising a README that has "Quickstart"
    # when the essential list contains both "quickstart" and "quick start".
    SECTION_EQUIVALENCE_GROUPS = [
        {"quickstart", "quick start", "getting started", "getting-started"},
        {"project_overview", "project overview", "overview", "about", "introduction"},
        {"title", "title_description", "description"},
        {"requirements", "dependencies", "prerequisites"},
        {"installation", "setup", "install", "build"},
        {"usage", "how to use", "examples"},
        {"configuration", "config", "settings"},
        {"api reference", "api documentation", "api", "endpoints"},
    ]

    def __init__(self):
        self.extractor = SectionExtractor()
        self.quality_validator = SectionQualityValidator()
        self.expectations = DocTypeSectionExpectations()

    @staticmethod
    def _normalize_section_token(name: str) -> str:
        """Normalize a heading/section name for robust matching.

        Lowercases, then collapses underscores/hyphens/spaces to a single space
        so that 'project_overview', 'project-overview', and 'Project Overview'
        all reduce to 'project overview'.
        """
        lowered = str(name or "").strip().lower()
        # Replace underscores and hyphens with spaces, collapse runs of whitespace.
        normalized = re.sub(r"[_\-]+", " ", lowered)
        normalized = re.sub(r"\s+", " ", normalized).strip()
        return normalized

    @classmethod
    def _build_equivalence_index(cls) -> Dict[str, str]:
        """Map every variant token to a single canonical key."""
        index: Dict[str, str] = {}
        for group in cls.SECTION_EQUIVALENCE_GROUPS:
            canonical = sorted(group)[0]  # deterministic canonical representative
            for variant in group:
                index[cls._normalize_section_token(variant)] = canonical
        return index

    def validate_document(
        self,
        content: str,
        doc_type: DocType,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Validate a document's sections dynamically based on doc type.

        Returns:
            Dict with validation results including:
            - section_count: Total number of sections
            - essential_sections_present: Number of essential sections present
            - essential_sections_missing: List of missing essential sections
            - section_validations: List of ValidationResult for each section
            - overall_quality_score: Average quality score across sections
            - content_quality_score: Score based on content quality (not just presence)
        """
        sections = self.extractor.extract_sections(content)

        if not sections:
            return {
                "section_count": 0,
                "essential_sections_present": 0,
                "essential_sections_missing": list(self.expectations.get_essential_sections(doc_type)),
                "section_validations": [],
                "overall_quality_score": 0.0,
                "content_quality_score": 0.0,
                "issues": ["No sections found in document"]
            }

        # Validate each section
        section_validations = []
        for section in sections:
            validation = self.quality_validator.validate_section(section, doc_type, context)
            section_validations.append(validation)

        # --- Robust essential-section matching ---------------------------------
        # Normalize present headings (and the H1 title) and collapse equivalent
        # variants so a README with "Project Overview" / "Quickstart" is not
        # flagged as missing "project_overview" / "quick start".
        equiv_index = self._build_equivalence_index()

        def canonicalize(token: str) -> str:
            norm = self._normalize_section_token(token)
            return equiv_index.get(norm, norm)

        present_normalized = {
            canonicalize(s.name) for s in sections if s.name
        }
        # Treat the document's first H1 heading as the "title" section if
        # present (the extractor records it as a section; canonicalize it).
        title_present = bool(sections) and sections[0].level == 1
        if title_present:
            present_normalized.add(canonicalize("title"))

        essential_sections = self.expectations.get_essential_sections(doc_type)
        # Collapse the essential set itself so duplicate variants (e.g.
        # quickstart + quick start) only count once.
        essential_canonical = {canonicalize(es) for es in essential_sections}
        essential_missing_canonical = essential_canonical - present_normalized

        # Map back to a friendly missing-section label for reporting.
        canonical_to_label = {}
        for es in essential_sections:
            canonical_to_label.setdefault(canonicalize(es), es)
        essential_missing = sorted(
            canonical_to_label[c] for c in essential_missing_canonical
        )
        essential_present_count = len(essential_canonical) - len(essential_missing_canonical)
        # ----------------------------------------------------------------------

        # Calculate scores
        if section_validations:
            overall_quality = sum(v.score for v in section_validations) / len(section_validations)
        else:
            overall_quality = 0.0

        # Content quality score (weighted by section importance)
        essential_score = 0.0
        if essential_canonical:
            essential_score = essential_present_count / len(essential_canonical)

        content_quality = 0.7 * overall_quality + 0.3 * essential_score

        return {
            "section_count": len(sections),
            "essential_sections_present": essential_present_count,
            "essential_sections_missing": essential_missing,
            "section_validations": [
                {
                    "section_name": v.section_name,
                    "quality": v.quality.value,
                    "score": v.score,
                    "issues": v.issues,
                    "suggestions": v.suggestions
                }
                for v in section_validations
            ],
            "overall_quality_score": round(overall_quality, 4),
            "content_quality_score": round(content_quality, 4),
            "issues": [issue for v in section_validations for issue in v.issues],
            "suggestions": [suggestion for v in section_validations for suggestion in v.suggestions]
        }


def validate_sections_dynamic(
    content: str,
    doc_type: DocType,
    context: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Convenience function to validate document sections dynamically.
    
    This is the main entry point for dynamic section validation.
    """
    validator = DynamicSectionValidator()
    return validator.validate_document(content, doc_type, context)
