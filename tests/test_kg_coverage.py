"""Tests for KG documentation coverage metrics."""

import json

import pytest

from evals.kg_coverage import (
    EntityRecord,
    RelationRecord,
    compute_entity_coverage,
    compute_portfolio_coverage,
    compute_relation_recall,
    evaluate_kg_documentation_coverage,
    extract_entity_records_from_payload,
    extract_relations_from_payload,
    filter_cohort_by_doc_type,
)
from evals.metrics import (
    _compute_entity_truthfulness,
    _extract_api_entities,
    _extract_readme_entities,
    _extract_uml_entities,
    evaluate_readme_document,
)


def test_entity_recall_detects_undocumented_kg_entities():
    records = [
        EntityRecord(name="UserService", kind="CLASS"),
        EntityRecord(name="AuthModule", kind="MODULE"),
        EntityRecord(name="processRequest", kind="FUNCTION"),
    ]
    cohort = filter_cohort_by_doc_type(records, "readme")
    assert "userservice" in cohort
    assert "authmodule" in cohort
    assert "processrequest" not in cohort

    result = compute_entity_coverage(
        mentioned_entities={"UserService"},
        knowledge_graph_entities=cohort,
        entity_records=records,
        doc_type="readme",
    )
    assert result.entity_recall == pytest.approx(0.5)
    assert result.existence_ratio == 1.0
    assert "authmodule" in result.undocumented_entities


def test_existence_ratio_unchanged_when_recall_low():
    truth = _compute_entity_truthfulness(
        mentioned_entities={"FakeEntity", "AnotherFake"},
        knowledge_graph_entities={"userservice", "authmodule"},
    )
    assert truth["existence_ratio"] == 0.0
    assert truth["entity_recall"] == 0.0


def test_portfolio_recall_unions_doc_types():
    records = [
        EntityRecord(name="UserService", kind="CLASS"),
        EntityRecord(name="listUsers", kind="ENDPOINT"),
        EntityRecord(name="AuthModule", kind="MODULE"),
    ]
    doc_entities = {
        "readme": {"UserService"},
        "api": {"listUsers"},
        "uml": set(),
    }
    result = compute_portfolio_coverage(
        doc_entities_by_type=doc_entities,
        knowledge_graph_entities={"userservice", "listusers", "authmodule"},
        entity_records=records,
    )
    assert result.entity_recall == pytest.approx(2 / 3)
    assert "authmodule" in result.undocumented_entities


def test_relation_recall_from_mermaid():
    relations = [
        RelationRecord(src="UserService", dst="AuthModule", rel_type="USES"),
        RelationRecord(src="OrderService", dst="PaymentService", rel_type="USES"),
    ]
    uml_sources = {
        "class.mmd": "classDiagram\nUserService --> AuthModule\n",
    }
    result = compute_relation_recall(uml_sources, relations)
    assert result.relation_recall == pytest.approx(0.5)
    assert len(result.undocumented_relations) == 1


def test_extract_structured_kg_payload():
    payload = {
        "nodes": [
            {"name": "UserService", "kind": "CLASS"},
            {"name": "GET /users", "kind": "ENDPOINT"},
        ],
        "relations": [{"src": "UserService", "dst": "AuthModule", "type": "USES"}],
        "relations_by_document_type": {
            "uml": [{"src": "A", "dst": "B", "type": "INHERITS"}],
        },
    }
    records = extract_entity_records_from_payload(payload)
    relations = extract_relations_from_payload(payload)
    assert len(records) == 2
    assert any(r.name == "UserService" for r in records)
    assert len(relations) >= 2


def test_readme_scoring_blends_entity_recall(tmp_path):
    kg = {"userservice", "authmodule", "paymentmodule"}
    records = [
        EntityRecord(name="UserService", kind="CLASS"),
        EntityRecord(name="AuthModule", kind="MODULE"),
        EntityRecord(name="PaymentModule", kind="MODULE"),
    ]
    doc = "# Features\n# Architecture\n\nUses `UserService` for auth.\n```python\nx=1\n```\n" * 30
    result_without_kg = evaluate_readme_document(doc)
    result_with_kg = evaluate_readme_document(
        doc,
        knowledge_graph_entities=kg,
        entity_records=records,
    )
    assert result_with_kg.metrics["entity_recall"] < 1.0
    assert result_with_kg.score <= result_without_kg.score or result_with_kg.metrics["truthfulness_validated"] == 1.0


def test_evaluate_kg_documentation_coverage_block():
    payload = evaluate_kg_documentation_coverage(
        readme_text="# Demo\nUses `UserService`.\n",
        api_document={"paths": {"/users": {"get": {"operationId": "listUsers"}}}},
        diagram_sources={"d.mmd": "classDiagram\nUserService --> AuthModule\n"},
        knowledge_graph_entities={"userservice", "authmodule", "listusers"},
        knowledge_graph_entities_by_document_type={
            "readme": {"userservice", "authmodule"},
            "api": {"listusers"},
            "uml": {"userservice", "authmodule"},
        },
        entity_records=[
            EntityRecord(name="UserService", kind="CLASS"),
            EntityRecord(name="AuthModule", kind="MODULE"),
            EntityRecord(name="listUsers", kind="ENDPOINT"),
        ],
        relations=[RelationRecord(src="UserService", dst="AuthModule", rel_type="USES")],
        extract_readme_entities_fn=_extract_readme_entities,
        extract_api_entities_fn=_extract_api_entities,
        extract_uml_entities_fn=_extract_uml_entities,
    )
    assert "portfolio" in payload
    assert "by_document_type" in payload
    assert payload["portfolio"]["entity_recall"] > 0.0
