"""Versioned, source-based audit of comments introduced by documentation commits.

This is intentionally separate from the paper composite. It measures observable
source-comment structure and provenance, not semantic correctness.
"""
from __future__ import annotations

import argparse
import ast
import difflib
import hashlib
import importlib.metadata
import io
import json
import re
import subprocess
import sys
import tokenize
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


SCHEMA_VERSION = "source-comments-v1"
LANGUAGE_BY_SUFFIX = {".py": "python", ".java": "java", ".cpp": "cpp", ".cc": "cpp", ".cxx": "cpp", ".h": "cpp", ".hpp": "cpp"}
DECLARATION_TYPES = {
    "java": {"class_declaration", "interface_declaration", "enum_declaration", "record_declaration", "method_declaration", "constructor_declaration", "field_declaration"},
    "cpp": {"class_specifier", "struct_specifier", "function_definition", "declaration", "namespace_definition"},
}
LEGAL_RE = re.compile(r"copyright|distributed under|licensed under|apache license|mit license|all rights reserved|spdx-license", re.I)
DIRECTIVE_RE = re.compile(r"^\s*#\s*(?:pylint:|noqa\b|type:\s*ignore\b|ruff:)", re.I)


@dataclass(frozen=True)
class Comment:
    text: str
    start_line: int
    end_line: int
    kind: str
    declaration: str | None
    legal: bool


def _git(repo: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", f"safe.directory={repo.resolve().as_posix()}", "-C", str(repo), *args],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=False,
    )
    if result.returncode:
        raise ValueError(f"Git verification failed for {repo.name}: {' '.join(args[:2])}: {result.stderr.strip()}")
    return result.stdout


def _git_bytes(repo: Path, rev: str, path: str) -> bytes:
    result = subprocess.run(
        ["git", "-c", f"safe.directory={repo.resolve().as_posix()}", "-C", str(repo), "show", f"{rev}:{path}"],
        capture_output=True, check=False,
    )
    if result.returncode:
        raise ValueError(f"Missing Git file {repo.name}@{rev[:12]}:{path}")
    return result.stdout


def _python_comments(source: str) -> tuple[list[Comment], list[tuple[str, int, int]], bool]:
    comments: list[Comment] = []
    declarations: list[tuple[str, int, int]] = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        tree = None
    if tree is not None:
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                declarations.append((node.name, node.lineno, node.end_lineno or node.lineno))
                if node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant) and isinstance(node.body[0].value.value, str):
                    doc = node.body[0]
                    comments.append(Comment(str(doc.value.value), doc.lineno, doc.end_lineno or doc.lineno, "docstring", node.name, False))
    declarations.sort(key=lambda x: x[1])
    try:
        tokens = tokenize.generate_tokens(io.StringIO(source).readline)
        for tok in tokens:
            if tok.type != tokenize.COMMENT:
                if tree is None and tok.type == tokenize.STRING and tok.string.startswith(('"""', "'''")):
                    comments.append(Comment(tok.string, tok.start[0], tok.end[0], "malformed_docstring", None, False))
                continue
            following = [d for d in declarations if 0 <= d[1] - tok.end[0] <= 2]
            decl = following[0][0] if following else None
            comments.append(Comment(tok.string, tok.start[0], tok.end[0], "line", decl, bool(LEGAL_RE.search(tok.string))))
    except tokenize.TokenError:
        return sorted(comments, key=lambda c: c.start_line), declarations, False
    return sorted(comments, key=lambda c: c.start_line), declarations, tree is not None


def _tree_sitter_comments(source: str, language: str) -> tuple[list[Comment], list[tuple[str, int, int]], bool]:
    try:
        from tree_sitter import Language, Parser
        if language == "java":
            import tree_sitter_java as grammar
        else:
            import tree_sitter_cpp as grammar
    except ImportError as exc:
        raise RuntimeError("Java/C++ comment audit requires tree-sitter==0.25.2 and the pinned Java/C++ grammars") from exc
    raw = source.encode("utf-8")
    root = Parser(Language(grammar.language())).parse(raw).root_node
    comments: list[Comment] = []
    declarations: list[tuple[str, int, int]] = []
    stack = [root]
    while stack:
        node = stack.pop()
        stack.extend(reversed(node.children))
        if node.type in DECLARATION_TYPES[language]:
            name_node = node.child_by_field_name("name")
            if name_node is None and node.type in {"function_definition", "declaration"}:
                name_node = node.child_by_field_name("declarator")
            if name_node is not None:
                name = raw[name_node.start_byte:name_node.end_byte].decode("utf-8", "replace")
                declarations.append((name, node.start_point.row + 1, node.end_point.row + 1))
        if node.type in {"comment", "line_comment", "block_comment"}:
            value = raw[node.start_byte:node.end_byte].decode("utf-8", "replace")
            kind = "block" if value.startswith("/*") else "line"
            comments.append(Comment(value, node.start_point.row + 1, node.end_point.row + 1, kind, None, bool(LEGAL_RE.search(value))))
    declarations.sort(key=lambda x: x[1])
    grouped: list[Comment] = []
    for comment in sorted(comments, key=lambda c: c.start_line):
        if (grouped and comment.kind == "line" and grouped[-1].kind == "line"
                and comment.start_line == grouped[-1].end_line + 1):
            prior = grouped.pop()
            value = prior.text + "\n" + comment.text
            grouped.append(Comment(value, prior.start_line, comment.end_line, "line", None, bool(LEGAL_RE.search(value))))
        else:
            grouped.append(comment)
    attached: list[Comment] = []
    for comment in grouped:
        # A declaration immediately following a comment block (allowing blank
        # lines, annotations and C++ template lines) is its structural target.
        following = [d for d in declarations if 0 <= d[1] - comment.end_line <= 5]
        name = following[0][0] if following else None
        attached.append(Comment(comment.text, comment.start_line, comment.end_line, comment.kind, name, comment.legal))
    return attached, declarations, not root.has_error


def _parse(source: str, language: str) -> tuple[list[Comment], list[tuple[str, int, int]], bool]:
    return _python_comments(source) if language == "python" else _tree_sitter_comments(source, language)


def _code_fingerprint(source: str, language: str) -> str:
    """Structural code representation with comments/docstrings excluded."""
    if language == "python":
        tree = ast.parse(source)

        class DropDocstrings(ast.NodeTransformer):
            def generic_visit(self, node: ast.AST) -> ast.AST:
                node = super().generic_visit(node)
                if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
                    body = node.body
                    if body and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str):
                        node.body = body[1:]
                return node

        return ast.dump(DropDocstrings().visit(tree), include_attributes=False)
    from tree_sitter import Language, Parser
    if language == "java":
        import tree_sitter_java as grammar
    else:
        import tree_sitter_cpp as grammar
    raw = source.encode("utf-8")
    root = Parser(Language(grammar.language())).parse(raw).root_node
    tokens: list[str] = []
    stack = [root]
    while stack:
        node = stack.pop()
        if node.type in {"comment", "line_comment", "block_comment"}:
            continue
        if node.children:
            stack.extend(reversed(node.children))
        else:
            tokens.append(raw[node.start_byte:node.end_byte].decode("utf-8", "replace"))
    return "\x1f".join(tokens)


def _normalized(comment: Comment) -> str:
    return re.sub(r"\s+", " ", comment.text).strip()


def _unmatched_comments(items: list[Comment], existing: list[Comment],
                        include_declaration: bool = True) -> list[Comment]:
    def key(comment: Comment) -> tuple[str, str | None, str]:
        return (_normalized(comment), comment.declaration if include_declaration else None, comment.kind)

    # Pair identical comments by closest source position. This is important
    # when repeated directives occur in one file: a modified first directive
    # must not make an unchanged later copy look removed.
    candidates = sorted(
        (abs(item.start_line - old.start_line), i, j)
        for i, item in enumerate(items) for j, old in enumerate(existing)
        if key(item) == key(old)
    )
    matched_items: set[int] = set()
    matched_existing: set[int] = set()
    for _distance, i, j in candidates:
        if i not in matched_items and j not in matched_existing:
            matched_items.add(i)
            matched_existing.add(j)
    return [item for i, item in enumerate(items) if i not in matched_items]


def _legal_lines(source: str) -> list[str]:
    return [line.strip() for line in source.splitlines() if LEGAL_RE.search(line)]


def _affected_declarations(repo: Path, source_sha: str, relative: str,
                           source: str, declarations: list[tuple[str, int, int]]) -> set[str]:
    """Map the source change (before documentation) onto final source declarations."""
    try:
        ancestor = _git_bytes(repo, f"{source_sha}^", relative).decode("utf-8", "replace")
    except ValueError:
        ancestor = ""  # File was added by the source change.
    changed_lines: set[int] = set()
    for tag, _i1, _i2, j1, j2 in difflib.SequenceMatcher(
        None, ancestor.splitlines(), source.splitlines(), autojunk=False
    ).get_opcodes():
        if tag != "equal":
            changed_lines.update(range(j1 + 1, j2 + 1))
            if j1 == j2:
                changed_lines.add(max(1, j1))
    return {name for name, start, end in declarations
            if any(start <= line <= end for line in changed_lines)}


def _audit_run(spec: dict[str, Any], artifacts_root: Path, manifest_dir: Path) -> dict[str, Any]:
    name = str(spec["name"])
    upstream = Path(spec["upstream"])
    repo = (upstream if upstream.is_absolute() else manifest_dir / upstream).resolve()
    source_sha = str(spec["source_sha"])
    bot_sha = str(spec["bot_sha"])
    if not repo.is_dir() or not re.fullmatch(r"[0-9a-f]{40}", source_sha) or not re.fullmatch(r"[0-9a-f]{40}", bot_sha):
        raise ValueError(f"Invalid repository or full SHA for {name}")
    _git(repo, "cat-file", "-e", f"{source_sha}^{{commit}}")
    _git(repo, "cat-file", "-e", f"{bot_sha}^{{commit}}")
    if _git(repo, "rev-parse", f"{bot_sha}^").strip() != source_sha:
        raise ValueError(f"Bot commit is not a direct child of source commit for {name}")
    bot_email = _git(repo, "show", "-s", "--format=%ae", bot_sha).strip()
    if spec.get("bot_author_email") and bot_email != spec["bot_author_email"]:
        raise ValueError(f"Unexpected bot author for {name}: {bot_email}")
    artifact_dir = artifacts_root / name
    manifest_file = artifact_dir / "touched_files.json"
    if not manifest_file.is_file():
        raise ValueError(f"Missing touched-file manifest for {name}")
    touched = json.loads(manifest_file.read_text(encoding="utf-8")).get("touched_files", [])
    if not isinstance(touched, list) or not touched:
        raise ValueError(f"No touched files for {name}")
    files: list[dict[str, Any]] = []
    counts = {key: 0 for key in (
        "touched_files", "files_with_bot_documentation", "added_or_modified_documentation",
        "attached_documentation", "legal_header_mutations", "removed_documentation",
        "replaced_existing_documentation", "parser_failures", "bot_introduced_parser_errors",
        "structurally_valid_documentation", "non_comment_code_mutations",
        "affected_declarations", "documented_affected_declarations", "file_level_documentation",
        "directive_mutations",
    )}
    for relative in touched:
        if not isinstance(relative, str) or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ValueError(f"Unsafe touched file path for {name}: {relative}")
        language = LANGUAGE_BY_SUFFIX.get(Path(relative).suffix.lower())
        if not language:
            raise ValueError(f"Unsupported touched source language for {name}: {relative}")
        final_path = artifact_dir / relative
        if not final_path.is_file():
            raise ValueError(f"Missing archived source file for {name}: {relative}")
        after_bytes = _git_bytes(repo, bot_sha, relative)
        if final_path.read_bytes().replace(b"\r\n", b"\n") != after_bytes.replace(b"\r\n", b"\n"):
            raise ValueError(f"Archived file differs from pinned bot commit for {name}: {relative}")
        before = _git_bytes(repo, source_sha, relative).decode("utf-8", "replace")
        after = after_bytes.decode("utf-8", "replace")
        old_comments, source_declarations, old_valid = _parse(before, language)
        new_comments, _, new_valid = _parse(after, language)
        affected = _affected_declarations(repo, source_sha, relative, before, source_declarations)
        flags: list[str] = []
        if not old_valid or not new_valid:
            counts["parser_failures"] += 1
            flags.append("parser_failure")
        if old_valid and not new_valid:
            counts["bot_introduced_parser_errors"] += 1
            flags.append("bot_introduced_parser_error")
        old_legal = [_normalized(c) for c in old_comments if c.legal]
        new_legal = [_normalized(c) for c in new_comments if c.legal]
        if old_legal != new_legal or _legal_lines(before) != _legal_lines(after):
            counts["legal_header_mutations"] += 1
            flags.append("legal_header_mutation")
        if ([_normalized(c) for c in old_comments if DIRECTIVE_RE.search(c.text)]
                != [_normalized(c) for c in new_comments if DIRECTIVE_RE.search(c.text)]):
            counts["directive_mutations"] += 1
            flags.append("lint_or_type_directive_mutation")
        if (language != "python" or (old_valid and new_valid)) and _code_fingerprint(before, language) != _code_fingerprint(after, language):
            counts["non_comment_code_mutations"] += 1
            flags.append("non_comment_code_mutation")
        stable_declarations = old_valid and new_valid
        added = [c for c in _unmatched_comments(new_comments, old_comments, stable_declarations) if not c.legal]
        file_level = [c for c in added if c.declaration is None and c.start_line == 1 and c.kind == "line"]
        removed = [c for c in _unmatched_comments(old_comments, new_comments, stable_declarations) if not c.legal]
        if not new_valid:
            # Tokenization may stop at an invalid bot-inserted docstring and
            # omit otherwise unchanged comments later in the file. Do not
            # report a removal when the raw final source still contains more
            # occurrences than the parser managed to recover.
            removed = [c for c in removed if not (
                after.count(c.text) > sum(c.text in parsed.text for parsed in new_comments)
            )]
        def same_target(old: Comment, new: Comment) -> bool:
            return bool(old.declaration and old.declaration == new.declaration) or (
                (not stable_declarations or (old.declaration is None and new.declaration is None))
                and old.start_line == new.start_line and old.kind == new.kind
            )

        replaced = [c for c in added if any(same_target(o, c) for o in removed)]
        removed_without_replacement = [c for c in removed if not any(same_target(c, n) for n in added)]
        if replaced:
            flags.append("existing_documentation_replaced_review")
        if removed_without_replacement:
            flags.append("documentation_removed_review")
        unattached = [c for c in added if c.declaration is None and c not in file_level]
        if unattached:
            flags.append("unattached_documentation_review")
        counts["touched_files"] += 1
        counts["files_with_bot_documentation"] += bool(added)
        counts["added_or_modified_documentation"] += len(added)
        counts["attached_documentation"] += sum(c.declaration is not None for c in added)
        counts["file_level_documentation"] += len(file_level)
        # Existing parse errors (e.g. unsupported C++ constructs) must not be
        # attributed to the bot. A newly introduced error invalidates this
        # file's generated comments; otherwise use structural attachment.
        counts["structurally_valid_documentation"] += sum(
            (c.declaration is not None or c in file_level) and not (old_valid and not new_valid) for c in added
        )
        counts["removed_documentation"] += len(removed_without_replacement)
        counts["replaced_existing_documentation"] += len(replaced)
        documented_affected = affected & {c.declaration for c in added if c.declaration}
        counts["affected_declarations"] += len(affected)
        counts["documented_affected_declarations"] += len(documented_affected)
        files.append({
            "path": relative, "language": language, "flags": flags,
            "source_parser_valid": old_valid, "bot_parser_valid": new_valid,
            "affected_declarations": sorted(affected),
            "documented_affected_declarations": sorted(documented_affected),
            "source_comments": [asdict(c) for c in old_comments],
            "final_comments": [asdict(c) for c in new_comments],
            "added_or_modified": [asdict(c) for c in added],
            "file_level_documentation": [asdict(c) for c in file_level],
            "removed_without_replacement": [asdict(c) for c in removed_without_replacement],
            "replaced_existing": [asdict(c) for c in replaced],
            "old_comment_count": len(old_comments), "final_comment_count": len(new_comments),
        })
    return {
        "name": name, "source_sha": source_sha, "bot_sha": bot_sha,
        "bot_author": _git(repo, "show", "-s", "--format=%an <%ae>", bot_sha).strip(),
        "counts": counts,
        "metrics": {
            "touched_file_coverage": counts["files_with_bot_documentation"] / counts["touched_files"],
            "attachment_precision": (counts["attached_documentation"] / counts["added_or_modified_documentation"]
                if counts["added_or_modified_documentation"] else None),
            "structural_validity": (counts["structurally_valid_documentation"] / counts["added_or_modified_documentation"]
                if counts["added_or_modified_documentation"] else None),
            "affected_declaration_coverage": (counts["documented_affected_declarations"] / counts["affected_declarations"]
                if counts["affected_declarations"] else None),
            "legal_header_preservation": 1 - counts["legal_header_mutations"] / counts["touched_files"],
            "bot_syntax_integrity": 1 - counts["bot_introduced_parser_errors"] / counts["touched_files"],
            "non_comment_code_integrity": 1 - counts["non_comment_code_mutations"] / counts["touched_files"],
        },
        "files": files,
    }


def audit_manifest(manifest_path: Path, artifacts_root: Path) -> dict[str, Any]:
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes.decode("utf-8"))
    if manifest.get("schema_version") != "1" or not isinstance(manifest.get("runs"), list):
        raise ValueError("Invalid comments audit manifest")
    versions: dict[str, str | None] = {"python": f"{sys.version_info.major}.{sys.version_info.minor}"}
    for package, key in (("tree-sitter", "tree_sitter"), ("tree-sitter-java", "tree_sitter_java"),
                         ("tree-sitter-cpp", "tree_sitter_cpp")):
        try:
            versions[key] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[key] = None
    required = manifest.get("parser_requirements", {})
    for key in ("tree_sitter", "tree_sitter_java", "tree_sitter_cpp"):
        if key in required and versions[key] != required[key]:
            raise ValueError(f"Pinned parser version mismatch: {key}: expected {required[key]}, got {versions[key]}")
    runs = [_audit_run(spec, artifacts_root, manifest_path.parent) for spec in manifest["runs"]]
    totals = {key: sum(run["counts"][key] for run in runs)
              for key in runs[0]["counts"]} if runs else {}

    def ratio(numerator: str, denominator: str) -> float | None:
        return totals[numerator] / totals[denominator] if totals.get(denominator) else None

    summary = {
        "run_count": len(runs), "counts": totals,
        "metrics": {
            "touched_file_coverage": ratio("files_with_bot_documentation", "touched_files"),
            "attachment_precision": ratio("attached_documentation", "added_or_modified_documentation"),
            "structural_validity": ratio("structurally_valid_documentation", "added_or_modified_documentation"),
            "affected_declaration_coverage": ratio("documented_affected_declarations", "affected_declarations"),
            "legal_header_preservation": (1 - ratio("legal_header_mutations", "touched_files")
                                          if totals.get("touched_files") else None),
            "bot_syntax_integrity": (1 - ratio("bot_introduced_parser_errors", "touched_files")
                                     if totals.get("touched_files") else None),
            "non_comment_code_integrity": (1 - ratio("non_comment_code_mutations", "touched_files")
                                           if totals.get("touched_files") else None),
        },
        "score": None,
        "score_status": "withheld: no validated scalar weighting; not part of paper composite",
    }
    return {
        "schema_version": SCHEMA_VERSION,
        "manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
        "parser_versions": versions,
        "metric_definitions": {
            "touched_file_coverage": "Touched source files with at least one new or modified non-legal bot comment / touched source files",
            "attachment_precision": "New or modified non-legal bot comments structurally attached to a declaration / all such comments",
            "structural_validity": "Attached or file-level bot comments in files without bot-introduced parse errors / all new or modified non-legal bot comments; baseline parser errors are reported separately",
            "affected_declaration_coverage": "Declarations intersecting the source change and newly documented by the bot / declarations intersecting the source change",
            "legal_header_preservation": "Touched files without a bot mutation to a legal/license comment block / touched files",
            "bot_syntax_integrity": "Touched files without a bot-introduced parser error / touched files",
            "non_comment_code_integrity": "Touched files without a bot-induced non-comment code-token change / touched files",
            "semantic_correctness": "Not deterministically assessed",
        },
        "summary": summary,
        "runs": runs,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit source comments from pinned documentation commits")
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--artifacts-root", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    report = audit_manifest(args.manifest, args.artifacts_root)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"Audited {len(report['runs'])} update runs: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
