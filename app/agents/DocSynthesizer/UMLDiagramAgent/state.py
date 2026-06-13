"""State Definition for the UML Diagrams Generator Agent."""

from typing import (
    Annotated, Any, Callable, Dict, List, Literal,
    NamedTuple, Optional, Tuple, TypedDict,
)
from enum import Enum

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from ..state import ContextChunk, RepositoryContext

# ============================================================================
# Configuration Enums
# ============================================================================

class DiagramType(str, Enum):
    """Types of UML diagrams supported."""
    CLASS = "class"
    SEQUENCE = "sequence"
    ARCHITECTURE = "architecture"
    # USE_CASE = "use_case" # Might not be implemented


class DiagramSyntax(str, Enum):
    """Output rendering syntax.  Drives which DiagramPromptBuilder is selected."""
    MERMAID = "mermaid"
    PLANTUML = "plantuml"

# ============================================================================
# TypedDicts
# ============================================================================


class DiagramSpec(TypedDict, total=False):
    """Specification for a single diagram to be generated."""
    type: DiagramType
    syntax: DiagramSyntax   # Rendering syntax: defaults to MERMAID when absent
    title: str
    description: str
    include_in_readme: bool # Default false for all, true for arch diagram
    include_legend: bool    # Whether to include a legend in the diagrams
    style: Optional[str]    # Optional style hint (e.g. "simple", "detailed", "include attributes", etc..)
    scope: str              # Class: Specific Module level, whole repo, etc..
                            # Arch: Deployment view, logical view, etc..
                            # Seq: Specific module, specific function, etc..
    whole_project: Optional[bool] # For including the other multi-repo in the diagram (more used in Arch. Diagrams)


# ============================================================================
# Delta-update types  (KG changeset passed into the update workflow)
# ============================================================================

class KGNodeChange(TypedDict, total=False):
    """One changed KG node as resolved by the triage node."""
    uri: str
    kind: str          # e.g. CLASS, FUNCTION, MODULE, FILE
    name: str
    file_path: str
    change_type: str   # "added" | "modified" | "deleted"


class KGChangeSet(TypedDict, total=False):
    """Resolved set of KG changes for a single commit / update request."""
    changes: List[KGNodeChange]
    changed_kinds: List[str]  # de-duplicated list of unique kinds that changed


# ============================================================================
# Strategy type  (used by generators/ to register per-type behaviour)
# ============================================================================

RetrievalCallsFn = Callable[[str, "DiagramSpec"], List[tuple]]
ContextCheckFn = Callable[[List[ContextChunk]], Tuple[bool, str]]
# Takes the resolved KG changeset + the diagram spec; returns True if this
# diagram instance is potentially affected and should be regenerated.
AffectedFn = Callable[[KGChangeSet, "DiagramSpec"], bool]


class DiagramStrategy(NamedTuple):
    """Everything the shared pipeline needs for a single diagram type."""
    get_retrieval_calls: RetrievalCallsFn
    generation_guidance: str
    is_context_sufficient: ContextCheckFn
    is_affected_by_changes: AffectedFn
    syntax_rules: str = ""


# ============================================================================
# Agent-level config & state
# ============================================================================
def _merge_diagram_results(left: Dict, right: Dict) -> Dict:
    """Reducer function: Merge two dicts of diagram results (content or files).

    In case of key conflicts, right-hand dict takes precedence.
    """
    merged = dict(left.copy() or {})
    merged.update(right or {})
    return merged

class DiagramsConfig(TypedDict):
    """Configuration for the Diagrams sub-agent."""
    diagrams: Dict[str, DiagramSpec]


class UMLDiagramAgentState(TypedDict, total=False):
    """State for the UML Diagram Agent.

    Follows Option C architecture:
        shared_bulk_retrieval → fan_out_generate → END
    Each diagram's type-specific retrieval, generation, and validation
    happen inside the fan-out node via asyncio.gather.
    """
    # ---- Input ----------------------------------------------------------
    repository_id: str
    task_id: str
    # project_id: Optional[str]
    user_id: Optional[str]  # User identifier for personalized memory

    # ---- Configuration ---------------------------------------------------
    config: DiagramsConfig  # holds a ``diagrams`` dict of DiagramSpec

    messages: Annotated[list[AnyMessage], add_messages]

    # ---- Agentic retrieval results --------------------------------------
    retrieved_context: List[ContextChunk]
    retrieval_rounds: int              # how many shared retrieval rounds done

    # ---- Structured context (built from context chunks) -----------------
    repository_context: RepositoryContext
    cross_repo_topology: Dict[str, Any]

    # ---- Generation state ------------------------------------------------
    current_step: Literal[
        "shared_retrieval",
        "fan_out",
        "done",
        None,
    ]

    # ---- Output ----------------------------------------------------------
    diagram_content: Annotated[Dict[str, str], _merge_diagram_results]
    diagram_files: Annotated[Dict[str, str], _merge_diagram_results]


    # ---- Update mode  ---------------------------------------------------
    update_mode: bool                                # True if updating existing diagrams
    existing_diagram_content: Dict[str, str]         # diagram key -> existing Mermaid code
    added_nodes: Optional[List[Dict[str, Any]]]
    modified_nodes: Optional[List[Dict[str, Any]]]
    deleted_nodes: Optional[List[Dict[str, Any]]]
    files: Optional[List[Dict[str, Any]]]
    changed_files: Optional[List[str]]
    changed_node_uris: Optional[List[str]]
    context_sufficient: bool                         # from ReadmeAgent protocol
    retry_count: int                                # global retry counter


    # ---- Delta-update fields (update workflow only) ---------------------
    # Resolved changeset built by triage_node from the raw URIs.
    kg_changeset: Optional[KGChangeSet]
    # Diagrams that triage determined are NOT affected by the current changes.
    # Passed through directly to diagram_content via the reducer; never sent
    # to a lane.  Dict[diagram_key -> existing_mermaid_code].
    diagrams_to_skip: Optional[Dict[str, str]]

    # ---- Error handling --------------------------------------------------
    error: Optional[str]
    qa_feedback: Optional[Dict[str, Any]]


class SpecificDiagramState(TypedDict, total=False):
    # ---- Inputs (set by fan_out_node) -----------------------------------
    repository_id: str
    project_id: Optional[str]
    user_id: Optional[str]
    diagram_key: str
    spec: DiagramSpec
    repository_context: RepositoryContext
    cross_repo_topology: Dict[str, Any]
    update_mode: bool
    existing_content: Optional[str]
    # How this lane should retrieve context:
    #   "full_generate"  — run the full strategy retrieval calls (default).
    #   "delta_update"   — only query the changed nodes' neighbourhood.
    change_type: Literal["full_generate", "delta_update"]
    # KG node URIs that changed (passed from UMLDiagramAgentState; used in
    # delta_update mode to scope the neighbourhood query).
    changed_uris: Optional[List[str]]
    # ---- Pipeline data --------------------------------------------------
    full_context: List[ContextChunk]
    diagram_content: str
    render_fix_attempts: int
    render_error: Optional[str]
    render_error_history: List[str]
    # ---- Outputs --------------------------------------------------------
    result_key: str
    result_content: str
    result_error: Optional[str]
    context_insufficient: bool
    qa_feedback: Optional[Dict[str, Any]]
