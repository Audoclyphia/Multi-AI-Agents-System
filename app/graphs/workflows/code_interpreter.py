from langgraph.graph import StateGraph, END
from app.core.state import CodeInterpreterState
from app.graphs.nodes import (
    start_node,
    load_files_node,
    split_files_node,
    generate_embeddings_node,
    query_node,
    summary_node
)

from app.graphs.edges import (
    should_skip_to_query,
    should_continue_after_load,
    should_continue_after_split,
    should_continue_after_embedding
)

def create_code_interpreter_workflow() -> StateGraph:
    
    # Initialize the graph
    workflow = StateGraph(CodeInterpreterState)
    print("in create code interpreter workflow...")
    # Add nodes
    workflow.add_node("start_node", start_node)
    workflow.add_node("split_files", split_files_node)
    workflow.add_node("generate_embeddings", generate_embeddings_node)
    workflow.add_node("summary", summary_node)
    
    # Set entry point
    workflow.set_entry_point("start_node")
    workflow.add_edge("start_node", "split_files")
    
    workflow.add_conditional_edges(
        "split_files",
        should_continue_after_split,
        {
            "continue": "generate_embeddings",
            "error": END,
            "no_chunks": END
        }
    )
    
    # Add edge from generate_embeddings - ADD DEBUGGING
    print("Before adding conditional edge from generate_embeddings to summary")
    workflow.add_conditional_edges(
        "generate_embeddings",
        should_continue_after_embedding,
        {
            "continue": "summary",
            "end": END
        }
    )
    print("Added edge from generate_embeddings to summary")
    
    # Debug before adding the final edge
    print("Before adding edge from summary to END")
    workflow.add_edge("summary", END)
    print("Added edge from summary to END")
    
    compiled = workflow.compile()
    print("Workflow compiled successfully")
    return compiled