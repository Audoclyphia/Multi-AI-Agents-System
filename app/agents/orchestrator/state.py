"""Orchestrator state."""

import operator
from typing import Annotated, Any, Dict, List, Optional

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict
from .intent_classifier import IntentType
from app.domain.enums.KG_Schema.node import Node

class AgentStep(TypedDict, total=False):
    agent_name: str
    dependencies: List[str]
    parameters: Dict[str, Any]

class PlanOutput(TypedDict, total=False):
    steps: List[AgentStep]

class OrchestratorState(TypedDict, total=False):
    """
    State for the top-level orchestrator graph.

    The orchestrator fans out to DocSynthesizer and ChangelogComposer in
    parallel, collects their results, and assembles the final output.

    ``task_type`` drives which agents run:
    - ``"initialize"`` — DocSynthesizer only (no commits yet).
    - ``"update"``     — DocSynthesizer + ChangelogComposer in parallel
                         (only when commit data is present in task_data).
    """

    # LangGraph message log (useful for tracing / debugging).
    messages: Annotated[list[AnyMessage], add_messages]

    # ---- Task info ----
    task_id: str
    repository_id: str
    user_id: Optional[str]          # User identifier for personalized memory
    task_type: str                  # "initialize" | "update"

    # ---- Intent & Feedback (Phase 1) ----
    intent_type: Optional[IntentType]      # e.g., "data_query", "system_query", "feedback"
    intent_metadata: Dict[str, Any] # Metadata carrying feedback sources
    targeted_agents: List[str]      # Agents targeted by feedback
    agent_feedback: Optional[Dict[str, Any]] # QA feedback
    pr_review_comments: Optional[List[Dict[str, Any]]] # User PR feedback

    # Raw payload decoded to a plain dict.
    # For update tasks this contains commits, modified/deleted nodes,
    # files, current doc artifacts, and repository metadata.
    task_data: Dict[str, Any]

    # Normalized delta payload (extracted from task_data once at run start).
    added_nodes: List[str]
    modified_nodes: List[Node]
    deleted_nodes: List[Node]
    files: List[Dict[str, Any]]

    # ---- Configuration ----
    # Loaded from relational db based on repository_id
    documentation_config: Dict[str, Any]
    artifact_plan: List[Dict[str, Any]]

    # ---- Update Data:
    existing_docs: Optional[Dict[str, Any]]   # Existing documentation artifacts

    # ---- Execution plan (set by planner_node / scheduler_node) ----
    agents_to_run: List[str]        # e.g. ["doc_synthesizer", "changelog"]
    plan: PlanOutput

    # ---- Results (set by execute_node) ----
    # agent_name -> {"status": "success"|"failed", "content": str, ...}
    agent_results: Annotated[Dict[str, Any], operator.ior]

    # ---- Final output (set by assemble_node) ----
    final_output: Optional[Dict[str, Any]]

    # ---- Error propagation ----
    error: Optional[str]
