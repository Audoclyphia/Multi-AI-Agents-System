"""Pipeline tracer — full observability for the UML diagram agent.

Captures every significant event in the generation pipeline so you can
see exactly what context was retrieved, what prompts were sent, what the
LLM returned, and what the sanitizer changed.

Usage
-----
Pass an instance via ``config["configurable"]["tracer"]``.  When no
tracer is provided the pipeline behaves identically (zero overhead).

After the run, call ``tracer.dump_text()`` for a human-readable trace
or ``tracer.dump_json()`` for structured JSON.
"""
from __future__ import annotations

import json
import textwrap
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


# ── Event structure ──────────────────────────────────────────────────

@dataclass
class TraceEvent:
    """Single event in the pipeline trace."""

    timestamp: str
    elapsed_ms: float          # ms since tracer creation
    phase: str                 # e.g. "shared_retrieval", "type_retrieval", "gap_fill", "generation", "validation", "sanitization"
    diagram_key: str           # "" for shared / global steps
    event_type: str            # e.g. "tool_call", "tool_result", "llm_prompt", "llm_response", "context_check", "info"
    title: str                 # short human-readable label
    data: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "timestamp": self.timestamp,
            "elapsed_ms": round(self.elapsed_ms, 1),
            "phase": self.phase,
            "diagram_key": self.diagram_key,
            "event_type": self.event_type,
            "title": self.title,
            "data": self.data,
        }


# ── Tracer ───────────────────────────────────────────────────────────

class PipelineTracer:
    """Collects structured trace events during a pipeline run.

    Thread-safe for use from ``asyncio.gather`` (append is atomic in
    CPython for lists).
    """

    def __init__(self) -> None:
        self._events: List[TraceEvent] = []
        self._t0 = time.monotonic()

    # ── Recording ─────────────────────────────────────────────────

    def record(
        self,
        phase: str,
        event_type: str,
        title: str,
        *,
        diagram_key: str = "",
        data: Optional[Dict[str, Any]] = None,
    ) -> None:
        """Append a trace event."""
        ev = TraceEvent(
            timestamp=datetime.now(timezone.utc).strftime("%H:%M:%S.%f")[:-3],
            elapsed_ms=(time.monotonic() - self._t0) * 1000,
            phase=phase,
            diagram_key=diagram_key,
            event_type=event_type,
            title=title,
            data=data or {},
        )
        self._events.append(ev)

    # ── Convenience wrappers ──────────────────────────────────────

    def tool_call(
        self, phase: str, tool_name: str, args: Dict, *, diagram_key: str = ""
    ) -> None:
        self.record(
            phase, "tool_call", f"TOOL → {tool_name}",
            diagram_key=diagram_key,
            data={"tool": tool_name, "args": args},
        )

    def tool_result(
        self, phase: str, tool_name: str, result: str, *, diagram_key: str = ""
    ) -> None:
        self.record(
            phase, "tool_result", f"TOOL ← {tool_name}",
            diagram_key=diagram_key,
            data={"tool": tool_name, "result": result},
        )

    def llm_prompt(
        self,
        phase: str,
        messages: List[Dict[str, str]],
        *,
        diagram_key: str = "",
        label: str = "",
    ) -> None:
        """Record all messages sent to the LLM in one event."""
        self.record(
            phase, "llm_prompt", label or f"LLM prompt ({phase})",
            diagram_key=diagram_key,
            data={"messages": messages},
        )

    def llm_response(
        self,
        phase: str,
        content: str,
        *,
        diagram_key: str = "",
        label: str = "",
        tool_calls: Optional[List[Dict]] = None,
    ) -> None:
        d: Dict[str, Any] = {"content": content}
        if tool_calls:
            d["tool_calls"] = tool_calls
        self.record(
            phase, "llm_response", label or f"LLM response ({phase})",
            diagram_key=diagram_key,
            data=d,
        )

    def context_check(
        self,
        diagram_key: str,
        sufficient: bool,
        reason: str,
    ) -> None:
        self.record(
            "context_check", "context_check",
            f"Context {'SUFFICIENT' if sufficient else 'INSUFFICIENT'} for {diagram_key}",
            diagram_key=diagram_key,
            data={"sufficient": sufficient, "reason": reason},
        )

    def sanitization(
        self, diagram_key: str, before: str, after: str
    ) -> None:
        changed = before.strip() != after.strip()
        self.record(
            "sanitization", "sanitization",
            f"Sanitize {diagram_key}: {'CHANGED' if changed else 'no change'}",
            diagram_key=diagram_key,
            data={"changed": changed, "before": before, "after": after},
        )

    # ── Output ────────────────────────────────────────────────────

    @property
    def events(self) -> List[TraceEvent]:
        return list(self._events)

    def dump_json(self, indent: int = 2) -> str:
        """Full trace as JSON string."""
        return json.dumps(
            [e.to_dict() for e in self._events],
            indent=indent,
            default=str,
            ensure_ascii=False,
        )

    def dump_text(self, max_content_chars: int = 0) -> str:
        """Human-readable trace.

        Parameters
        ----------
        max_content_chars:
            Maximum characters to show for large data fields.
            0 means unlimited (show everything).
        """
        lines: List[str] = []
        lines.append("=" * 100)
        lines.append("  UML DIAGRAM AGENT — FULL PIPELINE TRACE")
        lines.append("=" * 100)

        current_phase = ""
        current_diagram = ""

        for ev in self._events:
            # Phase / diagram header
            if ev.phase != current_phase or ev.diagram_key != current_diagram:
                current_phase = ev.phase
                current_diagram = ev.diagram_key
                header = f"[{ev.phase.upper()}]"
                if ev.diagram_key:
                    header += f"  diagram={ev.diagram_key}"
                lines.append("")
                lines.append("─" * 100)
                lines.append(header)
                lines.append("─" * 100)

            # Timestamp + title
            lines.append(f"\n  ⏱ {ev.timestamp}  (+{ev.elapsed_ms:.0f}ms)  {ev.title}")

            # Data rendering
            if ev.event_type == "llm_prompt":
                for msg in ev.data.get("messages", []):
                    role = msg.get("role", "?")
                    content = msg.get("content", "")
                    lines.append(f"\n    ┌─ {role.upper()} ─────────────────────────────")
                    content_display = self._maybe_truncate(content, max_content_chars)
                    for line in content_display.split("\n"):
                        lines.append(f"    │ {line}")
                    lines.append(f"    └─{'─' * 50}")

            elif ev.event_type == "llm_response":
                content = ev.data.get("content", "")
                tool_calls = ev.data.get("tool_calls")
                lines.append(f"\n    ┌─ LLM RESPONSE ─────────────────────────────")
                content_display = self._maybe_truncate(content, max_content_chars)
                for line in content_display.split("\n"):
                    lines.append(f"    │ {line}")
                if tool_calls:
                    lines.append(f"    │")
                    lines.append(f"    │ 🔧 Tool Calls: {len(tool_calls)}")
                    for tc in tool_calls:
                        lines.append(f"    │   → {tc.get('name', '?')}({json.dumps(tc.get('args', {}), default=str)[:200]})")
                lines.append(f"    └─{'─' * 50}")

            elif ev.event_type == "tool_call":
                tool = ev.data.get("tool", "?")
                args = ev.data.get("args", {})
                args_str = json.dumps(args, indent=2, default=str)
                lines.append(f"    → {tool}")
                args_display = self._maybe_truncate(args_str, max_content_chars)
                for line in args_display.split("\n"):
                    lines.append(f"      {line}")

            elif ev.event_type == "tool_result":
                result = ev.data.get("result", "")
                lines.append(f"    ← {ev.data.get('tool', '?')}  ({len(result)} chars)")
                result_display = self._maybe_truncate(result, max_content_chars)
                for line in result_display.split("\n"):
                    lines.append(f"      {line}")

            elif ev.event_type == "context_check":
                suf = ev.data.get("sufficient", False)
                reason = ev.data.get("reason", "")
                status = "✅ SUFFICIENT" if suf else "❌ INSUFFICIENT"
                lines.append(f"    {status}")
                if reason:
                    lines.append(f"    Reason: {reason}")

            elif ev.event_type == "sanitization":
                changed = ev.data.get("changed", False)
                if changed:
                    lines.append(f"    BEFORE:")
                    before_display = self._maybe_truncate(ev.data.get("before", ""), max_content_chars)
                    for line in before_display.split("\n"):
                        lines.append(f"      {line}")
                    lines.append(f"    AFTER:")
                    after_display = self._maybe_truncate(ev.data.get("after", ""), max_content_chars)
                    for line in after_display.split("\n"):
                        lines.append(f"      {line}")
                else:
                    lines.append(f"    (no changes needed)")

            else:
                # Generic data dump
                if ev.data:
                    data_str = json.dumps(ev.data, indent=2, default=str)
                    data_display = self._maybe_truncate(data_str, max_content_chars)
                    for line in data_display.split("\n"):
                        lines.append(f"    {line}")

        lines.append("")
        lines.append("=" * 100)
        lines.append(f"  TRACE COMPLETE — {len(self._events)} events")
        lines.append("=" * 100)
        return "\n".join(lines)

    @staticmethod
    def _maybe_truncate(text: str, max_chars: int) -> str:
        """Truncate if max_chars > 0; otherwise return as-is."""
        if max_chars <= 0 or len(text) <= max_chars:
            return text
        return text[:max_chars] + f"\n... (truncated at {max_chars} chars, total {len(text)})"

    def summary(self) -> str:
        """One-paragraph overview of what happened."""
        phases = {}
        for ev in self._events:
            key = (ev.phase, ev.diagram_key)
            phases.setdefault(key, []).append(ev)

        lines = [f"Pipeline trace: {len(self._events)} events"]
        for (phase, dk), evts in phases.items():
            types = {}
            for e in evts:
                types[e.event_type] = types.get(e.event_type, 0) + 1
            parts = ", ".join(f"{v} {k}" for k, v in types.items())
            label = phase
            if dk:
                label += f"[{dk}]"
            lines.append(f"  {label}: {parts}")
        return "\n".join(lines)
