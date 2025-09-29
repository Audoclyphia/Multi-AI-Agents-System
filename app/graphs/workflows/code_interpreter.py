from langgraph.graph import StateGraph, END
from app.core.state import CodeInterpreterState
from app.graphs.nodes import (
    split_files_node,
    summary_node
)

# from app.graphs.edges import (
#     should_skip_to_query,
#     should_continue_after_load,
#     should_continue_after_split,
#     should_continue_after_embedding
# )

def create_code_interpreter_workflow() -> StateGraph:
    
    # Initialize the graph
    workflow = StateGraph(CodeInterpreterState)
    
    # Add nodes
    workflow.add_node("split_files", split_files_node)
    workflow.add_node("summary", summary_node)
    
    # Set entry point
    workflow.set_entry_point("split_files")


    # Add conditional edges

    
    # Query always ends
    workflow.add_edge("split_files", "summary")
    workflow.add_edge("summary", END)
    
    return workflow.compile()