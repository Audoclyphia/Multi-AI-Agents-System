from app.agents.CodeInterpreter.state import CodeInterpreterState
from app.agents.CodeInterpreter.create_project_tree import create_project_tree
from app.agents.CodeInterpreter.semantic_analysis import semantic_analysis
from langchain_core.messages import AIMessage
from app.agents.CodeInterpreter.parsing_project import parsing_project
from app.agents.CodeInterpreter.kg_construction import kg_construction


def create_tree_node(state: CodeInterpreterState):
    """Creates project tree from scratch"""
    return create_project_tree(state)


def sync_semantics_node(state: CodeInterpreterState):
    """Generates or updates semantic analysis"""
    print("State: ", state)
    return semantic_analysis(state)


def parse_code_node(state: CodeInterpreterState):
    """Extracts code chunks from files"""
    relations, chunks = parsing_project(state)
    print("Relations: ", relations)
    print("Chunks: ", chunks)
    
    return {
        **state,
        "chunks": chunks,
        "relations": relations,
        "messages": [AIMessage(content="Code chunks extracted.")]
    }

def kg_construction_node(state: CodeInterpreterState):
    """constructs knowledge graph"""
    kg_construction(state)
    return {
        **state,
        "messages": [AIMessage(content="Constructed knowledge graph.")]
    }