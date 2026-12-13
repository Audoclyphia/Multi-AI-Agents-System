# Source-comments audit (version 1)

This audit evaluates comment edits in the five nonempty update workflows. Its input is the archived final source tree and the pinned source-to-bot Git commit pair in `comments_source_manifest.json`. It does not read `commented_*` files, fabricate patches from source-file prefixes, run an agent, or change the paper composite. The previous 38.4% synthetic-patch score remains in its original report for history, but is not a valid comment-quality result.

Run from the `Multi-AI-Agents-System` directory with Python 3.11 and the versions in `requirements-comments.txt`:

```text
python -m unittest evals.tests.test_comments_source_audit -v
python -m evals.comments_source_audit --manifest evals/benchmark/comments_source_manifest.json --artifacts-root tests/artifacts/orchestrator --output evals/output/comments_source_audit_v1.json
```

The JSON contains exact source/bot SHAs, bot authors, parser versions, comment spans, per-file flags, counts, denominators, and metric definitions. `score` is deliberately null: the multidimensional metrics have not been converted into a validated scalar or inserted into the historical weighted composite. Deterministic checks establish structure and provenance, not semantic truth, usefulness, or correctness of explanatory prose.

## Review of flagged source diffs

- **Python `code` update:** `handlers.py` and `messagebus.py` contain bot-inserted triple-quoted strings inside function parameter lists, and the final Python files fail parsing. Three lint directives were modified by appending prose. Existing comments/docstrings were replaced in `commands.py`, `model.py`, `flask_app.py`, `handlers.py`, and `messagebus.py`. The repeated `# pylint` directive in `handlers.py` was initially misidentified as removed; the positional-matching regression test now confirms it remains present.
- **API Gateway update:** All five touched Java files have generated prose inserted into their Apache-license comment blocks. The three client/controller files also replace existing JavaDoc. The source-to-bot diffs show no parser failure in these files.
- **Vets update:** `VetResource.java` changes its legal header and replaces two JavaDoc blocks, including an author-list block. It remains parseable.
- **Visits update:** `VisitResource.java` changes its legal header and JavaDoc. A generated route string containing `owners/*/pets` closes a JavaDoc block at `*/`, causing a bot-introduced parse error; token comparison consequently flags an effective code-token change. `ResourceNotFoundException.java` has an added file-level comment.
- **spdlog update:** Three files modify copyright-header comments. Several detailed existing comments are replaced. `daily_file_sink.h` loses six `#include` directives in the bot commit—an actual non-comment code change. All six touched C++ files had parser errors already at the source commit under the pinned tree-sitter grammar; none is counted as a bot-introduced parser error. Their comment spans and diff findings remain available, but declaration attachment in those files warrants manual caution.

Each flagged file's source-to-bot diff was inspected for the classifications above. These findings should be addressed or explicitly disclosed before using a scalar comment score in a paper. In particular, a high AI-judge score for source-comment prose cannot negate source-code or legal-header regressions.
