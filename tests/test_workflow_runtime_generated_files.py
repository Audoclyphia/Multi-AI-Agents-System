from app.main import WorkflowRuntime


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

    assert generated[0]["path"] == "README.md"
    assert generated[1]["path"] == "CHANGELOG.md"

    comment_entries = [item for item in generated if item["path"].startswith("src/")]
    assert len(comment_entries) == 2
    assert comment_entries[0]["path"] == "src/service.py"
    assert comment_entries[0]["content"] == "def run():\n    pass\n"
    assert comment_entries[0]["metadata"]["source_agent"] == "comments"
    assert comment_entries[0]["metadata"]["patch_count"] == "1"

    assert comment_entries[1]["path"] == "src/utils.py"
    assert comment_entries[1]["metadata"]["patch_count"] == "2"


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
    assert generated[0]["path"] == "src/valid.py"
    assert generated[0]["content"] == "print('ok')\n"
