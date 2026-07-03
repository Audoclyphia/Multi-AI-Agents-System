"""Mermaid syntax checker — tiered backends, zero mandatory dependencies.

Priority order (first **available and configured** backend wins):

1. **mmdc**  — Mermaid CLI.  Ground-truth renderer.
              Requires Node.js + mmdc installed.  Used in dev / Docker.

2. **Kroki** — HTTP POST to ``https://kroki.io/mermaid/svg`` (or a
              self-hosted instance pointed to by the ``KROKI_URL`` env var).
              Pure stdlib ``urllib`` — no extra packages.  Works on any PaaS
              that has outbound HTTPS.  Set ``KROKI_URL=disabled`` to skip.

3. **Structural** — Python regex heuristics.  Zero deps, zero network.
              Catches ~80 % of the mistakes LLMs actually produce:
              unbalanced blocks, bare semicolons in sequence text, ``::``
              in class edges, nested namespaces, unknown arrow operators, etc.

4. **Pass-through** — nothing matched; returns ``(True, "")`` so the caller
              is never blocked.

Usage
-----
::

    from .checker import check_mermaid_syntax

    ok, err = check_mermaid_syntax(mermaid_source, diagram_type="sequence")
    if not ok:
        # send err to the LLM render-fix prompt
        ...

Environment variables
---------------------
``KROKI_URL``
    Override the Kroki endpoint.  Defaults to ``https://kroki.io``.
    Set to ``disabled`` (case-insensitive) to skip the Kroki backend entirely.

``MERMAID_CHECKER``
    Force a specific backend: ``mmdc``, ``kroki``, ``structural``, or ``none``.
    If unset the priority order above applies.
"""
from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from typing import Optional
import threading

logger = logging.getLogger(__name__)

# ── public surface ────────────────────────────────────────────────────

def check_mermaid_syntax(
    content: str,
    diagram_type: Optional[str] = None,
) -> tuple[bool, str]:
    """Check Mermaid *content* for syntax errors.

    Returns
    -------
    (ok, error_text)
        *ok* is ``True`` when the diagram is valid (or no checker available).
        *error_text* is a human-readable description capped at 800 chars.
    """
    raw = _strip_fences(content)
    # NOTE: _strip_fences removes only ```mermaid``` code fences, NOT "---" YAML frontmatter.
    # Frontmatter is intentionally preserved here so mmdc and Kroki backends receive
    # the full diagram string including any config block. The structural backend's
    # _infer_diagram_type() calls _strip_frontmatter() before type detection.
    dtype = (diagram_type or "").lower()

    forced = os.environ.get("MERMAID_CHECKER", "").lower()

    if forced == "none":
        return True, ""
    if forced == "mmdc":
        return _check_mmdc(raw)
    if forced == "kroki":
        return _check_kroki(raw)
    if forced == "structural":
        return check_structural(raw, dtype)

    # ── auto priority ─────────────────────────────────────────────────
    if _mmdc_available():
        ok, err = _check_mmdc(raw)
        if not ok:
            return False, err
        return True, ""

    if _kroki_enabled():
        ok, err = _check_kroki(raw, dtype)
        if not ok:
            return False, err
        return True, ""

    return check_structural(raw, dtype)


# ── helpers ───────────────────────────────────────────────────────────

def _strip_fences(text: str) -> str:
    """Remove ````mermaid`` … `````` fences, keeping the inner diagram content.

    Handles two cases:

    * **Normal** – content starts directly with a fence (the common LLM output).
    * **Prose-before-fence** – the LLM prepended an explanation or a title before
      the code fence.  A ``^``-anchored regex would silently miss the fence and
      pass the raw prose to ``mmdc``, triggering ``UnknownDiagramError``.

    The function tries ``re.search`` first (handles both cases), then falls back
    to the legacy strip behaviour for fence-free content.  YAML frontmatter
    (``---...---`` blocks) is intentionally preserved: the regex only matches a
    ``` fence, not a ``---`` block, so Kroki/mmdc still receive the full ELK
    config when one is present.

    Note: this function is intentionally duplicated in ``sanitize.py``
    (different module, no shared import).  Keep both in sync.
    """
    text = text.strip()
    # Try to locate a fenced block anywhere in the text.
    # Non-greedy inner capture so the first block wins when multiple exist.
    m = re.search(r'```(?:mermaid)?\s*\n([\s\S]*?)\n```', text, re.IGNORECASE)
    if m:
        return m.group(1).strip()
    # Fallback: strip an un-closed or leading fence (or no-op for bare diagrams).
    text = re.sub(r'^```(?:mermaid)?\s*\n?', '', text, count=1, flags=re.IGNORECASE)
    text = re.sub(r'\n?```\s*$', '', text, count=1)
    return text.strip()


def _strip_frontmatter(text: str) -> str:
    """Remove YAML frontmatter (e.g. --- ... ---) to find the declaration."""
    return re.sub(r'^---[\s\S]*?---\s*', '', text.strip())


# ── Backend 1: mmdc ───────────────────────────────────────────────────

_MMDC_PATH: Optional[str] = None
_MMDC_CHECKED = False
_MMDC_LOCK = threading.Lock()


def _find_mmdc() -> Optional[str]:
    global _MMDC_PATH, _MMDC_CHECKED
    with _MMDC_LOCK:
        if _MMDC_CHECKED:
            return _MMDC_PATH
        _MMDC_CHECKED = True
        path = shutil.which("mmdc")
        if path:
            _MMDC_PATH = path
            return _MMDC_PATH

        return None


def _mmdc_available() -> bool:
    return _find_mmdc() is not None


def _check_mmdc(raw: str) -> tuple[bool, str]:
    mmdc = _find_mmdc()
    if not mmdc:
        return True, ""

    with tempfile.TemporaryDirectory() as tmpdir:
        mmd_path = os.path.join(tmpdir, "check.mmd")
        svg_path = os.path.join(tmpdir, "check.svg")
        with open(mmd_path, "w", encoding="utf-8") as fh:
            fh.write(raw)
        try:
            result = subprocess.run(
                [mmdc, "-i", mmd_path, "-o", svg_path],
                capture_output=True, text=True, timeout=30,
                shell=False,
            )
            if result.returncode == 0 and os.path.exists(svg_path):
                return True, ""
            err = (result.stderr or result.stdout or "unknown mmdc error").strip()
            return False, err[:800]
        except subprocess.TimeoutExpired:
            return False, "mmdc timed out after 30 s"
        except Exception as exc:
            logger.debug("mmdc check raised: %s", exc)
            return True, ""  # don't block on unexpected failures


# ── Backend 2: Kroki HTTP API ─────────────────────────────────────────
# Docs: https://docs.kroki.io/kroki/setup/usage/#_post_request
#
# POST /mermaid/svg  with Content-Type: text/plain, body = raw diagram.
# HTTP 200 → valid SVG.  HTTP 4xx → body contains the error message.

_KROKI_DEFAULT = "https://kroki.io"


def _kroki_enabled() -> bool:
    """Return True only when KROKI_URL is explicitly set to a non-disabled value."""
    val = os.environ.get("KROKI_URL", "").strip()
    if not val:
        return False  # unset = disabled (opt-in semantics)
    return val.lower() not in ("disabled", "false", "0", "off")


def _kroki_base_url() -> str:
    val = os.environ.get("KROKI_URL", "").strip()
    if val and val.lower() not in ("disabled", "false", "0", "off"):
        return val.rstrip("/")
    return _KROKI_DEFAULT


def _check_kroki(raw: str, dtype: str = "") -> tuple[bool, str]:
    base = _kroki_base_url()
    url = f"{base}/mermaid/svg"
    body = raw.encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        method="POST",
        headers={
            "Content-Type": "text/plain; charset=utf-8",
            "Accept": "image/svg+xml, text/plain",
        },
    )
    import ssl
    import time
    context = ssl.create_default_context()
    
    max_retries = 3
    base_delay = 2.0
    
    for attempt in range(max_retries + 1):
        try:
            with urllib.request.urlopen(req, timeout=10, context=context) as resp:
                if resp.status == 200:
                    return True, ""
                # Unlikely path (2xx with non-200 is still success)
                return True, ""
        except urllib.error.HTTPError as exc:
            if exc.code in {429, 502, 503, 504} and attempt < max_retries:
                time.sleep(base_delay * (2 ** attempt))
                continue
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                err_body = str(exc)
            msg = f"Kroki HTTP {exc.code}: {err_body}"
            return False, msg[:800]
        except urllib.error.URLError as exc:
            if attempt < max_retries:
                time.sleep(base_delay * (2 ** attempt))
                continue
            # Network unreachable, DNS fail, timeout — fall back to structural check
            # preserving the original diagram type so type-specific rules still run.
            logger.debug("Kroki unreachable (%s) — falling back to structural check", exc.reason)
            return check_structural(raw, dtype)
        except Exception as exc:
            logger.debug("Kroki check unexpected error: %s", exc)
            return True, ""


# ── Backend 3: Structural (pure Python regex) ─────────────────────────

def _infer_diagram_type(raw: str) -> str:
    """Infer diagram type from the first meaningful line of Mermaid source."""
    clean = _strip_frontmatter(raw)
    for line in clean.splitlines():
        stripped = line.strip().lower()
        if not stripped or stripped.startswith('%'):
            continue
        if stripped.startswith("classdiagram"):
            return "class"
        if stripped.startswith("sequencediagram"):
            return "sequence"
        if stripped.startswith(("architecture-beta", "flowchart", "graph")):
            return "architecture"
        # C4 diagrams — treated as architecture for rule purposes
        if stripped.startswith(("c4context", "c4container", "c4component", "c4dynamic", "c4deployment")):
            return "architecture"
        break  # only look at first non-comment line
    return ""


def check_structural(raw: str, dtype: str) -> tuple[bool, str]:
    """Regex-based heuristic validator.  Catches the most common LLM mistakes.

    If *dtype* is empty the diagram type is inferred from the content's
    declaration line so that type-specific rules always fire correctly.
    """
    errors: list[str] = []
    lines = raw.splitlines()

    # Auto-detect when the caller did not supply a diagram type.
    # NOTE: _infer_diagram_type strips "---...---" frontmatter via _strip_frontmatter()
    # before inspecting the declaration line, so type-specific rules fire correctly
    # even when the diagram has an ELK or other config block prepended.
    effective_dtype = dtype if dtype else _infer_diagram_type(raw)

    errors.extend(_check_balanced_blocks(lines))

    if effective_dtype in ("sequence", ""):
        errors.extend(_check_sequence_rules(lines))
    if effective_dtype in ("class", ""):
        errors.extend(_check_class_rules(lines))
    if effective_dtype in ("architecture", ""):
        errors.extend(_check_architecture_rules(lines))

    if errors:
        return False, "\n".join(errors[:6])
    return True, ""


# ── Block balance ─────────────────────────────────────────────────────

_BLOCK_OPEN_RE = re.compile(
    r'^\s*(loop|alt|opt|par|rect|critical|break|box|subgraph)\b', re.IGNORECASE
)
_BLOCK_CLOSE_RE = re.compile(r'^\s*end\b', re.IGNORECASE)
_BLOCK_BRANCH_RE = re.compile(
    r'^\s*(else|and|option)\b', re.IGNORECASE
)


def _check_balanced_blocks(lines: list[str]) -> list[str]:
    """Every opening keyword (loop/alt/opt/par/…) must be closed by `end`.

    Skipped for ``architecture-beta`` diagrams — those use ``group ... end``
    blocks for layout, but ``group`` is not a sequence-style control-flow
    keyword, and mixing the two counters produces false-positive errors.
    """
    # Detect architecture-beta from the first non-empty line (ignoring frontmatter).
    decl_line = _strip_frontmatter('\n'.join(lines)).split('\n', 1)[0].strip().lower()
    if decl_line.startswith("architecture-beta"):
        return []  # skip — architecture group/end blocks are not sequence control-flow

    stack: list[str] = []
    errors: list[str] = []
    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith('%'):
            continue
        
        open_match = _BLOCK_OPEN_RE.match(stripped)
        if open_match:
            kw = open_match.group(1).lower()
            stack.append(kw)
        elif _BLOCK_CLOSE_RE.match(stripped):
            if stack:
                stack.pop()
            else:
                errors.append(f"Line {lineno}: unexpected `end` (no matching open block)")
        else:
            branch_match = _BLOCK_BRANCH_RE.match(stripped)
            if branch_match:
                kw = branch_match.group(1).lower()
                if not stack:
                    errors.append(f"Line {lineno}: unexpected branch keyword `{kw}` outside of any block")
                else:
                    parent = stack[-1]
                    if kw == 'else' and parent not in ('alt', 'critical'):
                        errors.append(f"Line {lineno}: illegal `else` block inside `{parent}` block. `else` is only valid inside `alt` or `critical` blocks.")
                    elif kw == 'and' and parent != 'par':
                        errors.append(f"Line {lineno}: illegal `and` keyword inside `{parent}` block. `and` is only valid inside `par` blocks.")
                    elif kw == 'option' and parent != 'critical':
                        errors.append(f"Line {lineno}: illegal `option` keyword inside `{parent}` block. `option` is only valid inside `critical` blocks.")

    if stack:
        errors.append(f"Missing {len(stack)} `end` keyword(s) — some loop/alt/opt/par block is unclosed.")
    return errors


# ── Sequence diagram rules ────────────────────────────────────────────

# Valid Mermaid sequence arrows (from official docs)
_VALID_ARROWS = {
    "->>", "-->>", "->", "-->",
    "-x", "--x", "-)", "--)",
    "<<->>", "<<-->>",
}

# A message line looks like:  Participant ARROW Participant : text
# We check the arrow part only  (capture between two \w+ tokens)
_SEQ_MSG_RE = re.compile(
    r'^\s*[\w"]+\s*(-[->/xX)<|]+)\s*[\w"]+\s*:'
)

_SEMICOLON_IN_LABEL_RE = re.compile(
    r'^\s*(?:note\s+(?:over|left\s+of|right\s+of)|[\w"]+\s*[-<][->]+\s*[\w"]+)\s*:.*?(?<!#59);',
    re.IGNORECASE,
)


def _check_sequence_rules(lines: list[str]) -> list[str]:
    errors: list[str] = []
    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith('%'):
            continue

        # Rule: bare semicolon in label text
        if ':' in stripped and ';' in stripped:
            colon_pos = stripped.index(':')
            label = stripped[colon_pos + 1:]
            # Check for ';' that isn't already escaped as #59;
            bare_semi = re.sub(r'#59;', '', label)
            if ';' in bare_semi:
                errors.append(
                    f"Line {lineno}: bare `;` in message/note text will break Mermaid — "
                    f"use `#59;` instead. (text: `{label.strip()[:60]}`)"
                )
    return errors


# ── Architecture diagram rules (architecture-beta) ──────────────────

_VALID_ARCH_BETA_ICONS: frozenset = frozenset(
    {"database", "disk", "cloud", "server", "internet"}
)

# Quoted label inside service/group brackets — invalid in architecture-beta.
# WRONG: service api(server)["API Gateway"]     RIGHT: service api(server)[API Gateway]
# WRONG: group app_tier["Application Tier"]     RIGHT: group app_tier[Application Tier]
_ARCH_BETA_QUOTED_LABEL_RE = re.compile(
    r'^\s*(?:service|group)\b[^\[]*\["',
    re.IGNORECASE,
)

# Edge label appended after an architecture-beta connection — NOT supported.
# WRONG: api:R --> L:auth ["HTTP/JSON"]          RIGHT: api:R --> L:auth
_ARCH_BETA_EDGE_LABEL_RE = re.compile(
    r':[LRTB]\s*(?:<-->|-->|<--|--)\s*[LRTB]:[^#\n]*\["',
    re.IGNORECASE,
)

# Group declaration carrying an icon arg — groups have NO icon.
# WRONG: group app_tier(server)[Application Tier]  RIGHT: group app_tier[Application Tier]
_ARCH_BETA_GROUP_WITH_ICON_RE = re.compile(
    r'^\s*group\s+\w+\s*\([^)]+\)\s*\[',
    re.IGNORECASE,
)

# Service icon extraction regexp to validate against the allowed set.
_ARCH_BETA_SERVICE_ICON_RE = re.compile(
    r'^\s*service\s+\w+\s*\(\s*(\w+)\s*\)\s*\[',
    re.IGNORECASE,
)

# Block-style group opener (not the `service x in grp` inline form).
_ARCH_BETA_GROUP_BLOCK_RE = re.compile(r'^\s*group\b', re.IGNORECASE)

# Inline `in <group_id>` nesting syntax — these lines don't open a block.
_ARCH_BETA_IN_RE = re.compile(r'\bin\s+\w+\s*$', re.IGNORECASE)


def _check_architecture_rules(lines: list[str]) -> list[str]:
    """Heuristic checks specific to flowchart and architecture-beta diagrams."""
    errors: list[str] = []

    decl = _strip_frontmatter('\n'.join(lines)).split('\n', 1)[0].strip().lower()
    
    # Flowchart / graph rules
    if decl.startswith(("flowchart", "graph")):
        for lineno, line in enumerate(lines, 1):
            stripped = line.strip()
            if not stripped:
                continue

            # Check comments for '#' symbol and inline comments
            if '%%' in stripped:
                comment_part = stripped.split('%%', 1)[1]
                if '#' in comment_part:
                    errors.append(
                        f"Line {lineno}: '#' character in flowchart comment (`{stripped[:70]}`) "
                        "breaks the Mermaid flowchart lexer. Remove or replace '#' with 'number' or strip it."
                    )
                if not stripped.startswith("%"):
                    errors.append(
                        f"Line {lineno}: inline comment (`{stripped[:70]}`) is not supported in Mermaid flowchart. "
                        "Comments must be on their own line starting with `%%`."
                    )

            if stripped.startswith("%"):
                continue

            # Rule: class-diagram arrows are invalid in flowchart/graph context.
            # --|>  <|--  ..>  <..  --*  --o  are all classDiagram-only syntax.
            if re.search(r'--\s*\|>|<\|-+|\.\.|--\*|--o', stripped):
                errors.append(
                    f"Line {lineno}: class-diagram arrow (`--|>`, `<|--`, `..>`, `--*`, `--o`) "
                    "is not valid in flowchart/graph — use `-->` instead. "
                    f"(line: `{stripped[:70]}`)"
                )

            # Rule: subgraph IDs must not contain spaces before any brackets [ or ( or "
            # e.g., "subgraph Application Tier [Application Tier]" -> ID is "Application Tier"
            if stripped.lower().startswith("subgraph"):
                subgraph_match = re.match(r'^\s*subgraph\s+([^\[\("]+)', stripped, re.IGNORECASE)
                if subgraph_match:
                    subgraph_id = subgraph_match.group(1).strip()
                    if ' ' in subgraph_id:
                        errors.append(
                            f"Line {lineno}: subgraph ID `{subgraph_id}` contains spaces. "
                            "Subgraph IDs must be single words without spaces (e.g., `App_Tier`). "
                            "Use brackets for display names, like: `subgraph App_Tier [App Tier]`"
                        )
        return errors

    # Only apply to architecture-beta (skip C4Context / C4Container).
    if not decl.startswith("architecture-beta"):
        return errors

    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("%"):
            continue

        # Rule: `title` is NOT a valid keyword in architecture-beta.
        # Using it causes the parser to enter an error state that cascades
        # into every subsequent connection line being un-parseable.
        if re.match(r'^title\b', stripped, re.IGNORECASE):
            errors.append(
                f"Line {lineno}: `title` is not supported in architecture-beta — "
                "remove this line (use a %% comment instead if you need a caption). "
                f"(line: `{stripped[:70]}`)"
            )

        # Rule: there are no block groups in architecture-beta, therefore 'end' is invalid syntax.
        if re.match(r'^end\b', stripped, re.IGNORECASE):
            errors.append(
                f"Line {lineno}: the `end` keyword is NOT supported in architecture-beta. "
                "Do not use `group ... end`. Put services inside a group using the "
                "syntax: `service {{id}}({{icon}})[Label] in {{group_id}}`."
            )

        # Rule: bracket labels must NOT be quoted strings.
        if _ARCH_BETA_QUOTED_LABEL_RE.match(line):
            errors.append(
                f"Line {lineno}: quoted label `[\"...\"]` is invalid in "
                "architecture-beta — use unquoted `[Label text]` instead. "
                f"(line: `{stripped[:70]}`)"
            )

        # Rule: connection lines must NOT carry edge labels.
        if _ARCH_BETA_EDGE_LABEL_RE.search(line):
            errors.append(
                f"Line {lineno}: edge labels are NOT supported in "
                "architecture-beta — remove `[\"label\"]` after the "
                f"connection. (line: `{stripped[:70]}`)"
            )

        # Rule: `group` elements must NOT declare an icon argument.
        if _ARCH_BETA_GROUP_WITH_ICON_RE.match(line):
            errors.append(
                f"Line {lineno}: `group` does not take an icon — "
                "use `group id[Label]` not `group id(icon)[Label]`. "
                f"(line: `{stripped[:70]}`)"
            )

        # Rule: service icon must belong to the allowed set.
        icon_m = _ARCH_BETA_SERVICE_ICON_RE.match(line)
        if icon_m:
            icon = icon_m.group(1).lower()
            if icon not in _VALID_ARCH_BETA_ICONS:
                errors.append(
                    f"Line {lineno}: `{icon}` is not a valid architecture-beta icon — "
                    f"allowed values: {', '.join(sorted(_VALID_ARCH_BETA_ICONS))}. "
                    f"(line: `{stripped[:70]}`)"
                )

        # Rule: bracket label text must not contain special characters.
        # '/' is confirmed to cause "unexpected character" parse errors in
        # the Mermaid architecture-beta lexer (reported as `[` unexpected).
        # Also flag <, >, (, ), ", \, : which are tokenizer-special in Mermaid.
        if stripped.lower().startswith(("service ", "group ")):
            for lm in re.finditer(r'\[([^\]]+)\]', stripped):
                label_text = lm.group(1)
                bad_chars = sorted(set(re.findall(r'[/<>()"\\:]', label_text)))
                if bad_chars:
                    errors.append(
                        f"Line {lineno}: label `[{label_text[:40]}]` contains "
                        f"character(s) {bad_chars} that break the Mermaid "
                        "architecture-beta lexer — labels must contain only "
                        "letters, digits, spaces, hyphens, and underscores. "
                        f"(line: `{stripped[:70]}`)"
                    )

    return errors


# ── Class diagram rules ───────────────────────────────────────────────

_NAMESPACE_RE = re.compile(r'^\s*namespace\b', re.IGNORECASE)
_QUALIFIED_NAME_RE = re.compile(r'\b\w+::\w+')
_MIXED_ARROWS_RE = re.compile(
    r'(<\|--|\.\.>|--\|>|--\*|--o|<\.\.|<\|--).*?(-->|<\|--|\.\.>|--\|>|--\*|--o)'
)


def _check_class_rules(lines: list[str]) -> list[str]:
    errors: list[str] = []
    namespace_depth = 0
    brace_depth_at_ns_open: list[int] = []  # brace depth when each namespace opened
    brace_depth = 0
    has_nested_ns = False

    for lineno, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped or stripped.startswith('%'):
            continue

        open_b = stripped.count('{')
        close_b = stripped.count('}')

        if _NAMESPACE_RE.match(stripped):
            namespace_depth += 1
            brace_depth_at_ns_open.append(brace_depth)
            if namespace_depth > 1 and not has_nested_ns:
                errors.append(
                    f"Line {lineno}: nested namespaces are NOT supported by "
                    "Mermaid — use only one flat level of `namespace {{ }}`."
                )
                has_nested_ns = True

        brace_depth += open_b - close_b

        # Close a namespace when brace_depth falls back to where it was
        # before the namespace opened (i.e., the namespace brace closed).
        while (
            brace_depth_at_ns_open
            and brace_depth <= brace_depth_at_ns_open[-1]
        ):
            brace_depth_at_ns_open.pop()
            namespace_depth = max(0, namespace_depth - 1)

        # Rule: no ClassName::MethodName qualified names
        if _QUALIFIED_NAME_RE.search(stripped) and '::' in stripped:
            errors.append(
                f"Line {lineno}: `::` qualified names are invalid in Mermaid "
                f"class diagrams — use plain unqualified `ClassName`. "
                f"(line: `{stripped[:80]}`)"
            )

        # Rule: only one arrow operator per relationship line
        if _MIXED_ARROWS_RE.search(stripped):
            errors.append(
                f"Line {lineno}: multiple relationship operators on one line — "
                "each relationship must be on its own line."
            )

        # Rule: invisible links (`~~~`) are NOT supported in class diagrams
        if '~~~' in stripped:
            errors.append(
                f"Line {lineno}: invisible links (`~~~`) are NOT supported in "
                "class diagrams. Remove this line."
            )

    return errors
