"""Quick re-scoring of all three gold diagrams vs the agent's last output."""
import sys
sys.path.insert(0, ".")
from tests.uml_agent.dspy.offline_dspy_optimize import _score_mermaid_comparison, _extract_mermaid_entities

pairs = [
    ("class",        "tests/artifacts/uml/gold/20260303_204548_class.md",        "tests/artifacts/uml/20260303_204548_class.md"),
    ("sequence",     "tests/artifacts/uml/gold/20260303_204548_sequence.md",     "tests/artifacts/uml/20260303_204548_sequence.md"),
    ("architecture", "tests/artifacts/uml/gold/20260303_204548_architecture.md", "tests/artifacts/uml/20260303_204548_architecture.md"),
]

total = 0.0
for dtype, gold_path, pred_path in pairs:
    try:
        g = open(gold_path, encoding="utf-8").read()
        p = open(pred_path, encoding="utf-8").read()
        score, fb = _score_mermaid_comparison(g, p, dtype)
        total += score
        gold_e = _extract_mermaid_entities(g)
        pred_e = _extract_mermaid_entities(p)
        gold_lower = {x.lower() for x in gold_e}
        pred_lower = {x.lower() for x in pred_e}
        common = gold_lower & pred_lower
        recall = len(common) / max(len(gold_lower), 1)
        prec = len(common) / max(len(pred_lower), 1)
        print(f"{dtype:12s}  score={score:.3f}  recall={len(common)}/{len(gold_lower)}={recall:.2f}  prec={prec:.2f}  gold_ents={len(gold_lower)}  pred_ents={len(pred_lower)}")
        print(f"  -> {fb[:160]}")
        print()
    except FileNotFoundError as e:
        print(f"{dtype:12s}  MISSING: {e}")

print(f"=== Avg score (3 diagrams): {total/3:.3f} ===")
