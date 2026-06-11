#!/usr/bin/env python3
"""
Count Neo4j nodes per repository and compute statistics across repos.

Expected .env variables:
- NEO4J_URI
- NEO4J_USERNAME
- NEO4J_PASSWORD
- NEO4J_DATABASE
- AURA_INSTANCEID (optional)
- AURA_INSTANCENAME (optional)

Install:
    pip install neo4j pandas python-dotenv
"""

import os
from dataclasses import dataclass
from typing import List, Dict, Any, Optional

import pandas as pd
from dotenv import load_dotenv
from neo4j import GraphDatabase


@dataclass
class RepoNodeCount:
    repo_id: str
    repo_name: Optional[str]
    node_count: int


def get_env(name: str, required: bool = True) -> Optional[str]:
    value = os.getenv(name)
    if required and not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


def fetch_repo_node_counts(driver, database: str) -> List[RepoNodeCount]:
    """
    Counts all nodes that have a repo_id.
    Also tries to fetch the repository name if a REPOSITORY node exists.
    """
    cypher = """
    MATCH (n)
    WHERE n.repo_id IS NOT NULL
    OPTIONAL MATCH (r:REPOSITORY {repo_id: n.repo_id})
    WITH n.repo_id AS repo_id, coalesce(r.name, n.repo_id) AS repo_name, count(n) AS node_count
    RETURN repo_id, repo_name, node_count
    ORDER BY node_count DESC, repo_id ASC
    """

    records: List[RepoNodeCount] = []

    with driver.session(database=database) as session:
        result = session.run(cypher)
        for record in result:
            records.append(
                RepoNodeCount(
                    repo_id=record["repo_id"],
                    repo_name=record["repo_name"],
                    node_count=int(record["node_count"]),
                )
            )

    return records


def build_statistics(counts: pd.Series) -> Dict[str, Any]:
    """
    Returns a compact descriptive stats dict for repo node counts.
    """
    desc = counts.describe(percentiles=[0.25, 0.5, 0.75])

    stats = {
        "repos": int(desc["count"]),
        "total_nodes": int(counts.sum()),
        "mean": float(desc["mean"]),
        "std": float(desc["std"]) if pd.notna(desc["std"]) else None,
        "min": int(desc["min"]),
        "p25": float(desc["25%"]),
        "median": float(desc["50%"]),
        "p75": float(desc["75%"]),
        "max": int(desc["max"]),
    }

    # Extra helpful stats
    stats["range"] = stats["max"] - stats["min"]
    stats["iqr"] = stats["p75"] - stats["p25"]

    return stats


def main() -> None:
    load_dotenv()

    uri = get_env("NEO4J_URI")
    username = get_env("NEO4J_USERNAME")
    password = get_env("NEO4J_PASSWORD")
    database = get_env("NEO4J_DATABASE")

    driver = GraphDatabase.driver(uri, auth=(username, password))

    try:
        repo_counts = fetch_repo_node_counts(driver, database)

        if not repo_counts:
            print("No nodes with repo_id were found.")
            return

        df = pd.DataFrame(
            [
                {
                    "repo_id": x.repo_id,
                    "repo_name": x.repo_name,
                    "node_count": x.node_count,
                }
                for x in repo_counts
            ]
        )

        # Per-repo output
        print("\nPer-repository node counts:")
        print(df.to_string(index=False))

        # Statistics across repositories
        stats = build_statistics(df["node_count"])

        print("\nStatistics across repositories:")
        for key, value in stats.items():
            print(f"{key}: {value}")

        # Optional: save outputs
        df.to_csv("repo_node_counts.csv", index=False)
        pd.DataFrame([stats]).to_csv("repo_node_count_stats.csv", index=False)

        print("\nSaved:")
        print("- repo_node_counts.csv")
        print("- repo_node_count_stats.csv")

    finally:
        driver.close()


if __name__ == "__main__":
    main()