"""Unit tests for API Documentation Agent tools (tools.py).

Targets the deterministic, non-LLM tool classes so no live model is required:
  - OutputFormatterTool          (OpenAPI JSON / YAML / Markdown formatting)
  - DocumentationGeneratorTool   (regex-based parameter extraction + mock path)
  - YAMLFileTool                 (OpenAPI spec manipulation — pure dict ops)
  - KnowledgeGraphTool           (endpoint extraction from a mocked KG)

These cover the formatting and inference paths that the LLM-dependent
generation nodes do not exercise.
"""

from __future__ import annotations

import json
from typing import Any, Dict, List

import pytest

from app.agents.DocSynthesizer.apiAgent.tools import (
    OutputFormatterTool,
    DocumentationGeneratorTool,
    KnowledgeGraphTool,
    YAMLFileTool,
)
from app.agents.DocSynthesizer.apiAgent.state import (
    OutputFormat,
    GeneratedDocumentation,
)


# ============================================================================
# Fixtures
# ============================================================================

def _docs(**overrides) -> GeneratedDocumentation:
    base: GeneratedDocumentation = {
        "method": "POST",
        "summary": "Login a user",
        "description": "Authenticates and returns a token.",
        "operation_id": "loginUser",
        "tags": ["Auth"],
        "parameters": [
            {"name": "email", "in": "query", "required": True,
             "schema": {"type": "string"}, "description": "User email"},
        ],
        "request_body": {"required": True, "content": {"application/json": {"schema": {"type": "object"}}}},
        "responses": {"200": {"description": "OK"}, "401": {"description": "Unauthorized"}},
        "examples": {"sample": {"token": "abc"}},
    }
    base.update(overrides)  # type: ignore[arg-type]
    return base


# ============================================================================
# OutputFormatterTool
# ============================================================================

class TestOutputFormatterTool:
    def test_format_openapi_json_structure(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/auth/login", _docs(), OutputFormat.OPENAPI_JSON)
        spec = json.loads(out)
        assert spec["openapi"] == "3.0.3"
        assert "/auth/login" in spec["paths"]
        assert "post" in spec["paths"]["/auth/login"]
        op = spec["paths"]["/auth/login"]["post"]
        assert op["summary"] == "Login a user"
        assert op["tags"] == ["Auth"]
        assert "parameters" in op
        assert "requestBody" in op
        assert "x-examples" in op

    def test_format_openapi_json_method_lowercased(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/x", _docs(method="GET"), OutputFormat.OPENAPI_JSON)
        spec = json.loads(out)
        assert "get" in spec["paths"]["/x"]

    def test_format_openapi_json_minimal_docs(self):
        tool = OutputFormatterTool()
        minimal = _docs(parameters=[], request_body=None, examples=None, responses={})
        out = tool.format_output("/ping", minimal, OutputFormat.OPENAPI_JSON)
        spec = json.loads(out)
        op = spec["paths"]["/ping"]["post"]
        assert "parameters" not in op
        assert "requestBody" not in op
        # responses echo what was passed (empty dict here)
        assert op["responses"] == {}

    def test_format_openapi_yaml_is_yaml_string(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/auth/login", _docs(), OutputFormat.OPENAPI_YAML)
        assert isinstance(out, str)
        assert "openapi:" in out
        assert "/auth/login" in out
        assert "summary: Login a user" in out

    def test_format_markdown_basic(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/auth/login", _docs(), OutputFormat.MARKDOWN)
        assert "## POST /auth/login" in out
        assert "**Login a user**" in out
        assert "Authenticates and returns a token." in out

    def test_format_markdown_includes_parameter_table(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/x", _docs(), OutputFormat.MARKDOWN)
        assert "### Parameters" in out
        assert "| email |" in out
        assert "| string |" in out

    def test_format_markdown_includes_request_body(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/x", _docs(), OutputFormat.MARKDOWN)
        assert "### Request Body" in out
        assert "```json" in out

    def test_format_markdown_includes_responses(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/x", _docs(), OutputFormat.MARKDOWN)
        assert "### Responses" in out
        assert "**200**" in out
        assert "**401**" in out

    def test_format_markdown_skips_empty_sections(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/x", _docs(parameters=[], request_body=None),
                                 OutputFormat.MARKDOWN)
        assert "### Parameters" not in out
        assert "### Request Body" not in out

    def test_unknown_format_defaults_to_json(self):
        tool = OutputFormatterTool()
        out = tool.format_output("/x", _docs(), "bogus")  # type: ignore[arg-type]
        spec = json.loads(out)
        assert spec["openapi"] == "3.0.3"


# ============================================================================
# DocumentationGeneratorTool
# ============================================================================

class TestExtractParameterTypes:
    def setup_method(self):
        self.tool = DocumentationGeneratorTool(llm=None)

    def test_empty_snippet_returns_empty(self):
        assert self.tool.extract_parameter_types("") == {}

    def test_python_type_hints_extracted(self):
        out = self.tool.extract_parameter_types("def handler(name: str, age: int):")
        assert out.get("name") == "str"
        assert out.get("age") == "int"

    def test_request_body_annotation_extracted(self):
        # @RequestBody Type name  -> the 2-capture branch (type, name)
        out = self.tool.extract_parameter_types("@RequestBody UserDTO body")
        assert out.get("body") == "UserDTO"

    def test_multiple_type_hints_combined(self):
        snippet = "def check(name: str, count: int):\n"
        out = self.tool.extract_parameter_types(snippet)
        assert out["name"] == "str"
        assert out["count"] == "int"

    def test_no_matches_returns_empty(self):
        assert self.tool.extract_parameter_types("plain text with no annotations") == {}


class TestDocumentationGeneratorGenerate:
    @pytest.mark.asyncio
    async def test_mock_response_when_no_llm(self):
        tool = DocumentationGeneratorTool(llm=None)
        result = await tool.generate("/x", summary="Does X")
        assert result["method"] == "GET"
        assert result["summary"] == "Does X"
        assert "200" in result["responses"]
        assert result["operation_id"] == "mockOperation"

    @pytest.mark.asyncio
    async def test_mock_response_uses_endpoint_when_no_summary(self):
        tool = DocumentationGeneratorTool(llm=None)
        result = await tool.generate("/users", summary="")
        assert "users" in result["summary"]


# ============================================================================
# YAMLFileTool (pure OpenAPI spec dict manipulation)
# ============================================================================

class TestYAMLFileTool:
    def test_default_spec_has_openapi_version_and_info(self):
        tool = YAMLFileTool()
        spec = tool.default_spec()
        assert "openapi" in spec
        assert "info" in spec
        assert "paths" in spec

    def test_parse_yaml_document_returns_default_when_empty(self):
        tool = YAMLFileTool()
        out = tool.parse_yaml_document("")
        assert "paths" in out

    def test_parse_yaml_document_parses_valid_openapi_yaml(self):
        tool = YAMLFileTool()
        yaml_doc = "openapi: 3.0.3\npaths:\n  /x:\n    get:\n      summary: hi\n"
        out = tool.parse_yaml_document(yaml_doc)
        assert "/x" in out["paths"]
        assert out["paths"]["/x"]["get"]["summary"] == "hi"

    def test_parse_yaml_document_invalid_returns_default(self):
        tool = YAMLFileTool()
        out = tool.parse_yaml_document("::: not yaml :::\n  [unclosed")
        assert "paths" in out  # graceful default

    def test_dump_yaml_document_emits_yaml_string(self):
        tool = YAMLFileTool()
        spec = {"openapi": "3.0.3", "paths": {"/x": {"get": {"summary": "y"}}}}
        out = tool.dump_yaml_document(spec)
        assert "openapi:" in out
        assert "/x" in out

    def test_dump_yaml_document_handles_non_dict(self):
        tool = YAMLFileTool()
        out = tool.dump_yaml_document("not a dict")  # type: ignore[arg-type]
        assert "openapi:" in out  # falls back to default spec

    def test_add_endpoint_in_spec_creates_path(self):
        tool = YAMLFileTool()
        spec = {"openapi": "3.0.3", "paths": {}}
        ok, msg = tool.add_endpoint_in_spec(spec, "/login", "POST", {"summary": "login"})
        assert ok is True
        assert "/login" in spec["paths"]
        assert "post" in spec["paths"]["/login"]

    def test_add_endpoint_in_spec_updates_existing_path(self):
        tool = YAMLFileTool()
        spec = {"paths": {"/users": {"get": {}}}}
        tool.add_endpoint_in_spec(spec, "/users", "POST", {"summary": "create"})
        assert "post" in spec["paths"]["/users"]
        # existing method preserved
        assert "get" in spec["paths"]["/users"]

    def test_delete_endpoint_in_spec_removes_method(self):
        tool = YAMLFileTool()
        spec = {"paths": {"/u": {"get": {}, "post": {}}}}
        ok, _ = tool.delete_endpoint_in_spec(spec, "/u", "POST")
        assert ok is True
        assert "post" not in spec["paths"]["/u"]
        assert "get" in spec["paths"]["/u"]  # other methods kept

    def test_delete_endpoint_in_spec_removes_path_when_empty(self):
        tool = YAMLFileTool()
        spec = {"paths": {"/u": {"get": {}}}}
        ok, _ = tool.delete_endpoint_in_spec(spec, "/u", "GET")
        assert ok is True
        assert "/u" not in spec["paths"]  # entire path removed

    def test_delete_endpoint_in_spec_all_methods(self):
        tool = YAMLFileTool()
        spec = {"paths": {"/u": {"get": {}, "post": {}, "delete": {}}}}
        ok, _ = tool.delete_endpoint_in_spec(spec, "/u", method=None)
        assert ok is True
        assert "/u" not in spec["paths"]

    def test_delete_endpoint_not_found_returns_false(self):
        tool = YAMLFileTool()
        spec = {"paths": {"/a": {}}}
        ok, msg = tool.delete_endpoint_in_spec(spec, "/missing", "GET")
        assert ok is False
        assert "not found" in msg.lower()

    def test_delete_method_not_found_returns_false(self):
        tool = YAMLFileTool()
        spec = {"paths": {"/a": {"get": {}}}}
        ok, msg = tool.delete_endpoint_in_spec(spec, "/a", "PUT")
        assert ok is False
        assert "method" in msg.lower()

    def test_add_endpoint_invalid_spec_returns_false(self):
        tool = YAMLFileTool()
        ok, msg = tool.add_endpoint_in_spec("not a dict", "/x", "GET", {})  # type: ignore[arg-type]
        assert ok is False

    def test_delete_endpoint_invalid_spec_returns_false(self):
        tool = YAMLFileTool()
        ok, _ = tool.delete_endpoint_in_spec("not a dict", "/x", "GET")  # type: ignore[arg-type]
        assert ok is False


# ============================================================================
# KnowledgeGraphTool (with mocked KG client)
# ============================================================================

class FakeNode:
    """Minimal stand-in for the KG Node model used by KnowledgeGraphTool."""
    def __init__(self, uri, name, kind, metadata=None, code_snippet="",
                 summary_purpose="", file_path=""):
        self.uri = uri
        self.name = name
        self.kind = kind
        self.metadata = metadata or {}
        self.code_snippet = code_snippet
        self.summary_purpose = summary_purpose
        self.file_path = file_path

    @property
    def summary(self):
        return type("S", (), {"purpose": self.summary_purpose})()


class FakeKGClient:
    def __init__(self, nodes: List[Any], repo_id: str = "org/repo"):
        self._nodes = nodes
        self.repo_id = repo_id

    def get_all_nodes(self, kind=None, limit=25):
        return self._nodes[:limit]


class TestKnowledgeGraphTool:
    def test_get_endpoints_data_returns_endpoint_records(self):
        nodes = [
            FakeNode(uri="repo://r#e1", name="/login", kind="ENDPOINT",
                     metadata={"http_method": "POST", "url": "/login"},
                     summary_purpose="Logs in a user", code_snippet="def login(): pass"),
        ]
        tool = KnowledgeGraphTool(kg_client=FakeKGClient(nodes), repository_id="org/repo")  # type: ignore[arg-type]
        result = tool.get_endpoints_data(limit=10, repository_id="org/repo")
        assert len(result) == 1
        ep = result[0]
        # endpoint identifier is present in some field
        blob = json.dumps(ep, default=str)
        assert "/login" in blob

    def test_get_endpoints_data_empty_kg(self):
        tool = KnowledgeGraphTool(kg_client=FakeKGClient([]), repository_id="org/repo")  # type: ignore[arg-type]
        assert tool.get_endpoints_data() == []

    def test_get_endpoints_data_warns_on_repo_id_mismatch(self):
        nodes = [FakeNode(uri="r", name="/x", kind="ENDPOINT", metadata={})]
        tool = KnowledgeGraphTool(kg_client=FakeKGClient(nodes, repo_id="org/repo"),  # type: ignore[arg-type]
                                  repository_id="org/repo")
        result = tool.get_endpoints_data(repository_id="other/repo")
        assert isinstance(result, list)

    def test_get_endpoints_data_with_changed_uris_hint(self):
        # The tool accepts changed_node_uris as a hint; it does not strictly
        # filter the KG output but must still return a valid list without error.
        nodes = [
            FakeNode(uri="repo://r#a", name="/a", kind="ENDPOINT",
                     metadata={"http_method": "GET", "url": "/a"}),
            FakeNode(uri="repo://r#b", name="/b", kind="ENDPOINT",
                     metadata={"http_method": "GET", "url": "/b"}),
        ]
        tool = KnowledgeGraphTool(kg_client=FakeKGClient(nodes), repository_id="org/repo")  # type: ignore[arg-type]
        result = tool.get_endpoints_data(changed_node_uris=["repo://r#a"])
        assert isinstance(result, list)
        assert len(result) <= 2
