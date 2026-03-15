"""Mermaid entity extraction and scoring metric for DSPy optimization."""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, Optional, Set, Tuple

# ── Cache for LLM judge calls ────────────────────────────────────────
_JUDGE_CACHE: Dict[Tuple[str, str, str], Tuple[float, str]] = {}

# ── Compiled patterns ─────────────────────────────────────────────────

_CLASS_PATTERN = re.compile(r'\bclass\s+(\w+)', re.IGNORECASE)
_PARTICIPANT_ALIAS_PATTERN = re.compile(
    r'\b(?:participant|actor)\s+(\w+)\s+as\s+(\w+)', re.IGNORECASE,
)
_PARTICIPANT_PATTERN = re.compile(r'\b(?:participant|actor)\s+(\w+)', re.IGNORECASE)
_CONTAINER_PATTERN = re.compile(
    r'\b(?:Container|ContainerDb|ContainerQueue|ContainerDb_Ext|ComponentDb|Component|'
    r'System|SystemDb|System_Ext|SystemDb_Ext|System_Boundary|Enterprise_Boundary|'
    r'Boundary|Node|Node_L|Node_R|Person|Person_Ext|service)\s*\(\s*(\w+)',
    re.IGNORECASE,
)
_C4_REL_LINE_RE = re.compile(r'^\s*Rel(?:_\w+)?\s*\(', re.IGNORECASE)
_RELATIONSHIP_ENTITIES = re.compile(
    r'(\w+)\s*(?:<\|--|<\|\.\.|\-\->|\.\.\>|\-\-\*|\-\-o|\-\-|\->>|-->>|\-\)|-x)',
)
_MERMAID_KEYWORDS = frozenset({
    "end", "class", "note", "loop", "alt", "opt", "par", "rect",
    "activate", "deactivate", "title", "section", "direction",
    "autonumber", "else", "and", "over", "right", "left", "of",
})
_NOISE_ENTITY_RE = re.compile(r'^\d+$|^\d{8}_\d{6}$|^[0-9a-fA-F]{6,}$')


def _is_valid_entity(name: str) -> bool:
    return (
        len(name) > 1
        and name.lower() not in _MERMAID_KEYWORDS
        and not _NOISE_ENTITY_RE.match(name)
    )


def _extract_mermaid_entities(mermaid_text: str) -> Set[str]:
    """Extract class/participant/component names from Mermaid code."""
    if not mermaid_text:
        return set()
    entities: Set[str] = set()

    aliased_positions: Set[int] = set()
    for match in _PARTICIPANT_ALIAS_PATTERN.finditer(mermaid_text):
        aliased_positions.add(match.start())
        for nm in (match.group(1).strip(), match.group(2).strip()):
            if _is_valid_entity(nm):
                entities.add(nm)

    for match in _PARTICIPANT_PATTERN.finditer(mermaid_text):
        if match.start() not in aliased_positions:
            name = match.group(1).strip()
            if _is_valid_entity(name):
                entities.add(name)

    for pattern in [_CLASS_PATTERN, _CONTAINER_PATTERN, _RELATIONSHIP_ENTITIES]:
        for match in pattern.finditer(mermaid_text):
            name = match.group(1).strip()
            if _is_valid_entity(name):
                entities.add(name)

    return entities


def _extract_relationship_lines(mermaid_text: str) -> Set[str]:
    """Return normalized relationship lines."""
    rels: Set[str] = set()
    arrow_tokens = ["-->", "..>", "<|--", "<|..", "--*", "--o", "->>", "-->>", "--"]
    for line in mermaid_text.splitlines():
        stripped = line.strip()
        if any(arrow in stripped for arrow in arrow_tokens) or _C4_REL_LINE_RE.match(stripped):
            rels.add(re.sub(r'\s+', ' ', stripped).strip())
    return rels


def _heuristic_structure_score(diagram_type: str, output_text: str) -> float:
    """Check basic structural validity of a Mermaid diagram."""
    lower = output_text.lower().replace(" ", "")
    score = 0.0
    if diagram_type == "class" and "classdiagram" in lower:
        score += 0.5
    elif diagram_type == "sequence" and "sequencediagram" in lower:
        score += 0.5
    elif diagram_type == "architecture" and any(
        kw in lower for kw in ["c4context", "c4container", "architecture-beta", "flowchart", "graph"]
    ):
        score += 0.5
    if not any(token in lower for token in ["syntaxerror", "parseerror", "failedtogenerate"]):
        score += 0.3
    if 80 <= len(output_text) <= 12000:
        score += 0.2
    return min(score, 1.0)


def _score_mermaid_comparison(
    gold_text: str, pred_text: str, diagram_type: str,
) -> Tuple[float, str]:
    """Return (score, feedback). Weights: 40% recall, 20% precision, 20% structure, 20% rel coverage."""
    if not pred_text or len(pred_text) < 30:
        return 0.0, "Prediction is empty or too short (<30 chars)."

    gold_entities = _extract_mermaid_entities(gold_text)
    pred_entities = _extract_mermaid_entities(pred_text)

    if not gold_entities:
        s = _heuristic_structure_score(diagram_type, pred_text)
        return s, "No gold entities to compare; used structural heuristic only."

    gold_lower = {e.lower() for e in gold_entities}
    pred_lower = {e.lower() for e in pred_entities}
    common_lower = gold_lower & pred_lower
    recall = len(common_lower) / len(gold_lower)
    precision = len(common_lower) / len(pred_lower) if pred_lower else 0.0

    structure = _heuristic_structure_score(diagram_type, pred_text)

    gold_rels = _extract_relationship_lines(gold_text)
    pred_rels = _extract_relationship_lines(pred_text)
    if gold_rels:
        rel_hits = 0.0
        for gr in gold_rels:
            gold_words = {w.lower() for w in re.findall(r'\w+', gr)}
            for pr in pred_rels:
                if len(gold_words & {w.lower() for w in re.findall(r'\w+', pr)}) / max(len(gold_words), 1) > 0.5:
                    rel_hits += 1.0
                    break
        rel_coverage = rel_hits / len(gold_rels)
    else:
        rel_coverage = 0.5

    score = min(0.4 * recall + 0.2 * precision + 0.2 * structure + 0.2 * rel_coverage, 1.0)

    gold_by_lower = {e.lower(): e for e in gold_entities}
    pred_by_lower = {e.lower(): e for e in pred_entities}
    missed = {gold_by_lower[k] for k in (gold_lower - pred_lower) if k in gold_by_lower}
    invented = {pred_by_lower[k] for k in (pred_lower - gold_lower) if k in pred_by_lower}

    parts = [
        f"score={score:.3f} | recall={recall:.2f} ({len(common_lower)}/{len(gold_lower)}) "
        f"| precision={precision:.2f} | structure={structure:.2f} | rel_coverage={rel_coverage:.2f}",
    ]
    if missed:
        parts.append(f"Missing entities: {', '.join(sorted(missed)[:15])}")
    if invented:
        parts.append(f"Invented entities: {', '.join(sorted(invented)[:15])}")
    if structure < 0.5:
        parts.append(f"Structural issue: '{diagram_type}' declaration not found or syntax errors detected.")
    if gold_rels and rel_coverage < 0.5:
        parts.append(f"Low relationship coverage ({rel_coverage:.0%}): many gold relationships missing.")

    return score, " | ".join(parts)


def gold_comparison_metric(
    example: Any,
    prediction: Any,
    trace: Any = None,
    pred_name: Optional[str] = None,
    pred_trace: Any = None,
) -> Any:
    """Entity-overlap metric. Returns float for MIPROv2/Bootstrap, or
    dspy.Prediction(score, feedback) for GEPA (when pred_name is set).
    """
    score, feedback = _score_mermaid_comparison(
        str(getattr(example, "mermaid_code", "")),
        str(getattr(prediction, "mermaid_code", "")),
        str(getattr(example, "diagram_type", "")),
    )
    if pred_name is not None:
        try:
            import dspy
            return dspy.Prediction(score=score, feedback=feedback)
        except Exception:
            pass
    return score


# ── LLM-as-a-Judge metric ─────────────────────────────────────────────

def make_llm_judge_metric(max_context_chars: int = 3500) -> Callable:
    """Factory: returns a DSPy-compatible metric closure that uses an LLM
    as judge instead of comparing against gold diagrams.

    MUST be called AFTER dspy.configure() so the Predict module can resolve
    the active language model.

    The returned closure has the same signature as gold_comparison_metric
    and can be dropped into any DSPy optimizer (GEPA, MIPROv2, Bootstrap).

    Scoring formula: 0.60 * llm_score + 0.40 * heuristic_structure_score
    with a full heuristic fallback if the LLM call fails.
    """
    try:
        import dspy
    except ImportError:
        # If DSPy is not installed just fall back silently
        return gold_comparison_metric

    class AssessDiagramAlignment(dspy.Signature):  # type: ignore[misc]
        """You are a senior software architect reviewing an auto-generated
        Mermaid diagram.  Score it strictly on a scale from 0.0 to 1.0
        using the four criteria below:

        1. Factual accuracy  – every class/component/participant in the
           diagram exists in the source context; no invented elements.
        2. Coverage          – the diagram includes the key entities and
           relationships described in the source context.
        3. Structural validity – the Mermaid syntax is correct for the
           requested diagram_type (valid declaration, no parse errors).
        4. Relevance         – the diagram content fits the diagram type
           (e.g. a class diagram shows classes, not C4 containers).

        Be strict: penalise hallucinated elements and missing critical
        nodes/edges.  0.0 = completely wrong, 1.0 = perfect.
        """
        diagram_type: str = dspy.InputField(
            desc="Diagram type: class, sequence, or architecture"
        )
        source_context_snippet: str = dspy.InputField(
            desc=(
                f"Key excerpt (up to {max_context_chars} chars) from the "
                "repository / generation context that the diagram must represent"
            )
        )
        mermaid_code: str = dspy.InputField(
            desc="The generated Mermaid diagram to evaluate"
        )
        score: float = dspy.OutputField(
            desc="A single float between 0.0 and 1.0"
        )
        feedback: str = dspy.OutputField(
            desc="One or two sentences explaining the score, highlighting errors or missing elements"
        )

    _assess = dspy.Predict(AssessDiagramAlignment)

    def _parse_score(raw: Any) -> float:
        if isinstance(raw, (int, float)):
            return float(max(0.0, min(1.0, raw)))
        m = re.search(r"(\d+\.?\d*)", str(raw))
        if m:
            return float(max(0.0, min(1.0, float(m.group(1)))))
        return 0.0

    def llm_judge_metric(
        example: Any,
        prediction: Any,
        trace: Any = None,
        pred_name: Optional[str] = None,
        pred_trace: Any = None,
    ) -> Any:
        pred_text = str(getattr(prediction, "mermaid_code", ""))
        diagram_type = str(getattr(example, "diagram_type", ""))
        generation_context = str(getattr(example, "generation_context", ""))

        if not pred_text or len(pred_text) < 30:
            score = 0.0
            feedback = "Prediction is empty or too short (<30 chars)."
            if pred_name is not None:
                try:
                    return dspy.Prediction(score=score, feedback=feedback)
                except Exception:
                    pass
            return score

        struct_score = _heuristic_structure_score(diagram_type, pred_text)

        cache_key = (
            diagram_type,
            generation_context[:150],
            pred_text[:150],
        )
        if cache_key in _JUDGE_CACHE:
            llm_score, feedback = _JUDGE_CACHE[cache_key]
        else:
            snippet = generation_context[:max_context_chars]
            if len(generation_context) > max_context_chars:
                snippet += "\n...[context truncated]..."
            try:
                out = _assess(
                    diagram_type=diagram_type,
                    source_context_snippet=snippet,
                    mermaid_code=pred_text,
                )
                llm_score = _parse_score(getattr(out, "score", None))
                feedback = str(getattr(out, "feedback", ""))
            except Exception as exc:
                llm_score = struct_score
                feedback = f"LLM judge failed ({exc}); using structural heuristic."
            _JUDGE_CACHE[cache_key] = (llm_score, feedback)

        score = round(0.6 * llm_score + 0.4 * struct_score, 4)
        if pred_name is not None:
            try:
                return dspy.Prediction(score=score, feedback=feedback)
            except Exception:
                pass
        return score

    return llm_judge_metric


def make_hybrid_metric(max_context_chars: int = 3500) -> Callable:
    """Factory: returns a metric that routes to gold_comparison_metric for
    high-quality (gold) labels and to llm_judge_metric for weak labels.

    MUST be called AFTER dspy.configure().

    Routing logic: if example.label_quality == 'high' (set when gold data is
    available) → gold comparison; otherwise → LLM judge.
    Falls back to gold comparison for examples that lack a label_quality field.
    """
    judge = make_llm_judge_metric(max_context_chars=max_context_chars)

    def hybrid_metric(
        example: Any,
        prediction: Any,
        trace: Any = None,
        pred_name: Optional[str] = None,
        pred_trace: Any = None,
    ) -> Any:
        quality = str(getattr(example, "label_quality", "high"))
        if quality == "high":
            return gold_comparison_metric(example, prediction, trace, pred_name, pred_trace)
        return judge(example, prediction, trace, pred_name, pred_trace)

    return hybrid_metric
