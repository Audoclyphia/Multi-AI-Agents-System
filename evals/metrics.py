from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set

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


@dataclass
class CategoryResult:
    available: bool
    score: float
    rubric_level: int
    rubric_label: str
    metrics: Dict[str, float]
    notes: List[str]

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


CATEGORY_WEIGHTS: Mapping[str, float] = {
    "api": 0.35,
    "readme": 0.30,
    "uml": 0.20,
    "orchestration": 0.15,
    "retrieval": 0.15,
}


def evaluate_api_document(
    api_document: Any,
    knowledge_graph_entities: Optional[Set[str]] = None,
) -> CategoryResult:
    notes: List[str] = []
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

    base_score = _clamp01(
        0.20 * top_level_presence
        + 0.10 * openapi_version_valid
        + 0.15 * endpoint_coverage
        + 0.15 * _clamp01(operation_density)
        + 0.15 * summary_ratio
        + 0.10 * description_ratio
        + 0.15 * responses_ratio
    )

    api_entities = _extract_api_entities(api_document)
    truth = _compute_existence_ratio(api_entities, knowledge_graph_entities)
    score = _blend_with_truthfulness(
        base_score=base_score,
        existence_ratio=truth["existence_ratio"],
        validated=truth["truthfulness_validated"],
        truthfulness_weight=0.12,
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
            "entity_mentions": round(truth["entity_mentions"], 4),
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
) -> CategoryResult:
    notes: List[str] = []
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

    readability_proxy = _clamp01(1.0 - abs(avg_sentence_len - 18.0) / 18.0)
    length_score = _clamp01(_safe_div(float(word_count), 350.0))

    if missing_sections:
        notes.append("Missing README sections: " + ", ".join(missing_sections[:5]))
    if code_block_presence == 0.0:
        notes.append("No fenced code blocks were found.")

    base_score = _clamp01(
        0.45 * section_coverage
        + 0.15 * code_block_presence
        + 0.15 * heading_count_score
        + 0.15 * readability_proxy
        + 0.10 * length_score
    )

    readme_entities = _extract_readme_entities(text)
    truth = _compute_existence_ratio(readme_entities, knowledge_graph_entities)
    score = _blend_with_truthfulness(
        base_score=base_score,
        existence_ratio=truth["existence_ratio"],
        validated=truth["truthfulness_validated"],
        truthfulness_weight=0.10,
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
            "entity_mentions": round(truth["entity_mentions"], 4),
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
) -> CategoryResult:
    notes: List[str] = []
    if not diagram_sources:
        return _unavailable("No Mermaid diagram sources were found.")

    diagram_count = len(diagram_sources)
    non_empty = 0
    syntax_valid = 0
    relation_signals = 0
    error_free = 0

    uml_entities: Set[str] = set()

    for file_name, source in diagram_sources.items():
        content = str(source or "")
        normalized = content.strip().lower()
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

        uml_entities.update(_extract_uml_entities(content))

    non_empty_ratio = _safe_div(float(non_empty), float(diagram_count))
    syntax_ratio = _safe_div(float(syntax_valid), float(diagram_count))
    relation_ratio = _safe_div(float(relation_signals), float(diagram_count))
    error_free_ratio = _safe_div(float(error_free), float(diagram_count))

    base_score = _clamp01(
        0.35 * syntax_ratio
        + 0.25 * non_empty_ratio
        + 0.20 * error_free_ratio
        + 0.20 * relation_ratio
    )

    truth = _compute_existence_ratio(uml_entities, knowledge_graph_entities)
    score = _blend_with_truthfulness(
        base_score=base_score,
        existence_ratio=truth["existence_ratio"],
        validated=truth["truthfulness_validated"],
        truthfulness_weight=0.15,
    )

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
            "existence_ratio": round(truth["existence_ratio"], 4),
            "entity_mentions": round(truth["entity_mentions"], 4),
            "entity_matches": round(truth["entity_matches"], 4),
            "truthfulness_validated": round(truth["truthfulness_validated"], 4),
            "diagram_count": float(diagram_count),
            "confidence_proxy": round(confidence_proxy, 4),
        },
        notes=notes,
    )


def evaluate_orchestrator_result(orchestrator_result: Any) -> CategoryResult:
    notes: List[str] = []
    if not isinstance(orchestrator_result, dict):
        return _unavailable("Orchestrator result payload is missing.")

    required_fields = ["task_id", "repository_id", "task_type", "agents_ran", "agent_results"]
    field_presence = _safe_div(
        sum(1 for field in required_fields if field in orchestrator_result),
        len(required_fields),
    )

    task_type = str(orchestrator_result.get("task_type", "")).strip().lower()
    task_type_valid = 1.0 if task_type in {"initialize", "update"} else 0.0

    documentation_present = 1.0 if _non_empty(orchestrator_result.get("documentation")) else 0.0

    agent_results = orchestrator_result.get("agent_results")
    doc_synth_status = 0.0
    metadata_presence = 0.0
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

    if documentation_present == 0.0:
        notes.append("No top-level README documentation field in orchestrator output.")

    score = _clamp01(
        0.25 * field_presence
        + 0.15 * task_type_valid
        + 0.25 * documentation_present
        + 0.20 * doc_synth_status
        + 0.15 * metadata_presence
    )

    confidence_proxy = _confidence_from_notes(notes)

    return _build_result(
        score=score,
        metrics={
            "field_presence": round(field_presence, 4),
            "task_type_valid": round(task_type_valid, 4),
            "documentation_present": round(documentation_present, 4),
            "doc_synth_status": round(doc_synth_status, 4),
            "metadata_presence": round(metadata_presence, 4),
            "confidence_proxy": round(confidence_proxy, 4),
        },
        notes=notes,
    )


def evaluate_retrieval_context_quality(retrieval_context_quality: Any) -> CategoryResult:
    notes: List[str] = []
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

    for metric_name, metric_value in metrics_with_missing.items():
        if metric_value is None:
            notes.append(f"Missing retrieval metric: {metric_name}.")

    file_hit_rate = file_hit_rate if file_hit_rate is not None else 0.0
    symbol_hit_rate = symbol_hit_rate if symbol_hit_rate is not None else 0.0
    span_hit_rate = span_hit_rate if span_hit_rate is not None else 0.0
    coverage_ratio = coverage_ratio if coverage_ratio is not None else 0.0
    precision_ratio = precision_ratio if precision_ratio is not None else 0.0

    score = _clamp01(
        0.30 * file_hit_rate
        + 0.25 * symbol_hit_rate
        + 0.25 * span_hit_rate
        + 0.10 * coverage_ratio
        + 0.10 * precision_ratio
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
            "confidence_proxy": round(confidence_proxy, 4),
        },
        notes=notes,
    )


def compute_weighted_overall(
    category_results: Mapping[str, CategoryResult],
    category_weights: Mapping[str, float] = CATEGORY_WEIGHTS,
) -> Dict[str, Any]:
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
    return CategoryResult(
        available=False,
        score=0.0,
        rubric_level=1,
        rubric_label=score_to_rubric_label(0.0),
        metrics={},
        notes=[note],
    )


def _safe_div(numerator: float, denominator: float) -> float:
    if denominator == 0:
        return 0.0
    return numerator / denominator


def _clamp01(value: float) -> float:
    if value < 0.0:
        return 0.0
    if value > 1.0:
        return 1.0
    return value


def _non_empty(value: Any) -> bool:
    return bool(str(value or "").strip())


def _normalize_identifier(token: str) -> str:
    normalized = re.sub(r"[^a-z0-9_]+", "", str(token or "").strip().lower())
    return normalized


def _extract_entity_tokens(text: str) -> Set[str]:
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
    normalized_mentions = _normalize_entity_collection(mentioned_entities)
    mention_count = float(len(normalized_mentions))

    normalized_kg = _normalize_entity_collection(knowledge_graph_entities)
    if not normalized_kg:
        return {
            "existence_ratio": 1.0,
            "entity_mentions": mention_count,
            "entity_matches": 0.0,
            "truthfulness_validated": 0.0,
        }

    if mention_count == 0.0:
        return {
            "existence_ratio": 1.0,
            "entity_mentions": 0.0,
            "entity_matches": 0.0,
            "truthfulness_validated": 1.0,
        }

    match_count = float(sum(1 for token in normalized_mentions if token in normalized_kg))
    existence_ratio = _safe_div(match_count, mention_count)
    return {
        "existence_ratio": _clamp01(existence_ratio),
        "entity_mentions": mention_count,
        "entity_matches": match_count,
        "truthfulness_validated": 1.0,
    }


def _blend_with_truthfulness(
    base_score: float,
    existence_ratio: float,
    validated: float,
    truthfulness_weight: float,
) -> float:
    if validated < 0.5:
        return _clamp01(base_score)
    weight = _clamp01(truthfulness_weight)
    return _clamp01((1.0 - weight) * _clamp01(base_score) + weight * _clamp01(existence_ratio))


def _confidence_from_notes(notes: Sequence[str]) -> float:
    return _clamp01(1.0 - 0.12 * float(len(notes)))


def _pick_numeric(payload: Mapping[str, Any], aliases: Sequence[str]) -> Optional[float]:
    for alias in aliases:
        value = _lookup_nested_value(payload, alias)
        number = _coerce_float(value)
        if number is not None:
            return _clamp01(number)
    return None


def _lookup_nested_value(payload: Mapping[str, Any], dotted_key: str) -> Any:
    current: Any = payload
    for part in dotted_key.split("."):
        if not isinstance(current, Mapping) or part not in current:
            return None
        current = current[part]
    return current


def _coerce_float(value: Any) -> Optional[float]:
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


def _extract_headings(text: str) -> List[str]:
    headings: List[str] = []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            headings.append(stripped.lstrip("#").strip())
    return headings


def _first_non_empty_line(text: str) -> str:
    for line in text.splitlines():
        stripped = line.strip()
        if stripped:
            return stripped
    return ""


def _looks_like_legacy_endpoint_doc(api_document: Dict[str, Any]) -> bool:
    return (
        isinstance(api_document, dict)
        and _non_empty(api_document.get("method"))
        and isinstance(api_document.get("responses"), dict)
    )
