from core.state import CodeInterpreterState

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
    if state.get("embeddings_generated"):
        return "continue"
    return "end"