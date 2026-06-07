from app.main import WorkflowRuntime
from app.domain.entities.documentation import DocumentationFile
from app.domain.enums.doc_type import OutputFormat, DocumentationType

def test_extract_generated_files_includes_comment_file_results() -> None:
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

