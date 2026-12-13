"""Reproduce the paper's participant-cluster human-study summaries.

The A/B key is reconstructed from the original paper's reported means:
Black=A, PetClinic=B, spdlog=A for Audoclyphia. Confirm this key against
the original blinded-package assignment before treating the result as final.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from openpyxl import load_workbook


AUDOCLYPHIA_SIDE = ("A", "B", "A")
RATING_COLUMNS = (
    ((4, 5), (6, 7), (8, 9), (10, 11)),
    ((15, 16), (17, 18), (19, 20), (21, 22)),
    ((26, 27), (28, 29), (30, 31), (32, 33)),
)
PREFERENCE_COLUMNS = (12, 23, 34)
SEED = 20260909
REPLICATES = 200_000


def analyze(workbook_path: Path) -> dict:
    rows = list(load_workbook(workbook_path, read_only=True, data_only=True).active.values)
    if len(rows) != 21:
        raise ValueError(f"Expected 20 participants; found {len(rows) - 1}")
    audoclyphia, baseline, preferences = [], [], []
    for row in rows[1:]:
        a_row, b_row, p_row = [], [], []
        for project, side in enumerate(AUDOCLYPHIA_SIDE):
            for a_col, b_col in RATING_COLUMNS[project]:
                a_row.append(float(row[a_col if side == "A" else b_col]))
                b_row.append(float(row[b_col if side == "A" else a_col]))
            response = str(row[PREFERENCE_COLUMNS[project]])
            if response == "No difference":
                p_row.append(-1)
            elif f"prefer {side}" in response:
                p_row.append(1)
            elif f"prefer {'B' if side == 'A' else 'A'}" in response:
                p_row.append(0)
            else:
                raise ValueError(f"Unrecognized preference: {response!r}")
        audoclyphia.append(a_row)
        baseline.append(b_row)
        preferences.append(p_row)

    a = np.asarray(audoclyphia)
    b = np.asarray(baseline)
    p = np.asarray(preferences)
    participant_differences = (a - b).mean(axis=1)
    rng = np.random.default_rng(SEED)
    draws = rng.integers(0, len(a), size=(REPLICATES, len(a)))
    difference_bootstrap = participant_differences[draws].mean(axis=1)
    preference_bootstrap = p[draws]
    non_tie_counts = (preference_bootstrap != -1).sum(axis=(1, 2))
    preference_shares = (preference_bootstrap == 1).sum(axis=(1, 2)) / non_tie_counts

    return {
        "source_workbook_sha256": hashlib.sha256(workbook_path.read_bytes()).hexdigest(),
        "assignment_key": {"Black": "A", "PetClinic": "B", "spdlog": "A"},
        "assignment_key_status": "reconstructed_from_original_paper_means_pending_blinding_key_confirmation",
        "participant_count": len(a),
        "project_count": 3,
        "ratings_per_participant": 12,
        "audoclyphia_mean": float(a.mean()),
        "baseline_mean": float(b.mean()),
        "paired_difference": float(participant_differences.mean()),
        "preferences": {
            "audoclyphia": int((p == 1).sum()),
            "baseline": int((p == 0).sum()),
            "tie": int((p == -1).sum()),
        },
        "bootstrap": {
            "unit": "participant",
            "method": "percentile",
            "seed": SEED,
            "replicates": REPLICATES,
            "rating_difference_ci95": np.quantile(difference_bootstrap, [0.025, 0.975]).tolist(),
            "non_tie_preference_ci95": np.quantile(preference_shares, [0.025, 0.975]).tolist(),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("workbook", type=Path)
    parser.add_argument("--output", type=Path, default=Path("evals/output/human_study_reanalysis.json"))
    args = parser.parse_args()
    result = analyze(args.workbook)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
