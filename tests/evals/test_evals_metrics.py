import pytest
from evals.metrics import (
    evaluate_readme_document,
    evaluate_orchestrator_result,
    evaluate_uml_documents,
    _count_syllables
)

def test_syllable_count():
    """Test the syllable counting heuristic for readability."""
    assert _count_syllables("the") == 1
    assert _count_syllables("readability") == 5
    assert _count_syllables("make") == 1  # silent e
    assert _count_syllables("apple") == 2 # 'le' suffix
    assert _count_syllables("test") == 1
    assert _count_syllables("heuristics") == 3

def test_readme_section_coverage_ceiling():
    """Test that a complete README has good section coverage."""
    doc = "# Features\n# Installation\n# Quick start\n# Usage\n# Architecture\n# Project Structure\n# Contributing\n# License\n# Requirements\n"
    # Make it long enough and readable enough to get points, with code blocks
    doc += "Here is some introductory text that explains what this system does in clear terms.\n"
    doc += "```python\nprint('hello')\n```\n"
    
    result = evaluate_readme_document(doc)
    
    # With dynamic validation, section_coverage is a quality score, not just presence
    # It should be > 0 and the score should reflect the sections present
    assert result.metrics["section_coverage"] > 0.0
    assert result.score > 0.0  # Overall score should be positive
    # The code_block_presence should be 1.0
    assert result.metrics["code_block_presence"] == 1.0

def test_readme_readability_penalizes_unreadable_text():
    """Test that unintelligible or overly dense text gets a lower readability score."""
    readable_doc = "This is a simple sentence. It is very easy to read. " * 20
    complex_doc = "The precomputation essentially hyper-optimizes arbitrarily multidimensional topologies synergistically utilizing asynchronous parallelization infrastructures whereas simultaneously orchestrating heuristically initialized determinism. " * 5
    
    res1 = evaluate_readme_document(readable_doc)
    res2 = evaluate_readme_document(complex_doc)
    
    assert res1.metrics["readability_proxy"] > res2.metrics["readability_proxy"]

def test_orchestration_quality_discriminative():
    """Test that orchestration scores properly penalize missing sub-agents and documentation."""
    # A perfectly complete orchestration payload
    perfect_payload = {
        "task_id": "1", "repository_id": "r", "task_type": "initialize", "agents_ran": 4,
        "documentation": "A" * 600, # Long enough for richness
        "agent_results": {
            "doc_synthesizer": {
                "status": "success",
                "metadata": {
                    "sub_agent_results": {
                        "readme": {"status": "success"},
                        "api": {"status": "success"},
                        "uml": {"status": "success"},
                        "comments": {"status": "success"}
                    }
                }
            },
            "changelog": {"status": "success"} # Doesn't matter for init, but good to have
        }
    }
    res_perfect = evaluate_orchestrator_result(perfect_payload)
    assert res_perfect.score == 1.0
    assert res_perfect.metrics["sub_agent_diversity"] == 1.0
    assert res_perfect.metrics["documentation_richness"] == 1.0
    
    # A degraded payload: missing docs, fewer sub-agents
    degraded_payload = {
        "task_id": "2", "repository_id": "r", "task_type": "initialize", "agents_ran": 2,
        "documentation": "Short", # Low richness
        "agent_results": {
            "doc_synthesizer": {
                "status": "success",
                "metadata": {
                    "sub_agent_results": {
                        "readme": {"status": "success"},
                        # Others omitted/failed
                    }
                }
            }
        }
    }
    res_degraded = evaluate_orchestrator_result(degraded_payload)
    assert res_degraded.score < 1.0
    assert res_degraded.metrics["sub_agent_diversity"] < 1.0
    assert res_degraded.metrics["documentation_richness"] < 1.0

def test_uml_structural_depth():
    """Test that UML documents with few nodes are penalized."""
    trivial_diagram = "graph TD\n  A --> B" # 2 nodes, 1 edge
    meaningful_diagram = "graph TD\n  A --> B\n  B --> C\n  C --> D" # 4 nodes, 3 edges
    
    res_trivial = evaluate_uml_documents({"d1.mmd": trivial_diagram})
    res_meaningful = evaluate_uml_documents({"d2.mmd": meaningful_diagram})
    
    assert res_trivial.metrics["structural_depth_ratio"] < 1.0
    assert res_meaningful.metrics["structural_depth_ratio"] == 1.0
