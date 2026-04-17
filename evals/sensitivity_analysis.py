"""Sensitivity analysis for Audoclyphia metric profiles.

This script perturbs coefficients in the metric profile and measures
the variance in the evaluation's overall score across the dataset.
"""

import json
import logging
import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List

from evals.metric_profile import DEFAULT_METRIC_PROFILE

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")


def _perturb_profile(profile: Dict[str, Any], noise_factor: float) -> Dict[str, Any]:
    """Slightly perturb a profile's category weights by a noise factor."""
    new_profile = json.loads(json.dumps(profile))
    
    # Perturb category weights
    category_weights = new_profile.get("category_weights", {})
    for k, v in category_weights.items():
        # Perturb by e.g. -noise_factor to +noise_factor
        variation = v * noise_factor
        # Simplified: alternate adding and subtracting based on key hash
        sign = 1 if hash(k) % 2 == 0 else -1
        category_weights[k] = max(0.001, v + (sign * variation))
    new_profile["category_weights"] = category_weights
    
    # Truthfulness weights
    for cat_name, cat_data in new_profile.get("categories", {}).items():
        if "truthfulness_weight" in cat_data:
            tw = cat_data["truthfulness_weight"]
            cat_data["truthfulness_weight"] = max(0.0, min(1.0, tw * (1.0 + noise_factor)))
            
    return new_profile


def main() -> None:
    logging.info("Starting sensitivity analysis generator...")
    
    # Run the baseline first
    base_profile = DEFAULT_METRIC_PROFILE
    
    # We will test +/- 10%, 20%, 30% noise
    noise_factors = [0.1, 0.2, 0.3, -0.1, -0.2, -0.3]
    
    results: List[Dict[str, Any]] = []
    
    project_root = Path(__file__).resolve().parents[1]
    run_evals_script = project_root / "evals" / "run_evals.py"
    
    def _run_eval(profile_path: Path, output_json: Path) -> float:
        cmd = [
            "python", str(run_evals_script),
            "--metric-profile", str(profile_path),
            "--output", str(output_json)
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        report = json.loads(output_json.read_text(encoding="utf-8"))
        return report["summary"]["overall_average"]

    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        base_output = tmp_path / "base_eval.json"
        
        # Run baseline
        base_profile_path = tmp_path / "base_profile.json"
        base_profile_path.write_text(json.dumps(base_profile))
        
        try:
            base_score = _run_eval(base_profile_path, base_output)
            logging.info(f"Baseline Score: {base_score:.4f}")
            results.append({"noise": 0.0, "score": base_score, "variance": 0.0})
        except subprocess.CalledProcessError as e:
            logging.error("Evaluation failed. Make sure artifacts exist to evaluate.")
            return

        # Run perturbations
        for noise in noise_factors:
            perturbed = _perturb_profile(base_profile, noise_factor=noise)
            p_path = tmp_path / f"profile_{noise}.json"
            p_path.write_text(json.dumps(perturbed))
            
            p_output = tmp_path / f"output_{noise}.json"
            try:
                score = _run_eval(p_path, p_output)
                variance = score - base_score
                logging.info(f"Noise {noise*100:+.0f}% -> Score: {score:.4f} (Variance: {variance:+.4f})")
                results.append({"noise": noise, "score": score, "variance": variance})
            except subprocess.CalledProcessError as e:
                logging.warning(f"Run for noise {noise} failed: {e}")

    # Output simple CSV representation to terminal
    print("\n--- Sensitivity Profile Results ---")
    print("Noise, Overall_Score, Variance")
    for r in sorted(results, key=lambda x: x["noise"]):
        print(f"{r['noise']:>5.2f}, {r['score']:>12.4f}, {r['variance']:>8.4f}")


if __name__ == "__main__":
    main()
