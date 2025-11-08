from app.agents.CodeInterpreter.state import CodeInterpreterState


def decide_init_or_update(state: CodeInterpreterState) -> str:
    """Routing function: determines if workflow should init or update"""
    return "init" if not state.get("project_tree") else "update"
