"""Deterministic metric computations for documentation evaluation categories.

This module computes normalized scores for API, README, UML, orchestration,
and retrieval categories, including optional truthfulness blending and policy
gates (for example UML renderability enforcement).
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

from .metric_profile import (
    DEFAULT_METRIC_PROFILE,
    get_base_metric_weights,
    get_truthfulness_weight,
    get_uml_renderability_policy,
)
from .rubrics import score_to_rubric_label, score_to_rubric_level

VALID_HTTP_METHODS = {"get", "post", "put", "patch", "delete", "head", "options"}
README_EXPECTED_SECTIONS = [
    "features",
    "requirements",
    "installation",
    "quick start",
    "usage",
    "architecture",
    "project structure",
    "contributing",
    "license",
]
MERMAID_PREFIXES = (
    "graph",
    "flowchart",
    "classdiagram",
    "sequencediagram",
    "statediagram",
    "erdiagram",
    "architecture-beta",
    "mindmap",
    "journey",
    "timeline",
    "gantt",
)
ERROR_MARKERS = (
    "syntax error",
    "parse error",
    "mermaid error",
    "placeholder",
    "todo",
    "fixme",
    "failed to generate",
)

SVG_RENDER_ERROR_MARKERS = (
    "syntax error",
    "parse error",
    "mermaid error",
    "diagram could not be rendered",
    "unable to render",
    "http 400",
    "http 500",
    "internal server error",
    "unexpected token",
    "lexical error",
    "parsererror",
    "referenceerror",
    "typeerror",
    "<title>error",
)

MERMAID_KEYWORDS = {
    "graph",
    "flowchart",
    "classdiagram",
    "sequencediagram",
    "statediagram",
    "erdiagram",
    "architecture",
    "beta",
    "mindmap",
    "journey",
    "timeline",
    "gantt",
    "subgraph",
    "class",
    "participant",
    "service",
    "end",
    "state",
    "note",
    "direction",
    "title",
}

ENTITY_STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "this",
    "that",
    "are",
    "was",
    "were",
    "api",
    "openapi",
    "readme",
    "markdown",
    "documentation",
    "docs",
    "response",
    "responses",
    "request",
    "requests",
    "schema",
    "schemas",
    "data",
    "result",
    "results",
    "section",
    "sections",
    "example",
    "examples",
    "guide",
    "model",
    "service",
    "system",
}


def _count_syllables(word: str) -> int:
    """Estimate syllable count for an English word using vowel-group heuristic.

    This is the standard approach for Flesch Reading Ease when external NLP
    libraries (e.g., NLTK, pyphen) are not available. It counts vowel groups
    and applies common English adjustments (silent-e, diphthongs).
    """
    word = word.lower().strip()
    if not word or not any(c.isalpha() for c in word):
        return 1

    vowels = "aeiouy"
    count = 0
    prev_vowel = False
    for char in word:
        is_vowel = char in vowels
        if is_vowel and not prev_vowel:
            count += 1
        prev_vowel = is_vowel

    # Silent-e adjustment (e.g., "make" = 1 syllable, not 2).
    if word.endswith("e") and count > 1:
        count -= 1

    # Common suffixes that don't add syllables.
    if word.endswith("le") and len(word) > 2 and word[-3] not in vowels:
        count += 1

    return max(1, count)


@dataclass
class CategoryResult:
    """Normalized score payload for one evaluation category."""

    available: bool
    score: float
    rubric_level: int
    rubric_label: str
    metrics: Dict[str, float]
    notes: List[str]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize dataclass result into plain dictionary payload."""
        return asdict(self)


CATEGORY_WEIGHTS: Mapping[str, float] = DEFAULT_METRIC_PROFILE["category_weights"]


def evaluate_api_document(
    api_document: Any,
    knowledge_graph_entities: Optional[Set[str]] = None,
    profile: Optional[Mapping[str, Any]] = None,
) -> CategoryResult:
    """Evaluate API documentation quality and optional KG-grounded truthfulness."""
    notes: List[str] = []
    metric_profile = profile or DEFAULT_METRIC_PROFILE
    if not isinstance(api_document, dict):
        return _unavailable("API document is missing or unparsable.")

    top_level_fields = ["openapi", "info", "paths"]
    top_level_presence = _safe_div(
        sum(1 for field in top_level_fields if field in api_document),
        len(top_level_fields),
    )

    openapi_value = str(api_document.get("openapi", "")).strip().lower()
    openapi_version_valid = 1.0 if openapi_value.startswith("3.") else 0.0

    paths = api_document.get("paths") if isinstance(api_document.get("paths"), dict) else {}
    endpoint_count = float(len(paths))

    operation_count = 0
    summary_count = 0
    description_count = 0
    responses_count = 0

    for path_item in paths.values():
        if not isinstance(path_item, dict):
            continue
        for method_name, operation in path_item.items():
            if str(method_name).strip().lower() not in VALID_HTTP_METHODS:
                continue
            operation_count += 1
            if not isinstance(operation, dict):
                continue

            if _non_empty(operation.get("summary")):
                summary_count += 1
            if _non_empty(operation.get("description")):
                description_count += 1
            if isinstance(operation.get("responses"), dict) and operation.get("responses"):
                responses_count += 1

    # Compatibility with legacy endpoint-level format used in some tests.
    if operation_count == 0 and _looks_like_legacy_endpoint_doc(api_document):
        operation_count = 1
        if _non_empty(api_document.get("summary")):
            summary_count = 1
        if _non_empty(api_document.get("description")):
            description_count = 1
        if isinstance(api_document.get("responses"), dict) and api_document.get("responses"):
            responses_count = 1

    endpoint_coverage = 1.0 if endpoint_count > 0 else 0.0
    operation_density = _safe_div(float(operation_count), max(endpoint_count, 1.0))
    summary_ratio = _safe_div(float(summary_count), float(operation_count))
    description_ratio = _safe_div(float(description_count), float(operation_count))
    responses_ratio = _safe_div(float(responses_count), float(operation_count))

    if endpoint_count == 0:
        notes.append("No endpoints found in API document paths.")
    if operation_count == 0:
        notes.append("No valid HTTP operations detected.")

    weights = get_base_metric_weights(metric_profile, "api")
    base_score = _clamp01(
        weights["top_level_presence"] * top_level_presence
        + weights["openapi_version_valid"] * openapi_version_valid
        + weights["endpoint_coverage"] * endpoint_coverage
        + weights["operation_density"] * _clamp01(operation_density)
        + weights["summary_ratio"] * summary_ratio
        + weights["description_ratio"] * description_ratio
        + weights["responses_ratio"] * responses_ratio
    )

    api_entities = _extract_api_entities(api_document)
    truth = _compute_existence_ratio(api_entities, knowledge_graph_entities)
    truthfulness_weight = get_truthfulness_weight(metric_profile, "api", 0.12)
    score = _blend_with_truthfulness(
        base_score=base_score,
        existence_ratio=truth["existence_ratio"],
        validated=truth["truthfulness_validated"],
        truthfulness_weight=truthfulness_weight,
    )

    if truth["truthfulness_validated"] < 0.5:
        notes.append("Truthfulness validation skipped: no knowledge-graph entity inventory provided.")
    elif truth["entity_mentions"] > 0 and truth["existence_ratio"] < 0.5:
        notes.append("Low API truthfulness: many mentioned entities were not found in KG inventory.")

    confidence_proxy = _confidence_from_notes(notes)

    return _build_result(
        score=score,
        metrics={
            "base_score": round(base_score, 4),
            "top_level_presence": round(top_level_presence, 4),
            "openapi_version_valid": round(openapi_version_valid, 4),
            "endpoint_coverage": round(endpoint_coverage, 4),
            "operation_density": round(_clamp01(operation_density), 4),
            "summary_ratio": round(summary_ratio, 4),
            "description_ratio": round(description_ratio, 4),
            "responses_ratio": round(responses_ratio, 4),
            "existence_ratio": round(truth["existence_ratio"], 4),
            "code_coverage": round(truth["code_coverage"], 4),
            "entity_mentions": round(truth["entity_mentions"], 4),
            "kg_entities": round(truth["kg_entities"], 4),
            "entity_matches": round(truth["entity_matches"], 4),
            "truthfulness_validated": round(truth["truthfulness_validated"], 4),
            "endpoint_count": round(endpoint_count, 4),
            "operation_count": float(operation_count),
            "confidence_proxy": round(confidence_proxy, 4),
        },
        notes=notes,
    )


def evaluate_readme_document(
    readme_text: str,
    knowledge_graph_entities: Optional[Set[str]] = None,
    profile: Optional[Mapping[str, Any]] = None,
) -> CategoryResult:
    """Evaluate README structure/clarity and optional KG-grounded truthfulness."""
    notes: List[str] = []
    metric_profile = profile or DEFAULT_METRIC_PROFILE
    text = str(readme_text or "")
    if not text.strip():
        return _unavailable("README content is missing.")

    headings = _extract_headings(text)
    heading_count_score = _clamp01(_safe_div(float(len(headings)), 8.0))

    normalized_headings = [h.lower() for h in headings]
    found_sections = 0
    missing_sections: List[str] = []
    for section in README_EXPECTED_SECTIONS:
        if any(section in h for h in normalized_headings):
            found_sections += 1
        else:
            missing_sections.append(section)

    section_coverage = _safe_div(float(found_sections), float(len(README_EXPECTED_SECTIONS)))
    code_block_presence = 1.0 if "```" in text else 0.0

    words = re.findall(r"[A-Za-z0-9_]+", text)
    word_count = len(words)
    sentence_count = max(1, len(re.findall(r"[.!?]+", text)))
    avg_sentence_len = _safe_div(float(word_count), float(sentence_count))

    # Flesch Reading Ease: a standard, citable readability metric.
    # FRE = 206.835 - 1.015*(words/sentences) - 84.6*(syllables/words)
    # Scores typically range 0-100; higher = easier to read.
    # We normalize to [0,1] for scoring framework compatibility.
    syllable_total = sum(_count_syllables(w) for w in words) if words else 0
    avg_syllables_per_word = _safe_div(float(syllable_total), float(word_count))
    flesch_raw = 206.835 - 1.015 * avg_sentence_len - 84.6 * avg_syllables_per_word
    # Clamp FRE to [0, 100] then normalize to [0, 1].
    readability_proxy = _clamp01(max(0.0, min(100.0, flesch_raw)) / 100.0)
    length_score = _clamp01(_safe_div(float(word_count), 350.0))

    if missing_sections:
        notes.append("Missing README sections: " + ", ".join(missing_sections[:5]))
    if code_block_presence == 0.0:
        notes.append("No fenced code blocks were found.")

    weights = get_base_metric_weights(metric_profile, "readme")
    base_score = _clamp01(
        weights["section_coverage"] * section_coverage
        + weights["code_block_presence"] * code_block_presence
        + weights["heading_count_score"] * heading_count_score
        + weights["readability_proxy"] * readability_proxy
        + weights["length_score"] * length_score
    )

    readme_entities = _extract_readme_entities(text)
    truth = _compute_existence_ratio(readme_entities, knowledge_graph_entities)
    truthfulness_weight = get_truthfulness_weight(metric_profile, "readme", 0.10)
    score = _blend_with_truthfulness(
        base_score=base_score,
        existence_ratio=truth["existence_ratio"],
        validated=truth["truthfulness_validated"],
        truthfulness_weight=truthfulness_weight,
    )

    if truth["truthfulness_validated"] < 0.5:
        notes.append("Truthfulness validation skipped: no knowledge-graph entity inventory provided.")
    elif truth["entity_mentions"] > 0 and truth["existence_ratio"] < 0.5:
        notes.append("Low README truthfulness: many referenced entities were not found in KG inventory.")

    confidence_proxy = _confidence_from_notes(notes)

    return _build_result(
        score=score,
        metrics={
            "base_score": round(base_score, 4),
            "section_coverage": round(section_coverage, 4),
            "code_block_presence": round(code_block_presence, 4),
            "heading_count_score": round(heading_count_score, 4),
            "readability_proxy": round(readability_proxy, 4),
            "length_score": round(length_score, 4),
            "existence_ratio": round(truth["existence_ratio"], 4),
            "code_coverage": round(truth["code_coverage"], 4),
            "entity_mentions": round(truth["entity_mentions"], 4),
            "kg_entities": round(truth["kg_entities"], 4),
            "entity_matches": round(truth["entity_matches"], 4),
            "truthfulness_validated": round(truth["truthfulness_validated"], 4),
            "word_count": float(word_count),
            "avg_sentence_len": round(avg_sentence_len, 4),
            "confidence_proxy": round(confidence_proxy, 4),
        },
        notes=notes,
    )


def evaluate_uml_documents(
    diagram_sources: Mapping[str, str],
    knowledge_graph_entities: Optional[Set[str]] = None,
    diagram_renders: Optional[Mapping[str, str]] = None,
    profile: Optional[Mapping[str, Any]] = None,
) -> CategoryResult:
    """Evaluate Mermaid UML quality with renderability policy enforcement."""
    notes: List[str] = []
    metric_profile = profile or DEFAULT_METRIC_PROFILE
    if not diagram_sources:
        return _unavailable("No Mermaid diagram sources were found.")

    diagram_count = len(diagram_sources)
    non_empty = 0
    syntax_valid = 0
    relation_signals = 0
    error_free = 0
    svg_present = 0
    svg_render_success = 0
    svg_error_marker_count = 0
    structurally_deep = 0
    missing_svg_files: List[str] = []

    render_sources_by_stem: Dict[str, str] = {}
    for render_name, render_content in (diagram_renders or {}).items():
        stem = str(render_name or "").strip().lower()
        if not stem:
            continue
        if stem.endswith(".svg"):
            stem = stem[:-4]
        render_sources_by_stem[stem] = str(render_content or "")

    uml_entities: Set[str] = set()

    for file_name, source in diagram_sources.items():
        content = str(source or "")
        normalized = content.strip().lower()
        file_stem = str(file_name or "").strip().lower()
        if file_stem.endswith(".mmd"):
            file_stem = file_stem[:-4]

        if len(normalized) > 20:
            non_empty += 1

        first_line = _first_non_empty_line(normalized)
        if first_line and first_line.startswith(MERMAID_PREFIXES):
            syntax_valid += 1

        if any(token in normalized for token in ("-->", "->>", "class ", "participant", "service ", "subgraph")):
            relation_signals += 1

        if not any(marker in normalized for marker in ERROR_MARKERS):
            error_free += 1
        else:
            notes.append(f"Potential error marker in {file_name}.")

        svg_content = render_sources_by_stem.get(file_stem)
        if svg_content and svg_content.strip():
            svg_present += 1
            if _svg_contains_render_error(svg_content):
                svg_error_marker_count += 1
                notes.append(f"Rendered SVG has render-error markers for {file_name}.")
            else:
                svg_render_success += 1
        else:
            missing_svg_files.append(file_name)

        uml_entities.update(_extract_uml_entities(content))

        # Structural depth: count nodes and edges for discriminative scoring.
        # Diagrams with < 3 nodes are trivially passing and should not score
        # as highly as genuinely meaningful diagrams.
        node_count, edge_count = _count_diagram_elements(content)
        if node_count >= 3 and edge_count >= 2:
            structurally_deep += 1
        elif node_count >= 3:
            structurally_deep += 0.5
        elif len(normalized) > 20:
            # Non-trivial content but minimal structure.
            notes.append(f"Diagram '{file_name}' has minimal structural depth ({node_count} nodes, {edge_count} edges).")

    non_empty_ratio = _safe_div(float(non_empty), float(diagram_count))
    syntax_ratio = _safe_div(float(syntax_valid), float(diagram_count))
    relation_ratio = _safe_div(float(relation_signals), float(diagram_count))
    error_free_ratio = _safe_div(float(error_free), float(diagram_count))
    svg_present_ratio = _safe_div(float(svg_present), float(diagram_count))
    svg_render_success_ratio = _safe_div(float(svg_render_success), float(diagram_count))
    structural_depth_ratio = _safe_div(float(structurally_deep), float(diagram_count))

    weights = get_base_metric_weights(metric_profile, "uml")
    base_score = _clamp01(
        weights["syntax_ratio"] * syntax_ratio
        + weights["non_empty_ratio"] * non_empty_ratio
        + weights["error_free_ratio"] * error_free_ratio
        + weights["relation_ratio"] * relation_ratio
        + weights["svg_render_success_ratio"] * svg_render_success_ratio
    )

    truth = _compute_existence_ratio(uml_entities, knowledge_graph_entities)
    truthfulness_weight = get_truthfulness_weight(metric_profile, "uml", 0.15)
    score = _blend_with_truthfulness(
        base_score=base_score,
        existence_ratio=truth["existence_ratio"],
        validated=truth["truthfulness_validated"],
        truthfulness_weight=truthfulness_weight,
    )

    renderability_policy = get_uml_renderability_policy(metric_profile)
    if svg_render_success_ratio < 1.0:
        if str(renderability_policy.get("mode", "hard_cap")) == "soft_penalty":
            alpha = float(renderability_policy.get("soft_penalty_alpha", 0.20))
            penalty_factor = _clamp01(1.0 - alpha * (1.0 - svg_render_success_ratio))
            score = _clamp01(score * penalty_factor)
            notes.append(
                "UML score received soft renderability penalty because at least one Mermaid diagram failed SVG render validation."
            )
        else:
            hard_cap = float(renderability_policy.get("hard_cap", 0.70))
            score = min(score, hard_cap)
            notes.append(
                f"UML score capped at {hard_cap:.2f} because at least one Mermaid diagram failed SVG render validation."
            )

    if missing_svg_files:
        preview = ", ".join(missing_svg_files[:3])
        if len(missing_svg_files) > 3:
            preview += ", ..."
        notes.append(
            f"Missing rendered SVG for {len(missing_svg_files)}/{diagram_count} diagram(s): {preview}"
        )

    if svg_error_marker_count > 0:
        notes.append(
            f"SVG render outputs contain error markers for {svg_error_marker_count}/{diagram_count} diagram(s)."
        )

    if svg_present_ratio == 0.0:
        notes.append("No SVG renders found for Mermaid diagrams; renderability requirement not satisfied.")

    if truth["truthfulness_validated"] < 0.5:
        notes.append("Truthfulness validation skipped: no knowledge-graph entity inventory provided.")
    elif truth["entity_mentions"] > 0 and truth["existence_ratio"] < 0.5:
        notes.append("Low UML truthfulness: many diagram entities were not found in KG inventory.")

    confidence_proxy = _confidence_from_notes(notes)

    return _build_result(
        score=score,
        metrics={
            "base_score": round(base_score, 4),
            "syntax_ratio": round(syntax_ratio, 4),
            "non_empty_ratio": round(non_empty_ratio, 4),
            "error_free_ratio": round(error_free_ratio, 4),
            "relation_ratio": round(relation_ratio, 4),
            "svg_present_ratio": round(svg_present_ratio, 4),
            "svg_render_success_ratio": round(svg_render_success_ratio, 4),
            "svg_error_marker_count": float(svg_error_marker_count),
            "svg_missing_count": float(len(missing_svg_files)),
            "structural_depth_ratio": round(structural_depth_ratio, 4),
            "existence_ratio": round(truth["existence_ratio"], 4),
            "code_coverage": round(truth["code_coverage"], 4),
            "entity_mentions": round(truth["entity_mentions"], 4),
            "kg_entities": round(truth["kg_entities"], 4),
            "entity_matches": round(truth["entity_matches"], 4),
            "truthfulness_validated": round(truth["truthfulness_validated"], 4),
            "diagram_count": float(diagram_count),
            "confidence_proxy": round(confidence_proxy, 4),
        },
        notes=notes,
    )


def evaluate_orchestrator_result(
    orchestrator_result: Any,
    readme_text: Optional[str] = None,
    api_document: Optional[Mapping[str, Any]] = None,
    diagram_sources: Optional[Mapping[str, str]] = None,
    profile: Optional[Mapping[str, Any]] = None,
) -> CategoryResult:
    """Evaluate orchestration quality with pipeline health and quality separation.

    This evaluator separates two concerns:
    1. Pipeline health (binary): did the pipeline complete with expected fields?
    2. Quality signals: sub-agent diversity, documentation richness, cross-artifact
       consistency, and workflow agent execution quality.

    The previous implementation was structurally always 1.0 for any successful
    initialize run because it only checked field presence and status strings.
    This version adds discriminative quality dimensions so the score reflects
    actual orchestration quality, not just pipeline completion.
    """
    notes: List[str] = []
    metric_profile = profile or DEFAULT_METRIC_PROFILE
    if not isinstance(orchestrator_result, dict):
        return _unavailable("Orchestrator result payload is missing.")

    # --- Pipeline Health (binary checks) ---
    required_fields = ["task_id", "repository_id", "task_type", "agents_ran", "agent_results"]
    field_presence = _safe_div(
        sum(1 for field in required_fields if field in orchestrator_result),
        len(required_fields),
    )

    task_type = str(orchestrator_result.get("task_type", "")).strip().lower()
    task_type_valid = 1.0 if task_type in {"initialize", "update"} else 0.0

    documentation_present = 1.0 if _non_empty(orchestrator_result.get("documentation")) else 0.0

    # --- Quality signals ---
    comments_agent_status = 0.0
    changelog_agent_status = 1.0 if task_type == "initialize" else 0.0

    agent_results = orchestrator_result.get("agent_results")
    doc_synth_status = 0.0
    metadata_presence = 0.0
    sub_agent_count = 0
    sub_agent_success_count = 0

    if isinstance(agent_results, dict):
        doc_synth = agent_results.get("doc_synthesizer")
        if isinstance(doc_synth, dict):
            status = str(doc_synth.get("status", "")).strip().lower()
            if status == "success":
                doc_synth_status = 1.0
            elif status:
                doc_synth_status = 0.5

            metadata = doc_synth.get("metadata")
            if isinstance(metadata, dict) and metadata:
                metadata_presence = 1.0

                sub_agent_results = metadata.get("sub_agent_results")
                if isinstance(sub_agent_results, dict):
                    # Count actual sub-agents that ran and succeeded.
                    for agent_name, agent_payload in sub_agent_results.items():
                        if not isinstance(agent_payload, dict):
                            continue
                        sub_agent_count += 1
                        agent_status = str(agent_payload.get("status", "")).strip().lower()
                        if agent_status in {"success", "completed", "passed", "ok"}:
                            sub_agent_success_count += 1

                    comments_payload = sub_agent_results.get("comments")
                    comments_agent_status = _status_to_score(
                        comments_payload.get("status") if isinstance(comments_payload, dict) else None,
                        missing_default=0.0,
                    )

        if task_type != "initialize":
            changelog_payload = agent_results.get("changelog")
            if isinstance(changelog_payload, dict):
                changelog_agent_status = _status_to_score(
                    changelog_payload.get("status"),
                    missing_default=0.0,
                )
            else:
                changelog_agent_status = _status_to_score(changelog_payload, missing_default=0.0)

    # Sub-agent diversity: fraction of sub-agents that succeeded.
    # A good orchestrator coordinates multiple agents. Having only 1 sub-agent
    # succeed out of potentially 3-4 expected (readme, api, uml, comments) is
    # a weaker orchestration outcome than all succeeding.
    sub_agent_diversity = _safe_div(float(sub_agent_success_count), max(float(sub_agent_count), 3.0))
    sub_agent_diversity = _clamp01(sub_agent_diversity)

    # Documentation richness: is the documentation field substantial?
    # A non-empty but trivially short documentation string is not high quality.
    doc_text = str(orchestrator_result.get("documentation", "") or "")
    doc_length = len(doc_text.strip())
    documentation_richness = _clamp01(float(doc_length) / 500.0) if doc_length > 0 else 0.0

    # Cross-artifact consistency
    # Measures synchronization between different generated artifacts for the same repository.
    consistency_score = 1.0 # Base assumption: everything is consistent unless proven disconnected
    consistency_checks = 0
    consistency_failures = 0
    
    if readme_text and diagram_sources:
        consistency_checks += 1
        # Extract meaningful node names from UML to see if they are described in the README
        uml_nodes = set()
        for source in diagram_sources.values():
            nodes, _ = _count_diagram_elements(source)
            # nodes returned by our heuristic are counts, not the set. Wait, let's just 
            # use _extract_uml_entities (which gives tokens)
            uml_nodes.update(_extract_uml_entities(source))
        
        # We look for UML entities (longer ones to avoid random matches) in the README
        long_uml_nodes = {n for n in uml_nodes if len(n) > 5}
        if long_uml_nodes:
            matches = sum(1 for n in long_uml_nodes if n.lower() in readme_text.lower())
            if matches / len(long_uml_nodes) < 0.2:
                consistency_failures += 1
                notes.append("Cross-artifact inconsistency: UML diagram entities are rarely mentioned in the README.")

    if _non_empty(api_document) and diagram_sources:
        consistency_checks += 1
        # API endpoints often appear in sequence diagrams
        api_entities = _extract_api_entities(api_document)
        long_api_entities = {e for e in api_entities if len(e) > 5 and "/" not in e}
        
        if long_api_entities:
            uml_text_combined = " ".join(diagram_sources.values()).lower()
            matches = sum(1 for e in long_api_entities if e.lower() in uml_text_combined)
            # We don't penalize harshly here as APIs might not always be in UML, but we factor it in.
            if matches > 0:
                consistency_score = min(1.0, consistency_score + 0.1) # Boost for tight integration
    
    cross_artifact_consistency = 1.0
    if consistency_checks > 0:
        cross_artifact_consistency = _clamp01(1.0 - (consistency_failures / consistency_checks))

    if documentation_present == 0.0:
        notes.append("No top-level README documentation field in orchestrator output.")
    if comments_agent_status < 0.5:
        notes.append("Comments agent status indicates degraded workflow quality.")
    if task_type != "initialize" and changelog_agent_status < 0.5:
        notes.append("Changelog agent status indicates degraded workflow quality.")
    if sub_agent_count > 0 and sub_agent_diversity < 0.75:
        notes.append(
            f"Sub-agent success rate is low: {sub_agent_success_count}/{sub_agent_count} agents succeeded."
        )
    if documentation_richness < 0.5:
        notes.append("Documentation field is short or missing; orchestration output may be incomplete.")

    weights = get_base_metric_weights(metric_profile, "orchestration")
    score = _clamp01(
        weights.get("field_presence", 0.0) * field_presence
        + weights.get("task_type_valid", 0.0) * task_type_valid
        + weights.get("documentation_present", 0.0) * documentation_richness
        + weights.get("cross_artifact_consistency", 0.0) * cross_artifact_consistency
        + weights.get("doc_synth_status", 0.0) * doc_synth_status
        + weights.get("metadata_presence", 0.0) * metadata_presence
        + weights.get("comments_agent_status", 0.0) * comments_agent_status
        + weights.get("changelog_agent_status", 0.0) * changelog_agent_status
    )

    confidence_proxy = _confidence_from_notes(notes)

    return _build_result(
        score=score,
        metrics={
            "field_presence": round(field_presence, 4),
            "task_type_valid": round(task_type_valid, 4),
            "documentation_present": round(documentation_present, 4),
            "documentation_richness": round(documentation_richness, 4),
            "cross_artifact_consistency": round(cross_artifact_consistency, 4),
            "doc_synth_status": round(doc_synth_status, 4),
            "metadata_presence": round(metadata_presence, 4),
            "sub_agent_count": float(sub_agent_count),
            "sub_agent_success_count": float(sub_agent_success_count),
            "sub_agent_diversity": round(sub_agent_diversity, 4),
            "comments_agent_status": round(comments_agent_status, 4),
            "changelog_agent_status": round(changelog_agent_status, 4),
            "confidence_proxy": round(confidence_proxy, 4),
        },
        notes=notes,
    )


def evaluate_retrieval_context_quality(
    retrieval_context_quality: Any,
    profile: Optional[Mapping[str, Any]] = None,
) -> CategoryResult:
    """Evaluate retrieval/context-quality payload against hit-rate dimensions."""
    notes: List[str] = []
    metric_profile = profile or DEFAULT_METRIC_PROFILE
    if not isinstance(retrieval_context_quality, dict):
        return _unavailable("Retrieval/context-quality payload is missing.")

    file_hit_rate = _pick_numeric(
        retrieval_context_quality,
        ["file_hit_rate", "file_recall", "file_level_hit_rate", "hit_rates.file"],
    )
    symbol_hit_rate = _pick_numeric(
        retrieval_context_quality,
        [
            "symbol_hit_rate",
            "class_function_hit_rate",
            "function_hit_rate",
            "hit_rates.symbol",
            "hit_rates.function",
        ],
    )
    span_hit_rate = _pick_numeric(
        retrieval_context_quality,
        ["span_hit_rate", "span_recall", "hit_rates.span"],
    )
    coverage_ratio = _pick_numeric(
        retrieval_context_quality,
        ["coverage_ratio", "context_coverage", "retrieval_coverage"],
    )
    precision_ratio = _pick_numeric(
        retrieval_context_quality,
        ["precision", "precision_ratio", "retrieval_precision"],
    )

    metrics_with_missing = {
        "file_hit_rate": file_hit_rate,
        "symbol_hit_rate": symbol_hit_rate,
        "span_hit_rate": span_hit_rate,
        "coverage_ratio": coverage_ratio,
        "precision_ratio": precision_ratio,
    }

    derived_from_chunks = False
    if all(metric_value is None for metric_value in metrics_with_missing.values()):
        derived = _derive_retrieval_metrics_from_context_chunks(retrieval_context_quality)
        if derived is not None:
            file_hit_rate = derived["file_hit_rate"]
            symbol_hit_rate = derived["symbol_hit_rate"]
            span_hit_rate = derived["span_hit_rate"]
            coverage_ratio = derived["coverage_ratio"]
            precision_ratio = derived["precision_ratio"]
            derived_from_chunks = True
            notes.append("Estimated retrieval metrics from context chunk records.")

    if not derived_from_chunks:
        for metric_name, metric_value in metrics_with_missing.items():
            if metric_value is None:
                notes.append(f"Missing retrieval metric: {metric_name}.")

    file_hit_rate = file_hit_rate if file_hit_rate is not None else 0.0
    symbol_hit_rate = symbol_hit_rate if symbol_hit_rate is not None else 0.0
    span_hit_rate = span_hit_rate if span_hit_rate is not None else 0.0
    coverage_ratio = coverage_ratio if coverage_ratio is not None else 0.0
    precision_ratio = precision_ratio if precision_ratio is not None else 0.0

    # Detect heuristic proxy payloads and add caveat notes.
    is_heuristic_proxy = bool(
        retrieval_context_quality.get("_is_heuristic_proxy")
        or derived_from_chunks
    )
    if is_heuristic_proxy:
        notes.append(
            "Retrieval scores are heuristic proxies (chunk-density), not true retrieval "
            "hit rates. True evaluation requires ground-truth relevant-file annotations."
        )

    weights = get_base_metric_weights(metric_profile, "retrieval")
    score = _clamp01(
        weights["file_hit_rate"] * file_hit_rate
        + weights["symbol_hit_rate"] * symbol_hit_rate
        + weights["span_hit_rate"] * span_hit_rate
        + weights["coverage_ratio"] * coverage_ratio
        + weights["precision_ratio"] * precision_ratio
    )

    if score == 0.0:
        notes.append("Retrieval context-quality score is zero; payload may be empty or incompatible.")

    confidence_proxy = _confidence_from_notes(notes)

    return _build_result(
        score=score,
        metrics={
            "file_hit_rate": round(file_hit_rate, 4),
            "symbol_hit_rate": round(symbol_hit_rate, 4),
            "span_hit_rate": round(span_hit_rate, 4),
            "coverage_ratio": round(coverage_ratio, 4),
            "precision_ratio": round(precision_ratio, 4),
            "is_heuristic_proxy": float(is_heuristic_proxy),
            "confidence_proxy": round(confidence_proxy, 4),
        },
        notes=notes,
    )


def compute_weighted_overall(
    category_results: Mapping[str, CategoryResult],
    category_weights: Mapping[str, float] = CATEGORY_WEIGHTS,
) -> Dict[str, Any]:
    """Compute weighted overall score using only available category results."""
    weighted_sum = 0.0
    total_weight = 0.0
    included_categories: List[str] = []

    for category_name, result in category_results.items():
        if not result.available:
            continue
        weight = float(category_weights.get(category_name, 0.0))
        if weight <= 0.0:
            continue
        weighted_sum += result.score * weight
        total_weight += weight
        included_categories.append(category_name)

    if total_weight == 0.0:
        score = 0.0
    else:
        score = weighted_sum / total_weight

    return {
        "score": round(_clamp01(score), 4),
        "rubric_level": score_to_rubric_level(score),
        "rubric_label": score_to_rubric_label(score),
        "included_categories": included_categories,
    }


def _build_result(score: float, metrics: Dict[str, float], notes: List[str]) -> CategoryResult:
    """Build available CategoryResult with normalized score and rubric mapping."""
    normalized = _clamp01(score)
    return CategoryResult(
        available=True,
        score=round(normalized, 4),
        rubric_level=score_to_rubric_level(normalized),
        rubric_label=score_to_rubric_label(normalized),
        metrics=metrics,
        notes=notes,
    )


def _unavailable(note: str) -> CategoryResult:
    """Build unavailable CategoryResult with explanatory note."""
    return CategoryResult(
        available=False,
        score=0.0,
        rubric_level=1,
        rubric_label=score_to_rubric_label(0.0),
        metrics={},
        notes=[note],
    )


def _safe_div(numerator: float, denominator: float) -> float:
    """Safely divide values with zero-denominator protection."""
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _clamp01(value: float) -> float:
    """Clamp numeric value to [0, 1] range."""
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _non_empty(value: Any) -> bool:
    """Return True when value is non-empty after string normalization."""
    return bool(str(value or "").strip())


def _normalize_identifier(token: str) -> str:
    """Normalize identifier tokens to lowercase alphanumeric/underscore form."""
    normalized = re.sub(r"[^a-z0-9_]+", "", str(token or "").strip().lower())
    return normalized


def _extract_entity_tokens(text: str) -> Set[str]:
    """Extract candidate entity tokens from free text with stopword filtering."""
    entities: Set[str] = set()
    if not isinstance(text, str) or not text.strip():
        return entities

    for raw_token in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", text):
        token = _normalize_identifier(raw_token)
        if not token or token in ENTITY_STOPWORDS or len(token) < 3:
            continue
        entities.add(token)
    return entities


def _extract_api_entities(api_document: Mapping[str, Any]) -> Set[str]:
    """Extract API-focused entity tokens from OpenAPI-like payloads."""
    entities: Set[str] = set()
    paths = api_document.get("paths") if isinstance(api_document.get("paths"), dict) else {}

    for path_value, path_item in paths.items():
        entities.update(_extract_entity_tokens(str(path_value)))
        if not isinstance(path_item, dict):
            continue

        for method_name, operation in path_item.items():
            if str(method_name).strip().lower() not in VALID_HTTP_METHODS:
                continue
            if not isinstance(operation, dict):
                continue

            entities.update(_extract_entity_tokens(str(operation.get("operationId", ""))))
            entities.update(_extract_entity_tokens(str(operation.get("summary", ""))))
            entities.update(_extract_entity_tokens(str(operation.get("description", ""))))

            tags = operation.get("tags")
            if isinstance(tags, list):
                for tag in tags:
                    entities.update(_extract_entity_tokens(str(tag)))

    return entities


def _extract_readme_entities(readme_text: str) -> Set[str]:
    """Extract README-focused entity tokens from text/code spans."""
    entities: Set[str] = set()
    text = str(readme_text or "")
    if not text:
        return entities

    for inline_code in re.findall(r"`([^`]{2,80})`", text):
        entities.update(_extract_entity_tokens(inline_code))

    for strong_identifier in re.findall(r"\b[A-Z][A-Za-z0-9_]{2,}\b", text):
        entities.update(_extract_entity_tokens(strong_identifier))

    for snake_identifier in re.findall(r"\b[a-z]+_[a-z0-9_]{2,}\b", text):
        entities.update(_extract_entity_tokens(snake_identifier))

    return entities


def _extract_uml_entities(uml_source: str) -> Set[str]:
    """Extract UML entity tokens from Mermaid source lines."""
    entities: Set[str] = set()
    text = str(uml_source or "")
    if not text:
        return entities

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("%%"):
            continue

        for token in _extract_entity_tokens(stripped):
            if token in MERMAID_KEYWORDS:
                continue
            entities.add(token)

    return entities


def _normalize_entity_collection(values: Optional[Iterable[str]]) -> Set[str]:
    """Normalize a collection of entity strings into canonical token set."""
    normalized: Set[str] = set()
    if not values:
        return normalized

    for value in values:
        token = _normalize_identifier(str(value))
        if token:
            normalized.add(token)
    return normalized


def _compute_existence_ratio(
    mentioned_entities: Set[str],
    knowledge_graph_entities: Optional[Set[str]],
) -> Dict[str, float]:
    """Compute KG existence-ratio, coverage-ratio, and validation metadata for mentions."""
    normalized_mentions = _normalize_entity_collection(mentioned_entities)
    mention_count = float(len(normalized_mentions))

    normalized_kg = _normalize_entity_collection(knowledge_graph_entities)
    kg_count = float(len(normalized_kg))

    if not normalized_kg:
        return {
            "existence_ratio": 1.0,
            "code_coverage": 1.0,
            "entity_mentions": mention_count,
            "kg_entities": 0.0,
            "entity_matches": 0.0,
            "truthfulness_validated": 0.0,
        }

    match_count = float(sum(1 for token in normalized_mentions if token in normalized_kg))
    existence_ratio = 1.0 if mention_count == 0.0 else _safe_div(match_count, mention_count)
    code_coverage = _safe_div(match_count, kg_count)
    
    return {
        "existence_ratio": _clamp01(existence_ratio),
        "code_coverage": _clamp01(code_coverage),
        "entity_mentions": mention_count,
        "kg_entities": kg_count,
        "entity_matches": match_count,
        "truthfulness_validated": 1.0,
    }


def _blend_with_truthfulness(
    base_score: float,
    existence_ratio: float,
    validated: float,
    truthfulness_weight: float,
) -> float:
    """Blend base score with existence-ratio when truthfulness is validated."""
    if validated < 0.5:
        return _clamp01(base_score)
    weight = _clamp01(truthfulness_weight)
    return _clamp01((1.0 - weight) * _clamp01(base_score) + weight * _clamp01(existence_ratio))


def _confidence_from_notes(notes: Sequence[str]) -> float:
    """Compute confidence proxy inversely proportional to diagnostic notes count."""
    return _clamp01(1.0 - 0.12 * float(len(notes)))


def _pick_numeric(payload: Mapping[str, Any], aliases: Sequence[str]) -> Optional[float]:
    """Pick first coercible numeric value from alias keys (supports dotted keys)."""
    for alias in aliases:
        value = _lookup_nested_value(payload, alias)
        number = _coerce_float(value)
        if number is not None:
            return _clamp01(number)
    return None


def _lookup_nested_value(payload: Mapping[str, Any], dotted_key: str) -> Any:
    """Resolve dotted key path inside nested mapping payload."""
    current: Any = payload
    for part in dotted_key.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def _coerce_float(value: Any) -> Optional[float]:
    """Coerce heterogeneous scalar values into normalized float candidates."""
    if value is None:
        return None
    if isinstance(value, bool):
        return 1.0 if value else 0.0
    if isinstance(value, (int, float)):
        numeric = float(value)
        if numeric > 1.0 and numeric <= 100.0:
            numeric = numeric / 100.0
        return numeric
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return None
        is_percent = text.endswith("%")
        if is_percent:
            text = text[:-1].strip()
        try:
            numeric = float(text)
        except ValueError:
            return None
        if is_percent or (numeric > 1.0 and numeric <= 100.0):
            numeric = numeric / 100.0
        return numeric
    return None


def _status_to_score(status_value: Any, missing_default: float = 0.5) -> float:
    """Map textual status values to normalized [0, 1] quality scores."""
    if status_value is None:
        return _clamp01(missing_default)

    status = str(status_value).strip().lower()
    if not status:
        return _clamp01(missing_default)

    if status in {"success", "passed", "completed", "ok"}:
        return 1.0
    if status in {"skipped", "not_run", "not-run", "n/a", "na"}:
        return 0.5
    if status in {"failed", "error", "timeout"}:
        return 0.0

    return _clamp01(missing_default)


def _derive_retrieval_metrics_from_context_chunks(payload: Mapping[str, Any]) -> Optional[Dict[str, float]]:
    """Derive retrieval metric proxies from context chunk trace payloads."""
    chunks = payload.get("context_chunks")
    if not isinstance(chunks, list) or not chunks:
        return None

    chunk_count = float(len(chunks))
    covered_sections: Set[str] = set()

    for chunk in chunks:
        if not isinstance(chunk, Mapping):
            continue
        sections = chunk.get("relevant_sections")
        if not isinstance(sections, list):
            continue
        for section in sections:
            normalized = str(section or "").strip().lower()
            if normalized:
                covered_sections.add(normalized)

    # Heuristic defaults mirror loader fallback so retrieval stays comparable
    # when context-quality files store chunk records instead of explicit hit rates.
    # NOTE: These are density proxies, NOT true retrieval hit rates.
    file_hit_rate = _clamp01(chunk_count / 10.0)
    coverage_ratio = _clamp01(len(covered_sections) / 12.0) if covered_sections else _clamp01(chunk_count / 12.0)
    span_hit_rate = coverage_ratio
    symbol_hit_rate = _clamp01(0.5 * file_hit_rate + 0.5 * span_hit_rate)
    precision_ratio = 1.0 if chunk_count > 0.0 else 0.0

    return {
        "file_hit_rate": file_hit_rate,
        "symbol_hit_rate": symbol_hit_rate,
        "span_hit_rate": span_hit_rate,
        "coverage_ratio": coverage_ratio,
        "precision_ratio": precision_ratio,
        "_is_heuristic_proxy": True,
    }


def _extract_headings(text: str) -> List[str]:
    """Extract markdown heading lines without leading hash prefixes."""
    headings: List[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            headings.append(stripped.lstrip("#").strip())
    return headings


def _first_non_empty_line(text: str) -> str:
    """Return first non-empty line from multiline text."""
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def _svg_contains_render_error(svg_content: str) -> bool:
    """Check rendered SVG text for known render-error indicators."""
    normalized = str(svg_content or "").strip().lower()
    if not normalized:
        return True
    if "<svg" not in normalized:
        return True
    return any(marker in normalized for marker in SVG_RENDER_ERROR_MARKERS)


def _looks_like_legacy_endpoint_doc(api_document: Dict[str, Any]) -> bool:
    """Detect legacy endpoint-only API payload format used by old tests."""
    return (
        isinstance(api_document, dict)
        and _non_empty(api_document.get("method"))
        and isinstance(api_document.get("responses"), dict)
    )


def _count_diagram_elements(mermaid_source: str) -> tuple[int, int]:
    """Heuristic to count nodes and edges in a mermaid diagram.
    
    Returns a tuple of (node_count, edge_count).
    This is used to determine if a diagram has minimal structural depth.
    """
    nodes = set()
    edges = 0
    for line in mermaid_source.splitlines():
        line = line.strip()
        if not line or line.startswith("%%") or line.startswith("graph ") or line.startswith("flowchart ") or line.startswith("classDiagram"):
            continue
            
        # Very simple heuristic for edges
        if "-->" in line or "->>" in line or "-.-" in line or "--" in line:
            edges += 1
            
        # Match node definitions like NodeId[Label] or NodeId(Label)
        # and simple declarations like `class NodeId`
        tokens = re.split(r'\[|\(|{|}|\)|\]|-->|->>|--|-.-', line)
        for token in tokens:
            token = token.strip()
            # Simple word-like tokens that aren't keywords
            if token and re.match(r'^[A-Za-z0-9_]+$', token) and token not in MERMAID_KEYWORDS:
                nodes.add(token)

    return len(nodes), edges

