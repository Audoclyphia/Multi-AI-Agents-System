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
 "UserController exposes a GET /users/{id} endpoint.",
 "The PaymentModule depends on StripeClient for payment processing."]
"""

CLAIM_DECOMPOSITION_USER = """
Documentation to analyze:
---
{document_content}
---

Extract {min_claims}–{max_claims} atomic factual claims about the codebase.
"""
