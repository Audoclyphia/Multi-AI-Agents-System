"""
Per-doc-type rubric definitions for LLM-judge scoring.
Rubrics are dynamically selected based on DocType, not hardcoded.
"""
from __future__ import annotations
from .doc_classifier import DocType

RUBRICS: dict[str, dict[str, dict[str, str]]] = {
    DocType.README.value: {
        "purpose_clarity": {
            "1.0": "Clearly states what the project does and why it exists in the opening.",
            "0.5": "Mentions what it is but purpose is buried or ambiguous.",
            "0.0": "No clear statement of what the project does.",
        },
        "setup_completeness": {
            "1.0": "Step-by-step installation with prerequisites and commands.",
            "0.5": "Brief or incomplete setup instructions.",
            "0.0": "No installation or setup information.",
        },
        "usage_examples": {
            "1.0": "At least one concrete code snippet or command showing usage.",
            "0.5": "Describes usage textually without executable examples.",
            "0.0": "No usage information.",
        },
        "structural_coherence": {
            "1.0": "Well-structured with logical heading hierarchy, not just a wall of text.",
            "0.5": "Has some structure but chaotic or inconsistent.",
            "0.0": "No structure, gibberish, or pure marketing copy.",
        },
        "source_faithfulness": {
            "1.0": "All claims match the source context — no invented dependencies, fake URLs, or fabricated features.",
            "0.5": "Mostly grounded, minor suspicious claims.",
            "0.0": "Contains claims clearly contradicted by or absent from the source context.",
        },
    },
    DocType.API_REFERENCE.value: {
        "endpoint_coverage": {
            "1.0": "Documents all endpoints visible in the source context.",
            "0.5": "Covers main endpoints but omits some from the source.",
            "0.0": "Endpoint list is incomplete or fabricated.",
        },
        "parameter_accuracy": {
            "1.0": "Parameters, types, and required/optional flags match the source.",
            "0.5": "Mostly accurate with minor mismatches.",
            "0.0": "Parameters are invented or contradict the source.",
        },
        "response_documentation": {
            "1.0": "Response schemas and status codes are documented and realistic.",
            "0.5": "Only partial response documentation.",
            "0.0": "No response documentation or entirely fabricated.",
        },
        "structural_coherence": {
            "1.0": "Follows a consistent structure per endpoint (method, path, params, responses).",
            "0.5": "Inconsistent structure across endpoints.",
            "0.0": "No recognizable API documentation structure.",
        },
        "source_faithfulness": {
            "1.0": "All documented endpoints and behaviors match the source context.",
            "0.5": "Mostly faithful with some minor additions.",
            "0.0": "Documents endpoints or behaviors not present in the source.",
        },
    },
    DocType.ARCHITECTURE.value: {
        "component_accuracy": {
            "1.0": "All named components match classes/services visible in the source context.",
            "0.5": "Most components match, some invented or missing.",
            "0.0": "Components are largely fabricated or unrecognizable from source.",
        },
        "relationship_accuracy": {
            "1.0": "Described relationships (calls, depends on, stores in) match the source.",
            "0.5": "Some relationships are plausible but not verifiable from source.",
            "0.0": "Relationships are invented or clearly wrong.",
        },
        "completeness": {
            "1.0": "Covers the main architectural concerns visible in the codebase.",
            "0.5": "Covers part of the architecture but misses significant areas.",
            "0.0": "Entirely incomplete or superficial.",
        },
        "source_faithfulness": {
            "1.0": "Every architectural claim is grounded in the source context.",
            "0.5": "Mostly grounded, some speculative.",
            "0.0": "Describes an architecture that doesn't match the source.",
        },
    },
    DocType.CHANGELOG.value: {
        "entry_clarity": {
            "1.0": "Each entry clearly describes what changed and why.",
            "0.5": "Entries exist but are vague or incomplete.",
            "0.0": "No clear description of changes.",
        },
        "scope_accuracy": {
            "1.0": "Changes mentioned correspond to real changes visible in the source context.",
            "0.5": "Some changes are plausible, some seem invented.",
            "0.0": "Changes described are not grounded in the source.",
        },
        "categorization": {
            "1.0": "Changes are properly categorized (Added, Changed, Fixed, Removed).",
            "0.5": "Partial categorization or inconsistent.",
            "0.0": "No categorization.",
        },
    },
    DocType.TUTORIAL.value: {
        "step_progression": {
            "1.0": "Logical, easy-to-follow sequence of steps.",
            "0.5": "Steps are included but may confusingly skip intermediate states.",
            "0.0": "A wall of text lacking actionable steps.",
        },
        "learning_objective_met": {
            "1.0": "Clearly states a goal and demonstrably achieves it.",
            "0.5": "Goal is fuzzy or partially achieved.",
            "0.0": "No clear objective or fails to teach the concept.",
        },
        "source_faithfulness": {
            "1.0": "Concepts and code examples match the source context perfectly.",
            "0.5": "Mostly grounded, but uses non-existent APIs.",
            "0.0": "Fabricated content that misrepresents the actual project.",
        },
    },
    DocType.MODULE_GUIDE.value: {
        "domain_clarity": {
            "1.0": "Precisely outlines the module's responsibility boundaries.",
            "0.5": "Briefly describes the module but mixes concerns.",
            "0.0": "Does not explain what the module handles.",
        },
        "interface_coverage": {
            "1.0": "Documents public classes/functions effectively.",
            "0.5": "Some coverage of public APIs, but major omissions.",
            "0.0": "No usable interface mappings.",
        },
        "source_faithfulness": {
            "1.0": "Fully grounded in the actual codebase.",
            "0.5": "Mostly factual, some hallucinations.",
            "0.0": "Describes an imaginary module.",
        },
    },
    DocType.UNKNOWN.value: {
        "content_quality": {
            "1.0": "Content is well-written, coherent, and technically meaningful.",
            "0.5": "Partially coherent but with gaps or issues.",
            "0.0": "Incoherent, empty, or meaningless.",
        },
        "source_faithfulness": {
            "1.0": "Claims match the source context provided.",
            "0.5": "Mostly grounded.",
            "0.0": "Contains claims that contradict the source.",
        },
    },
}

COMPOSITE_WEIGHTS: dict[str, dict[str, float]] = {
    DocType.README.value: {
        "purpose_clarity": 0.25,
        "setup_completeness": 0.20,
        "usage_examples": 0.20,
        "structural_coherence": 0.15,
        "source_faithfulness": 0.20,
    },
    DocType.API_REFERENCE.value: {
        "endpoint_coverage": 0.25,
        "parameter_accuracy": 0.25,
        "response_documentation": 0.20,
        "structural_coherence": 0.10,
        "source_faithfulness": 0.20,
    },
    DocType.ARCHITECTURE.value: {
        "component_accuracy": 0.30,
        "relationship_accuracy": 0.25,
        "completeness": 0.20,
        "source_faithfulness": 0.25,
    },
    DocType.CHANGELOG.value: {
        "entry_clarity": 0.35,
        "scope_accuracy": 0.40,
        "categorization": 0.25,
    },
    DocType.TUTORIAL.value: {
        "step_progression": 0.40,
        "learning_objective_met": 0.30,
        "source_faithfulness": 0.30,
    },
    DocType.MODULE_GUIDE.value: {
        "domain_clarity": 0.30,
        "interface_coverage": 0.40,
        "source_faithfulness": 0.30,
    },
    DocType.UNKNOWN.value: {
        "content_quality": 0.60,
        "source_faithfulness": 0.40,
    },
}
