"""QA Verifier Agent State"""

from typing import List, Dict, Any, Optional, Annotated
from typing_extensions import TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

from ...domain.enums.agent_type import AgentType


class QAVerifierState(TypedDict, total=False):
    requesting_agent: AgentType
    messages: Annotated[list[AnyMessage], add_messages]
    feedback: Optional[Dict[str, Any]]
    