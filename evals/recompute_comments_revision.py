"""Recalculate the paper composite with the source-comment audit score.

Arithmetic only: no generation agents, LLM calls, or source regeneration.
The original camera-ready reconstruction remains unchanged.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from statistics import mean


OUTPUT = Path(__file__).resolve().parent / "output"
OLD = OUTPUT / "camera_ready_composite_reconstruction.json"
AUDIT = OUTPUT / "comments_source_audit_v1.json"
NEW = OUTPUT / "comments_revised_composite.json"
DIMENSIONS = (
    "affected_declaration_coverage",
    "structural_validity",
    "legal_header_preservation",
    "bot_syntax_integrity",
    "non_comment_code_integrity",
)


def _load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    old = _load(OLD)
    audit = _load(AUDIT)
    runs = audit["runs"]
    if audit.get("schema_version") != "source-comments-v1" or len(runs) != 5:
        raise ValueError("Expected five version-1 source-comments audit runs")
    if len({run["name"] for run in runs}) != 5:
        raise ValueError("Duplicate update run in comments audit")
    per_run = []
    for run in runs:
        values = {name: run["metrics"][name] for name in DIMENSIONS}
        if any(value is None or not 0 <= value <= 1 for value in values.values()):
            raise ValueError(f"Unavailable or invalid comments dimension for {run['name']}")
        per_run.append({"name": run["name"], "dimensions": values, "score": mean(values.values())})
    comments_score = mean(row["score"] for row in per_run)
    prior_det = old["tracks"]["deterministic"]
    categories = {name: dict(data) for name, data in prior_det["category_scores"].items()}
    previous_comments_score = float(categories["comments"]["mean"])
    categories["comments"] = {"n": len(per_run), "mean": comments_score,
                              "protocol": "source-comments-v1; macro mean of five equal-weight per-run dimension scores"}
    weights = prior_det["weights"]
    det = sum(categories[name]["mean"] * weight for name, weight in weights.items()) / sum(weights.values())
    ai = float(old["tracks"]["ai_judged"]["score"])
    clear = float(old["tracks"]["clear"]["score"])
    track_weights = old["composite"]["weights"]
    overall = (track_weights["deterministic"] * det
               + track_weights["ai_judged"] * ai
               + track_weights["clear"] * clear)
    codewiki = 0.6879
    result = {
        "operation": "arithmetic recomputation from archived deterministic, AI-judged, CLEAR, and source-comments reports; no agents run",
        "source_sha256": {str(path.name): _sha(path) for path in (OLD, AUDIT)},
        "comments_protocol": {
            "version": "source-comments-v1",
            "dimension_weights": {name: 0.2 for name in DIMENSIONS},
            "per_run": per_run,
            "category_score": comments_score,
            "category_aggregation": "Unweighted macro mean across five valid updates; each run is the equal-weight mean of five rates.",
            "historical_synthetic_score_invalid": previous_comments_score,
            "semantic_accuracy_measured_deterministically": False,
        },
        "deterministic": {"category_scores": categories, "weights": weights, "score": det},
        "ai_judged_score_unchanged": ai,
        "clear_score_unchanged": clear,
        "overall": {"weights": track_weights, "score": overall, "percentage": overall * 100},
        "codewiki_author_reported": {"score": codewiki, "descriptive_point_gap": (overall - codewiki) * 100,
                                     "directly_comparable": False},
        "caveat": "The comments rubric was defined after artifact inspection; this is an exploratory revised composite, not a pre-registered benchmark or proof of superiority.",
    }
    NEW.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"comments={comments_score:.6f} deterministic={det:.6f} overall={overall:.6f} gap_pp={(overall-codewiki)*100:.3f}")
    print(NEW)


if __name__ == "__main__":
    main()
