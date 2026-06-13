"""Tier 1: deterministic checks — entity existence + structural rules + security + link syntax.

This module provides two LangGraph nodes that run deterministic validations:
- entity_check_node: checks entity hallucination against the KG.
- structural_rules_node: applies doc‑type‑specific structural rules, security scanning,
  and link syntax validation (optional, controlled by feature toggles).

Both nodes return a TierResult that the routing function can consume.
"""

import logging
import re
from typing import Any, Dict, List, Set, Tuple
from urllib.parse import urlparse

from langchain_core.runnables.config import RunnableConfig

from .state import QAVerifierState, TierResult
from .tools import extract_entity_tokens, check_entity_existence
from .verifier_config import (
    TIER1_ENTITY_HALLUCINATION_THRESHOLD,
    TIER1_STRUCTURAL_RULES_ENABLED,
    TIER1_SECURITY_CHECKS_ENABLED,
    TIER1_LINK_VALIDATION_ENABLED,
)

logger = logging.getLogger(__name__)


# --------------------------------------------------------------------------
# Helper functions for structural rules (plain functions, no lambdas)
# --------------------------------------------------------------------------

def _has_valid_heading_levels(text: str, min_level: int = 1, max_level: int = 3) -> bool:
    """Check for ATX headings with a space after the hashes."""
    return bool(re.search(rf'(?m)^\s*#{{{min_level},{max_level}}}\s+\S+', text))


def _is_readable_content(text: str, min_words: int = 20) -> bool:
    """Heuristic: at least `min_words` words and not mostly gibberish.
    
    Excludes common markdown syntax and code markers from the alphabetic check
    to avoid false negatives on valid technical documentation.
    """
    if not text:
        return False
    words = text.split()
    if len(words) < min_words:
        return False
    # Filter out markdown syntax, code markers, and punctuation-only tokens
    non_alpha_prefixes = ('#', '`', '*', '-', '_', '+', '>', '|')
    meaningful_words = [
        w for w in words 
        if w and not w.startswith(non_alpha_prefixes) and w.strip('.,!?;:')
    ]
    if len(meaningful_words) < min_words:
        return False
    # At least 60% of meaningful words start with an alphabetic character (relaxed from 80%)
    alpha_words = sum(1 for w in meaningful_words if w and w[0].isalpha())
    return alpha_words / len(meaningful_words) > 0.6


def _has_required_sections(text: str, required: List[str]) -> List[str]:
    """Return list of required section headings that are missing.
    
    If required is empty, checks that the document has at least one H2 section.
    This allows flexibility for different doc types while ensuring structure.
    """
    missing = []
    lower_text = text.lower()
    
    # If no specific sections required, just check for at least one H2 section
    if not required:
        if not re.search(r'(?m)^##\s+\S+', lower_text):
            missing.append("any H2 section")
        return missing
    
    for section in required:
        # Match a line that starts with #, then spaces, then the section name
        if not re.search(rf'(?m)^#+\s+{re.escape(section.lower())}\s*$', lower_text):
            missing.append(section)
    return missing


def _is_valid_uml(text: str) -> bool:
    """Check for PlantUML, Mermaid, or arrow‑based diagram syntax."""
    if not text or len(text.strip()) < 20:
        return False
    # PlantUML
    if re.search(r'(?m)^\s*@startuml', text):
        return True
    # Mermaid diagram type
    if re.search(r'(?m)^\s*(flowchart|sequenceDiagram|classDiagram|stateDiagram|erDiagram|gitGraph|gantt)\b', text, re.IGNORECASE):
        return True
    # Structural arrows with some substance
    if re.search(r'-->|<-|<\||\|\|>|\.\.>', text):
        return len(text) > 100
    return False


def _is_valid_openapi(text: str) -> bool:
    """Lightweight OpenAPI validation (no full schema check)."""
    lower = text.lower()
    has_version = re.search(r'^(openapi|swagger)\s*:\s*["\']?[0-9.]+', lower, re.MULTILINE)
    has_info = re.search(r'^info\s*:', lower, re.MULTILINE)
    has_paths = re.search(r'^paths\s*:', lower, re.MULTILINE)
    if not (has_version and has_info and has_paths):
        return False
    # At least one operation under paths - extract paths section more robustly
    paths_match = re.search(r'(?s)^paths\s*:(.*)', lower, re.MULTILINE)
    if not paths_match:
        return False
    paths_content = paths_match.group(1)
    return bool(re.search(r'^\s+/\S+\s*:\s*\n\s+(get|post|put|delete|patch)\s*:', paths_content, re.MULTILINE))


def _is_valid_changelog(text: str) -> bool:
    """Keep a Changelog validation."""
    lower = text.lower()
    # Has a "Changelog" heading
    if not re.search(r'^#+\s+.*changelog', lower, re.MULTILINE):
        return False
    # Has a version heading with a date
    if not re.search(r'^##?\s+\[[0-9]+\.[0-9]+\.[0-9]+\]\s+-\s+[0-9]{4}-[0-9]{2}-[0-9]{2}', lower, re.MULTILINE):
        return False
    # Unreleased section (if present) should have subheadings
    if re.search(r'^##?\s+\[unreleased\]\s*$', lower, re.MULTILINE):
        if not re.search(r'^##?\s+\[unreleased\]\s*$(?:\n\s*###\s+(added|changed|fixed))', lower, re.MULTILINE | re.IGNORECASE):
            return False
    # Check minimum length (at least 50 characters to avoid stub changelogs)
    if len(text.strip()) < 50:
        return False
    return True


# Per‑doc‑type structural rule definitions (using the helpers above)
_STRUCTURAL_RULES: Dict[str, List[Tuple[str, Any]]] = {
    "readme": [
        ("Contains a title (H1 or H2)", lambda t: _has_valid_heading_levels(t, 1, 2)),
        ("No placeholder markers (TODO/FIXME)", lambda t: not re.search(r'(?i)\b(todo|fixme|placeholder)\b', t)),
    ],
    "api": [
        ("Valid OpenAPI specification (version, info, paths)", _is_valid_openapi),
        ("At least one operation defined", lambda t: bool(re.search(r'^\s+/\S+\s*:\s*\n\s+(get|post|put|delete|patch)\s*:', t, re.MULTILINE | re.IGNORECASE))),
        ("Balanced braces/brackets", lambda t: t.count('{') == t.count('}') and t.count('[') == t.count(']')),
    ],
    "uml": [
        ("Contains valid UML syntax", _is_valid_uml),
        ("Diagram not empty (≥50 chars)", lambda t: len(t.strip()) > 50),
    ],
    "comments": [
        ("Non‑empty and not pure punctuation", lambda t: len(t.strip()) > 5 and not all(c in '.,!?;:' for c in t.strip())),
        ("No generation placeholders", lambda t: not re.search(r'(?i)(auto-generated|llm|placeholder)', t)),
    ],
    "changelog": [
        ("Has H1 heading with 'Changelog'", lambda t: bool(re.search(r'^#\s+.*changelog', t.lower(), re.MULTILINE))),
        ("Contains at least one version heading", lambda t: bool(re.search(r'^##?\s+\[[0-9]+\.[0-9]+\.[0-9]+\]', t, re.MULTILINE))),
        ("Non-empty and substantial (≥50 chars)", lambda t: len(t.strip()) >= 50),
    ],
}


# --------------------------------------------------------------------------
# Security scanning helpers
# --------------------------------------------------------------------------

def _contains_secrets(text: str) -> List[str]:
    """Return list of secret types found in the text."""
    patterns = {
        "AWS Key": r'AKIA[0-9A-Z]{16}',
        "GitHub Token": r'ghp_[0-9A-Za-z]{36}',
        "Generic API Key (32+ hex)": r'\b[a-f0-9]{32,64}\b',
        "Private Key (PEM)": r'-----BEGIN (RSA|DSA|EC) PRIVATE KEY-----',
    }
    found = []
    for name, pattern in patterns.items():
        if re.search(pattern, text):
            found.append(name)
    return found


def _is_valid_link_syntax(link: str) -> bool:
    """Basic URL or relative path syntax check (no network).
    
    Catches obvious typos like 'htp://' while allowing common valid schemes.
    """
    if link.startswith(('/', './', '../', '#')):
        return bool(link.strip('/#'))
    parsed = urlparse(link)
    # Reject common typos: schemes that look like http/https but are misspelled
    if parsed.scheme.lower() in {'htp', 'htts', 'htttp', 'httpp'}:
        return False
    # Allow common schemes even if they don't have traditional netloc (mailto, tel, etc.)
    if parsed.scheme.lower() in {'mailto', 'tel', 'data', 'javascript'}:
        return bool(parsed.scheme and parsed.path)
    # For other schemes, require both scheme and netloc
    return bool(parsed.scheme and parsed.netloc)


def _extract_markdown_links(text: str) -> List[str]:
    """Extract all URLs from Markdown links and raw HTTP(S) URLs."""
    links = []
    # Inline Markdown links [text](url)
    for match in re.finditer(r'\[([^\]]+)\]\(([^)]+)\)', text):
        links.append(match.group(2))
    # Raw URLs
    for match in re.finditer(r'(https?://[^\s<>]+)', text):
        links.append(match.group(0))
    return list(set(links))


# --------------------------------------------------------------------------
# Node: entity_check_node (only entity hallucination, no structural)
# --------------------------------------------------------------------------

async def entity_check_node(
    state: QAVerifierState, config: RunnableConfig
) -> Dict[str, Any]:
    """
    Extract entity tokens from the generated doc and cross-check against
    the KG entity inventory. Returns a TierResult containing only the
    entity‑related issues and score.
    """
    logger.info("Tier1/entity_check: START - node executing")
    kg = config["configurable"].get("kg")
    doc = state.get("document_content", "")
    doc_type = state.get("doc_type", "readme").lower()

    if doc_type == "comments":
        logger.info("Tier1/entity_check: skipping for doc_type='comments' with score=0.8")
        return {"tier1_result": TierResult(tier=1, passed=True, score=0.8, issues=["Skipped for doc_type='comments'"], used_node_uris=[], claim_verdicts=[])}

    tokens = extract_entity_tokens(doc)
    if not tokens:
        logger.info("Tier1/entity_check: no identifiers found, treating as partial pass with score=0.8")
        return {"tier1_result": TierResult(tier=1, passed=True, score=0.8, issues=["No entities found to verify - partial pass"], used_node_uris=[], claim_verdicts=[])}

    kg_entities: Set[str] = set()
    if kg:
        try:
            kg_entities = set(kg.get_all_node_names())
        except Exception as e:
            logger.warning(f"Failed to retrieve KG node names: {e}")

    result = check_entity_existence(tokens, kg_entities)
    hallucination_rate = result["hallucination_rate"]
    passed = hallucination_rate <= TIER1_ENTITY_HALLUCINATION_THRESHOLD
    score = max(0.0, 1.0 - hallucination_rate)

    issues = []
    if not passed:
        issues.append(
            f"Entity hallucination rate {hallucination_rate:.0%} exceeds threshold "
            f"{TIER1_ENTITY_HALLUCINATION_THRESHOLD:.0%}. Unknown: {result['unknown'][:5]}"
        )

    logger.info("Tier1/entity_check: passed=%s score=%.2f hallucination_rate=%.2f", passed, score, hallucination_rate)
    return {
        "tier1_result": TierResult(tier=1, passed=passed, score=score, issues=issues, used_node_uris=[], claim_verdicts=[])
    }


# --------------------------------------------------------------------------
# Node: structural_rules_node (structural + security + link, merges with existing)
# --------------------------------------------------------------------------

async def structural_rules_node(
    state: QAVerifierState, config: RunnableConfig
) -> Dict[str, Any]:
    """
    Apply doc‑type‑specific structural rules, security scanning, and link validation.
    Merges results with any existing Tier1 entry (e.g., from entity_check_node).
    """
    logger.info("Tier1/structural_rules: START - node executing")
    if not TIER1_STRUCTURAL_RULES_ENABLED:
        return {}

    doc_type = state.get("doc_type", "readme").lower()
    doc = state.get("document_content", "")
    existing = state.get("tier1_result") or {}
    issues = list(existing.get("issues", []))
    scores = [existing.get("score", 1.0)]
    passed_flags = [existing.get("passed", True)]

    # ---- 1. Structural rules ----
    rules = _STRUCTURAL_RULES.get(doc_type, [])
    failures = []
    for desc, check_func in rules:
        try:
            if not check_func(doc):
                failures.append(desc)
        except Exception as e:
            logger.warning(f"Structural rule '{desc}' raised exception: {e}")
            failures.append(f"{desc} (check failed internally)")
    if failures:
        issues.extend(failures)
        passed_flags.append(False)
        scores.append(1.0 - (len(failures) / max(len(rules), 1)))
    else:
        passed_flags.append(True)
        scores.append(1.0)

    # ---- 2. Security checks (optional) ----
    if TIER1_SECURITY_CHECKS_ENABLED and doc_type not in ("changelog", "comments"):
        secrets = _contains_secrets(doc)
        if secrets:
            issues.append(f"Potential secrets detected: {', '.join(secrets)}. Remove before publishing.")
            passed_flags.append(False)
            scores.append(0.0)
        else:
            passed_flags.append(True)
            scores.append(1.0)

    # ---- 3. Link syntax validation (optional) ----
    if TIER1_LINK_VALIDATION_ENABLED and doc_type != "comments":
        links = _extract_markdown_links(doc)
        invalid = [link for link in links if not _is_valid_link_syntax(link)]
        if invalid:
            issues.append(f"Malformed link(s) found: {', '.join(invalid[:5])}")
            passed_flags.append(False)
            link_score = 1.0 - (len(invalid) / max(len(links), 1))
            scores.append(link_score)
        else:
            passed_flags.append(True)
            scores.append(1.0)

    # ---- Merge results ----
    overall_passed = all(passed_flags) if passed_flags else True
    overall_score = min(scores) if scores else 0.8  # Default to 0.8 if no checks ran (partial pass)

    logger.info("Tier1/structural_rules: doc_type=%s passed=%s score=%.2f failures=%d", doc_type, overall_passed, overall_score, len(issues)-len(existing.get("issues",[])))
    return {
        "tier1_result": TierResult(
            tier=1,
            passed=overall_passed,
            score=overall_score,
            issues=issues,
            used_node_uris=existing.get("used_node_uris", []),
            claim_verdicts=existing.get("claim_verdicts", []),
        )
    }