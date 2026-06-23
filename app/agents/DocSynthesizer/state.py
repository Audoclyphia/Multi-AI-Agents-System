"""DocSynthesizer orchestrator state.

Shared types used by multiple sub-agents (README, UML Diagrams, etc.)
live here so every sub-agent can import from one canonical location.
"""

from typing import List, Dict, Any, Optional, Annotated
from typing_extensions import TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from ...domain.enums.agent_type import AgentType


# -----------------------------------------------------------------------
# State reducers for parallel fan-out execution
# -----------------------------------------------------------------------

def _merge_dicts(a: Dict, b: Dict) -> Dict:
    """Merge two dicts — later lane updates win on key collision."""
    return {**a, **b}


def _append_list(a: List, b: List) -> List:
    """Append two lists — used to accumulate completed agent names."""
    return list(a) + list(b)


def _append_unique(a: List, b: List) -> List:
    """Append, deduplicating by value."""
    if not a:
        a = []
    if not b:
        b = []
    existing = set(a)
    return list(a) + [x for x in b if x not in existing]


# -----------------------------------------------------------------------
# Shared KG retrieval types  (used by README agent, UML agent, etc.)
# -----------------------------------------------------------------------

class ContextChunk(TypedDict, total=False):
    """A single piece of retrieved context from the knowledge graph."""
    name: str
    source: str                       # "relational" | "semantic"
    query: str                        # the Cypher or search text used
    data: Any                         # raw result rows / text snippets
    relevant_sections: List[str]      # which doc sections this serves


class RepositoryContext(TypedDict, total=False):
    """Structured context gathered from the knowledge graph.

    Built by merging raw ``ContextChunk`` results into a single dict
    that prompt-building functions consume.
    """
    name: str
    description: Optional[str]
    tech_stack: List[str]
    main_languages: List[str]
    entry_points: List[str]
    files: List[str]
    directory_structure: str
    dependencies: List[str]
    core_components: List[Dict[str, Any]]
    key_features: List[str]
    outbound_calls: List[str]
    inbound_contracts: List[str]
    cross_repo_integrations: List[str]
    has_cli: bool
    has_api: bool
    has_tests: bool
    license_type: Optional[str]
    package_manager: Optional[str]
    scripts: Dict[str, str]
    config_files: List[str]
    project_types: List[str]
    detected_badges: List[str]

    # Project-scope fields (populated when project_scope=True in config)
    project_name: Optional[str]
    project_description: Optional[str]
    sibling_repositories: List[Dict[str, Any]]
    cross_repo_topology: Dict[str, List[Dict[str, Any]]]

    # Badge guidance text (from BadgeDetectorTool)
    badge_guidance: Optional[str]


# -----------------------------------------------------------------------
# KG Schema representation  (shared — any retrieval agent needs this)
# -----------------------------------------------------------------------

class KGSchemaInfo(TypedDict, total=False):
    """Knowledge-graph schema descriptor."""
    node_kinds: List[str]                         # e.g. ["REPOSITORY","FILE","CLASS",...]
    relationship_types: List[str]                  # e.g. ["CONTAINS","USES",...]
    properties_by_kind: Dict[str, List[str]]       # kind → [prop1, prop2, ...]
    sample_nodes: List[Dict[str, Any]]             # small sample for LLM orientation
    has_vector_index: bool                          # whether a vector index exists


# Hardcoded schema — the indexing pipeline guarantees this structure.
KG_SCHEMA: KGSchemaInfo = {
    "node_kinds": [
        "REPOSITORY", "MODULE", "FILE", "CLASS",
        "INTERFACE", "FUNCTION", "CLUSTER", "ENDPOINT"
    ],
    "relationship_types": [
        "CONTAINS", "INHERITS", "USES", "IMPLEMENTS", "DEPENDS", "BELONGS_TO", "EXTERNAL_REPO_CALL",
    ],
    "properties_by_kind": {
        "REPOSITORY": ["name", "uri", "repo_id", "project_id", "file_path", "metadata_json", "created_at", "updated_at"],
        "MODULE":     ["name", "uri", "repo_id", "project_id", "file_path", "metadata_json", "created_at", "updated_at"],
        "FILE":       ["name", "uri", "repo_id", "project_id", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "summary_complexity_score",
                       "summary_is_cross_repo_candidate", "summary_outbound_calls", "summary_inbound_contracts",
                       "text_embedding", "metadata_json", "created_at", "updated_at"],
        "CLASS":      ["name", "uri", "repo_id", "project_id", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "summary_complexity_score",
                       "summary_is_cross_repo_candidate", "summary_outbound_calls", "summary_inbound_contracts",
                       "text_embedding", "metadata_json", "created_at", "updated_at"],
        "INTERFACE":  ["name", "uri", "repo_id", "project_id", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "summary_complexity_score",
                       "summary_is_cross_repo_candidate", "summary_outbound_calls", "summary_inbound_contracts",
                       "text_embedding", "metadata_json", "created_at", "updated_at"],
        "FUNCTION":   ["name", "uri", "repo_id", "project_id", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "summary_complexity_score",
                       "summary_is_cross_repo_candidate", "summary_outbound_calls", "summary_inbound_contracts",
                       "text_embedding", "metadata_json", "created_at", "updated_at"],
        "ENDPOINT":   ["name", "uri", "repo_id", "project_id", "file_path", "language", "code_snippet", "code_hash",
                       "summary_purpose", "summary_feature_domain", "summary_complexity_score",
                       "summary_is_cross_repo_candidate", "summary_outbound_calls", "summary_inbound_contracts",
                       "text_embedding", "metadata_json", "created_at", "updated_at"],
        "CLUSTER":    ["name", "uri", "repo_id", "project_id", "centroid", "summary_purpose", "summary_feature_domain",
                       "metadata_json", "created_at", "updated_at"],
    },
    "has_vector_index": True,
}

KG_CONCEPTUAL_SCHEMA: Dict[str, Any] = {
    "node_kinds": [
        {"kind": "REPOSITORY", "description": "Root node representing a code repository"},
        {"kind": "MODULE", "description": "A logical grouping of related files (package/directory)"},
        {"kind": "FILE", "description": "A single source code file"},
        {"kind": "CLASS", "description": "A class definition with methods and attributes"},
        {"kind": "INTERFACE", "description": "An interface or abstract contract"},
        {"kind": "FUNCTION", "description": "A standalone function or method"},
        {"kind": "ENDPOINT", "description": "An API route or web endpoint definition"},
        {"kind": "CLUSTER", "description": "A semantic grouping of related code by feature domain"},
    ],
    "relationship_types": [
        {"type": "CONTAINS", "description": "Parent contains child (repo→module→file→class→function)"},
        {"type": "INHERITS", "description": "Class extends another class"},
        {"type": "USES", "description": "Code element calls or references another"},
        {"type": "IMPLEMENTS", "description": "Class implements an interface"},
        {"type": "DEPENDS", "description": "Relation between the repository nodes and the repo's dependency files (pom.xml, requirements.txt, etc)"},
        {"type": "BELONGS_TO", "description": "Node belongs to a cluster or file"},
        {"type": "EXTERNAL_REPO_CALL", "description": "Cross-repository integration point"},
    ],
    "queryable_properties": {
        "identity": ["name", "uri", "repo_id", "file_path", "language"],
        "semantics": ["summary_purpose", "summary_feature_domain", "summary_complexity_score",
                       "summary_is_cross_repo_candidate", "summary_outbound_calls", "summary_inbound_contracts"],
        "content": ["code_snippet"],
    },
    "excluded_from_queries": [
        "text_embedding (internal vector — use semantic_search tool instead)",
        "centroid (internal clustering vector)",
        "code_hash (internal dedup hash)",
        "created_at / updated_at (internal timestamps)",
        "metadata_json (internal pipeline metadata)",
    ],
    "has_vector_index": True,
}



# -----------------------------------------------------------------------
# Diagram spec  (user / LLM-supplied request for a diagram)
# -----------------------------------------------------------------------

class DiagramSpec(TypedDict, total=False):
    """A single diagram that should be generated.

    ``diagram_type`` is a category (``architecture``, ``sequence``,
    ``class``, ``er``, ``flowchart``, ``component``, ).
    ``label`` is a human-friendly title (e.g.  ``"Auth Flow"``).
    ``description`` is an optional hint for the Diagrams agent.

    Multiple specs can share the same ``diagram_type``  e.g. two
    sequence diagrams for different flows.
    """
    diagram_type: str          # architecture | sequence | class | er | ...
    label: str                 # human-friendly title
    description: str           # optional context / hint for the diagram agent


# -----------------------------------------------------------------------
# Diagram placeholder contract  (derived at planning time)
# -----------------------------------------------------------------------

class DiagramPlaceholder(TypedDict):
    """Concrete placeholder the README embeds for one diagram.

    Built automatically from a ``DiagramSpec`` during planning:
    - ``key``      unique slug  (e.g. ``"sequence_auth_flow"``)
    - ``markdown`` image ref    (e.g. ``![Auth Flow](docs/sequence_auth_flow.mmd)``)
    - ``path``     expected file path (e.g. ``docs/sequence_auth_flow.mmd``)
    """
    key: str
    markdown: str
    path: str


# -----------------------------------------------------------------------
# Markdown reference contract  (derived at planning time)
# -----------------------------------------------------------------------

class MarkdownReference(TypedDict, total=False):
    """Reference to another markdown file being generated.

    Built automatically from ``markdown_outputs`` during planning:
    - ``file_path``  path to the markdown file (e.g. ``"docs/ARCHITECTURE.md"``)
    - ``title``     human-friendly title (e.g. ``"Architecture"``)
    - ``description`` brief description of content
    - ``sections``    list of section names (e.g. ``["Overview", "Features"]``)
    """
    file_path: str
    title: str
    description: str
    sections: List[str]


# -----------------------------------------------------------------------
# Per-agent lane state  (sent via Send for parallel fan-out)
# -----------------------------------------------------------------------

class AgentLaneState(TypedDict, total=False):
    """Isolated state slice sent to one agent lane via Send.

    Carries only the fields each invoker reads from the main state.
    Results are merged back into DocSynthesizerState via reducers.
    """
    agent_name: str
    repository_id: str
    task_id: str
    user_id: Optional[str]
    task_type: str
    repository_context: Dict[str, Any]
    cross_repo_topology: Dict[str, Any]
    retrieved_context: List[ContextChunk]
    agent_configs: Dict[str, Any]
    existing_docs: Dict[str, str]
    added_nodes: List[Dict[str, Any]]
    added_nodes_data: List[Dict[str, Any]]
    modified_nodes: List[Dict[str, Any]]
    after_modification_nodes: List[Dict[str, Any]]
    deleted_nodes: List[Dict[str, Any]]
    files: List[Dict[str, Any]]
    diagram_specs: List[DiagramSpec]
    retrieval_tasks: Dict[str, Any]
    diagram_placeholders: List[DiagramPlaceholder]
    markdown_references: List[MarkdownReference]


# -----------------------------------------------------------------------
# Main state
# -----------------------------------------------------------------------

class DocSynthesizerState(TypedDict, total=False):
    """
    State for the DocSynthesizer sub-orchestrator.

    Manages coordination between sub-agents (README, Diagrams, OpenAPI, Comments)
    running **in parallel**.
    """

    # Core conversation
    messages: Annotated[list[AnyMessage], add_messages]
    agent_type: AgentType

    # Task information
    current_task: Optional[Dict[str, Any]]
    task_type: str  # initialize | update | regenerate

    # Repository context
    repository_id: str
    project_id: str
    task_id: str
    user_id: Optional[str]  # User identifier for personalized memory
    repository_context: Dict[str, Any]
    cross_repo_topology: Dict[str, Any]
    retrieved_context: List[ContextChunk]
    added_nodes: List[Dict[str, Any]]
    added_nodes_data: List[Dict[str, Any]]
    modified_nodes: List[Dict[str, Any]]
    after_modification_nodes: List[Dict[str, Any]]
    deleted_nodes: List[Dict[str, Any]]
    files: List[Dict[str, Any]]
    retrieval_tasks: Dict[str, Any]

    # Sub-agent coordination  (parallel)
    planned_agents: List[str]              # agents selected during planning
    completed_agents: Annotated[List[str], _append_unique]           # agents that have finished
    sub_agent_results: Annotated[Dict[str, Any], _merge_dicts]     # agent_name -> result dict

    # Per-agent overrides  (caller-supplied)
    agent_configs: Dict[str, Any]          # agent_name -> kwargs forwarded to that agent
    existing_docs: Dict[str, str]          # agent_name -> prior output (update mode)
    agent_feedback: Dict[str, Any]         # agent_name -> QA feedback (regenerate mode)
    patch_attempted: bool
    pr_feedback: Optional[List[Any]]       # PR review feedback
    user_feedback: Optional[List[Any]]     # Explicit user feedback
    
    # Feedback targeting for precise sub-agent selection
    targeted_sub_agents: List[str]          # specific sub-agents to run (from PR review feedback)
    affected_files: List[str]              # files mentioned in feedback

    # Diagram configuration  (user-supplied or LLM-determined)
    diagram_specs: List[DiagramSpec]       # requested diagrams

    # Diagram <-> README binding  (derived from diagram_specs at plan time)
    diagram_placeholders: List[DiagramPlaceholder]
    generated_diagrams: Annotated[Dict[str, str], _merge_dicts]    # key -> actual file path

    # Markdown cross-references  (derived from markdown_outputs at plan time)
    markdown_references: List[MarkdownReference]  # other markdown files being generated

    # Output assembly
    documentation_sections: Annotated[Dict[str, str], _merge_dicts]  # agent_name -> raw output
    final_documentation: Optional[str]
    api_documentation: Optional[str]  # API docs stored separately from README

    # QA verifier bookkeeping
    qa_attempts: int                     # how many times QA retry loop has run
    qa_results: Dict[str, Any]           # agent_name -> QAVerifierAgent result dict

    # Processing bookkeeping
    intermediate_results: List[Dict[str, Any]]
    error: Optional[str]
    metadata: Dict[str, Any]