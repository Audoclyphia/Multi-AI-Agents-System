"""
Dynamic example syntax validation for documentation.

This module provides language-aware syntax validation for code examples
in documentation without hardcoding specific languages or patterns.

Design Principles:
- No hardcoded language lists
- Dynamic language detection
- Extensible validation strategies
- Graceful degradation on validation failures
"""
from __future__ import annotations

import ast
import json
import re
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


class Language(Enum):
    """Programming languages with validation support."""
    PYTHON = "python"
    JAVASCRIPT = "javascript"
    TYPESCRIPT = "typescript"
    JAVA = "java"
    C = "c"
    CPP = "cpp"
    CSHARP = "csharp"
    GO = "go"
    RUST = "rust"
    SHELL = "shell"
    BASH = "bash"
    JSON = "json"
    YAML = "yaml"
    XML = "xml"
    HTML = "html"
    MARKDOWN = "markdown"
    UNKNOWN = "unknown"


class SyntaxQuality(Enum):
    """Quality levels for syntax validation."""
    VALID = "valid"
    INVALID = "invalid"
    WARNING = "warning"
    UNKNOWN = "unknown"


@dataclass
class CodeExample:
    """Information about a detected code example."""
    language: Language
    code: str
    line_number: int
    block_type: str  # "fenced", "indented", "inline"
    context: str  # Surrounding text for context


@dataclass
class ValidationResult:
    """Result of syntax validation."""
    language: Language
    quality: SyntaxQuality
    score: float  # 0.0 to 1.0
    errors: List[str]
    warnings: List[str]
    suggestions: List[str]


class LanguageDetector:
    """Detects programming language from code patterns."""
    
    # Language-specific patterns (heuristic-based, not exhaustive)
    PATTERNS = {
        Language.PYTHON: [
            r'^def\s+\w+\s*\(',  # Function definition
            r'^class\s+\w+.*:',  # Class definition
            r'^import\s+\w+',  # Import statement
            r'^from\s+\w+\s+import',  # From import
            r'^if\s+__name__\s*==\s*[\'"]__main__[\'"]',  # Main guard
            r'#\s*',  # Comments
            r'print\s*\(',  # Print function
        ],
        Language.JAVASCRIPT: [
            r'function\s+\w+\s*\(',  # Function declaration
            r'const\s+\w+\s*=',  # Const declaration
            r'let\s+\w+\s*=',  # Let declaration
            r'var\s+\w+\s*=',  # Var declaration
            r'console\.log\s*\(',  # Console log
            r'//\s*',  # Single-line comments
            r'/\*\*',  # JSDoc comments
            r'require\s*\(',  # CommonJS require
            r'import\s+.*from',  # ES6 import
        ],
        Language.TYPESCRIPT: [
            r'interface\s+\w+',  # Interface
            r'type\s+\w+\s*=',  # Type alias
            r':\s*\w+\[\]',  # Array type
            r':\s*string\b',  # String type
            r':\s*number\b',  # Number type
            r':\s*boolean\b',  # Boolean type
        ],
        Language.JAVA: [
            r'public\s+class\s+\w+',  # Public class
            r'public\s+static\s+void\s+main',  # Main method
            r'System\.out\.println',  # Print statement
            r'import\s+java\.',  # Java import
            r'package\s+\w+',  # Package declaration
        ],
        Language.C: [
            r'#include\s*<',  # Include directive
            r'int\s+main\s*\(',  # Main function
            r'printf\s*\(',  # Printf
            r'scanf\s*\(',  # Scanf
            r'void\s+\w+\s*\(',  # Void function
        ],
        Language.CPP: [
            r'#include\s*<',  # Include directive
            r'std::',  # STD namespace
            r'cout\s*<<',  # Cout
            r'cin\s*>>',  # Cin
            r'class\s+\w+',  # Class
            r'namespace\s+\w+',  # Namespace
        ],
        Language.CSHARP: [
            r'using\s+\w+;',  # Using directive
            r'namespace\s+\w+',  # Namespace
            r'public\s+class\s+\w+',  # Public class
            r'Console\.WriteLine',  # Console output
            r'List<\w+>',  # Generic list
        ],
        Language.GO: [
            r'package\s+\w+',  # Package
            r'func\s+\w+\s*\(',  # Function
            r'import\s*\(',  # Import
            r'fmt\.Print',  # Fmt print
            r'var\s+\w+',  # Var declaration
            r':=\s*',  # Short variable declaration
        ],
        Language.RUST: [
            r'fn\s+\w+\s*\(',  # Function
            r'let\s+mut\s+\w+',  # Mutable variable
            r'impl\s+\w+',  # Impl block
            r'use\s+\w+::',  # Use statement
            r'println!\s*\(',  # Print macro
        ],
        Language.SHELL: [
            r'^#!/bin/(bash|sh)',  # Shebang
            r'^\w+\s*\(\)',  # Function
            r'if\s+\[',  # If test
            r'for\s+\w+\s+in',  # For loop
            r'echo\s+',  # Echo
            r'\$\{?\w+\}?',  # Variable expansion
        ],
        Language.JSON: [
            r'^\s*\{',  # Object start
            r'^\s*\[',  # Array start
            r'"\w+"\s*:',  # Key-value pair
        ],
        Language.YAML: [
            r'^\w+\s*:',  # Key-value
            r'^\s+-\s+',  # List item
            r'^\s*\|\s*$',  # Literal block
        ],
        Language.XML: [
            r'<\w+[^>]*>',  # Opening tag
            r'</\w+>',  # Closing tag
            r'<\w+[^/]*/>',  # Self-closing tag
        ],
        Language.HTML: [
            r'<\w+[^>]*>',  # Opening tag
            r'</\w+>',  # Closing tag
            r'<!DOCTYPE',  # Doctype
            r'<html',  # HTML tag
        ],
    }
    
    @classmethod
    def detect_language(cls, code: str, hint: Optional[str] = None) -> Language:
        """Detect language from code patterns with optional hint."""
        code_lower = code.lower()
        
        # Use hint if provided and valid
        if hint:
            hint_lower = hint.lower().strip()
            try:
                return Language(hint_lower)
            except ValueError:
                pass  # Invalid hint, continue with detection
        
        # Score each language based on pattern matches
        scores: Dict[Language, int] = {lang: 0 for lang in Language}
        
        for language, patterns in cls.PATTERNS.items():
            for pattern in patterns:
                if re.search(pattern, code, re.MULTILINE):
                    scores[language] += 1
        
        # Find language with highest score
        max_score = max(scores.values())
        if max_score == 0:
            return Language.UNKNOWN
        
        # Get all languages with max score
        candidates = [lang for lang, score in scores.items() if score == max_score]
        
        # If multiple candidates, prefer more common languages
        priority_order = [
            Language.PYTHON, Language.JAVASCRIPT, Language.TYPESCRIPT,
            Language.JAVA, Language.GO, Language.RUST, Language.SHELL
        ]
        
        for lang in priority_order:
            if lang in candidates:
                return lang
        
        return candidates[0] if candidates else Language.UNKNOWN


class SyntaxValidator:
    """Validates syntax for different programming languages."""
    
    @classmethod
    def validate(cls, example: CodeExample) -> ValidationResult:
        """Validate a code example's syntax."""
        language = example.language
        
        if language == Language.UNKNOWN:
            return ValidationResult(
                language=language,
                quality=SyntaxQuality.UNKNOWN,
                score=0.5,
                errors=[],
                warnings=["Language could not be detected"],
                suggestions=["Consider adding a language hint to the code block"]
            )
        
        # Dispatch to language-specific validator
        validator_method = f"_validate_{language.value}"
        if hasattr(cls, validator_method):
            return getattr(cls, validator_method)(example)
        else:
            # No specific validator, return neutral result
            return ValidationResult(
                language=language,
                quality=SyntaxQuality.UNKNOWN,
                score=0.5,
                errors=[],
                warnings=[f"No syntax validator available for {language.value}"],
                suggestions=[]
            )
    
    @classmethod
    def _validate_python(cls, example: CodeExample) -> ValidationResult:
        """Validate Python syntax using AST parsing."""
        errors = []
        warnings = []
        suggestions = []
        
        try:
            ast.parse(example.code)
            quality = SyntaxQuality.VALID
            score = 1.0
        except SyntaxError as exc:
            quality = SyntaxQuality.INVALID
            score = 0.0
            errors.append(f"Syntax error at line {exc.lineno}: {exc.msg}")
            suggestions.append("Fix the syntax error in the code example")
        except Exception as exc:
            quality = SyntaxQuality.WARNING
            score = 0.5
            warnings.append(f"Unexpected error during validation: {exc}")
        
        return ValidationResult(
            language=example.language,
            quality=quality,
            score=score,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    @classmethod
    def _validate_javascript(cls, example: CodeExample) -> ValidationResult:
        """Validate JavaScript syntax (basic validation)."""
        errors = []
        warnings = []
        suggestions = []
        
        # Basic syntax checks (not a full parser)
        code = example.code
        
        # Check for balanced braces
        open_braces = code.count('{')
        close_braces = code.count('}')
        if open_braces != close_braces:
            errors.append(f"Unbalanced braces: {open_braces} open, {close_braces} close")
        
        # Check for balanced parentheses
        open_parens = code.count('(')
        close_parens = code.count(')')
        if open_parens != close_parens:
            errors.append(f"Unbalanced parentheses: {open_parens} open, {close_parens} close")
        
        # Check for balanced brackets
        open_brackets = code.count('[')
        close_brackets = code.count(']')
        if open_brackets != close_brackets:
            errors.append(f"Unbalanced brackets: {open_brackets} open, {close_brackets} close")
        
        # Check for common syntax errors
        if re.search(r'function\s+\w+\s*\([^)]*\)(?!{)', code):
            warnings.append("Function declaration without body")
        
        if errors:
            quality = SyntaxQuality.INVALID
            score = 0.0
        elif warnings:
            quality = SyntaxQuality.WARNING
            score = 0.7
        else:
            quality = SyntaxQuality.VALID
            score = 1.0
        
        return ValidationResult(
            language=example.language,
            quality=quality,
            score=score,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    @classmethod
    def _validate_json(cls, example: CodeExample) -> ValidationResult:
        """Validate JSON syntax."""
        errors = []
        warnings = []
        suggestions = []
        
        try:
            json.loads(example.code)
            quality = SyntaxQuality.VALID
            score = 1.0
        except json.JSONDecodeError as exc:
            quality = SyntaxQuality.INVALID
            score = 0.0
            errors.append(f"JSON error at line {exc.lineno}, column {exc.colno}: {exc.msg}")
            suggestions.append("Fix the JSON syntax error")
        
        return ValidationResult(
            language=example.language,
            quality=quality,
            score=score,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    # TypeScript uses same validation as JavaScript (basic)
    _validate_typescript = _validate_javascript
    
    # Shell uses basic validation
    @classmethod
    def _validate_shell(cls, example: CodeExample) -> ValidationResult:
        """Validate shell script syntax (basic validation)."""
        errors = []
        warnings = []
        suggestions = []
        
        code = example.code
        
        # Check for common issues
        if re.search(r'\$\{?\w+\}?\s*=\s*\w+', code):
            warnings.append("Variable assignment might need to be without $")
        
        if re.search(r'if\s+\[.*\](?!;)', code):
            warnings.append("If statement might need semicolon or then keyword")
        
        if errors:
            quality = SyntaxQuality.INVALID
            score = 0.0
        elif warnings:
            quality = SyntaxQuality.WARNING
            score = 0.7
        else:
            quality = SyntaxQuality.VALID
            score = 1.0
        
        return ValidationResult(
            language=example.language,
            quality=quality,
            score=score,
            errors=errors,
            warnings=warnings,
            suggestions=suggestions
        )
    
    # Bash uses same validation as shell
    _validate_bash = _validate_shell
    
    # For other languages, return unknown quality
    @classmethod
    def _validate_unknown(cls, example: CodeExample) -> ValidationResult:
        """Return unknown validation for unsupported languages."""
        return ValidationResult(
            language=example.language,
            quality=SyntaxQuality.UNKNOWN,
            score=0.5,
            errors=[],
            warnings=[f"No syntax validator available for detected language"],
            suggestions=[]
        )


class ExampleExtractor:
    """Extracts code examples from markdown documents."""
    
    FENCED_CODE_PATTERN = re.compile(r'```(\w*)\n(.*?)```', re.DOTALL)
    INDENTED_CODE_PATTERN = re.compile(r'^( {4}|\t).*$', re.MULTILINE)
    INLINE_CODE_PATTERN = re.compile(r'`([^`]+)`')
    
    @classmethod
    def extract_examples(cls, content: str) -> List[CodeExample]:
        """Extract all code examples from markdown content."""
        examples = []
        lines = content.split('\n')
        
        # Extract fenced code blocks
        for match in cls.FENCED_CODE_PATTERN.finditer(content):
            lang_hint = match.group(1).strip() if match.group(1) else None
            code = match.group(2)
            line_number = content[:match.start()].count('\n') + 1
            
            language = LanguageDetector.detect_language(code, lang_hint)
            
            examples.append(CodeExample(
                language=language,
                code=code,
                line_number=line_number,
                block_type="fenced",
                context=cls._get_context(content, match.start(), match.end())
            ))
        
        return examples
    
    @classmethod
    def _get_context(cls, content: str, start: int, end: int) -> str:
        """Get surrounding context for a code block."""
        context_start = max(0, start - 100)
        context_end = min(len(content), end + 100)
        return content[context_start:context_end]


class DynamicExampleValidator:
    """Main validator that coordinates example extraction and validation."""
    
    def __init__(self):
        self.extractor = ExampleExtractor()
        self.language_detector = LanguageDetector()
        self.syntax_validator = SyntaxValidator()
    
    def validate_document(
        self,
        content: str,
        context: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        Validate code examples in a document dynamically.
        
        Returns:
            Dict with validation results including:
            - example_count: Total number of code examples
            - valid_count: Number of valid examples
            - invalid_count: Number of invalid examples
            - unknown_count: Number of examples with unknown language
            - example_validations: List of ValidationResult for each example
            - overall_syntax_score: Average syntax score across examples
            - by_language: Breakdown by language
        """
        examples = self.extractor.extract_examples(content)
        
        if not examples:
            return {
                "example_count": 0,
                "valid_count": 0,
                "invalid_count": 0,
                "unknown_count": 0,
                "example_validations": [],
                "overall_syntax_score": 1.0,  # No examples = perfect score
                "by_language": {},
                "issues": [],
                "suggestions": []
            }
        
        # Validate each example
        validations = []
        for example in examples:
            validation = self.syntax_validator.validate(example)
            validations.append({
                "language": validation.language.value,
                "quality": validation.quality.value,
                "score": validation.score,
                "errors": validation.errors,
                "warnings": validation.warnings,
                "suggestions": validation.suggestions,
                "line_number": example.line_number,
                "block_type": example.block_type
            })
        
        # Calculate statistics
        valid_count = sum(1 for v in validations if v["quality"] == "valid")
        invalid_count = sum(1 for v in validations if v["quality"] == "invalid")
        unknown_count = sum(1 for v in validations if v["quality"] == "unknown")
        
        # Calculate overall score
        if validations:
            overall_score = sum(v["score"] for v in validations) / len(validations)
        else:
            overall_score = 1.0
        
        # Group by language
        by_language: Dict[str, Dict[str, Any]] = {}
        for validation in validations:
            lang = validation["language"]
            if lang not in by_language:
                by_language[lang] = {
                    "count": 0,
                    "valid": 0,
                    "invalid": 0,
                    "unknown": 0,
                    "avg_score": 0.0
                }
            by_language[lang]["count"] += 1
            by_language[lang][f"validation_{validation['quality']}"] = \
                by_language[lang].get(f"validation_{validation['quality']}", 0) + 1
            by_language[lang]["avg_score"] = (
                by_language[lang]["avg_score"] * (by_language[lang]["count"] - 1) + validation["score"]
            ) / by_language[lang]["count"]
        
        # Collect all issues and suggestions
        all_issues = [issue for v in validations for issue in v["errors"]]
        all_suggestions = [suggestion for v in validations for suggestion in v["suggestions"]]
        
        return {
            "example_count": len(examples),
            "valid_count": valid_count,
            "invalid_count": invalid_count,
            "unknown_count": unknown_count,
            "example_validations": validations,
            "overall_syntax_score": round(overall_score, 4),
            "by_language": by_language,
            "issues": all_issues,
            "suggestions": all_suggestions
        }


def validate_examples_dynamic(
    content: str,
    context: Optional[Dict[str, Any]] = None
) -> Dict[str, Any]:
    """
    Convenience function to validate code examples dynamically.
    
    This is the main entry point for dynamic example validation.
    """
    validator = DynamicExampleValidator()
    return validator.validate_document(content, context)
