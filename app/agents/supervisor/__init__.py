"""
Supervisor Agent Module.

This module provides the supervisor agent that orchestrates other documentation agents
using a "Supervisor-as-Tools" pattern where sub-agents are wrapped as tools.

Components:
    - SupervisorNodes: Workflow nodes for the supervisor graph
    - SupervisorState: State management for supervisor workflow
    - Agent Tools: Wrappers that expose agents as callable tools
    - SupervisorToolFactory: Factory for creating supervisor tools
"""

from .state import (
    SupervisorState,
    AgentToolCall,
    create_initial_supervisor_state,
)

from .nodes import (
    SupervisorNodes,
    SUPERVISOR_SYSTEM_PROMPT,
)

from .tools import (
    # Input Schemas
    DocSynthesizerInput,
    ChangelogComposerInput,
    FinishInput,
    # Tool Classes
    AgentAsTool,
    DocSynthesizerTool,
    ChangelogComposerTool,
    FinishTool,
    # Factory
    SupervisorToolFactory,
)


__all__ = [
    # State
    "SupervisorState",
    "AgentToolCall",
    "create_initial_supervisor_state",
    # Nodes
    "SupervisorNodes",
    "SUPERVISOR_SYSTEM_PROMPT",
    # Input Schemas
    "DocSynthesizerInput",
    "ChangelogComposerInput",
    "FinishInput",
    # Tools
    "AgentAsTool",
    "DocSynthesizerTool",
    "ChangelogComposerTool",
    "FinishTool",
    "SupervisorToolFactory",
]
