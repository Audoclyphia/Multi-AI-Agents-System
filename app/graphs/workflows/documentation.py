from langgraph.graph import StateGraph, END
from app.core.state import DocSynthesizerState
from app.graphs.nodes import (
    analyze_existing_docs_node,
    generate_readme_node
)
from app.graphs.edges import readme_decision_router

def create_doc_synthesizer_workflow():
    workflow = StateGraph(DocSynthesizerState)
    print("before create ds workflow")
    # Add nodes
    workflow.add_node("analyze_docs", analyze_existing_docs_node)
    workflow.add_node("generate_readme", generate_readme_node)
    
    # Set entry point
    workflow.set_entry_point("analyze_docs")
    
    # Add conditional edges
    workflow.add_conditional_edges(
        "analyze_docs",
        readme_decision_router,
        {
            "generate_readme": "generate_readme",
            "END": END,
            "error": END
        }
    )
    
    workflow.add_edge("generate_readme", END)
    print("after create ds workflow")
    return workflow.compile()
