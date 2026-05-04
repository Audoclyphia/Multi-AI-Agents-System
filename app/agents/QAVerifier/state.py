"""QA Verifier Agent State — tiered verification pipeline."""

from typing import List, Dict, Any, Optional, Annotated
from typing_extensions import TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from ...domain.enums.agent_type import AgentType
from ...domain.enums.doc_type import DocumentationType


class ClaimVerdict(TypedDict, total=False):
    """Result of verifying a single atomic claim."""
    claim: str                      # the atomic claim text
    source_node_uri: str            # KG node used for verification
    label: str                      # "entailment" | "contradiction" | "neutral"
    score: float                    # NLI confidence 0.0–1.0
    rationale: str                  # optional: LLM judge explanation


class TierResult(TypedDict, total=False):
    """Outcome from one verification tier."""
    tier: int                       # 1 | 2 | 3
    passed: bool
    score: float                    # aggregate 0.0–1.0
    issues: List[str]               # human-readable failure reasons
    claim_verdicts: List[ClaimVerdict]
    used_node_uris: List[str]       # KG nodes the tier queried


class QAVerifierState(TypedDict, total=False):
    # ---- Identity ----
    requesting_agent: AgentType
    doc_type: str                   # "readme" | "api" | "uml" | "comments" | "changelog"
    repository_id: str

    # ---- Input: what we are verifying ----
    document_content: str           # the generated document text
    generated_node_uris: List[str]  # URIs the generator retrieved (to AVOID reusing)

    # ---- Commit delta (used by ChangelogCommitStrategy) ----
    # Each item is a dict with at least {"name": str, "file_path": str}
    modified_nodes: List[Dict[str, Any]]
    added_nodes: List[Dict[str, Any]]
    deleted_nodes: List[Dict[str, Any]]

    # ---- Tier results ----
    tier1_result: Optional[TierResult]
    tier2_result: Optional[TierResult]
    tier3_result: Optional[TierResult]

    # ---- Final verdict ----
    verification_passed: bool
    overall_score: float            # weighted aggregate 0.0–1.0
    feedback: Optional[Dict[str, Any]]  # structured feedback for retry

    # ---- Routing control ----
    active_tier: int                # which tier is currently executing
    skip_tier2: bool                # True if Tier 1 already failed hard
    skip_tier3: bool                # True if Tier 2 gave high confidence

    # ---- LangGraph messages ----
    messages: Annotated[list[AnyMessage], add_messages]