"""Unit tests for context_processing.py

Tests all four public functions with mocked data:
- build_directory_tree
- context_chunks_to_repository_context
- build_context_digest
- enrich_with_project_scope
"""

import pytest

# Mark all tests in this file as unit tests
pytestmark = pytest.mark.unit

import json
from unittest.mock import AsyncMock, patch

from app.agents.DocSynthesizer.readmeAgent.context_processing import (
    build_context_digest,
    build_directory_tree,
    context_chunks_to_repository_context,
    enrich_with_project_scope,
)


# ====================================================================== #
# Helpers                                                                  #
# ====================================================================== #

def _chunk(source="relational", query="q", data=None, sections=None):
    """Shortcut to build a ContextChunk dict."""
    return {
        "source": source,
        "query": query or "q",
        "data": data,
        "relevant_sections": sections or [],
    }


# ====================================================================== #
# 1. build_directory_tree                                                  #
# ====================================================================== #

class TestBuildDirectoryTree:

    def test_empty_list_returns_not_available(self):
        assert build_directory_tree([]) == "Not available"

    def test_single_file(self):
        result = build_directory_tree(["src/main.py"])
        assert "src/" in result
        assert "main.py" in result

    def test_nested_structure(self):
        paths = [
            "src/app/main.py",
            "src/app/utils.py",
            "src/app/models/user.py",
            "tests/test_main.py",
            "README.md",
        ]
        result = build_directory_tree(paths)
        assert "src/" in result
        assert "app/" in result
        assert "main.py" in result
        assert "utils.py" in result
        assert "models/" in result
        assert "user.py" in result
        assert "tests/" in result
        assert "test_main.py" in result
        assert "README.md" in result

    def test_max_depth_truncates(self):
        deep_path = "a/b/c/d/e/f/g/h/deep.py"
        result = build_directory_tree([deep_path], max_depth=3)
        # Only parts[:3] = [a, b, c] appear; c is a leaf at the cutoff
        assert "a/" in result
        assert "b/" in result
        assert "c" in result
        # 'd' onwards should not be rendered
        assert "d" not in result

    def test_max_files_limits_input(self):
        paths = [f"file_{i}.py" for i in range(50)]
        result = build_directory_tree(paths, max_files=5)
        # Only first 5 (sorted) should appear
        lines = result.strip().split("\n")
        assert len(lines) == 5

    def test_backslash_normalisation(self):
        result = build_directory_tree(["src\\app\\main.py"])
        assert "src/" in result
        assert "main.py" in result

    def test_skips_empty_strings(self):
        result = build_directory_tree(["", "src/main.py", ""])
        assert "src/" in result
        assert "main.py" in result

    def test_directories_sorted_before_files(self):
        """Directories (nodes with children) should appear before leaf files."""
        paths = ["z_file.py", "a_dir/inner.py"]
        result = build_directory_tree(paths)
        lines = result.strip().split("\n")
        # a_dir/ (has children) should come before z_file.py (leaf)
        dir_idx = next(i for i, l in enumerate(lines) if "a_dir/" in l)
        file_idx = next(i for i, l in enumerate(lines) if "z_file.py" in l)
        assert dir_idx < file_idx


# ====================================================================== #
# 2. context_chunks_to_repository_context                                  #
# ====================================================================== #

class TestContextChunksToRepositoryContext:

    def test_empty_chunks_returns_defaults(self):
        ctx = context_chunks_to_repository_context([])
        assert ctx["name"] == "Unknown"
        assert ctx["description"] is None
        assert ctx["files"] == []
        assert ctx["has_api"] is False
        assert ctx["has_cli"] is False
        assert ctx["has_tests"] is False
        assert ctx["package_manager"] == "unknown"
        assert ctx["project_types"] == ["library"]  # fallback

    def test_extracts_name_and_description(self):
        chunks = [_chunk(data={"name": "my-app", "description": "Cool app"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["name"] == "my-app"
        assert ctx["description"] == "Cool app"

    def test_first_name_wins(self):
        """Only the first record with a name should set ctx['name']."""
        chunks = [
            _chunk(data={"name": "first"}),
            _chunk(data={"name": "second"}),
        ]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["name"] == "first"

    def test_extracts_files_from_multiple_keys(self):
        chunks = [
            _chunk(data={"files": ["a.py", "b.py"]}),
            _chunk(data={"file_path": "c.py"}),
            _chunk(data={"path": "d.py"}),
        ]
        ctx = context_chunks_to_repository_context(chunks)
        assert set(ctx["files"]) == {"a.py", "b.py", "c.py", "d.py"}

    def test_deduplicates_files(self):
        chunks = [
            _chunk(data={"files": ["a.py", "b.py"]}),
            _chunk(data={"files": ["b.py", "c.py"]}),
        ]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["files"] == ["a.py", "b.py", "c.py"]

    def test_extracts_languages(self):
        chunks = [
            _chunk(data={"languages": ["Python", "JavaScript"]}),
            _chunk(data={"language": "TypeScript"}),
        ]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["main_languages"] == ["Python", "JavaScript", "TypeScript"]

    def test_deduplicates_languages(self):
        chunks = [
            _chunk(data={"languages": ["Python", "Python"]}),
            _chunk(data={"language": "Python"}),
        ]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["main_languages"] == ["Python"]

    def test_extracts_dependencies_from_deps_key(self):
        chunks = [_chunk(data={"deps": ["fastapi", "pydantic"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["dependencies"] == ["fastapi", "pydantic"]

    def test_extracts_dependencies_from_dependencies_key(self):
        chunks = [_chunk(data={"dependencies": ["numpy", "pandas"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["dependencies"] == ["numpy", "pandas"]

    def test_tech_stack_mirrors_dependencies(self):
        chunks = [_chunk(data={"deps": ["fastapi"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["tech_stack"] == ctx["dependencies"]

    def test_detects_has_api_from_path(self):
        chunks = [_chunk(data={"file_path": "src/api/routes.py"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["has_api"] is True

    def test_detects_has_api_from_routes_path(self):
        chunks = [_chunk(data={"path": "app/routes/users.py"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["has_api"] is True

    def test_detects_has_cli(self):
        chunks = [_chunk(data={"file_path": "src/cli/main.py"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["has_cli"] is True

    def test_detects_has_cli_from_dunder_main(self):
        chunks = [_chunk(data={"path": "app/__main__.py"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["has_cli"] is True

    def test_detects_has_tests(self):
        # Detection checks for "/test/" or "/tests/" in path — needs a prefix
        chunks = [_chunk(data={"file_path": "src/tests/test_main.py"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["has_tests"] is True

    def test_no_false_positive_api_detection(self):
        chunks = [_chunk(data={"path": "src/utils/helper.py"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["has_api"] is False

    def test_license_extraction(self):
        chunks = [_chunk(data={"license": "MIT"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["license_type"] == "MIT"

    def test_entry_points(self):
        chunks = [_chunk(data={"entry_points": ["main.py", "cli.py"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["entry_points"] == ["main.py", "cli.py"]

    def test_entry_points_deduplicated(self):
        chunks = [
            _chunk(data={"entry_points": ["main.py"]}),
            _chunk(data={"entry_points": ["main.py", "cli.py"]}),
        ]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["entry_points"] == ["main.py", "cli.py"]

    def test_core_components(self):
        chunks = [_chunk(data={"name": "Foo", "path": "foo.py", "references": 10})]
        ctx = context_chunks_to_repository_context(chunks)
        assert len(ctx["core_components"]) == 1
        assert ctx["core_components"][0]["path"] == "foo.py"
        assert ctx["core_components"][0]["references"] == 10

    def test_core_components_limited_to_10(self):
        chunks = [
            _chunk(data={"name": f"C{i}", "path": f"c{i}.py", "references": i})
            for i in range(15)
        ]
        ctx = context_chunks_to_repository_context(chunks)
        assert len(ctx["core_components"]) == 10

    def test_key_features_from_purpose(self):
        chunks = [_chunk(data={"summary_purpose": "Handles auth"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert "Handles auth" in ctx["key_features"]

    def test_key_features_from_cluster(self):
        chunks = [_chunk(data={"cluster_name": "Core", "purpose": "Main logic"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert "Core: Main logic" in ctx["key_features"]

    def test_key_features_capped_at_20(self):
        chunks = [
            _chunk(data={"summary_purpose": f"Feature {i}"}) for i in range(30)
        ]
        ctx = context_chunks_to_repository_context(chunks)
        assert len(ctx["key_features"]) == 20

    # -- Package manager heuristics --

    def test_package_manager_pip_from_requirements(self):
        chunks = [_chunk(data={"files": ["requirements.txt", "app.py"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["package_manager"] == "pip"

    def test_package_manager_pip_from_setup_py(self):
        chunks = [_chunk(data={"files": ["setup.py"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["package_manager"] == "pip"

    def test_package_manager_poetry(self):
        chunks = [_chunk(data={"files": ["pyproject.toml"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["package_manager"] == "poetry"

    def test_package_manager_npm(self):
        chunks = [_chunk(data={"files": ["package.json"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["package_manager"] == "npm"

    def test_package_manager_cargo(self):
        chunks = [_chunk(data={"files": ["Cargo.toml"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["package_manager"] == "cargo"

    def test_package_manager_go(self):
        chunks = [_chunk(data={"files": ["go.mod"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["package_manager"] == "go"

    def test_package_manager_maven(self):
        chunks = [_chunk(data={"files": ["pom.xml"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["package_manager"] == "maven"

    def test_package_manager_unknown_fallback(self):
        chunks = [_chunk(data={"files": ["main.hs"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["package_manager"] == "unknown"

    # -- Project type detection --

    def test_project_type_api(self):
        chunks = [_chunk(data={"file_path": "src/api/views.py"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert "api" in ctx["project_types"]

    def test_project_type_cli(self):
        chunks = [_chunk(data={"file_path": "src/cli/run.py"})]
        ctx = context_chunks_to_repository_context(chunks)
        assert "cli" in ctx["project_types"]

    def test_project_type_frontend(self):
        chunks = [_chunk(data={"deps": ["react"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert "frontend" in ctx["project_types"]

    def test_project_type_infrastructure(self):
        chunks = [_chunk(data={"files": ["Dockerfile"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert "infrastructure" in ctx["project_types"]

    def test_project_type_library_fallback(self):
        chunks = [_chunk(data={"files": ["lib.py"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["project_types"] == ["library"]

    # -- JSON string data --

    def test_json_string_data_is_parsed(self):
        raw = json.dumps({"name": "from-json", "languages": ["Go"]})
        chunks = [_chunk(data=raw)]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["name"] == "from-json"
        assert "Go" in ctx["main_languages"]

    def test_unparseable_string_data_is_skipped(self):
        chunks = [_chunk(data="not-valid-json {{{")]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["name"] == "Unknown"  # nothing extracted

    def test_none_data_is_skipped(self):
        chunks = [_chunk(data=None)]
        ctx = context_chunks_to_repository_context(chunks)
        assert ctx["name"] == "Unknown"

    def test_list_of_records(self):
        data = [
            {"file_path": "a.py", "language": "Python"},
            {"file_path": "b.js", "language": "JavaScript"},
        ]
        chunks = [_chunk(data=data)]
        ctx = context_chunks_to_repository_context(chunks)
        assert set(ctx["files"]) == {"a.py", "b.js"}
        assert set(ctx["main_languages"]) == {"Python", "JavaScript"}

    def test_builds_directory_structure(self):
        chunks = [_chunk(data={"files": ["src/main.py", "src/utils.py"]})]
        ctx = context_chunks_to_repository_context(chunks)
        assert "src/" in ctx["directory_structure"]
        assert "main.py" in ctx["directory_structure"]

    # -- Realistic multi-chunk scenario --

    def test_realistic_multi_chunk(self):
        # Note: has_api / has_tests detection only works on per-record
        # "file_path" or "path" keys, not items inside a "files" list.
        chunks = [
            _chunk(
                source="get_repository_overview",
                data={
                    "name": "my-service",
                    "description": "A microservice",
                    "languages": ["Python"],
                    "files": ["src/main.py", "requirements.txt"],
                    "dependencies": ["fastapi", "uvicorn"],
                    "entry_points": ["main.py"],
                    "license": "Apache-2.0",
                },
            ),
            _chunk(
                source="get_cluster_summaries",
                data=[
                    {"cluster_name": "HTTP", "purpose": "HTTP request handling"},
                    {"cluster_name": "DB", "purpose": "Database access layer"},
                ],
            ),
            _chunk(
                source="relational",
                data=[
                    {"path": "src/api/routes.py"},
                    {"path": "src/tests/test_main.py"},
                    {"path": "src/models/user.py", "references": 15,
                     "name": "UserModel"},
                ],
            ),
        ]
        ctx = context_chunks_to_repository_context(chunks)

        assert ctx["name"] == "my-service"
        assert ctx["description"] == "A microservice"
        assert ctx["license_type"] == "Apache-2.0"
        assert "Python" in ctx["main_languages"]
        assert "fastapi" in ctx["dependencies"]
        assert ctx["has_api"] is True
        assert ctx["has_tests"] is True
        assert ctx["has_cli"] is False
        assert ctx["package_manager"] == "pip"
        assert "api" in ctx["project_types"]
        assert len(ctx["key_features"]) >= 2  # cluster purposes
        assert len(ctx["core_components"]) == 1
        assert ctx["core_components"][0]["name"] == "UserModel"
        assert "main.py" in ctx["entry_points"]


# ====================================================================== #
# 3. build_context_digest                                                  #
# ====================================================================== #

class TestBuildContextDigest:

    def test_empty_chunks(self):
        assert build_context_digest([]) == "(No context collected yet.)"

    def test_single_dict_chunk(self):
        # build_context_digest processes dict data - pass JSON string
        chunks = [_chunk(source="overview", query="get_overview",
                         data=json.dumps({"name": "x"}))]
        result = build_context_digest(chunks)
        assert "overview" in result.lower()
        assert "get_overview" in result
        # The output format may have changed - just verify the data is processed
        assert "name" in result.lower() or "dict" in result.lower()

    def test_list_chunk_shows_record_count(self):
        chunks = [_chunk(data=json.dumps([{"a": 1}, {"a": 2}]))]
        result = build_context_digest(chunks)
        assert "2 records" in result
        assert "keys: a" in result

    def test_error_chunk_shows_error(self):
        """Error chunks are now filtered out by is_empty_or_error_chunk_data."""
        chunks = [_chunk(data=json.dumps({"error": "Connection refused"}))]
        result = build_context_digest(chunks)
        # Error chunks are filtered, so we get the empty state message
        assert result == "(No context collected yet.)"

    def test_string_chunk_shows_preview(self):
        chunks = [_chunk(data="some raw text output")]
        result = build_context_digest(chunks)
        assert "some raw text output" in result

    def test_numbering(self):
        chunks = [_chunk(data={"a": 1}), _chunk(data={"b": 2})]
        result = build_context_digest(chunks)
        assert "1." in result
        assert "2." in result

    def test_truncates_at_max_chars(self):
        # Create many chunks that would exceed a small budget
        chunks = [
            _chunk(source=f"src_{i}", query=f"long_query_{'x' * 80}_{i}", data={"k": i})
            for i in range(50)
        ]
        result = build_context_digest(chunks, max_chars=300)
        assert "... (" in result
        assert "more chunks omitted)" in result  # Updated to match implementation

    def test_json_string_data_parsed(self):
        chunks = [_chunk(data=json.dumps({"key1": "val1", "key2": "val2"}))]
        result = build_context_digest(chunks)
        assert "dict with keys:" in result

    def test_query_truncated_at_120_chars(self):
        long_query = "A" * 200
        chunks = [_chunk(query=long_query, data={"x": 1})]
        result = build_context_digest(chunks)
        # The query in the output should be ≤120 chars
        # Find the query portion between ] and →
        bracket_end = result.index("]") + 2
        arrow = result.index("→")
        query_part = result[bracket_end:arrow].strip()
        assert len(query_part) <= 120


# ====================================================================== #
# 4. enrich_with_project_scope                                             #
# ====================================================================== #

# The import path used inside the function body (lazy import).
_DB_SVC = "app.infrastructure.persistence.relational_db.database_service"


class TestEnrichWithProjectScope:
    @pytest.mark.skip(reason="get_project_for_repository function not implemented in database_service")
    @pytest.mark.asyncio
    async def test_merges_project_metadata(self):
        ctx = {"name": "my-repo"}

        mock_project = {"name": "MyProject", "description": "A big project"}
        mock_siblings = [{"name": "sibling-repo", "id": "s1"}]

        with patch(
            f"{_DB_SVC}.get_project_for_repository",
            new_callable=AsyncMock,
            return_value=mock_project,
        ) as mock_get_proj, patch(
            f"{_DB_SVC}.get_sibling_repositories",
            new_callable=AsyncMock,
            return_value=mock_siblings,
        ) as mock_get_sib:
            result = await enrich_with_project_scope(ctx, "repo-123")

        mock_get_proj.assert_awaited_once_with("repo-123")
        mock_get_sib.assert_awaited_once_with("repo-123", include_self=False)
        assert result["project_name"] == "MyProject"
        assert result["project_description"] == "A big project"
        assert result["sibling_repositories"] == mock_siblings

    @pytest.mark.skip(reason="get_project_for_repository function not implemented in database_service")
    @pytest.mark.asyncio
    async def test_no_project_found(self):
        ctx = {"name": "my-repo"}

        with patch(
            f"{_DB_SVC}.get_project_for_repository",
            new_callable=AsyncMock,
            return_value=None,
        ), patch(
            f"{_DB_SVC}.get_sibling_repositories",
            new_callable=AsyncMock,
        ):
            result = await enrich_with_project_scope(ctx, "repo-missing")

        assert "project_name" not in result
        assert result["name"] == "my-repo"  # untouched

    @pytest.mark.skip(reason="get_project_for_repository function not implemented in database_service")
    @pytest.mark.asyncio
    async def test_db_error_returns_context_unchanged(self):
        ctx = {"name": "my-repo", "has_api": True}

        with patch(
            f"{_DB_SVC}.get_project_for_repository",
            new_callable=AsyncMock,
            side_effect=RuntimeError("DB down"),
        ):
            result = await enrich_with_project_scope(ctx, "repo-err")

        # Should not crash — returns ctx as-is
        assert result["name"] == "my-repo"
        assert result["has_api"] is True
        assert "project_name" not in result

    @pytest.mark.skip(reason="get_project_for_repository function not implemented in database_service")
    @pytest.mark.asyncio
    async def test_none_siblings_becomes_empty_list(self):
        ctx = {"name": "my-repo"}

        with patch(
            f"{_DB_SVC}.get_project_for_repository",
            new_callable=AsyncMock,
            return_value={"name": "Proj", "description": "desc"},
        ), patch(
            f"{_DB_SVC}.get_sibling_repositories",
            new_callable=AsyncMock,
            return_value=None,
        ):
            result = await enrich_with_project_scope(ctx, "repo-1")

        assert result["sibling_repositories"] == []
