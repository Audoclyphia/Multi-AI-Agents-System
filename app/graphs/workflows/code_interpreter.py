from langgraph.graph import StateGraph, END
from core.state import CodeInterpreterState
from graphs.nodes import (
    load_files_node,
    split_files_node,
    generate_embeddings_node,
    query_node
)

from graphs.edges import (
    should_continue_after_load,
    should_continue_after_split,
    should_query
)

def create_code_interpreter_workflow() -> StateGraph:
    
    # Initialize the graph
    workflow = StateGraph(CodeInterpreterState)
    
    # Add nodes
    workflow.add_node("load_files", load_files_node)
    workflow.add_node("split_files", split_files_node)
    workflow.add_node("generate_embeddings", generate_embeddings_node)
    workflow.add_node("query", query_node)
    
    # Set entry point
    workflow.set_entry_point("load_files")
    
    # Add conditional edges
    workflow.add_conditional_edges(
        "load_files",
        should_continue_after_load,
        {
            "continue": "split_files",
            "error": END,
            "no_files": END
        }
    )
    
    workflow.add_conditional_edges(
        "split_files",
        should_continue_after_split,
        {
            "continue": "generate_embeddings",
            "error": END,
            "no_chunks": END
        }
    )
    
    # Add edge from generate_embeddings
    workflow.add_conditional_edges(
        "generate_embeddings",
        should_query,
        {
            "query": "query",
            "end": END
        }
    )
    
    # Query always ends
    workflow.add_edge("query", END)
    
    return workflow.compile()