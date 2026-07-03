from app.main import WorkflowRuntime
from app.domain.entities.documentation import DocumentationFile
from app.domain.enums.doc_type import OutputFormat, DocumentationType

def test_extract_generated_files_includes_comment_file_results() -> None:
    """
    Verify that when the coordinating orchestrator returns file changes produced by the 
    inline comment sub-agent, the runtime correctly extracts and packages them as modified 
    code file artifacts.
    
    This ensures that:
    1. Generated README and CHANGELOG documentation are correctly extracted.
    2. Modified code files are identified, and their updated contents are captured.
    3. Metadata attributes such as the source agent ("comments") and patch counts are 
       properly attached to the extracted files.
    """
    orchestrator_result = {
        "documentation": "# README",
        "changelog": "## Changelog",
        "agent_results": {
            "doc_synthesizer": {
                "metadata": {
                    "sub_agent_results": {
                        "comments": {
                            "file_results": [
                                {
                                    "file_path": "src/service.py",
                                    "updated_content": "def run():\n    pass\n",
                                    "patches": [{"node_uri": "n1"}],
                                },
                                {
                                    "file_path": "src/utils.py",
                                    "updated_content": "def util():\n    return 1\n",
                                    "patches": [{"node_uri": "n2"}, {"node_uri": "n3"}],
                                },
                            ]
                        }
                    }
                }
            }
        },
    }

    generated = WorkflowRuntime._extract_generated_files(orchestrator_result)

    assert generated[0].path == "README.md"
    assert generated[1].path == "CHANGELOG.md"

    comment_entries = [item for item in generated if item.path.startswith("src/")]
    assert len(comment_entries) == 2
    assert comment_entries[0].path == "src/service.py"
    assert comment_entries[0].content == "def run():\n    pass\n"
    assert comment_entries[0].metadata["source_agent"] == "comments"
    assert comment_entries[0].metadata["patch_count"] == "1"

    assert comment_entries[1].path == "src/utils.py"
    assert comment_entries[1].metadata["patch_count"] == "2"


def test_extract_generated_files_skips_invalid_comment_file_results() -> None:
    """
    Verify that the runtime filters out corrupt, incomplete, or invalid file changes 
    from the inline comment sub-agent's results.
    
    This checks that files with empty paths, missing paths, null contents, or incorrect 
    formats (non-dictionaries) are skipped, and only fully valid file changes are returned.
    """
    orchestrator_result = {
        "agent_results": {
            "doc_synthesizer": {
                "metadata": {
                    "sub_agent_results": {
                        "comments": {
                            "file_results": [
                                {"file_path": "", "updated_content": "x"},
                                {"updated_content": "x"},
                                {"file_path": "src/ok.py", "updated_content": None},
                                "not-a-dict",
                                {"file_path": "src/valid.py", "updated_content": "print('ok')\n"},
                            ]
                        }
                    }
                }
            }
        }
    }

    generated = WorkflowRuntime._extract_generated_files(orchestrator_result)

    assert len(generated) == 1
    assert generated[0].path == "src/valid.py"
    assert generated[0].content == "print('ok')\n"

from unittest.mock import patch, MagicMock
import urllib.error

@patch("urllib.request.urlopen")
def test_extract_generated_files_includes_diagram_file_results(mock_urlopen: MagicMock) -> None:
    """
    Verify that when diagram generation is successful, the runtime correctly extracts 
    the raw diagram source file (e.g. Mermaid .mmd file) from the sub-agent results.
    
    This is especially important when the rendering server bypass is active, ensuring that 
    the source format, documentation type, and source-level metadata are preserved.
    """
    # Mock successful HTTP response from Kroki (ignored since Kroki bypass is active)
    mock_resp = MagicMock()
    mock_resp.status = 200
    mock_resp.read.return_value = b"<svg>test_diagram</svg>"
    mock_resp.__enter__.return_value = mock_resp
    mock_urlopen.return_value = mock_resp

    orchestrator_result = {
        "agent_results": {
            "doc_synthesizer": {
                "metadata": {
                    "generated_diagrams": {
                        "architecture": "docs/architecture.svg"
                    },
                    "sub_agent_results": {
                        "diagrams": {
                            "status": "success",
                            "content": "{\"architecture\": \"graph TD; A-->B;\"}"
                        }
                    }
                }
            }
        }
    }

    generated = WorkflowRuntime._extract_diagram_generated_files(orchestrator_result)
    
    # Since Kroki SVG rendering is bypassed, we should have exactly 1 file: the .mmd source file
    assert len(generated) == 1
    
    mmd_file = generated[0]
    assert mmd_file.path == "docs/architecture.mmd"
    assert mmd_file.content == "graph TD; A-->B;"
    assert mmd_file.format == OutputFormat.MERMAID
    assert mmd_file.doc_type == DocumentationType.DIAGRAM
    assert mmd_file.metadata["artifact_type"] == "diagram_source"


@patch("urllib.request.urlopen")
def test_extract_generated_files_handles_kroki_failure(mock_urlopen: MagicMock) -> None:
    """
    Verify that if the external diagram rendering service (Kroki) fails or is unreachable, 
    the runtime handles the error gracefully.
    
    Instead of crashing, the workflow should fall back to preserving and saving the 
    raw diagram source file (e.g. PlantUML .puml file) so that no work is lost.
    """
    # Mock failure HTTP response from Kroki
    mock_urlopen.side_effect = urllib.error.URLError("Connection refused")

    orchestrator_result = {
        "agent_results": {
            "doc_synthesizer": {
                "metadata": {
                    "generated_diagrams": {
                        "architecture": "docs/architecture.svg"
                    },
                    "sub_agent_results": {
                        "diagrams": {
                            "status": "success",
                            "content": "{\"architecture\": \"graph TD; A-->B;\"}",
                            "metadata": {
                                "diagram_specs": {
                                    "architecture": {"syntax": "plantuml"}
                                }
                            }
                        }
                    }
                }
            }
        }
    }

    generated = WorkflowRuntime._extract_diagram_generated_files(orchestrator_result)
    
    # We should have exactly 1 file: the .puml source (since rendering failed and no markdown fallback is added)
    assert len(generated) == 1
    
    puml_file = generated[0]
    assert puml_file.path == "docs/architecture.puml"
    assert puml_file.content == "graph TD; A-->B;"
    assert puml_file.format == OutputFormat.PLANTUML
    assert puml_file.doc_type == DocumentationType.DIAGRAM
    assert puml_file.metadata["artifact_type"] == "diagram_source"


def test_extract_generated_files_merges_existing_files() -> None:
    """
    Verify that the runtime correctly merges newly generated documentation with existing 
    files previously saved in the repository branch.
    
    Specifically, it verifies:
    1. Newly generated files (like README and CHANGELOG) take precedence and overwrite old ones.
    2. Unmodified files already in the branch (like diagrams, API yaml files, and code files) 
       are preserved.
    3. Merged files are assigned their correct inferred categories and output formats.
    """
    orchestrator_result = {
        "documentation": "# New README",
        "changelog": "## New Changelog",
    }
    
    # Files that already existed in the branch
    existing_files = [
        {"path": "README.md", "content": "# Old README"},
        {"path": "docs/architecture.mmd", "content": "graph TD; A-->B;"},
        {"path": "api_documentation.yaml", "content": "openapi: 3.0.0"},
        {"path": "src/module.py", "content": "print('hello')"},
    ]

    generated = WorkflowRuntime._extract_generated_files(orchestrator_result, existing_files)

    # We should have 5 files total (New README, New Changelog, plus the 3 non-overwritten existing files)
    assert len(generated) == 5

    # Check that new files took precedence
    readme = next(f for f in generated if f.path == "README.md")
    assert readme.content == "# New README"

    changelog = next(f for f in generated if f.path == "CHANGELOG.md")
    assert changelog.content == "## New Changelog"

    # Check that existing files were merged with correct inferred types/formats
    diagram = next(f for f in generated if f.path == "docs/architecture.mmd")
    assert diagram.content == "graph TD; A-->B;"
    assert diagram.doc_type == DocumentationType.DIAGRAM
    assert diagram.format == OutputFormat.MERMAID

    api = next(f for f in generated if f.path == "api_documentation.yaml")
    assert api.content == "openapi: 3.0.0"
    assert api.doc_type == DocumentationType.API_REFERENCE
    assert api.format == OutputFormat.YAML

    code = next(f for f in generated if f.path == "src/module.py")
    assert code.content == "print('hello')"
    assert code.doc_type == DocumentationType.CODE_FILE
    assert code.format == OutputFormat.code


