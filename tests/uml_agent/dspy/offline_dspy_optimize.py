"""Offline DSPy optimization for UML agent prompts.

Builds a dataset from real agent traces, runs GEPA/MIPROv2/BootstrapFewShot
optimization, and exports the refined instruction + few-shot demos so they
can be applied back to the agent's prompt builders.

    # Build dataset only:
    python tests/uml_agent/offline_dspy_optimize.py --build-only \
        --projects-manifest tests/uml_agent/dspy_projects.example.json

    # Run optimization (default: GEPA):
    python tests/uml_agent/offline_dspy_optimize.py --run-optimize \
        --projects-manifest tests/uml_agent/dspy_projects.example.json \
        --allow-single-project

    # Auto-discover all repos with trace files:
    python tests/uml_agent/offline_dspy_optimize.py --run-optimize \
        --auto-discover --allow-weak-labels --allow-single-project

    # Initialize gold label templates for manual curation:
    python tests/uml_agent/offline_dspy_optimize.py --build-only \
        --gold-dir tests/artifacts/uml/gold --init-gold-dir
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from dotenv import load_dotenv
    load_dotenv(override=False)
except ImportError:
    pass

from tests.uml_agent.dspy._dspy_data import (
    DEFAULT_ARTIFACTS_DIR, OUT_DIR,
    UMLExample, UMLValidateExample,
    build_examples, build_validate_examples,
    export_dataset, init_gold_templates,
    _load_project_sources,
)
from tests.uml_agent.dspy._dspy_metric import (
    _extract_mermaid_entities, _heuristic_structure_score,
    _score_mermaid_comparison, gold_comparison_metric,
    make_llm_judge_metric, make_hybrid_metric,
)


# -- Export helpers -------------------------------------------------------

def _extract_predictor_prompts(
    compiled_module: Any,
    fields: List[str],
) -> tuple[str, List[Dict[str, str]]]:
    """Return (instruction, demos) from the longest predictor in compiled_module."""
    instruction = ""
    demos: List[Dict[str, str]] = []
    try:
        for _name, predictor in compiled_module.named_predictors():
            if hasattr(predictor, "signature"):
                sig = predictor.signature
                if hasattr(sig, "instructions") and sig.instructions:
                    candidate = str(sig.instructions)
                    if len(candidate) > len(instruction):
                        instruction = candidate
            if hasattr(predictor, "demos") and predictor.demos:
                for demo in predictor.demos:
                    d = {f: str(getattr(demo, f)) for f in fields if getattr(demo, f, None) is not None}
                    if d:
                        demos.append(d)
    except Exception as exc:
        print(f"[dspy-offline] Warning: prompt extraction failed: {exc}")
    return instruction, demos


def _export_optimized_prompts(
    compiled_module: Any,
    output_dir: Path,
    run_id: str,
    validate_compiled: Any = None,
) -> Dict[str, Any]:
    """Write optimized instructions, demos, and a human-readable report."""
    output_dir.mkdir(parents=True, exist_ok=True)
    exported: List[str] = []

    def _write(path: Path, text: str) -> None:
        path.write_text(text, encoding="utf-8")
        exported.append(str(path))

    gen_instruction, gen_demos = _extract_predictor_prompts(
        compiled_module, ["diagram_type", "generation_context", "mermaid_code", "reasoning"]
    )
    if gen_instruction:
        _write(output_dir / f"{run_id}_generation_instruction.txt", gen_instruction)
    if gen_demos:
        _write(output_dir / f"{run_id}_generation_demos.json",
               json.dumps(gen_demos, indent=2, ensure_ascii=False))

    val_instruction, val_demos = "", []
    if validate_compiled is not None:
        val_instruction, val_demos = _extract_predictor_prompts(
            validate_compiled, ["diagram_type", "validation_context", "corrected_diagram"]
        )
        if val_instruction:
            _write(output_dir / f"{run_id}_validation_instruction.txt", val_instruction)
        if val_demos:
            _write(output_dir / f"{run_id}_validation_demos.json",
                   json.dumps(val_demos, indent=2, ensure_ascii=False))

    sep, thin = "=" * 72, "-" * 72
    lines = [
        sep, "DSPy Optimization Report", f"Run ID : {run_id}", sep, "",
        "SECTION 1 - GENERATION PROMPT", thin,
        f"Instruction ({len(gen_instruction)} chars):", "",
        gen_instruction or "(no instruction extracted)", "",
        f"Few-shot demos: {len(gen_demos)}",
    ]
    for i, d in enumerate(gen_demos[:3], 1):
        lines += [
            f"  Demo {i}: diagram_type={d.get('diagram_type', '?')}",
            f"    context  (first 120): {d.get('generation_context', '')[:120]}",
            f"    mermaid  (first 120): {d.get('mermaid_code', '')[:120]}",
        ]
    if len(gen_demos) > 3:
        lines.append(f"  ... ({len(gen_demos) - 3} more in generation_demos.json)")

    lines += ["", "SECTION 2 - VALIDATION PROMPT", thin]
    if validate_compiled is None:
        lines.append("(not optimized in this run -- re-run with more trace data)")
    else:
        lines += [
            f"Instruction ({len(val_instruction)} chars):", "",
            val_instruction or "(no instruction extracted)", "",
            f"Few-shot demos: {len(val_demos)}",
        ]
        for i, d in enumerate(val_demos[:3], 1):
            lines += [
                f"  Demo {i}: diagram_type={d.get('diagram_type', '?')}",
                f"    context   (first 120): {d.get('validation_context', '')[:120]}",
                f"    corrected (first 120): {d.get('corrected_diagram', '')[:120]}",
            ]
        if len(val_demos) > 3:
            lines.append(f"  ... ({len(val_demos) - 3} more in validation_demos.json)")

    lines += [
        "", "SECTION 3 - HOW TO APPLY", thin,
        "Generation instruction:",
        f"  -> Copy {run_id}_generation_instruction.txt",
        "  -> Replace build_system_prompt() / UMLGenerateSignature docstring in",
        "     app/agents/DocSynthesizer/UMLDiagramAgent/prompts/prompts.py",
        "", "Few-shot demos:",
        f"  -> Load {run_id}_generation_demos.json as few-shot examples",
        "     in build_generation_prompt().",
        "", "Validation instruction (if present):",
        f"  -> Copy {run_id}_validation_instruction.txt",
        "  -> Replace UMLValidateSignature docstring in prompts/prompts.py.",
        "", sep,
    ]
    _write(output_dir / f"{run_id}_optimization_report.txt", "\n".join(lines))

    print(f"\n[dspy-offline] === Export ===")
    print(f"[dspy-offline] Generation: {len(gen_instruction)} chars, {len(gen_demos)} demos")
    if validate_compiled is not None:
        print(f"[dspy-offline] Validation: {len(val_instruction)} chars, {len(val_demos)} demos")
    for f in exported:
        print(f"  -> {f}")

    return {
        "generation_instruction_chars": len(gen_instruction),
        "generation_demo_count": len(gen_demos),
        "validation_instruction_chars": len(val_instruction),
        "validation_demo_count": len(val_demos),
        "exported_files": exported,
    }


# -- Core optimizer -------------------------------------------------------

def run_dspy_optimization(
    examples: List[UMLExample],
    output_dir: Path,
    run_id: str,
    allow_weak_labels: bool = False,
    allow_single_project: bool = False,
    dev_project_id: str = "",
    optimizer_name: str = "gepa",
    validate_examples: Optional[List[UMLValidateExample]] = None,
    metric_name: str = "hybrid",
) -> Dict[str, Any]:
    """Run DSPy optimization on real UML agent prompts and export results."""

    # Phase 1: labeled records
    labeled_records: List[Dict[str, str]] = []
    for ex in sorted(examples, key=lambda e: (e.project_id, e.source_timestamp, e.diagram_type)):
        target = ex.gold_mermaid or (ex.candidate_mermaid if allow_weak_labels else None)
        if target:
            labeled_records.append({
                "project_id": ex.project_id,
                "diagram_type": ex.diagram_type,
                "system_prompt": ex.system_prompt,
                "generation_context": ex.generation_context,
                "mermaid_code": target,
                "label_quality": ex.label_quality,
            })

    if len(labeled_records) < 2:
        return {
            "status": "skipped",
            "reason": f"Not enough labeled examples ({len(labeled_records)}). Need >=2.",
        }

    # Phase 2: train/dev split
    by_project: Dict[str, List[Dict[str, str]]] = {}
    for s in labeled_records:
        by_project.setdefault(s["project_id"], []).append(s)
    project_ids = sorted(by_project.keys())

    if len(project_ids) < 2:
        if not allow_single_project:
            return {
                "status": "skipped",
                "reason": "Only one project. Use --allow-single-project for exploratory runs.",
            }
        train_records, dev_records = labeled_records[:-1], labeled_records[-1:]
        selected_dev_project = project_ids[0]
        split_strategy = "single_project_fallback"
    else:
        selected_dev_project = dev_project_id.strip() or project_ids[-1]
        if selected_dev_project not in by_project:
            return {"status": "skipped", "reason": f"Dev project '{selected_dev_project}' not found."}
        dev_records = by_project[selected_dev_project]
        train_records = [s for pid, samples in by_project.items() if pid != selected_dev_project for s in samples]
        split_strategy = "holdout_project"

    if not train_records or not dev_records:
        return {"status": "skipped", "reason": "Empty train/dev split."}

    # Phase 3: configure DSPy LM
    try:
        dspy = importlib.import_module("dspy")
    except Exception as exc:
        return {"status": "skipped", "reason": f"DSPy import failed: {exc}"}

    api_key = os.getenv("LLM_OPENROUTER_API_KEY") or os.getenv("OPENROUTER_API_KEY")
    if not api_key:
        return {"status": "skipped", "reason": "OPENROUTER_API_KEY not set"}

    model = os.getenv("OPENROUTER_EVAL_MODEL", "google/gemini-2.0-flash-001").strip('"')
    try:
        dspy.configure(lm=dspy.LM(
            model=f"openai/{model}",
            api_base="https://openrouter.ai/api/v1",
            api_key=api_key,
            temperature=0.2,
            max_tokens=4096,
        ))
    except Exception as exc:
        return {"status": "failed", "reason": f"DSPy LM config failed: {exc}"}

    # Phase 3b: resolve metric function now that dspy.configure() has been called
    _METRIC_NAMES = {"gold", "llm_judge", "hybrid"}
    effective_metric_name = metric_name if metric_name in _METRIC_NAMES else "hybrid"
    if effective_metric_name == "llm_judge":
        active_metric = make_llm_judge_metric()
        print(f"[dspy-offline] Metric: LLM-as-a-Judge (zero-shot, no gold required)")
    elif effective_metric_name == "hybrid":
        active_metric = make_hybrid_metric()
        print(f"[dspy-offline] Metric: Hybrid (gold comparison for high-quality labels, LLM judge for weak labels)")
    else:
        active_metric = gold_comparison_metric
        print(f"[dspy-offline] Metric: Gold comparison (entity overlap)")

    # Phase 4: DSPy signature + module
    representative_system = train_records[0]["system_prompt"] or (
        "You are the UML Diagram Agent. Generate a syntactically valid "
        "Mermaid.js diagram grounded entirely in the provided repository context. "
        "Output ONLY a fenced Mermaid code block."
    )

    class UMLDiagramGenerate(dspy.Signature):
        __doc__ = representative_system
        diagram_type: str = dspy.InputField(desc="Diagram type: class, sequence, or architecture")
        generation_context: str = dspy.InputField(
            desc="Full generation context: spec, repo overview, KG chunks, and constraints."
        )
        mermaid_code: str = dspy.OutputField(
            desc="Complete fenced Mermaid code block grounded in the context. No prose."
        )

    class UMLDiagramModule(dspy.Module):
        def __init__(self):
            super().__init__()
            self.generate = dspy.ChainOfThought(UMLDiagramGenerate)

        def forward(self, diagram_type: str, generation_context: str):
            return self.generate(diagram_type=diagram_type, generation_context=generation_context)

    # Phase 5: DSPy examples
    def _make_examples(records):
        return [
            dspy.Example(
                project_id=s["project_id"],
                diagram_type=s["diagram_type"],
                generation_context=s["generation_context"],
                mermaid_code=s["mermaid_code"],
                label_quality=s.get("label_quality", "weak"),
            ).with_inputs("diagram_type", "generation_context")
            for s in records
        ]

    trainset = _make_examples(train_records)
    devset = _make_examples(dev_records)
    print(f"\n[dspy-offline] Train={len(trainset)}, Dev={len(devset)}, "
          f"split={split_strategy}, optimizer={optimizer_name}")

    # Phase 6: optimization with fallback chain
    teleprompt = importlib.import_module("dspy.teleprompt")
    optimization_method = "fallback_unoptimized"
    compiled = UMLDiagramModule()

    if optimizer_name == "gepa":
        try:
            reflection_lm = dspy.LM(
                model=f"openai/{model}", api_base="https://openrouter.ai/api/v1",
                api_key=api_key, temperature=1.0, max_tokens=8192,
            )
            compiled = getattr(teleprompt, "GEPA")(
                metric=active_metric, auto="light", reflection_lm=reflection_lm,
            ).compile(UMLDiagramModule(), trainset=trainset, valset=devset)
            optimization_method = "GEPA"
            print("[dspy-offline] GEPA compilation succeeded")
        except Exception as exc:
            print(f"[dspy-offline] GEPA failed ({exc}), falling back to MIPROv2")
            optimizer_name = "mipro"

    if optimizer_name == "mipro":
        try:
            compiled = getattr(teleprompt, "MIPROv2")(
                metric=active_metric, auto="light",
                max_bootstrapped_demos=2, max_labeled_demos=2, verbose=True,
            ).compile(UMLDiagramModule(), trainset=trainset, valset=devset,
                      max_bootstrapped_demos=2, max_labeled_demos=2)
            optimization_method = "MIPROv2"
            print("[dspy-offline] MIPROv2 compilation succeeded")
        except Exception as exc:
            print(f"[dspy-offline] MIPROv2 failed ({exc}), falling back to BootstrapFewShot")
            optimizer_name = "bootstrap"

    if optimizer_name == "bootstrap":
        try:
            compiled = getattr(teleprompt, "BootstrapFewShot")(
                metric=active_metric, max_bootstrapped_demos=2, max_labeled_demos=2,
            ).compile(UMLDiagramModule(), trainset=trainset)
            optimization_method = "BootstrapFewShot"
            print("[dspy-offline] BootstrapFewShot compilation succeeded")
        except Exception as exc:
            print(f"[dspy-offline] BootstrapFewShot failed ({exc}), using unoptimized module")

    # Phase 7: dev evaluation
    print("\n[dspy-offline] === Dev Evaluation ===")
    dev_results: List[Dict[str, Any]] = []
    for sample in devset:
        try:
            pred = compiled(diagram_type=sample.diagram_type, generation_context=sample.generation_context)
            output_text = str(getattr(pred, "mermaid_code", ""))
            reasoning = str(getattr(pred, "reasoning", ""))
        except Exception as exc:
            output_text, reasoning = f"[ERROR: {exc}]", ""

        gold_score, _ = _score_mermaid_comparison(str(sample.mermaid_code), output_text, sample.diagram_type)
        gold_e = {e.lower() for e in _extract_mermaid_entities(str(sample.mermaid_code))}
        pred_e = {e.lower() for e in _extract_mermaid_entities(output_text)}
        common_e = gold_e & pred_e
        entity_recall = len(common_e) / max(len(gold_e), 1)
        entity_precision = len(common_e) / max(len(pred_e), 1)

        # Compute LLM judge score for the dev eval when not running pure gold metric
        judge_score: Optional[float] = None
        if effective_metric_name in ("llm_judge", "hybrid"):
            try:
                raw = active_metric(
                    sample,
                    type("_P", (), {"mermaid_code": output_text})(),
                )
                judge_score = round(float(raw) if isinstance(raw, (int, float)) else
                                    float(getattr(raw, "score", 0.0)), 4)
            except Exception:
                pass

        # Primary score for logging: prefer judge score; fall back to gold comparison
        score = judge_score if judge_score is not None else gold_score
        label_quality = str(getattr(sample, "label_quality", "?"))
        dev_result: Dict[str, Any] = {
            "project_id": str(getattr(sample, "project_id", "unknown")),
            "diagram_type": sample.diagram_type,
            "label_quality": label_quality,
            "score": round(score, 4),
            "gold_comparison_score": round(gold_score, 4),
            "entity_recall": round(entity_recall, 4),
            "entity_precision": round(entity_precision, 4),
            "missed_entities": sorted(gold_e - pred_e)[:20],
            "invented_entities": sorted(pred_e - gold_e)[:20],
            "reasoning_preview": reasoning[:500],
            "output_preview": output_text[:1000],
        }
        if judge_score is not None:
            dev_result["llm_judge_score"] = judge_score
        dev_results.append(dev_result)
        judge_info = f"  judge={judge_score:.3f}" if judge_score is not None else ""
        print(f"  {sample.diagram_type}: score={score:.3f}  "
              f"recall={entity_recall:.2f}  precision={entity_precision:.2f}{judge_info}")

    # Phase 8: validation prompt optimization
    compiled_validate = None
    if validate_examples and len(validate_examples) >= 2:
        print(f"\n[dspy-offline] === Validation Prompt Optimization "
              f"({len(validate_examples)} examples) ===")

        class UMLValidateSignature(dspy.Signature):
            """Review the Mermaid diagram draft against the retrieved context. Fix syntax errors, remove invented elements, and return only the corrected diagram. Output ONLY a fenced Mermaid code block -- no prose."""
            diagram_type: str = dspy.InputField(desc="Diagram type: class, sequence, or architecture")
            validation_context: str = dspy.InputField(
                desc="Reviewer rules, draft diagram, and retrieved context"
            )
            corrected_diagram: str = dspy.OutputField(
                desc="Corrected ```mermaid ... ``` block. No prose."
            )

        class UMLValidateModule(dspy.Module):
            def __init__(self):
                super().__init__()
                self.validate = dspy.Predict(UMLValidateSignature)

            def forward(self, diagram_type: str, validation_context: str):
                return self.validate(diagram_type=diagram_type, validation_context=validation_context)

        val_trainset = [
            dspy.Example(
                diagram_type=ex.diagram_type,
                validation_context=ex.validation_context,
                corrected_diagram=ex.corrected_diagram,
            ).with_inputs("diagram_type", "validation_context")
            for ex in validate_examples
        ]
        try:
            compiled_validate = getattr(teleprompt, "BootstrapFewShot")(
                metric=lambda ex, pred, trace=None: _heuristic_structure_score(
                    str(getattr(ex, "diagram_type", "")),
                    str(getattr(pred, "corrected_diagram", "")),
                ),
                max_bootstrapped_demos=2,
                max_labeled_demos=2,
            ).compile(UMLValidateModule(), trainset=val_trainset)
            print("[dspy-offline] Validation optimization succeeded")
        except Exception as exc:
            print(f"[dspy-offline] Validation optimization skipped: {exc}")

    # Phase 9: export
    export_info = _export_optimized_prompts(compiled, output_dir, run_id, compiled_validate)

    dev_path = output_dir / f"{run_id}_dspy_dev_results.json"
    dev_path.write_text(json.dumps(dev_results, indent=2, ensure_ascii=False), encoding="utf-8")

    avg = lambda key: round(sum(r[key] for r in dev_results) / max(len(dev_results), 1), 4)
    judge_scores_present = [r["llm_judge_score"] for r in dev_results if "llm_judge_score" in r]
    avg_judge = round(sum(judge_scores_present) / max(len(judge_scores_present), 1), 4) if judge_scores_present else None
    summary_out: Dict[str, Any] = {
        "status": "ok",
        "optimization_method": optimization_method,
        "metric_name": effective_metric_name,
        "split_strategy": split_strategy,
        "dev_project_id": selected_dev_project,
        "project_count": len(project_ids),
        "train_count": len(trainset),
        "dev_count": len(devset),
        "dev_results_path": str(dev_path),
        "avg_score": avg("score"),
        "avg_gold_comparison_score": avg("gold_comparison_score"),
        "avg_entity_recall": avg("entity_recall"),
        "avg_entity_precision": avg("entity_precision"),
        "export": export_info,
    }
    if avg_judge is not None:
        summary_out["avg_llm_judge_score"] = avg_judge
    return summary_out


# -- CLI ------------------------------------------------------------------

def main() -> int:
    parser = argparse.ArgumentParser(description="Offline DSPy optimizer for UML prompts")
    parser.add_argument("--artifacts-dir", default=str(DEFAULT_ARTIFACTS_DIR))
    parser.add_argument("--project-id", default="nn_project")
    parser.add_argument("--gold-dir", default="")
    parser.add_argument("--projects-manifest", default="",
                        help="JSON array: [{project_id, artifacts_dir, gold_dir?}]")
    parser.add_argument("--auto-discover", action="store_true",
                        help="Scan --artifacts-dir subdirs for trace files. Overrides --projects-manifest.")
    parser.add_argument("--init-gold-dir", action="store_true",
                        help="Copy latest candidates to gold-dir for manual curation")
    parser.add_argument("--build-only", action="store_true")
    parser.add_argument("--run-optimize", action="store_true")
    parser.add_argument("--optimizer", default="gepa", choices=["gepa", "mipro", "bootstrap"])
    parser.add_argument(
        "--metric",
        default="hybrid",
        choices=["gold", "llm_judge", "hybrid"],
        help=(
            "Metric to use during DSPy optimization. "
            "'gold': entity-overlap against gold diagrams (requires gold data). "
            "'llm_judge': LLM-as-a-Judge; evaluates factual alignment with the "
            "generation context — no gold data required. "
            "'hybrid' (default): uses gold comparison for high-quality labels and "
            "the LLM judge for weak / auto-generated labels."
        ),
    )
    parser.add_argument("--allow-weak-labels", action="store_true")
    parser.add_argument("--allow-single-project", action="store_true")
    parser.add_argument("--dev-project-id", default="")
    args = parser.parse_args()

    run_id = datetime.now().strftime("%Y%m%d_%H%M%S")

    try:
        sources = _load_project_sources(args)
    except Exception as exc:
        print(f"[dspy-offline] Failed to load project sources: {exc}")
        return 2

    examples, source_timestamps = build_examples(sources)
    validate_examples = build_validate_examples(sources)
    if validate_examples:
        print(f"[dspy-offline] Validation examples: {len(validate_examples)}")

    if not examples:
        print("[dspy-offline] No examples found. Run smoke tests first to generate traces.")
        return 1

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    dataset_path = export_dataset(examples, OUT_DIR, run_id)
    projects = sorted({ex.project_id for ex in examples})
    summary: Dict[str, Any] = {
        "run_id": run_id,
        "source_timestamps": source_timestamps,
        "projects": projects,
        "artifact_count": len(examples),
        "gold_count": sum(1 for ex in examples if ex.gold_mermaid),
        "dataset_path": str(dataset_path),
    }

    print(f"[dspy-offline] {len(examples)} examples from {len(projects)} project(s) "
          f"(gold: {summary['gold_count']}, weak: {len(examples) - summary['gold_count']})")

    if args.init_gold_dir:
        by_project: Dict[str, List[UMLExample]] = {}
        for ex in examples:
            by_project.setdefault(ex.project_id, []).append(ex)
        init_result = {}
        for source in sources:
            if source.project_id not in by_project or not source.gold_dir:
                continue
            ts = source_timestamps.get(source.project_id, run_id)
            init_result[source.project_id] = init_gold_templates(
                by_project[source.project_id], source.gold_dir, ts, source.project_id,
            )
        if not init_result:
            print("[dspy-offline] --init-gold-dir: no project had a configured gold_dir")
            return 2
        summary["gold_init"] = init_result
        print(json.dumps(init_result, indent=2))

    if args.build_only and not args.run_optimize:
        summary["status"] = "build_only"
        (OUT_DIR / f"{run_id}_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return 0

    if args.run_optimize:
        result = run_dspy_optimization(
            examples, OUT_DIR, run_id,
            allow_weak_labels=args.allow_weak_labels,
            allow_single_project=args.allow_single_project,
            dev_project_id=args.dev_project_id,
            optimizer_name=args.optimizer,
            validate_examples=validate_examples,
            metric_name=args.metric,
        )
        summary["optimization"] = result
        (OUT_DIR / f"{run_id}_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") in {"ok", "skipped"} else 2

    summary["status"] = "no_action"
    (OUT_DIR / f"{run_id}_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
