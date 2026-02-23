"""DocSynthesizer orchestrator state."""

from typing import List, Dict, Any, Optional, Annotated
from typing_extensions import TypedDict

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from ...domain.enums.agent_type import AgentType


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
    - ``markdown`` image ref    (e.g. ``![Auth Flow](docs/sequence_auth_flow.png)``)
    - ``path``     expected file path (e.g. ``docs/sequence_auth_flow.png``)
    """
    key: str
    markdown: str
    path: str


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
    task_id: str
    repository_context: Dict[str, Any]
    file_changes: List[Dict[str, Any]]

    # Sub-agent coordination  (parallel)
    planned_agents: List[str]              # agents selected during planning
    completed_agents: List[str]            # agents that have finished
    sub_agent_results: Dict[str, Any]      # agent_name -> result dict

    # Diagram configuration  (user-supplied or LLM-determined)
    diagram_specs: List[DiagramSpec]       # requested diagrams

    # Diagram <-> README binding  (derived from diagram_specs at plan time)
    diagram_placeholders: List[DiagramPlaceholder]
    generated_diagrams: Dict[str, str]     # key -> actual file path

    # Output assembly
    documentation_sections: Dict[str, str]  # agent_name -> raw output
    final_documentation: Optional[str]

    # Processing bookkeeping
    intermediate_results: List[Dict[str, Any]]
    error: Optional[str]
    metadata: Dict[str, Any]