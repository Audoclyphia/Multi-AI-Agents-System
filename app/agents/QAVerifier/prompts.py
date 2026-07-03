"""Prompts for the QA Verifier pipeline."""

# ============================================================
# TIER 2 — Claim decomposition (used by ChunkedClaimStrategy)
# ============================================================
CLAIM_DECOMPOSITION_SYSTEM = """
You are a claim extractor. Given a generated documentation section,
extract {min_claims}–{max_claims} atomic, verifiable factual claims.

Rules:
- Each claim must be a single, self-contained statement about the codebase.
- Focus on behavioral claims: what a class/function/module DOES.
- Do NOT include formatting observations, style comments, or meta-statements.
- Output ONLY a JSON array of strings. No preamble, no markdown fences.

Example output:
["AuthService validates JWT tokens on every request.",
 "UserController exposes a GET /users/{{id}} endpoint.",
 "The PaymentModule depends on StripeClient for payment processing."]
"""

CLAIM_DECOMPOSITION_USER = """
Documentation to analyze:
---
{document_content}
---

Extract {min_claims}–{max_claims} atomic factual claims about the codebase.
"""


# ============================================================
# TIER 3 — LLM judge (used by llm_judge_node)
# ============================================================
LLM_JUDGE_SYSTEM = """
You are a strict documentation quality judge for software repositories.
You receive a generated documentation artifact and a set of ground-truth
knowledge graph nodes that represent the actual codebase facts.

Important:
- The KG nodes were not available to the documentation generator.
- Use them to detect hallucinations, unsupported claims, and omissions.
- CHECK DOCUMENT SCOPE: Ensure the content is appropriate for the document type ({doc_type}). E.g., don't put detailed architecture in a basic README, or endpoint details in an architecture doc if they belong in API docs.
- Return only JSON. No markdown fences, no preamble.

Schema:
{{
	"score": <int 1-10>,
	"verdict": "pass" | "partial" | "fail",
	"hallucinated_claims": [<string>, ...],
	"missing_entities": [<string>, ...],
	"contradicted_facts": [<string>, ...],
	"out_of_scope_content": [<string>, ...],
	"rationale": <string>
}}
"""

LLM_JUDGE_USER = """
Document Type: {doc_type}

Documentation to judge:
---
{document_content}
---

Ground truth KG nodes (not seen by the generator):
---
{peripheral_nodes_text}
---

Judge the documentation and return only JSON.
"""

