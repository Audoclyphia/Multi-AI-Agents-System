"""KG documentation coverage metrics (entity recall, relation recall, portfolio).

Measures whether knowledge-graph nodes and relations are represented in generated
documentation. Complements truthfulness (existence_ratio / precision) which checks
whether doc-mentioned entities exist in the KG.

Doc-type cohorts use NodeKind filters so README is not penalized for omitting
every FUNCTION, while portfolio recall measures cross-artifact coverage.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

# Expected NodeKind cohorts per document type (uppercase, matching KG schema).
DOC_TYPE_EXPECTED_KINDS: Dict[str, Set[str]] = {
    "readme": {"REPOSITORY", "MODULE", "CLUSTER", "CLASS"},
    "api": {"ENDPOINT", "CLASS", "FUNCTION"},
    "uml": {"CLASS", "INTERFACE", "MODULE"},
    "comments": {"FUNCTION", "CLASS"},
    "changelog": set(),  # lifecycle-specific; uses changed-node subset when provided
}

PORTFOLIO_EXCLUDED_KINDS: Set[str] = {"FILE"}

RELATION_EDGE_PATTERN = re.compile(
    r"([\w\d_.]+)\s*"
    r"(?:-->|---|->|<--|<->|-.->|==>|--o|o--|"
    r"\|\||\||--\|>|\.\.\|>|\*--|<\|--|\.\.>|\.\.)"
    r"(?:\|[^|]+\|)?\s*"  # Optional text on edge like |runs black|
    r"([\w\d_.]+)",
    re.IGNORECASE,
)

UML_RELATION_TYPES: Set[str] = {
    "USES",
    "INHERITS",
    "IMPLEMENTS",
    "BELONGS_TO",
}

MAX_UNDOCUMENTED_LIST = 50

# Patterns for entities that are KG noise, not real documentation targets.
# A README/UML should never be penalized for not documenting these, and they
# should not be counted as "hallucinated" mentions either.
_NOISE_ENTITY_RE = re.compile(
    r"^(cluster_\d+|"          # auto-generated clustering artifacts (cluster_0..n)
    r"test[a-z0-9_]*|"         # test identifiers (testaddbatch, test_allocate, ...)
    r"e2e|"                    # end-to-end test label
    r"mock[a-z0-9_]*|"         # mocks/stubs
    r"fake[a-z0-9_]*|"         # fakes
    r"stub[a-z0-9_]*|"         # stubs
    r"conftest|"               # pytest fixtures
    r"_test|"
    r"_mock)$",
    re.IGNORECASE,
)


def _is_noise_entity(token: str) -> bool:
    """Return True for auto-generated / test / mock entities that are not real
    documentation targets (cluster_0, testaddbatch, e2e, fake*...)."""
    if not token:
        return True
    return bool(_NOISE_ENTITY_RE.match(token))


def _filter_noise(tokens: Set[str]) -> Set[str]:
    """Strip noise entities from a normalized-token set."""
    return {t for t in tokens if not _is_noise_entity(t)}


@dataclass
class EntityRecord:
    """KG entity with optional kind for cohort filtering."""

    name: str
    kind: str = ""
    normalized: str = ""

    def __post_init__(self) -> None:
        if not self.normalized:
            self.normalized = _normalize_token(self.name)


@dataclass
class RelationRecord:
    """KG relation edge for coverage checks."""

    src: str
    dst: str
    rel_type: str
    src_normalized: str = ""
    dst_normalized: str = ""

    def __post_init__(self) -> None:
        if not self.src_normalized:
            self.src_normalized = _normalize_token(self.src)
        if not self.dst_normalized:
            self.dst_normalized = _normalize_token(self.dst)


@dataclass
class EntityCoverageResult:
    """Entity recall metrics for one doc type or portfolio."""

    entity_recall: float
    existence_ratio: float
    entity_mentions: int
    kg_entities: int
    entity_matches: int
    truthfulness_validated: float
    undocumented_entities: List[str] = field(default_factory=list)
    cohort_kinds: List[str] = field(default_factory=list)

    def to_metrics_dict(self) -> Dict[str, Any]:
        return {
            "entity_recall": round(self.entity_recall, 4),
            "existence_ratio": round(self.existence_ratio, 4),
            "entity_mentions": float(self.entity_mentions),
            "kg_entities": float(self.kg_entities),
            "entity_matches": float(self.entity_matches),
            "truthfulness_validated": round(self.truthfulness_validated, 4),
            "undocumented_entities": self.undocumented_entities,
            "cohort_kinds": self.cohort_kinds,
            # Backward compatibility alias (deprecated).
            "code_coverage": round(self.entity_recall, 4),
        }


@dataclass
class RelationCoverageResult:
    """Relation recall for UML/architecture artifacts."""

    relation_recall: float
    kg_relations: int
    relation_matches: int
    truthfulness_validated: float
    undocumented_relations: List[Dict[str, str]] = field(default_factory=list)

    def to_metrics_dict(self) -> Dict[str, Any]:
        return {
            "relation_recall": round(self.relation_recall, 4),
            "kg_relations": float(self.kg_relations),
            "relation_matches": float(self.relation_matches),
            "truthfulness_validated": round(self.truthfulness_validated, 4),
            "undocumented_relations": self.undocumented_relations,
        }


def _normalize_token(value: str) -> str:
    token = re.sub(r"[^a-z0-9_]+", "", str(value or "").strip().lower())
    return token if len(token) >= 2 else ""


def _safe_div(numerator: float, denominator: float) -> float:
    if denominator <= 0.0:
        return 0.0
    return numerator / denominator


def _clamp01(value: float) -> float:
    return max(0.0, min(1.0, value))


def filter_cohort_by_doc_type(
    entity_records: Sequence[EntityRecord],
    doc_type: str,
    fallback_entities: Optional[Set[str]] = None,
) -> Set[str]:
    """Return normalized entity tokens expected for a document type cohort."""
    expected_kinds = DOC_TYPE_EXPECTED_KINDS.get(doc_type, set())
    if entity_records and expected_kinds:
        filtered = {
            rec.normalized
            for rec in entity_records
            if rec.normalized and rec.kind.upper() in expected_kinds
            and not rec.name.strip().startswith("_")
            and len(rec.normalized) > 2
        }
        if filtered:
            return _filter_noise(filtered)
    if fallback_entities:
        return _filter_noise({
            _normalize_token(e)
            for e in fallback_entities
            if _normalize_token(e) and not e.strip().startswith("_") and len(_normalize_token(e)) > 2
        })
    if entity_records:
        return _filter_noise({
            rec.normalized
            for rec in entity_records
            if rec.normalized and not rec.name.strip().startswith("_") and len(rec.normalized) > 2
        })
    return set()


def filter_portfolio_cohort(
    entity_records: Sequence[EntityRecord],
    fallback_entities: Optional[Set[str]] = None,
) -> Set[str]:
    """Return global KG cohort excluding low-signal kinds (e.g. FILE)."""
    if entity_records:
        filtered = {
            rec.normalized
            for rec in entity_records
            if rec.normalized and rec.kind.upper() not in PORTFOLIO_EXCLUDED_KINDS
            and not rec.name.strip().startswith("_")
            and len(rec.normalized) > 2
        }
        if filtered:
            return _filter_noise(filtered)
    if fallback_entities:
        return _filter_noise({
            _normalize_token(e)
            for e in fallback_entities
            if _normalize_token(e) and not e.strip().startswith("_") and len(_normalize_token(e)) > 2
        })
    return set()


def compute_entity_coverage(
    mentioned_entities: Set[str],
    knowledge_graph_entities: Optional[Set[str]],
    entity_records: Optional[Sequence[EntityRecord]] = None,
    doc_type: Optional[str] = None,
    max_undocumented: int = MAX_UNDOCUMENTED_LIST,
) -> EntityCoverageResult:
    """Compute precision (existence_ratio) and recall (entity_recall) vs KG cohort."""
    normalized_mentions = {_normalize_token(e) for e in mentioned_entities}
    # Strip noise tokens (test/cluster/mock) from BOTH mentions and cohort so
    # the precision signal is fair: a doc is neither rewarded for documenting
    # test helpers nor penalized for mentioning entities the cohort excludes.
    normalized_mentions = _filter_noise({t for t in normalized_mentions if t})
    mention_count = len(normalized_mentions)

    records = list(entity_records or [])
    cohort_kinds: List[str] = []
    # Full KG surface (all kinds, noise/FILE filtered) used for PRECISION
    # (existence_ratio): a doc mentions a real entity if it matches ANY real KG
    # node, regardless of kind — a README naming a FUNCTION is not a
    # hallucination just because the README recall cohort is CLASS-scoped.
    full_kg: Set[str] = set()
    if records:
        full_kg = _filter_noise({
            rec.normalized
            for rec in records
            if rec.normalized
            and rec.kind.upper() not in PORTFOLIO_EXCLUDED_KINDS
            and not rec.name.strip().startswith("_")
            and len(rec.normalized) > 2
        })
    elif knowledge_graph_entities:
        full_kg = _filter_noise({
            _normalize_token(e) for e in knowledge_graph_entities if _normalize_token(e)
        })

    if doc_type and records:
        kinds = DOC_TYPE_EXPECTED_KINDS.get(doc_type, set())
        cohort_kinds = sorted(kinds)
        normalized_kg = filter_cohort_by_doc_type(records, doc_type, knowledge_graph_entities)
    else:
        normalized_kg = _filter_noise({
            _normalize_token(e) for e in (knowledge_graph_entities or set()) if _normalize_token(e)
        })

    kg_count = len(normalized_kg)

    if kg_count == 0:
        # No KG entities to recall: we cannot validate truthfulness (no ground truth)
        # and entity_recall is undefined (0/0). Return 0.0 for both so that empty KGs
        # do not silently inflate scores — callers should treat kg_entities==0 as a
        # data-quality signal rather than a perfect result.
        return EntityCoverageResult(
            entity_recall=0.0,
            existence_ratio=1.0,  # No false entities mentioned (vacuously true)
            entity_mentions=mention_count,
            kg_entities=0,
            entity_matches=0,
            truthfulness_validated=0.0,  # Cannot validate: no ground truth
            undocumented_entities=[],
            cohort_kinds=cohort_kinds,
        )

    # RECALL: how many doc-type-cohort entities does the doc mention?
    recall_matches = normalized_mentions & normalized_kg
    recall_match_count = len(recall_matches)
    entity_recall = _safe_div(float(recall_match_count), float(kg_count))

    # PRECISION (existence_ratio): how many doc mentions are real entities in the
    # FULL KG (any kind)? This avoids penalizing a doc for naming entities whose
    # kind is outside its narrow recall cohort.
    precision_pool = full_kg if full_kg else normalized_kg
    precision_matches = normalized_mentions & precision_pool
    precision_match_count = len(precision_matches)
    existence_ratio = 1.0 if mention_count == 0 else _safe_div(float(precision_match_count), float(mention_count))

    # For reporting continuity, entity_matches reflects the recall match count.
    undocumented = sorted(normalized_kg - normalized_mentions)[:max_undocumented]

    return EntityCoverageResult(
        entity_recall=_clamp01(entity_recall),
        existence_ratio=_clamp01(existence_ratio),
        entity_mentions=mention_count,
        kg_entities=kg_count,
        entity_matches=recall_match_count,
        truthfulness_validated=1.0,
        undocumented_entities=undocumented,
        cohort_kinds=cohort_kinds,
    )


def compute_portfolio_coverage(
    doc_entities_by_type: Mapping[str, Set[str]],
    knowledge_graph_entities: Optional[Set[str]],
    entity_records: Optional[Sequence[EntityRecord]] = None,
    max_undocumented: int = MAX_UNDOCUMENTED_LIST,
) -> EntityCoverageResult:
    """Compute cross-artifact entity recall: union of all doc entities vs global KG."""
    all_mentions: Set[str] = set()
    for entities in doc_entities_by_type.values():
        all_mentions.update(entities)

    records = list(entity_records or [])
    if records:
        normalized_kg = filter_portfolio_cohort(records, knowledge_graph_entities)
    else:
        normalized_kg = {
            _normalize_token(e) for e in (knowledge_graph_entities or set()) if _normalize_token(e)
        }

    return compute_entity_coverage(
        mentioned_entities=all_mentions,
        knowledge_graph_entities=normalized_kg,
        entity_records=None,
        doc_type=None,
        max_undocumented=max_undocumented,
    )


def extract_mermaid_relations(uml_sources: Mapping[str, str]) -> Set[Tuple[str, str]]:
    """Extract normalized (src, dst) edge pairs from Mermaid diagram sources."""
    edges: Set[Tuple[str, str]] = set()
    for source in uml_sources.values():
        for line in str(source).splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("%%"):
                continue
            for match in RELATION_EDGE_PATTERN.finditer(stripped):
                src = _normalize_token(match.group(1))
                dst = _normalize_token(match.group(2))
                if src and dst and src != dst:
                    edges.add((src, dst))
                    edges.add((dst, src))
    return edges


def compute_relation_recall(
    uml_sources: Mapping[str, str],
    relations: Sequence[RelationRecord],
    doc_type: str = "uml",
    max_undocumented: int = MAX_UNDOCUMENTED_LIST,
) -> RelationCoverageResult:
    """Compute fraction of KG relations represented in UML Mermaid diagrams."""
    if not relations:
        return RelationCoverageResult(
            relation_recall=1.0,
            kg_relations=0,
            relation_matches=0,
            truthfulness_validated=0.0,
            undocumented_relations=[],
        )

    mermaid_edges = extract_mermaid_relations(uml_sources)
    if not mermaid_edges:
        undocumented = [
            {"src": rel.src, "dst": rel.dst, "type": rel.rel_type}
            for rel in relations[:max_undocumented]
        ]
        return RelationCoverageResult(
            relation_recall=0.0,
            kg_relations=len(relations),
            relation_matches=0,
            truthfulness_validated=1.0,
            undocumented_relations=undocumented,
        )

    match_count = 0
    undocumented: List[Dict[str, str]] = []
    for rel in relations:
        rel_type = rel.rel_type.upper()
        if doc_type == "uml" and rel_type not in UML_RELATION_TYPES:
            continue
        represented = (
            (rel.src_normalized, rel.dst_normalized) in mermaid_edges
            or (rel.dst_normalized, rel.src_normalized) in mermaid_edges
        )
        if represented:
            match_count += 1
        elif len(undocumented) < max_undocumented:
            undocumented.append({"src": rel.src, "dst": rel.dst, "type": rel.rel_type})

    kg_rel_count = sum(
        1
        for rel in relations
        if doc_type != "uml" or rel.rel_type.upper() in UML_RELATION_TYPES
    )
    recall = _safe_div(float(match_count), float(kg_rel_count)) if kg_rel_count else 1.0

    return RelationCoverageResult(
        relation_recall=_clamp01(recall),
        kg_relations=kg_rel_count,
        relation_matches=match_count,
        truthfulness_validated=1.0,
        undocumented_relations=undocumented,
    )


def extract_entity_records_from_payload(payload: Any) -> List[EntityRecord]:
    """Extract structured entity records (name + kind) from kg_entities.json payload."""
    records: List[EntityRecord] = []
    if not isinstance(payload, Mapping):
        return records

    nodes = payload.get("nodes")
    if isinstance(nodes, list):
        for node in nodes:
            if not isinstance(node, Mapping):
                continue
            name = str(node.get("name") or "").strip()
            if not name:
                continue
            kind = str(node.get("kind") or "").strip().upper()
            records.append(EntityRecord(name=name, kind=kind))

    entries = payload.get("entities")
    if isinstance(entries, list):
        for entry in entries:
            if not isinstance(entry, Mapping):
                continue
            if "name" in entry and "kind" in entry:
                name = str(entry.get("name") or "").strip()
                if name:
                    records.append(
                        EntityRecord(name=name, kind=str(entry.get("kind") or "").strip().upper())
                    )
                continue
            data = entry.get("data")
            if isinstance(data, str):
                try:
                    import json

                    parsed = json.loads(data)
                except Exception:
                    parsed = None
                if isinstance(parsed, Mapping):
                    rows = parsed.get("rows")
                    if isinstance(rows, list):
                        for row in rows:
                            if isinstance(row, Mapping) and row.get("name"):
                                records.append(
                                    EntityRecord(
                                        name=str(row["name"]),
                                        kind=str(row.get("kind") or "").strip().upper(),
                                    )
                                )

    return records


def extract_relations_from_payload(payload: Any) -> List[RelationRecord]:
    """Extract relation records from kg_entities.json payload."""
    relations: List[RelationRecord] = []
    if not isinstance(payload, Mapping):
        return relations

    raw_relations = payload.get("relations")
    if isinstance(raw_relations, list):
        for rel in raw_relations:
            if not isinstance(rel, Mapping):
                continue
            src = str(rel.get("src") or rel.get("source") or "").strip()
            dst = str(rel.get("dst") or rel.get("target") or "").strip()
            rel_type = str(rel.get("type") or rel.get("rel_type") or "USES").strip().upper()
            if src and dst:
                relations.append(RelationRecord(src=src, dst=dst, rel_type=rel_type))

    by_doc_type = payload.get("relations_by_document_type")
    if isinstance(by_doc_type, Mapping):
        uml_rels = by_doc_type.get("uml")
        if isinstance(uml_rels, list):
            for rel in uml_rels:
                if not isinstance(rel, Mapping):
                    continue
                src = str(rel.get("src") or "").strip()
                dst = str(rel.get("dst") or "").strip()
                rel_type = str(rel.get("type") or "USES").strip().upper()
                if src and dst:
                    relations.append(RelationRecord(src=src, dst=dst, rel_type=rel_type))

    return relations


def evaluate_kg_documentation_coverage(
    readme_text: str,
    api_document: Any,
    diagram_sources: Mapping[str, str],
    knowledge_graph_entities: Optional[Set[str]],
    knowledge_graph_entities_by_document_type: Optional[Mapping[str, Set[str]]],
    entity_records: Optional[Sequence[EntityRecord]] = None,
    relations: Optional[Sequence[RelationRecord]] = None,
    extract_readme_entities_fn: Any = None,
    extract_api_entities_fn: Any = None,
    extract_uml_entities_fn: Any = None,
) -> Dict[str, Any]:
    """Build full kg_documentation_coverage block for deterministic reports."""
    if not all((extract_readme_entities_fn, extract_api_entities_fn, extract_uml_entities_fn)):
        raise ValueError(
            "extract_readme_entities_fn, extract_api_entities_fn, and "
            "extract_uml_entities_fn are required"
        )

    readme_extract = extract_readme_entities_fn
    api_extract = extract_api_entities_fn
    uml_extract = extract_uml_entities_fn

    kg_by_type = dict(knowledge_graph_entities_by_document_type or {})
    records = list(entity_records or [])

    readme_entities = readme_extract(readme_text) if readme_text else set()
    api_entities = api_extract(api_document) if isinstance(api_document, dict) else set()
    uml_entities: Set[str] = set()
    for source in diagram_sources.values():
        uml_entities.update(uml_extract(source))

    doc_entities_by_type = {
        "readme": readme_entities,
        "api": api_entities,
        "uml": uml_entities,
    }

    by_doc_type: Dict[str, Dict[str, Any]] = {}
    for doc_type in ("readme", "api", "uml"):
        cohort = kg_by_type.get(doc_type) or knowledge_graph_entities
        coverage = compute_entity_coverage(
            mentioned_entities=doc_entities_by_type[doc_type],
            knowledge_graph_entities=cohort,
            entity_records=records,
            doc_type=doc_type,
        )
        by_doc_type[doc_type] = coverage.to_metrics_dict()

    portfolio = compute_portfolio_coverage(
        doc_entities_by_type=doc_entities_by_type,
        knowledge_graph_entities=knowledge_graph_entities,
        entity_records=records,
    )

    relation_block: Optional[Dict[str, Any]] = None
    if relations and diagram_sources:
        rel_result = compute_relation_recall(diagram_sources, relations)
        relation_block = rel_result.to_metrics_dict()

    return {
        "by_document_type": by_doc_type,
        "portfolio": portfolio.to_metrics_dict(),
        "relations": relation_block,
    }
