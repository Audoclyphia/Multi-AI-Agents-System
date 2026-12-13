"""Behavioral tests for the source-based comments audit."""
from __future__ import annotations

import json
import subprocess
import tempfile
import unittest
from pathlib import Path

from evals.comments_source_audit import audit_manifest


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(repo), *args], text=True, stderr=subprocess.DEVNULL
    ).strip()


class SourceCommentsAuditTests(unittest.TestCase):
    def _audit_change(self, suffix: str, before_text: str, after_text: str, ancestor_text: str | None = None) -> dict:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo = root / "repo"
            repo.mkdir()
            git(repo, "init", "-q")
            git(repo, "config", "user.name", "Fixture")
            git(repo, "config", "user.email", "fixture@example.invalid")
            filename = f"Sample{suffix}"
            source = repo / filename
            source.write_text(ancestor_text if ancestor_text is not None else before_text, encoding="utf-8")
            git(repo, "add", filename)
            git(repo, "commit", "-qm", "ancestor")
            if ancestor_text is not None:
                source.write_text(before_text, encoding="utf-8")
                git(repo, "add", filename)
                git(repo, "commit", "-qm", "source")
            before = git(repo, "rev-parse", "HEAD")
            source.write_text(after_text, encoding="utf-8")
            git(repo, "add", filename)
            git(repo, "commit", "-qm", "bot docs")
            after = git(repo, "rev-parse", "HEAD")
            artifacts = root / "artifacts" / "fixture_update"
            artifacts.mkdir(parents=True)
            (artifacts / filename).write_bytes(source.read_bytes())
            (artifacts / "touched_files.json").write_text(
                json.dumps({"touched_files": [filename]}), encoding="utf-8"
            )
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"schema_version": "1", "runs": [{
                "name": "fixture_update", "upstream": str(repo),
                "source_sha": before, "bot_sha": after,
            }]}), encoding="utf-8")
            return audit_manifest(manifest, root / "artifacts")["runs"][0]

    def test_python_docstring_added_by_bot_is_attributed_not_old_comment(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            repo = root / "repo"
            repo.mkdir()
            git(repo, "init", "-q")
            git(repo, "config", "user.name", "Fixture")
            git(repo, "config", "user.email", "fixture@example.invalid")
            source = repo / "module.py"
            source.write_text('def work(x):\n    return x + 1\n', encoding="utf-8")
            git(repo, "add", "module.py")
            git(repo, "commit", "-qm", "source")
            before = git(repo, "rev-parse", "HEAD")
            source.write_text('def work(x):\n    """Return x increased by one."""\n    return x + 1\n', encoding="utf-8")
            git(repo, "add", "module.py")
            git(repo, "commit", "-qm", "bot docs")
            after = git(repo, "rev-parse", "HEAD")
            artifacts = root / "artifacts" / "fixture_update"
            artifacts.mkdir(parents=True)
            (artifacts / "module.py").write_bytes(source.read_bytes())
            (artifacts / "touched_files.json").write_text(
                json.dumps({"touched_files": ["module.py"]}), encoding="utf-8"
            )
            manifest = root / "manifest.json"
            manifest.write_text(json.dumps({"schema_version": "1", "runs": [{
                "name": "fixture_update", "upstream": str(repo),
                "source_sha": before, "bot_sha": after,
            }]}), encoding="utf-8")
            report = audit_manifest(manifest, root / "artifacts")
            self.assertEqual(report["summary"]["counts"]["added_or_modified_documentation"], 1)
            result = report["runs"][0]
            self.assertEqual(result["counts"]["added_or_modified_documentation"], 1)
            self.assertEqual(result["counts"]["attached_documentation"], 1)
            self.assertEqual(result["counts"]["legal_header_mutations"], 0)

    def test_java_javadoc_replacement_is_attached_and_legal_header_change_is_flagged(self) -> None:
        result = self._audit_change(
            ".java",
            "/* Copyright 2026 Example */\n/** Lists vets with paging and filtering. */\nclass Sample {}\n",
            "/* Copyright 2026 Example. Extra generated prose. */\n/** Lists vets. */\nclass Sample {}\n",
        )
        self.assertEqual(result["counts"]["added_or_modified_documentation"], 1)
        self.assertEqual(result["counts"]["attached_documentation"], 1)
        self.assertEqual(result["counts"]["replaced_existing_documentation"], 1)
        self.assertEqual(result["counts"]["legal_header_mutations"], 1)

    def test_cpp_one_documentation_comment_counts_without_density_target(self) -> None:
        result = self._audit_change(
            ".cpp",
            "int work() { return 1; }\n",
            "/// Return the fixed work value.\nint work() { return 1; }\n",
        )
        self.assertEqual(result["counts"]["added_or_modified_documentation"], 1)
        self.assertEqual(result["counts"]["attached_documentation"], 1)
        self.assertEqual(result["metrics"]["touched_file_coverage"], 1.0)

    def test_preexisting_comment_is_not_credited_to_bot(self) -> None:
        result = self._audit_change(
            ".java",
            "/** Existing class documentation. */\nclass Sample { int work() { return 1; } }\n",
            "/** Existing class documentation. */\nclass Sample { /** New method documentation. */ int work() { return 1; } }\n",
        )
        self.assertEqual(result["counts"]["added_or_modified_documentation"], 1)

    def test_bot_change_to_executable_code_is_flagged(self) -> None:
        result = self._audit_change(
            ".py",
            "def work():\n    return 1\n",
            "def work():\n    \"\"\"Return two.\"\"\"\n    return 2\n",
        )
        self.assertEqual(result["counts"]["non_comment_code_mutations"], 1)

    def test_legal_block_mutation_detected_even_when_copyright_line_unchanged(self) -> None:
        result = self._audit_change(
            ".java",
            "/*\n * Copyright 2026 Example\n */\nclass Sample {}\n",
            "/* Added generated prose\n * Copyright 2026 Example\n */\nclass Sample {}\n",
        )
        self.assertEqual(result["counts"]["legal_header_mutations"], 1)
        self.assertEqual(result["counts"]["added_or_modified_documentation"], 0)

    def test_contiguous_cpp_line_comment_is_one_block(self) -> None:
        result = self._audit_change(
            ".cpp",
            "int work() { return 1; }\n",
            "// Return the documented result.\n// This is the second line.\nint work() { return 1; }\n",
        )
        self.assertEqual(result["counts"]["added_or_modified_documentation"], 1)

    def test_documentation_covers_declaration_changed_before_bot_commit(self) -> None:
        result = self._audit_change(
            ".java",
            "class Sample { int work() { return 2; } }\n",
            "class Sample { /** Return the revised value. */ int work() { return 2; } }\n",
            ancestor_text="class Sample { int work() { return 1; } }\n",
        )
        self.assertGreaterEqual(result["counts"]["affected_declarations"], 1)
        self.assertGreaterEqual(result["counts"]["documented_affected_declarations"], 1)

    def test_docstring_inserted_into_parameter_list_is_recorded_as_invalid(self) -> None:
        result = self._audit_change(
            ".py",
            "def work(x):\n    return x\n",
            "def work(\n    \"\"\"Return the value.\"\"\"\n    x,\n):\n    return x\n",
        )
        self.assertEqual(result["counts"]["added_or_modified_documentation"], 1)
        self.assertEqual(result["counts"]["bot_introduced_parser_errors"], 1)
        self.assertEqual(result["counts"]["structurally_valid_documentation"], 0)

    def test_file_header_documentation_is_valid_without_declaration_attachment(self) -> None:
        result = self._audit_change(
            ".py",
            "import os\n\ndef work():\n    return 1\n",
            "# Module-level documentation.\nimport os\n\ndef work():\n    return 1\n",
        )
        self.assertEqual(result["counts"]["file_level_documentation"], 1)
        self.assertEqual(result["counts"]["structurally_valid_documentation"], 1)

    def test_cpp_code_mutation_detected_despite_preexisting_parser_error(self) -> None:
        result = self._audit_change(
            ".cpp",
            "int broken( { return 1; }\n",
            "// Added explanation.\nint broken( { return 2; }\n",
        )
        self.assertEqual(result["counts"]["non_comment_code_mutations"], 1)
        self.assertEqual(result["counts"]["bot_introduced_parser_errors"], 0)

    def test_identical_text_on_new_declaration_is_still_attributed(self) -> None:
        result = self._audit_change(
            ".py",
            'def first():\n    """Return a value."""\n    return 1\n',
            'def first():\n    """Return a value."""\n    return 1\n\ndef second():\n    """Return a value."""\n    return 2\n',
        )
        self.assertEqual(result["counts"]["added_or_modified_documentation"], 1)

    def test_comment_appended_to_lint_directive_is_replacement_not_removal(self) -> None:
        result = self._audit_change(
            ".py",
            "# pylint: disable=broad-except\ndef work():\n    return 1\n",
            "# pylint: disable=broad-except  # Module explanation.\ndef work():\n    return 1\n",
        )
        self.assertEqual(result["counts"]["replaced_existing_documentation"], 1)
        self.assertEqual(result["counts"]["removed_documentation"], 0)
        self.assertEqual(result["counts"]["directive_mutations"], 1)

    def test_parser_failure_does_not_turn_unchanged_comment_into_removal(self) -> None:
        result = self._audit_change(
            ".py",
            "# Keep this comment.\ndef work():\n    return 1\n\ndef broken(x):\n    return x\n",
            "# Keep this comment.\ndef work():\n    return 1\n\ndef broken(\n    \"\"\"Bad placement.\"\"\"\n    x,\n):\n    return x\n",
        )
        self.assertEqual(result["counts"]["removed_documentation"], 0)

    def test_tokenizer_stopping_at_bad_signature_does_not_fake_later_removal(self) -> None:
        result = self._audit_change(
            ".py",
            "def work(x):\n    return x\n\n# Keep later comment.\ndef next_work():\n    return 1\n",
            "def work(\n    \"\"\"Bad placement.\"\"\"\n    x,\n):\n    return x\n\n# Keep later comment.\ndef next_work():\n    return 1\n",
        )
        self.assertEqual(result["counts"]["removed_documentation"], 0)

    def test_repeated_directive_modified_once_does_not_remove_later_copy(self) -> None:
        result = self._audit_change(
            ".py",
            "# pylint: disable=unused-argument\ndef first():\n    return 1\n# pylint: disable=unused-argument\ndef second(x):\n    return x\n",
            "# pylint: disable=unused-argument  # Module note.\ndef first():\n    return 1\n# pylint: disable=unused-argument\ndef second(\n    \"\"\"Bad placement.\"\"\"\n    x,\n):\n    return x\n",
        )
        self.assertEqual(result["counts"]["removed_documentation"], 0)

    def test_archived_handlers_directive_survives_malformed_docstring(self) -> None:
        root = Path(__file__).resolve().parents[2]
        manifest = root / "evals" / "benchmark" / "comments_source_manifest.json"
        artifacts = root / "tests" / "artifacts" / "orchestrator"
        if not manifest.is_file() or not artifacts.is_dir():
            self.skipTest("Archived evaluation fixtures are not available")
        report = audit_manifest(manifest, artifacts)
        code_run = next(r for r in report["runs"] if r["name"] == "audoclyphia-evals_code_update")
        handlers = next(f for f in code_run["files"] if f["path"].endswith("handlers.py"))
        self.assertEqual(handlers["removed_without_replacement"], [])


if __name__ == "__main__":
    unittest.main()
