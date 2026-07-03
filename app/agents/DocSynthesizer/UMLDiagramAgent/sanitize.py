"""Post-processing sanitizer for generated Mermaid diagrams.

Fixes common LLM syntax errors that prevent Mermaid.js rendering:

1. **Class diagrams**: ``<<Interface>>`` annotations must be inside a
   ``class Name { }`` block, not standalone in a namespace.  Relationships
   (``<|--``, ``-->`` etc.) must be outside namespace blocks.

2. **C4 diagrams**: ``LAYOUT_WITH_LEGEND()``, ``LAYOUT_TOP_DOWN()`` etc.
   are PlantUML-only — strip them.  Nested ``Container_Boundary`` inside
   ``System_Boundary`` is unsupported — flatten.  ``Container``,
   ``Container_Boundary``, and ``Component`` elements are only valid in
   ``C4Container`` / ``C4Component`` — auto-promote ``C4Context`` to
   ``C4Container`` when these elements are present.

3. **General**: strip markdown fences (````mermaid`` / ``````) so the
   stored content is raw Mermaid, always.
"""
from __future__ import annotations

import re
from typing import Optional


# ─────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────

def sanitize_mermaid(content: str, diagram_type: Optional[str] = None) -> str:
    """Apply all sanitization passes to a Mermaid diagram string.

    Parameters
    ----------
    content:
        Raw LLM output (may include ````mermaid`` fences).
    diagram_type:
        One of ``"class"``, ``"sequence"``, ``"architecture"`` (or ``None``
        to auto-detect).

    Returns
    -------
    str
        Cleaned Mermaid code (no fences).
    """
    text = _strip_fences(content)

    if diagram_type is None:
        diagram_type = _detect_type(text)

    if diagram_type == "class":
        text = _fix_class_diagram(text)
    elif diagram_type == "sequence":
        text = _fix_sequence_diagram(text)
    elif diagram_type == "architecture":
        text = _fix_architecture_diagram(text)
        text = _fix_flowchart_arrows(text)
        text = _fix_flowchart_comments(text)

    # Universal fixes
    text = _strip_layout_functions(text)
    text = _collapse_blank_lines(text)
    return text.strip()


# ─────────────────────────────────────────────────────────────
# Internals
# ─────────────────────────────────────────────────────────────

def _strip_fences(text: str) -> str:
    """Remove ````mermaid`` … `````` fences, keeping the inner diagram content.

    Handles two cases:

    * **Normal** – content starts directly with a fence (the common LLM output).
    * **Prose-before-fence** – the LLM prepended an explanation or a title before
      the code fence.  A ``^``-anchored regex would silently miss the fence and
      pass the raw prose to ``mmdc``, triggering ``UnknownDiagramError``.

    The function tries ``re.search`` first (handles both cases), then falls back
    to the legacy strip behaviour for fence-free content.

    Note: this function is intentionally duplicated in ``checker.py``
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


def _detect_type(text: str) -> str:
    first = _strip_frontmatter(text).split('\n', 1)[0].strip().lower()
    if first.startswith('classdiagram'):
        return "class"
    if first.startswith('sequencediagram'):
        return "sequence"
    if first.startswith(('c4context', 'c4container', 'c4component', 'architecture-beta', 'flowchart', 'graph')):
        return "architecture"
    return "unknown"


# ── Class diagram fixes ──────────────────────────────────────

def _fix_class_diagram(text: str) -> str:
    """Fix common classDiagram issues inside namespace blocks.

    1. Move ``<<interface>>`` / ``<<abstract>>`` standalone annotations
       into a ``class Name { <<Annotation>> }`` form.
    2. Move relationships out of namespace blocks.
    3. Convert standalone ``ClassName : +method()`` into class body form.
    """
    lines = text.split('\n')
    out_lines: list[str] = []
    deferred_relationships: list[str] = []
    namespace_depth = 0
    # When nested namespace declarations are dropped, skip their trailing
    # closing braces to keep the outer classDiagram structure balanced.
    skipped_namespace_close_indents: list[int] = []

    i = 0
    while i < len(lines):
        line = lines[i]
        stripped = line.strip()

        # Ignore lines with invalid ~~~ connections linking invisible classes (unsupported layout hack)
        if '~~~' in stripped:
            i += 1
            continue

        # Track namespace depth and normalize namespace identifiers so Mermaid accepts them.
        # Mermaid classDiagram does not support nested namespaces. We flatten by
        # dropping inner namespace wrappers while preserving inner class content.
        ns_match = _NAMESPACE_LINE_RE.match(line)
        if ns_match:
            indent, ns_name, rest = ns_match.groups()
            clean_name = _sanitize_namespace_identifier(ns_name)
            indent_len = len(indent)

            # Inline nested namespace declarations are also invalid, e.g.:
            # namespace dao { namespace response {
            inline_nested_count = len(
                re.findall(r'\bnamespace\s+[^\s{]+\s*\{', rest, flags=re.IGNORECASE)
            )
            if inline_nested_count:
                rest = re.split(
                    r'\bnamespace\s+[^\s{]+\s*\{',
                    rest,
                    maxsplit=1,
                    flags=re.IGNORECASE,
                )[0]
                skipped_namespace_close_indents.extend([indent_len] * inline_nested_count)

            line = f"{indent}namespace {clean_name}{rest}"

            # Flatten nested namespace wrappers by dropping the declaration line.
            if namespace_depth > 0:
                skipped_namespace_close_indents.append(indent_len)
                i += 1
                continue

            namespace_depth += 1
            out_lines.append(line)
            i += 1
            continue

        # Track braces for namespace depth
        if namespace_depth > 0:
            open_braces = stripped.count('{')
            close_braces = stripped.count('}')

            # Skip closing braces that belong to dropped nested namespaces.
            if stripped == '}' and skipped_namespace_close_indents:
                current_indent = len(line) - len(line.lstrip())
                if current_indent <= skipped_namespace_close_indents[-1]:
                    skipped_namespace_close_indents.pop()
                    i += 1
                    continue

            # Check if this is a standalone annotation line:
            # <<interface>> ClassName  or  <<Interface>> ClassName
            anno_match = re.match(
                r'^(\s*)<<(\w+)>>\s+(\w+)\s*$', line
            )
            if anno_match:
                indent, annotation, class_name = anno_match.groups()
                # Convert to class block form
                out_lines.append(f'{indent}class {class_name} {{')
                out_lines.append(f'{indent}    <<{annotation}>>')
                # Absorb following "ClassName : +method()" lines
                j = i + 1
                while j < len(lines):
                    next_stripped = lines[j].strip()
                    # Match "ClassName : +method() ReturnType" or "ClassName : -attr Type"
                    member_match = re.match(
                        r'^\s*' + re.escape(class_name) + r'\s*:\s*(.+)$',
                        lines[j]
                    )
                    if member_match:
                        member = member_match.group(1).strip()
                        out_lines.append(f'{indent}    {member}')
                        j += 1
                    elif next_stripped == '' or next_stripped.startswith('%%'):
                        break
                    else:
                        break
                out_lines.append(f'{indent}}}')
                i = j
                continue

            # Check if this is a standalone member line:
            # ClassName : +method()
            member_match = re.match(
                r'^(\s*)(\w+)\s*:\s*(.+)$', line
            )
            if member_match and not stripped.startswith('class ') and not stripped.startswith('%'):
                indent, class_name, member = member_match.groups()
                # Check if the class was already defined; if not, wrap in a class
                # For simplicity, just output as-is if inside a class block
                # This case is handled by the annotation absorber above
                pass

            # Check if line is a relationship (should be outside namespace)
            if _is_relationship_line(stripped):
                deferred_relationships.append(stripped)
                i += 1
                # Handle brace tracking for the skipped line
                namespace_depth += open_braces - close_braces
                if namespace_depth < 0:
                    namespace_depth = 0
                continue

            namespace_depth += open_braces - close_braces
            if namespace_depth < 0:
                namespace_depth = 0
            out_lines.append(line)
        else:
            out_lines.append(line)

        i += 1

    # Append deferred relationships at end
    if deferred_relationships:
        out_lines.append('')
        out_lines.append('    %% Relationships (moved outside namespaces)')
        for rel in deferred_relationships:
            out_lines.append(f'    {rel}')

    return '\n'.join(out_lines)


_RELATIONSHIP_PATTERNS = [
    r'<\|--', r'<\|\.\.', r'\.\.\|>', r'--\|>',
    r'--\*', r'--o', r'\.\.>', r'<\.\.', r'-->',
    r'<--', r'--', r'\.\.', r'<\|',
]
_RELATIONSHIP_RE = re.compile(
    r'^\s*\w[\w~<>,\s]*\s+('
    + '|'.join(_RELATIONSHIP_PATTERNS)
    + r')\s+'
)


def _is_relationship_line(stripped: str) -> bool:
    """Return True if the line looks like a Mermaid relationship."""
    if stripped.startswith(('%%', 'class ', 'namespace ', '}')):
        return False
    return bool(_RELATIONSHIP_RE.match(stripped))


_SEQUENCE_INLINE_SPLIT_RE = re.compile(
    r'\s{2,}(?='
    r'(?:participant|actor|note|activate|deactivate|autonumber|loop|alt|opt|par|rect|critical|break|box)\b'
    r'|[A-Za-z_][\w.]*\s*(?:-+|<+)[x>]+'
    r')',
    re.IGNORECASE,
)


def _split_inline_sequence_statements(line: str) -> list[str]:
    """Split malformed sequence statements collapsed onto a single line.

    LLM output occasionally contains two Mermaid statements on one line,
    e.g. ``title \"Flow\"        User->>Auth: login``. Mermaid sequence
    grammar requires one statement per line.
    """
    stripped = line.strip()
    if not stripped.lower().startswith('title '):
        return [line]

    indent = line[: len(line) - len(line.lstrip())]
    current = line.rstrip()
    parts: list[str] = []

    while True:
        split_at = _SEQUENCE_INLINE_SPLIT_RE.search(current)
        if not split_at:
            parts.append(current)
            break

        head = current[:split_at.start()].rstrip()
        tail = current[split_at.end():].lstrip()
        if not head or not tail:
            parts.append(current)
            break

        parts.append(head)
        current = f'{indent}{tail}'

    return parts


def _is_sequence_message(line: str) -> bool:
    return any(arrow in line for arrow in ('->>', '-->>', '->', '-->', '-x', '--x', '-)', '--)'))


def _fix_sequence_diagram(text: str) -> str:
    """Fix common sequence diagram issues.

    1. Escape bare semicolons in message/note label text.
       Mermaid uses ``;`` as a line separator (equivalent to a newline), so a
       literal semicolon in label text MUST be written as ``#59;``.
       Example broken:  ``note over NN: step one; step two``
       Fixed:           ``note over NN: step one#59; step two``
    """
    lines = text.split('\n')
    normalized_lines: list[str] = []
    for line in lines:
        normalized_lines.extend(_split_inline_sequence_statements(line))
    lines = normalized_lines

    out: list[str] = []
    active_participants: dict[str, int] = {}
    # Prefixes that never carry free-form label text after ':'
    _SKIP_PREFIXES = (
        '%%',
        'sequenceDiagram',
        'participant ',
        'actor ',
        'link ',
        'links ',
    )

    stack: list[tuple[int, str]] = []
    open_re = re.compile(r'^\s*(loop|alt|opt|par|rect|critical|break|box|subgraph)\b', re.IGNORECASE)
    close_re = re.compile(r'^\s*end\b', re.IGNORECASE)
    else_re = re.compile(r'^\s*else\b', re.IGNORECASE)

    for line in lines:
        stripped = line.strip()
        if stripped in {'```', '```mermaid'}:
            continue
        if not stripped or any(stripped.startswith(p) for p in _SKIP_PREFIXES):
            out.append(line)
            continue

        lower = stripped.lower()
        if lower.startswith('activate '):
            parts = stripped.split(None, 1)
            if len(parts) == 2:
                key = parts[1].strip().lower()
                if key:
                    active_participants[key] = active_participants.get(key, 0) + 1
            out.append(line)
            continue

        if lower.startswith('deactivate '):
            parts = stripped.split(None, 1)
            if len(parts) == 2:
                key = parts[1].strip().lower()
                if key and active_participants.get(key, 0) > 0:
                    active_participants[key] -= 1
                    out.append(line)
            # Drop unmatched deactivation lines: Mermaid renderers reject them.
            continue

        # Only touch lines that carry a text label after ':'
        processed_line = line
        if ':' in line and ';' in line:
            colon_pos = line.index(':')
            prefix = line[:colon_pos + 1]
            label = line[colon_pos + 1:]
            if ';' in label:
                # Protect already-escaped #59; then replace bare semicolons
                label = label.replace('#59;', '\x00SEMI\x00')
                label = label.replace(';', '#59;')
                label = label.replace('\x00SEMI\x00', '#59;')
            processed_line = prefix + label

        # Block tracking on the final line to be appended
        stripped_proc = processed_line.strip()
        if not _is_sequence_message(stripped_proc):
            open_match = open_re.match(stripped_proc)
            if open_match:
                kw = open_match.group(1).lower()
                stack.append((len(out), kw))
            elif close_re.match(stripped_proc):
                if stack:
                    stack.pop()
            elif else_re.match(stripped_proc):
                if stack:
                    last_idx, last_kw = stack[-1]
                    if last_kw == 'opt':
                        out[last_idx] = re.sub(r'\bopt\b', 'alt', out[last_idx], count=1, flags=re.IGNORECASE)
                        stack[-1] = (last_idx, 'alt')

        out.append(processed_line)
    return '\n'.join(out)


# ── Flowchart / graph fixes ──────────────────────────────────

# Class-diagram-only arrows that LLMs incorrectly use in flowchart/graph diagrams.
# All of these cause parse errors in flowchart context and should be replaced with -->
_CLASS_ARROWS_IN_FLOWCHART_RE = re.compile(
    r'(?<!\|)'           # don't match inside --|>  (already covered below)
    r'(-+\|>|<\|-+)'    # --|>  <|--
    r'|'
    r'(\.+>|<\.+)'       # ..>  <..
    r'|'
    r'(-+\*|-+o)'        # --*  --o  (composition / aggregation)
)


def _fix_flowchart_arrows(text: str) -> str:
    """Replace class-diagram arrow syntax with valid flowchart ``-->`` arrows.

    LLMs frequently emit ``--|>``, ``<|--``, ``..>``, ``--*``, ``--o`` in
    flowchart/graph diagrams.  These are only valid in ``classDiagram`` and
    cause Mermaid parse errors in every other diagram type.

    Only applies to ``flowchart`` / ``graph`` declarations; no-ops for
    ``architecture-beta`` and C4 diagrams (which have their own sanitizers).
    """
    first_line = _strip_frontmatter(text).split('\n', 1)[0].strip().lower()
    if not first_line.startswith(('flowchart', 'graph ')):
        return text

    out_lines: list[str] = []
    for line in text.split('\n'):
        stripped = line.strip()
        # Skip comments and declarations
        if not stripped or stripped.startswith('%') or stripped.lower().startswith(('flowchart', 'graph ', 'subgraph', 'end')):
            out_lines.append(line)
            continue

        # Replace class-diagram arrow variants with plain -->
        fixed = re.sub(r'--\s*\|>', '-->', line)    # --|>  (inheritance)
        fixed = re.sub(r'<\|-+', '<--', fixed)      # <|--  (reverse inheritance → <--)
        fixed = re.sub(r'\.\.>', '-->', fixed)       # ..>   (dependency)
        fixed = re.sub(r'<\.\.', '<--', fixed)       # <..   (reverse dependency)
        fixed = re.sub(r'--\*', '-->', fixed)        # --*   (composition)
        fixed = re.sub(r'--o', '-->', fixed)         # --o   (aggregation)
        out_lines.append(fixed)

    return '\n'.join(out_lines)


# ── Architecture diagram fixes ───────────────────────────────

def _fix_architecture_diagram(text: str) -> str:
    """Fix C4 and architecture-beta issues."""
    text = _strip_layout_functions(text)
    # Promote C4Context → C4Container when Container-level elements are present.
    # C4Context only supports Person/System/System_Ext/System_Boundary.
    # Container, Container_Boundary, and Component are C4Container constructs;
    # using them in C4Context causes mmdc to crash with a TypeError.
    text = _fix_c4_type_mismatch(text)
    # Flatten nested Container_Boundary inside System_Boundary
    # by converting inner Container_Boundary to just a comment + its contents
    text = _flatten_nested_boundaries(text)
    # Fix architecture-beta-specific syntax errors (quoted labels, edge
    # labels, group icon arguments) that cause silent render failures.
    text = _fix_arch_beta_syntax(text)
    return text


def _fix_arch_beta_syntax(text: str) -> str:
    """Auto-fix common ``architecture-beta`` syntax errors.

    1. **Quoted bracket labels** — ``["Label"]`` → ``[Label]``
       LLMs often quote labels inside brackets, which Mermaid rejects.
       Applies to both ``service`` and ``group`` declaration lines.

    2. **Edge labels on connections** — ``svc:R --> L:svc2 ["REST"]`` → ``svc:R --> L:svc2``
       architecture-beta connections do NOT support inline labels.

    3. **Icon on group declarations** — ``group id(server)[Label]`` → ``group id[Label]``
       Only ``service`` elements accept an icon arg; ``group`` does not.

    **Note:** Pass order is critical. The sequence of fixes (title strip -> label quotes -> 
    edge labels -> group icons -> special chars -> block conversion -> dedup) must be preserved.
    """
    # Only apply to architecture-beta diagrams.
    first_line = _strip_frontmatter(text).split('\n', 1)[0].strip().lower()
    if not first_line.startswith('architecture-beta'):
        return text
    
    original_text = text

    # Fix 0: strip `title` lines — `title` is NOT valid in architecture-beta.
    # The `title` keyword is supported by other Mermaid diagram types (C4, flowchart,
    # etc.) so LLMs frequently include it; in architecture-beta it causes the parser
    # to enter an error state that then breaks every subsequent connection line.
    text = re.sub(r'(?m)^\s*title\b[^\n]*\n?', '', text)

    # Fix 1: strip quotes from bracket labels on service/group lines.
    # "service api(server)[\"API Gateway\"]" → "service api(server)[API Gateway]"
    text = re.sub(
        r'(?m)^(\s*(?:service|group)\b[^\[]*)\["([^\"]*)"\]',
        r'\1[\2]',
        text,
    )

    # Fix 2: remove unsupported edge labels from connection lines.
    # "api:R --> L:auth [\"REST\"]" → "api:R --> L:auth"
    text = re.sub(
        r'(:[LRTB]\s*(?:<-->|-->|<--|--)?\s*[LRTB]:\w+)\s*\["[^"]*"\]',
        r'\1',
        text,
        flags=re.IGNORECASE,
    )

    # Fix 3: remove icon argument from group declarations.
    # "group app_tier(server)[Application Tier]" → "group app_tier[Application Tier]"
    text = re.sub(
        r'(?m)^(\s*group\s+\w+)\s*\([^)]+\)(\s*\[)',
        r'\1\2',
        text,
        flags=re.IGNORECASE,
    )

    # Fix 4: strip special characters from bracket labels on service/group lines.
    # The '/' in labels like [Web Browser / Mobile] is confirmed to cause
    # "unexpected character" parse errors in the Mermaid architecture-beta lexer.
    # Also sanitise <, >, (, ), ", \, : which are tokenizer-special in Mermaid.
    def _clean_label(m: re.Match) -> str:
        inner = m.group(1)
        inner = inner.replace('/', ' ')
        inner = re.sub(r'[<>()"\\:]', '', inner)
        inner = re.sub(r' {2,}', ' ', inner).strip()
        return f'[{inner}]'

    out_lines = []
    for line in text.split('\n'):
        s = line.strip().lower()
        if s.startswith('service ') or s.startswith('group '):
            line = re.sub(r'\[([^\]]*)\]', _clean_label, line)
        out_lines.append(line)
    text = '\n'.join(out_lines)

    # Fix 5: convert invalid block-style group declarations used by LLMs
    # into valid architecture-beta inline grouping syntax.
    text = _convert_arch_beta_group_blocks(text)

    # Fix 6: architecture-beta does not tolerate repeated edges between
    # the same element pair (even with different side hints).
    text = _dedupe_arch_beta_connections(text)

    # Sanity check: if the declaration was accidentally stripped, abort all fixes
    if "architecture-beta" not in text.lower():
        import logging
        logging.getLogger(__name__).warning("Architecture beta sanitizer corrupted output, falling back to original")
        return original_text

    return text


def _convert_arch_beta_group_blocks(text: str) -> str:
    """Convert ``group Label ... end`` blocks to valid architecture-beta syntax.

    Invalid (commonly produced by LLMs):
        group Application Tier
            service api(server)[API]
        end

    Valid output:
        group application_tier[Application Tier]
        service api(server)[API] in application_tier
    """
    lines = text.split('\n')
    out: list[str] = []
    group_stack: list[str] = []
    used_group_ids: set[str] = set()

    for line in lines:
        stripped = line.strip()
        if not stripped:
            out.append(line)
            continue

        # Handle invalid block-style group opener (no [Label] form).
        if re.match(r'^group\s+[^\[]+$', stripped, flags=re.IGNORECASE):
            indent = line[: len(line) - len(line.lstrip())]
            raw_label = stripped[5:].strip()
            raw_label = raw_label.strip('"\'')
            raw_label = re.sub(r'\s{2,}', ' ', raw_label)

            base_group_id = _to_arch_beta_identifier(raw_label)
            group_id = base_group_id
            suffix = 2
            while group_id in used_group_ids:
                group_id = f"{base_group_id}_{suffix}"
                suffix += 1
            used_group_ids.add(group_id)
            group_stack.append(group_id)

            out.append(f"{indent}group {group_id}[{raw_label}]")
            continue

        # Drop closing `end` for converted block-style groups.
        if re.match(r'^end\b', stripped, flags=re.IGNORECASE):
            if group_stack:
                group_stack.pop()
                continue
            out.append(line)
            continue

        # If currently inside a converted group block, attach declarations to it.
        if group_stack and not re.search(r'\bin\s+\w+\s*$', stripped, flags=re.IGNORECASE):
            current_group = group_stack[-1]
            if re.match(r'^(service|junction)\b', stripped, flags=re.IGNORECASE):
                out.append(f"{line.rstrip()} in {current_group}")
                continue

        out.append(line)

    # If the stack isn't empty, the block tracking failed (e.g. unclosed groups).
    # Return the original text rather than producing corrupted grouping.
    if group_stack:
        import logging
        logging.getLogger(__name__).warning("_convert_arch_beta_group_blocks failed (unclosed groups), skipping pass")
        return text

    return '\n'.join(out)


def _to_arch_beta_identifier(label: str) -> str:
    """Convert free-text labels to valid architecture-beta identifiers."""
    cleaned = re.sub(r'[^0-9A-Za-z_]+', '_', label.strip().lower())
    cleaned = re.sub(r'_+', '_', cleaned).strip('_')
    if not cleaned:
        cleaned = 'group'
    if cleaned[0].isdigit():
        cleaned = f"group_{cleaned}"
    return cleaned


def _dedupe_arch_beta_connections(text: str) -> str:
    """Remove duplicate architecture-beta connections by element pair."""
    first_line = _strip_frontmatter(text).split('\n', 1)[0].strip().lower()
    if not first_line.startswith('architecture-beta'):
        return text

    conn_re = re.compile(
        r'^\s*(\w+)\s*:[LRTB]\s*(?:<-->|-->|<--|--|<-->)\s*[LRTB]\s*:(\w+)\s*$',
        flags=re.IGNORECASE,
    )

    seen_pairs: set[tuple[str, str]] = set()
    out: list[str] = []

    for line in text.split('\n'):
        stripped = line.strip()
        match = conn_re.match(stripped)
        if not match:
            out.append(line)
            continue

        left = match.group(1).lower()
        right = match.group(2).lower()
        pair_key = tuple(sorted((left, right)))
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)
        out.append(line)

    return '\n'.join(out)


# Patterns that indicate C4Container-level elements are in use
_C4_CONTAINER_ELEMENT_RE = re.compile(
    r'^\s*(?:Container|Container_Boundary|ContainerDb|ContainerQueue|Component)\s*\(',
    re.MULTILINE,
)


def _fix_c4_type_mismatch(text: str) -> str:
    """Promote ``C4Context`` to ``C4Container`` when Container-level elements are present.

    The LLM frequently generates ``C4Context`` as the diagram type while using
    ``Container``, ``Container_Boundary``, ``ContainerDb``, or ``Component``
    elements — which only exist in ``C4Container``.  Mermaid's renderer
    crashes silently with ``TypeError: Cannot read properties of undefined
    (reading 'x')`` in this case, giving the render-fix LLM no actionable
    signal.

    This pass is deterministic: if the body contains any Container-level
    keyword and the declaration is ``C4Context``, the declaration is swapped
    to ``C4Container``.
    """
    if not re.match(r'^\s*C4Context\b', text):
        return text  # Not a C4Context diagram — nothing to do

    if _C4_CONTAINER_ELEMENT_RE.search(text):
        # Replace only the first occurrence of C4Context (the declaration line)
        text = re.sub(r'\bC4Context\b', 'C4Container', text, count=1)

    return text


def _strip_layout_functions(text: str) -> str:
    """Remove LAYOUT_WITH_LEGEND(), LAYOUT_TOP_DOWN(), etc."""
    text = re.sub(
        r'^\s*LAYOUT_(?:WITH_LEGEND|TOP_DOWN|LEFT_RIGHT|BOTTOM_TOP)\(\)\s*$',
        '',
        text,
        flags=re.MULTILINE,
    )
    return text


def _flatten_nested_boundaries(text: str) -> str:
    """Simple flattener: if Container_Boundary appears inside System_Boundary,
    convert the inner Container_Boundary to a comment.
    
    Full nested AST parsing is overkill — we just look for the pattern
    of one boundary starting before the other closes.
    """
    lines = text.split('\n')
    boundary_depth = 0
    out: list[str] = []

    for line in lines:
        stripped = line.strip()

        if re.match(r'System_Boundary\s*\(', stripped):
            boundary_depth += 1
            out.append(line)
        elif re.match(r'Container_Boundary\s*\(', stripped) and boundary_depth > 0:
            # Nested — convert to comment + keep contents
            label_match = re.search(r'"([^"]*)"', stripped)
            label = label_match.group(1) if label_match else "Group"
            indent = line[:len(line) - len(line.lstrip())]
            out.append(f'{indent}%% {label}')
            # Skip the opening brace on this line
        else:
            out.append(line)

    return '\n'.join(out)


def _collapse_blank_lines(text: str) -> str:
    """Collapse 3+ blank lines into 2."""
    return re.sub(r'\n{3,}', '\n\n', text)


# ── Helpers ─────────────────────────────────────────────────────────

# Match a namespace declaration line, capturing indent, name, and trailing chars/braces
_NAMESPACE_LINE_RE = re.compile(r'^(\s*)namespace\s+([^\s{]+)(.*)$')


def _sanitize_namespace_identifier(name: str) -> str:
    """Mermaid namespaces must be simple identifiers (letters, digits, underscores).

    Replace dots, hyphens, and other punctuation with underscores and collapse repeats.
    Fall back to ``Namespace`` if the name is emptied by sanitation.
    """
    cleaned = re.sub(r'[^0-9A-Za-z_]', '_', name)
    cleaned = re.sub(r'_+', '_', cleaned).strip('_')
    return cleaned or "Namespace"


def _fix_flowchart_comments(text: str) -> str:
    """Strip '#' character from comments and split inline comments into separate lines in flowchart/graph diagrams."""
    first_line = _strip_frontmatter(text).split('\n', 1)[0].strip().lower()
    if not first_line.startswith(('flowchart', 'graph ')):
        return text

    out_lines: list[str] = []
    for line in text.split('\n'):
        if '%%' in line:
            parts = line.split('%%', 1)
            code_part = parts[0]
            comment_part = parts[1]
            indent = len(code_part) - len(code_part.lstrip())
            indent_str = code_part[:indent]
            
            clean_comment = comment_part.replace('#', '')
            
            if code_part.strip():
                # Inline comment! Place it on a separate line before the node/edge code
                out_lines.append(f"{indent_str}%%{clean_comment}")
                out_lines.append(code_part.rstrip())
            else:
                out_lines.append(f"{indent_str}%%{clean_comment}")
        else:
            out_lines.append(line)
    return '\n'.join(out_lines)
