from app.core.state import CodeInterpreterState, DocSynthesizerState

def should_skip_to_query(state: CodeInterpreterState) -> str:
    if (state.get("embeddings_generated")): 
        return "skip"
    return "continue"

def should_continue_after_load(state: CodeInterpreterState) -> str:
    if state.get("error"):
        return "error"
    if not state.get("files"):
        return "no_files"
    return "continue"

def should_continue_after_split(state: CodeInterpreterState) -> str:
    if state.get("error"):
        return "error"
    if not state.get("chunks"):
        return "no_chunks"
    return "continue"

def should_continue_after_embedding(state: CodeInterpreterState) -> str:
    print("CHECKING EMBEDDINGS STATUS...")
    if state.get("error"):
        print(f"ERROR DETECTED: {state.get('error')}")
        return "end"
    
    if state.get("embeddings_generated"):
        print("I am continuing to summary node!!")
        return "continue"
    
    print("Embeddings not generated, ending workflow")
    return "end"


# Doc Synthesizer Edges
def doc_synthesizer_router(state: DocSynthesizerState) -> str:
    """Route to next doc synthesizer task"""
    current_task = state.get("current_task", "readme")
    completed = state.get("completed_tasks", [])
    
    if state.get("error"):
        return "error"
    
    task_flow = {
        "readme": "generate_readme" if "readme" not in completed else "update_comments",
        "comments": "update_comments" if "comments" not in completed else "generate_docstrings", 
        "docstrings": "generate_docstrings" if "docstrings" not in completed else "generate_api_docs",
        "api_docs": "generate_api_docs" if "api_docs" not in completed else "complete",
        "complete": "END"
    }
    
    return task_flow.get(current_task, "END")

def should_continue_doc_synthesis(state: DocSynthesizerState) -> str:
    """Check if doc synthesis should continue"""
    if state.get("error"):
        return "error"
    if state.get("current_task") == "complete":
        return "END"
    return "continue"


def readme_decision_router(state: DocSynthesizerState) -> str:
    """Route based on README analysis decision"""
    decision = state.get("readme_decision", "CREATE")
    
    if state.get("error"):
        return "error"
    
    routing_map = {
        "CREATE": "generate_readme",
        "UPDATE": "generate_readme", 
        "END": "END"
    }
    
    return routing_map.get(decision, "generate_readme")

