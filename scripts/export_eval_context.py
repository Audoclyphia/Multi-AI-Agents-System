#!/usr/bin/env python3
"""Export KG context sidecar for evaluation lanes and deterministic coverage metrics.

Writes tests/artifacts/context/{repo_name}.json and optionally copies a full
kg_entities.json (nodes + relations + doc-type cohorts) into artifact folders.

Usage:
    python scripts/export_eval_context.py --repo-name my-repo
    python scripts/export_eval_context.py --repo-name my-repo --artifact-dir tests/artifacts/orchestrator/my-repo
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List

from dotenv import load_dotenv

load_dotenv()

_PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

_DEFAULT_OUTPUT_DIR = _PROJECT_ROOT / "tests" / "artifacts" / "context"

_KGNODE_QUERIES = {
    "classes": (
        "MATCH (n:KGNode {repo_id: $repo_id, kind: 'CLASS'}) "
        "RETURN n.name AS name, n.kind AS kind, "
        "coalesce(n.summary.purpose, '') AS purpose, "
        "coalesce(n.summary.feature_domain, '') AS feature_domain, "
        "coalesce(n.code_snippet, '') AS code_snippet, "
        "n.file_path AS file_path "
        "LIMIT 100"
    ),
    "interfaces": (
        "MATCH (n:KGNode {repo_id: $repo_id, kind: 'INTERFACE'}) "
        "RETURN n.name AS name, n.kind AS kind, "
        "coalesce(n.summary.purpose, '') AS purpose, "
        "coalesce(n.summary.feature_domain, '') AS feature_domain, "
        "coalesce(n.code_snippet, '') AS code_snippet, "
        "n.file_path AS file_path "
        "LIMIT 50"
    ),
    "functions": (
        "MATCH (n:KGNode {repo_id: $repo_id, kind: 'FUNCTION'}) "
        "RETURN n.name AS name, n.kind AS kind, "
        "coalesce(n.summary.purpose, '') AS purpose, "
        "coalesce(n.summary.feature_domain, '') AS feature_domain, "
        "coalesce(n.code_snippet, '') AS code_snippet, "
        "n.file_path AS file_path "
        "LIMIT 150"
    ),
    "endpoints": (
        "MATCH (n:KGNode {repo_id: $repo_id, kind: 'ENDPOINT'}) "
        "RETURN n.name AS name, n.kind AS kind, "
        "coalesce(n.metadata.method, '') + ' ' + coalesce(n.metadata.path, n.name) AS endpoint, "
        "coalesce(n.summary.purpose, '') AS purpose, "
        "coalesce(n.summary.feature_domain, '') AS feature_domain, "
        "coalesce(n.code_snippet, '') AS code_snippet, "
        "n.file_path AS file_path "
        "LIMIT 80"
    ),
    "modules": (
        "MATCH (n:KGNode {repo_id: $repo_id, kind: 'MODULE'}) "
        "RETURN n.name AS name, n.kind AS kind, "
        "coalesce(n.summary.purpose, '') AS purpose, "
        "coalesce(n.summary.feature_domain, '') AS feature_domain, "
        "n.file_path AS file_path "
        "LIMIT 50"
    ),
    "clusters": (
        "MATCH (n:KGNode {repo_id: $repo_id, kind: 'CLUSTER'}) "
        "RETURN n.name AS name, n.kind AS kind, "
        "coalesce(n.summary.purpose, '') AS purpose, "
        "coalesce(n.summary.feature_domain, '') AS feature_domain "
        "LIMIT 30"
    ),
    "repository": (
        "MATCH (n:KGNode {repo_id: $repo_id, kind: 'REPOSITORY'}) "
        "RETURN n.name AS name, coalesce(n.summary.purpose, n.name) AS description LIMIT 1"
    ),
    "relations": (
        "MATCH (a:KGNode)-[r]->(b:KGNode) "
        "WHERE (a.repo_id = $repo_id AND b.repo_id = $repo_id AND type(r) IN ['USES', 'INHERITS', 'IMPLEMENTS', 'CONTAINS', 'DEPENDS', 'BELONGS_TO']) "
        "   OR (type(r) = 'EXTERNAL_REPO_CALL' AND (a.repo_id = $repo_id OR b.repo_id = $repo_id)) "
        "RETURN a.name AS src, b.name AS dst, type(r) AS type LIMIT 300"
    ),
}


def _query_neo4j(repo_id: str) -> Dict[str, Any]:
    from neo4j import GraphDatabase

    uri = os.environ.get("NEO4J_URI", "bolt://localhost:7687")
    user = os.environ.get("NEO4J_USERNAME", "neo4j")
    password = os.environ.get("NEO4J_PASSWORD", "")

    driver = GraphDatabase.driver(uri, auth=(user, password))
    data: Dict[str, Any] = {
        "repo_id": repo_id,
        "nodes": [],
        "relations": [],
        "classes": [],
        "functions": [],
        "endpoints": [],
        "description": None,
    }
    seen_nodes: set[str] = set()

    with driver.session() as session:
        for key, query in _KGNODE_QUERIES.items():
            rows = session.run(query, repo_id=repo_id).data()
            if key == "repository":
                if rows:
                    data["description"] = rows[0].get("description")
                continue
            if key == "relations":
                for row in rows:
                    data["relations"].append(
                        {
                            "src": row.get("src"),
                            "dst": row.get("dst"),
                            "type": row.get("type"),
                        }
                    )
                continue

            names: List[str] = []
            for row in rows:
                name = row.get("name") or row.get("endpoint")
                if not name:
                    continue
                names.append(str(name))
                node_key = f"{row.get('kind', key)}:{name}"
                if node_key not in seen_nodes:
                    seen_nodes.add(node_key)
                    node_data = {
                        "name": str(name),
                        "kind": str(row.get("kind") or key).upper(),
                    }
                    # Add rich semantic fields if available
                    if row.get("purpose"):
                        node_data["purpose"] = str(row.get("purpose"))
                    if row.get("feature_domain"):
                        node_data["feature_domain"] = str(row.get("feature_domain"))
                    if row.get("code_snippet"):
                        node_data["code_snippet"] = str(row.get("code_snippet"))
                    if row.get("file_path"):
                        node_data["file_path"] = str(row.get("file_path"))
                    data["nodes"].append(node_data)
            if key == "classes":
                data["classes"] = names
            elif key == "functions":
                data["functions"] = names
            elif key == "endpoints":
                data["endpoints"] = names

    driver.close()
    return data


def _build_kg_entities_payload(data: Dict[str, Any]) -> Dict[str, Any]:
    """Build kg_entities.json-compatible payload with doc-type cohorts."""
    nodes = data.get("nodes") or []
    relations = data.get("relations") or []

    def names_for_kinds(kinds: set[str]) -> List[str]:
        return [n["name"] for n in nodes if str(n.get("kind", "")).upper() in kinds and n.get("name")]

    entities_by_document_type = {
        "readme": names_for_kinds({"REPOSITORY", "MODULE", "CLUSTER", "CLASS"}),
        "api": names_for_kinds({"ENDPOINT", "CLASS", "FUNCTION"}),
        "uml": names_for_kinds({"CLASS", "INTERFACE", "MODULE"}),
    }

    uml_relations = [
        rel for rel in relations if str(rel.get("type", "")).upper() in {"USES", "INHERITS", "IMPLEMENTS", "CONTAINS", "DEPENDS", "BELONGS_TO", "EXTERNAL_REPO_CALL"}
    ]

    return {
        "repo_id": data.get("repo_id"),
        "nodes": nodes,
        "relations": relations,
        "entities_by_document_type": entities_by_document_type,
        "relations_by_document_type": {"uml": uml_relations},
    }


def export_context(
    repo_name: str,
    output_dir: Path,
    artifact_dir: Path | None = None,
) -> Path:
    """Export eval context sidecar and optional kg_entities.json."""
    data = _query_neo4j(repo_name)
    # Extract base name from repo_id (e.g., "audoclyphia-evals/black" -> "black")
    base_name = repo_name.split("/")[-1].split("\\")[-1]
    sidecar_path = output_dir / f"{base_name}.json"
    sidecar_path.parent.mkdir(parents=True, exist_ok=True)
    sidecar_path.write_text(json.dumps(data, indent=2), encoding="utf-8")

    if artifact_dir:
        artifact_dir.mkdir(parents=True, exist_ok=True)
        kg_payload = _build_kg_entities_payload(data)
        (artifact_dir / "kg_entities.json").write_text(
            json.dumps(kg_payload, indent=2), encoding="utf-8"
        )

    return sidecar_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Export KG eval context sidecar from Neo4j.")
    parser.add_argument("--repo-name", required=True, help="Repository ID / repo_id in Neo4j.")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=_DEFAULT_OUTPUT_DIR,
        help="Directory for context sidecar JSON files.",
    )
    parser.add_argument(
        "--artifact-dir",
        type=Path,
        default=None,
        help="Optional orchestrator artifact dir to also write kg_entities.json.",
    )
    args = parser.parse_args()

    try:
        path = export_context(args.repo_name, args.output_dir, args.artifact_dir)
    except Exception as exc:
        print(f"Export failed: {exc}", file=sys.stderr)
        return 1

    print(f"Wrote eval context: {path}")
    if args.artifact_dir:
        print(f"Wrote kg_entities.json: {args.artifact_dir / 'kg_entities.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
