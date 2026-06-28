"""Aggregate deterministic + RAGAS lane reports into one system scorecard.

Reads:
  - evals/output/update_report.json (deterministic; has cohorts + agent_scorecard)
  - evals/output/*_quality_report.json (RAGAS lane outputs)

Writes:
  - evals/output/system_score.json        (single machine-readable scorecard)
  - evals/output/COMPREHENSIVE_EVALUATION_REPORT.md  (data-driven, regenerates
    from the JSONs so the narrative can never contradict the numbers again)

Run:
  python -m evals.aggregate_reports
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

OUTPUT_DIR = Path(__file__).resolve().parent / "output"
DETERMINISTIC_REPORT = "update_report.json"
MD_REPORT = "COMPREHENSIVE_EVALUATION_REPORT.md"
SYSTEM_SCORE = "system_score.json"

# Map lane report basenames to a friendly agent name + deterministic counterpart.
LANE_MAP = {
    "audoclyphia_comments_quality_report.json": ("comments_ragas", "comments"),
    "audoclyphia_changelog_quality_report.json": ("changelog_ragas", "changelog"),
    "audoclyphia_api_quality_report.json": ("api_ragas", "api"),
    "audoclyphia_docs_quality_report.json": ("docs_ragas", "readme"),  # readme/architecture
    "audoclyphia_uml_quality_report.json": ("uml_ragas", "uml"),
    # unprefixed fallbacks
    "comments_quality_report.json": ("comments_ragas", "comments"),
    "changelog_quality_report.json": ("changelog_ragas", "changelog"),
    "api_quality_report.json": ("api_ragas", "api"),
    "docs_quality_report.json": ("docs_ragas", "readme"),
    "uml_quality_report.json": ("uml_ragas", "uml"),
}

RUBRIC_LABELS = [
    (0.85, "excellent"),
    (0.70, "good"),
    (0.55, "acceptable"),
    (0.40, "weak"),
    (0.20, "very_poor"),
    (0.0, "critical"),
]


def _label(score: float) -> str:
    for threshold, name in RUBRIC_LABELS:
        if score >= threshold:
            return name
    return "critical"


def _load_json(path: Path) -> Optional[Dict[str, Any]]:
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _collect_lane_scores() -> Dict[str, Dict[str, Any]]:
    """Return {agent_name: {score, repo_count, source_file}} for each RAGAS lane present."""
    out: Dict[str, Dict[str, Any]] = {}
    for fname, (lane_name, det_category) in LANE_MAP.items():
        data = _load_json(OUTPUT_DIR / fname)
        if not data:
            continue
        out[det_category] = {
            "lane": lane_name,
            "score": data.get("overall_composite"),
            "repo_count": data.get("repo_count"),
            "source_file": fname,
            "axes": data.get("axes"),
            "metric": data.get("metric"),
        }
    return out


def aggregate() -> Dict[str, Any]:
    """Build the unified system scorecard from deterministic + lane reports."""
    det = _load_json(OUTPUT_DIR / DETERMINISTIC_REPORT) or {}
    det_summary = det.get("summary", {}) or {}

    system_scores = det_summary.get("system_scores", {}) or {}
    cohorts = det_summary.get("cohorts", {}) or {}
    det_scorecard = det_summary.get("agent_scorecard", {}) or {}

    lane_scores = _collect_lane_scores()

    # Merge deterministic per-agent stats with RAGAS lane scores.
    agents: Dict[str, Dict[str, Any]] = {}
    all_categories = set(det_scorecard.keys()) | set(lane_scores.keys())
    for cat in ("readme", "api", "uml", "orchestration", "retrieval", "comments", "changelog"):
        if cat not in all_categories:
            continue
        entry: Dict[str, Any] = {}
        d = det_scorecard.get(cat)
        if d:
            entry.update({
                "deterministic_mean": d.get("mean_score"),
                "deterministic_repos": d.get("repos_evaluated"),
                "available_ratio": d.get("available_ratio"),
                "min": d.get("min_score"),
                "max": d.get("max_score"),
            })
        lane = lane_scores.get(cat)
        if lane:
            entry["ragas_lane"] = {
                "lane": lane["lane"],
                "score": lane["score"],
                "repo_count": lane["repo_count"],
                "axes": lane.get("axes"),
            }
        # Headline = deterministic if present (covers all 7 categories uniformly),
        # else the lane score. Label always derived from the headline.
        headline = entry.get("deterministic_mean")
        if headline is None and lane:
            headline = lane["score"]
        entry["headline_score"] = round(headline, 4) if isinstance(headline, (int, float)) else None
        entry["label"] = _label(headline) if isinstance(headline, (int, float)) else "no_data"
        agents[cat] = entry

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "system_scores": {
            "init": system_scores.get("init_score"),
            "update": system_scores.get("update_score"),
            "overall": system_scores.get("overall_score"),
            "init_repo_count": system_scores.get("init_repo_count"),
            "update_repo_count": system_scores.get("update_repo_count"),
        },
        "cohorts": cohorts,
        "agents": agents,
        "clear_summary": det.get("clear_summary"),
        "deterministic_report": DETERMINISTIC_REPORT,
        "sources": sorted({fname for fname in LANE_MAP if (OUTPUT_DIR / fname).exists()}),
    }


def _md_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for row in rows:
        cells = []
        for c in row:
            if isinstance(c, float):
                cells.append(f"{c:.4f}")
            elif c is None:
                cells.append("—")
            else:
                cells.append(str(c))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


def render_markdown(scorecard: Dict[str, Any]) -> str:
    ss = scorecard["system_scores"]
    overall = ss.get("overall")
    out: list[str] = []
    out.append("# Audoclyphia Multi-Agent System: System Evaluation Scorecard")
    out.append("")
    out.append(f"**Generated**: {scorecard['generated_at']}  ")
    out.append(f"**Data sources**: deterministic `{scorecard['deterministic_report']}` + RAGAS/LLM-judge lane reports")
    out.append("")
    out.append("> This report is generated programmatically from the JSON outputs. ")
    out.append("> Edit `evals/aggregate_reports.py`, not this file — regenerating overwrites it.")
    out.append("")
    out.append("## Headline System Scores")
    out.append("")
    out.append(_md_table(
        ["Workflow", "Score", "Label", "Repos"],
        [
            ["Initialization", ss.get("init"), _label(ss["init"]) if ss.get("init") is not None else "—", ss.get("init_repo_count")],
            ["Update", ss.get("update"), _label(ss["update"]) if ss.get("update") is not None else "—", ss.get("update_repo_count")],
            ["Overall", overall, _label(overall) if overall is not None else "—", (ss.get("init_repo_count") or 0) + (ss.get("update_repo_count") or 0)],
        ],
    ))
    out.append("")
    out.append("## Per-Agent Scorecard")
    out.append("")
    agents = scorecard["agents"]
    out.append(_md_table(
        ["Agent", "Deterministic mean", "Repos", "Available", "RAGAS lane score", "Headline", "Label"],
        [
            [
                cat,
                agents[cat].get("deterministic_mean"),
                agents[cat].get("deterministic_repos"),
                agents[cat].get("available_ratio"),
                (agents[cat].get("ragas_lane") or {}).get("score"),
                agents[cat].get("headline_score"),
                agents[cat].get("label"),
            ]
            for cat in ("readme", "api", "uml", "orchestration", "retrieval", "comments", "changelog")
            if cat in agents
        ],
    ))
    out.append("")
    out.append("**Reading the table**: Deterministic mean is the heuristic score over repos where the agent ran. ")
    out.append("RAGAS lane score is the LLM-judge score for the same agent. Comments/changelog are update-only agents. ")
    out.append("Available = fraction of candidate repos where the agent produced output (low available_ratio means the agent failed to run or produced no output).")
    out.append("")
    out.append("## Cohort Category Averages")
    out.append("")
    cohorts = scorecard.get("cohorts", {}) or {}
    for stage in ("initialize", "update", "unknown"):
        c = cohorts.get(stage)
        if not c:
            continue
        avgs = c.get("category_averages", {}) or {}
        out.append(f"### {stage.title()} ({c.get('repo_count', 0)} repos, overall {c.get('overall_average')})")
        if avgs:
            out.append("")
            out.append(_md_table(
                ["Category", "Average"],
                [[k, v] for k, v in sorted(avgs.items())],
            ))
        out.append("")
    clear = scorecard.get("clear_summary")
    if clear and clear.get("repo_count"):
        out.append("## CLEAR Framework")
        out.append("")
        out.append(_md_table(
            ["Metric", "Value"],
            [
                ["Repositories", clear.get("repo_count")],
                ["Measured", clear.get("measured_count")],
                ["Inferred", clear.get("inferred_count")],
                ["Composite average", clear.get("composite_average")],
            ],
        ))
        out.append("")
    return "\n".join(out)


def main() -> int:
    scorecard = aggregate()
    (OUTPUT_DIR / SYSTEM_SCORE).write_text(json.dumps(scorecard, indent=2), encoding="utf-8")
    (OUTPUT_DIR / MD_REPORT).write_text(render_markdown(scorecard), encoding="utf-8")
    print(f"Wrote {OUTPUT_DIR / SYSTEM_SCORE}")
    print(f"Wrote {OUTPUT_DIR / MD_REPORT}")
    ss = scorecard["system_scores"]
    print(f"Init={ss.get('init')}  Update={ss.get('update')}  Overall={ss.get('overall')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
