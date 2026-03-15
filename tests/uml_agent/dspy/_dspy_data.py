"""Data models, IO helpers, and example builders for offline DSPy optimization."""
from __future__ import annotations

import argparse
import json
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_ARTIFACTS_DIR = PROJECT_ROOT / "tests" / "artifacts" / "uml"
OUT_DIR = PROJECT_ROOT / "tests" / "artifacts" / "uml" / "dspy"

DIAGRAM_TYPES = ["class", "sequence", "architecture"]


@dataclass
class ProjectSource:
    project_id: str
    artifacts_dir: Path
    gold_dir: Optional[Path]


@dataclass
class UMLExample:
    """One training/eval example mirroring a real agent generation call."""
    project_id: str
    diagram_type: str
    system_prompt: str        # build_system_prompt() output
    generation_context: str  # build_generation_prompt() output (user msg)
    candidate_mermaid: str
    gold_mermaid: Optional[str]
    label_source: str
    label_quality: str
    source_timestamp: str


@dataclass
class UMLValidateExample:
    """Training example for the validation/correction step."""
    project_id: str
    diagram_type: str
    validation_context: str  # full validation system message
    corrected_diagram: str   # final saved diagram
    source_timestamp: str


# ── IO helpers ────────────────────────────────────────────────────────

def _read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_path(raw_path: str) -> Path:
    path = Path(raw_path)
    return path if path.is_absolute() else PROJECT_ROOT / path


def _extract_ts(path: Path) -> str:
    """Extract a stable prefix from a trace filename for diagram file lookup.

    Old format: ``20260303_204548_trace_*.json``  → returns ``"20260303_204548"``
    New format: ``{Project}_{scope}_trace.json``  → returns the scope token,
    e.g. ``"full_3types"``, ``"class_focused"``, ``"arch_layered"``,
    ``"sequence_flows"``.  The scope is always the last 2 underscore-delimited
    words before the ``_trace`` suffix.
    """
    # Old timestamp prefix
    m = re.match(r"^(\d{8}_\d{6})_", path.name)
    if m:
        return m.group(1)
    # New format: {ProjectName}_{word1}_{word2}_trace.json
    stem = path.stem  # e.g. "Test_fuzzy_logic_full_3types_trace"
    if stem.endswith("_trace"):
        inner = stem[:-6]  # strip "_trace" → "Test_fuzzy_logic_full_3types"
        # 2-word scope (e.g. full_3types, class_focused, arch_layered, sequence_flows)
        parts = inner.rsplit("_", 2)
        if len(parts) == 3:
            return f"{parts[1]}_{parts[2]}"
        # 1-word scope fallback
        parts1 = inner.rsplit("_", 1)
        if len(parts1) == 2:
            return parts1[1]
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def _find_best_trace_file(artifacts_dir: Path) -> Optional[Path]:
    """Return the most recent trace file, preferring full-coverage traces.

    Pattern priority (highest first):
    1. New format full-coverage: ``*_full_3types_trace.json``
    2. Old format full-coverage: ``*_trace_all_3_types.json``
    3. Old format scoped:        ``*_trace_*_full_3types.json``
    4. Old format any:           ``*_trace_*.json``
    5. New format any scope:     ``*_trace.json``
    """
    for pattern in [
        "*_full_3types_trace.json",
        "*_trace_all_3_types.json",
        "*_trace_*_full_3types.json",
        "*_trace_*.json",
        "*_trace.json",
    ]:
        matches = sorted(artifacts_dir.glob(pattern))
        if matches:
            return matches[-1]
    return None


def _extract_generation_prompts(
    trace_events: List[Dict[str, Any]],
) -> Dict[str, Dict[str, str]]:
    """Return {diagram_type: {"system": ..., "user": ...}} from generation-phase events."""
    by_type: Dict[str, Dict[str, str]] = {}
    for event in trace_events:
        if event.get("phase") != "generation" or event.get("event_type") != "llm_prompt":
            continue
        key = event.get("diagram_key", "")
        payload = event.get("data", {})
        messages = payload.get("messages", []) if isinstance(payload, dict) else []
        if not isinstance(messages, list):
            continue
        system_msgs = [m for m in messages if isinstance(m, dict) and m.get("role") == "system"]
        user_msgs = [m for m in messages if isinstance(m, dict) and m.get("role") == "user"]
        if not user_msgs:
            continue
        by_type[key] = {
            "system": system_msgs[-1].get("content", "") if system_msgs else "",
            "user": user_msgs[-1].get("content", ""),
        }
    return by_type


def _extract_validation_prompts(
    trace_events: List[Dict[str, Any]],
) -> Dict[str, str]:
    """Return {diagram_key: system_message} from validation-phase events."""
    by_type: Dict[str, str] = {}
    for event in trace_events:
        if event.get("phase") != "validation" or event.get("event_type") != "llm_prompt":
            continue
        key = event.get("diagram_key", "")
        payload = event.get("data", {})
        messages = payload.get("messages", []) if isinstance(payload, dict) else []
        if not isinstance(messages, list):
            continue
        system_msgs = [m for m in messages if isinstance(m, dict) and m.get("role") == "system"]
        if system_msgs and key:
            by_type[key] = system_msgs[-1].get("content", "")
    return by_type


def _load_generated_mermaid(artifacts_dir: Path, ts: str, diagram_type: str) -> Optional[str]:
    exact = artifacts_dir / f"{ts}_{diagram_type}.md"
    if exact.exists():
        return exact.read_text(encoding="utf-8")
    matches = sorted(artifacts_dir.glob(f"{ts}_*_{diagram_type}.md"))
    return matches[0].read_text(encoding="utf-8") if matches else None


def _load_gold_mermaid(gold_dir: Optional[Path], ts: str, diagram_type: str) -> Optional[str]:
    if not gold_dir:
        return None
    for path in [
        gold_dir / f"{ts}_{diagram_type}.md",
        gold_dir / f"{diagram_type}.md",
        gold_dir / f"gold_{diagram_type}.md",
    ]:
        if path.exists():
            return path.read_text(encoding="utf-8")
    return None


# ── Project source discovery ──────────────────────────────────────────

def _discover_project_sources_auto(artifacts_dir: Path) -> List[ProjectSource]:
    """Scan for project subdirectories with trace files."""
    SKIP_DIRS = {"gold", "dspy", "1", "2", "3", "4", "5"}
    shared_gold = artifacts_dir / "gold"
    sources: List[ProjectSource] = []

    if _find_best_trace_file(artifacts_dir):
        sources.append(ProjectSource(
            project_id="root",
            artifacts_dir=artifacts_dir,
            gold_dir=shared_gold if shared_gold.exists() else None,
        ))

    for subdir in sorted(artifacts_dir.iterdir()):
        if not subdir.is_dir() or subdir.name in SKIP_DIRS:
            continue
        if not _find_best_trace_file(subdir):
            continue
        repo_gold = subdir / "gold"
        sources.append(ProjectSource(
            project_id=subdir.name,
            artifacts_dir=subdir,
            gold_dir=repo_gold if repo_gold.exists() else (shared_gold if shared_gold.exists() else None),
        ))

    if sources:
        print(f"[dspy-offline] auto-discover: {len(sources)} project source(s): "
              + ", ".join(s.project_id for s in sources))
    else:
        print(f"[dspy-offline] auto-discover: no trace files found under {artifacts_dir}")
    return sources


def _load_project_sources(args: argparse.Namespace) -> List[ProjectSource]:
    if getattr(args, "auto_discover", False):
        return _discover_project_sources_auto(_resolve_path(args.artifacts_dir))

    if args.projects_manifest:
        manifest_path = _resolve_path(args.projects_manifest)
        payload = _read_json(manifest_path)
        if not isinstance(payload, list):
            raise ValueError("projects-manifest must be a JSON array")
        sources: List[ProjectSource] = []
        for item in payload:
            if not isinstance(item, dict):
                continue
            project_id = str(item.get("project_id", "")).strip()
            artifacts_dir_raw = str(item.get("artifacts_dir", "")).strip()
            gold_dir_raw = str(item.get("gold_dir", "")).strip()
            if not project_id or not artifacts_dir_raw:
                continue
            sources.append(ProjectSource(
                project_id=project_id,
                artifacts_dir=_resolve_path(artifacts_dir_raw),
                gold_dir=_resolve_path(gold_dir_raw) if gold_dir_raw else None,
            ))
        if not sources:
            raise ValueError("projects-manifest did not produce any valid project source")
        return sources

    return [ProjectSource(
        project_id=args.project_id,
        artifacts_dir=_resolve_path(args.artifacts_dir),
        gold_dir=_resolve_path(args.gold_dir) if args.gold_dir else None,
    )]


# ── Example builders ──────────────────────────────────────────────────

def _build_examples_for_source(source: ProjectSource) -> Tuple[List[UMLExample], str]:
    trace_path = _find_best_trace_file(source.artifacts_dir)
    if not trace_path:
        return [], ""
    ts = _extract_ts(trace_path)
    prompts_by_type = _extract_generation_prompts(_read_json(trace_path))
    examples: List[UMLExample] = []
    for diagram_type in DIAGRAM_TYPES:
        prompts = prompts_by_type.get(diagram_type, {})
        system_prompt = prompts.get("system", "").strip()
        user_prompt = prompts.get("user", "").strip()
        candidate = _load_generated_mermaid(source.artifacts_dir, ts, diagram_type)
        if not user_prompt or not candidate:
            continue
        gold = _load_gold_mermaid(source.gold_dir, ts, diagram_type)
        examples.append(UMLExample(
            project_id=source.project_id,
            diagram_type=diagram_type,
            system_prompt=system_prompt,
            generation_context=user_prompt,
            candidate_mermaid=candidate,
            gold_mermaid=gold,
            label_source="gold" if gold else "artifact_candidate",
            label_quality="high" if gold else "weak",
            source_timestamp=ts,
        ))
    return examples, ts


def build_examples(sources: List[ProjectSource]) -> Tuple[List[UMLExample], Dict[str, str]]:
    all_examples: List[UMLExample] = []
    source_timestamps: Dict[str, str] = {}
    for source in sources:
        examples, ts = _build_examples_for_source(source)
        if examples:
            all_examples.extend(examples)
            source_timestamps[source.project_id] = ts
    return all_examples, source_timestamps


def _build_validate_examples_for_source(source: ProjectSource) -> List[UMLValidateExample]:
    trace_path = _find_best_trace_file(source.artifacts_dir)
    if not trace_path:
        return []
    ts = _extract_ts(trace_path)
    val_prompts = _extract_validation_prompts(_read_json(trace_path))
    examples: List[UMLValidateExample] = []
    for diagram_type in DIAGRAM_TYPES:
        system_prompt = val_prompts.get(diagram_type, "").strip()
        corrected = _load_generated_mermaid(source.artifacts_dir, ts, diagram_type)
        if system_prompt and corrected:
            examples.append(UMLValidateExample(
                project_id=source.project_id,
                diagram_type=diagram_type,
                validation_context=system_prompt,
                corrected_diagram=corrected,
                source_timestamp=ts,
            ))
    return examples


def build_validate_examples(sources: List[ProjectSource]) -> List[UMLValidateExample]:
    all_examples: List[UMLValidateExample] = []
    for source in sources:
        all_examples.extend(_build_validate_examples_for_source(source))
    return all_examples


# ── Dataset export + gold init ────────────────────────────────────────

def export_dataset(examples: List[UMLExample], output_dir: Path, run_id: str) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    out_path = output_dir / f"{run_id}_dataset.jsonl"
    with out_path.open("w", encoding="utf-8") as handle:
        for ex in examples:
            handle.write(json.dumps({
                "project_id": ex.project_id,
                "diagram_type": ex.diagram_type,
                "system_prompt": ex.system_prompt,
                "generation_context": ex.generation_context,
                "candidate_mermaid": ex.candidate_mermaid,
                "gold_mermaid": ex.gold_mermaid,
                "label_source": ex.label_source,
                "label_quality": ex.label_quality,
                "source_timestamp": ex.source_timestamp,
            }, ensure_ascii=False) + "\n")
    return out_path


def init_gold_templates(
    examples: List[UMLExample], gold_dir: Path, source_ts: str, project_id: str,
) -> Dict[str, Any]:
    gold_dir.mkdir(parents=True, exist_ok=True)
    created: List[str] = []
    skipped: List[str] = []
    for ex in examples:
        target = gold_dir / f"{source_ts}_{ex.diagram_type}.md"
        if target.exists():
            skipped.append(str(target))
        else:
            target.write_text(ex.candidate_mermaid, encoding="utf-8")
            created.append(str(target))
    guide = gold_dir / "README.md"
    if not guide.exists():
        guide.write_text(
            "# Curated UML Gold Labels\n\n"
            "Naming: `<timestamp>_{class,sequence,architecture}.md`\n\n"
            "Flow: `--init-gold-dir` → edit files → `--run-optimize`.",
            encoding="utf-8",
        )
    return {"project_id": project_id, "created": created, "skipped_existing": skipped, "guide": str(guide)}
