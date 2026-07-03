"""Integration tests for DocSynthesizer orchestrator feedback ingestion and QA failure logging.

Runs with:
    pytest tests/test_orchestrator_feedback.py
"""

import pytest
from app.agents.DocSynthesizer.nodes import ingest_user_feedback, log_qa_failure_memory

@pytest.mark.asyncio
async def test_ingest_user_feedback():
    store = {}
    repo_id = "test-org/test-repo"
    user_id = "user456"

    # Mock State with both user feedback and PR feedback
    state = {
        "repository_id": repo_id,
        "user_id": user_id,
        "user_feedback": [
            "Use clear and professional docstrings.",
            {"category": "audience", "value": "senior engineers"},
        ],
        "pr_feedback": [
            "The generated inline comments in python are too verbose.",
            {"feedback": "The UML diagram has broken syntax or missing boxes", "agent": "uml"},
        ]
    }

    # Run ingestion
    await ingest_user_feedback(state, store)

    # 1. Verify User Preferences saved
    user_prefs = store.get(("_user_", user_id))
    assert user_prefs is not None
    assert len(user_prefs) == 2
    
    # Verify categories and values
    pref_values = [p["value"] for p in user_prefs]
    assert "Use clear and professional docstrings." in pref_values
    assert "senior engineers" in pref_values

    # 2. Verify PR Feedbacks written as negative examples to repository scopes
    comment_repo_mems = store.get(("comment", repo_id))
    assert comment_repo_mems is not None
    assert len(comment_repo_mems) == 1
    assert comment_repo_mems[0]["type"] == "failure_pattern"
    assert "python are too verbose" in comment_repo_mems[0]["failure_reason"]

    uml_repo_mems = store.get(("uml", repo_id))
    assert uml_repo_mems is not None
    assert len(uml_repo_mems) == 1
    assert uml_repo_mems[0]["type"] == "render_fix"
    assert "broken syntax" in uml_repo_mems[0]["error"]


@pytest.mark.asyncio
async def test_log_qa_failure_memory():
    store = {}
    repo_id = "test-org/test-repo"

    # Mock state
    state = {
        "repository_id": repo_id,
    }

    # Mock QA feedback critique
    feedback = {
        "critique": "The docstring has incorrect parameters.",
        "issues": [
            "Missing param 'x' documentation.",
            "Incorrect return type description."
        ]
    }

    # Log QA failure memory for comment agent
    await log_qa_failure_memory("comment", feedback, state, store)

    # Verify repository-level memory
    repo_mems = store.get(("comment", repo_id))
    assert repo_mems is not None
    assert len(repo_mems) == 1
    assert repo_mems[0]["type"] == "failure_pattern"
    
    failure_reason = repo_mems[0]["failure_reason"]
    assert "incorrect parameters" in failure_reason
    assert "Missing param 'x'" in failure_reason
    assert "Incorrect return type" in failure_reason

    # Verify global-level memory
    global_mems = store.get(("_global_", "comment"))
    assert global_mems is not None
    assert len(global_mems) == 1
    assert global_mems[0]["type"] == "failure_pattern"
    assert "incorrect parameters" in global_mems[0]["failure_reason"]
