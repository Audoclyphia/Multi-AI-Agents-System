"""Runtime configuration for the QA Verifier tiers."""

TIER1_ENTITY_HALLUCINATION_THRESHOLD = 0.25  # fail if >25% entities unknown to KG
CHANGELOG_HALLUCINATION_THRESHOLD = 0.25     # fail if >25% changelog mentions not in commit delta
CHANGELOG_HALLUCINATION_WARNING = 0.15       # log warning when rate exceeds this but still passes

# Toggle individual check categories
TIER1_STRUCTURAL_RULES_ENABLED = True
TIER1_SECURITY_CHECKS_ENABLED = True
TIER1_LINK_VALIDATION_ENABLED = True

TIER2_NLI_MODEL = "cross-encoder/nli-deberta-v3-small"  # ~85MB, CPU-friendly
TIER2_ENTAILMENT_THRESHOLD = 0.65              # claim is supported if score >= this
TIER2_MIN_CLAIMS = 5                           # decompose at least this many claims
TIER2_MAX_CLAIMS = 15                          # cap to control latency
TIER2_PASS_SCORE = 0.70                        # overall Tier 2 pass threshold
TIER2_HIGH_CONFIDENCE = 0.90                   # above this, skip Tier 3
TIER2_API_OPERATION_PASS_SCORE = 0.50          # % of operationIds that must resolve in KG

TIER3_PERIPHERAL_HOP = 2                       # how many hops to sample peripheral nodes
TIER3_PERIPHERAL_LIMIT = 15                    # max peripheral nodes to send to judge
TIER3_LLM_PASS_SCORE = 6                       # judge score (out of 10) to approve

LLM_TIMEOUT_SECONDS = 45.0  # max time to wait for any LLM call (increased from 30s for complex diagrams)

OVERALL_WEIGHTS = {1: 0.20, 2: 0.45, 3: 0.35}  # tier contribution to overall_score