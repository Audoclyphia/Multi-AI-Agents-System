from langgraph.graph import StateGraph, START, END
from app.agents.CodeInterpreter.state import CodeInterpreterState
from app.agents.CodeInterpreter.nodes import (
    create_tree_node,
    sync_semantics_node,
    parse_code_node,
    kg_construction_node
)
from app.agents.CodeInterpreter.edges import decide_init_or_update

def create_code_interpreter_workflow() -> StateGraph:
    """Unified workflow with conditional routing for init and update scenarios"""
    
    workflow = StateGraph(CodeInterpreterState)
    
    # Add nodes
    workflow.add_node("create_tree", create_tree_node)
    workflow.add_node("sync_semantics", sync_semantics_node)
    workflow.add_node("parse_code", parse_code_node)
    workflow.add_node("kg_construction", kg_construction_node)
    
    # Conditional routing from START
    workflow.add_conditional_edges(
        START,
        decide_init_or_update,
        {
            "init": "create_tree",
            "update": "sync_semantics"
        }
    )
    
    # Both paths converge to semantic analysis
    workflow.add_edge("create_tree", "sync_semantics")
    workflow.add_edge("sync_semantics", "parse_code")
    workflow.add_edge("parse_code", "kg_construction")
    workflow.add_edge("kg_construction", END)
    
    return workflow.compile()