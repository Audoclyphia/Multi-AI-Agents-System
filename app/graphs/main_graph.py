from langgraph.graph import StateGraph, END
from app.core.state import MainWorkflowState
from app.graphs.workflows.code_interpreter import create_code_interpreter_workflow
from app.graphs.workflows.documentation import create_doc_synthesizer_workflow

def create_main_workflow():
    workflow = StateGraph(MainWorkflowState)
    
    # Create subgraphs
    print("Started creating ci graph")
    code_interpreter_graph = create_code_interpreter_workflow()
    print("Started creating ds graph")
    doc_synthesizer_graph = create_doc_synthesizer_workflow()
    print("Completed all workflows...")

    def run_code_interpreter(state: MainWorkflowState):
        # Extract/prepare code interpreter state

        ci_state = state.get("code_interpreter_state", {})

        # ci_state = {
        #     "directory_path": "",
        #     "files": files,
        #     "chunks": [],
        #     "error": None,
        #     "messages": [],
        #     "summary": ""
        # }
        
        result = code_interpreter_graph.invoke(ci_state)
        
        return {
            **state,
            "code_interpreter_state": result,
            "current_agent": "doc_synthesizer",
            "completed_agents": state.get("completed_agents", []) + ["code_interpreter"]
        }
    
    def run_doc_synthesizer(state: MainWorkflowState):
        # Extract code analysis from code interpreter results
        code_analysis = state.get("code_interpreter_state", {})
        
        ds_state = {
            "code_analysis": code_analysis,
            "repository_structure": {
                "name": state.get("repository_name", ""),
                "description": state.get("repository_description", ""),
                "url": state.get("repository_url", "")
            },
            "readme_content": None,
            "existing_readme": None,
            "existing_readme_files": state.get("existing_readme_files", {}),
            # "code_comments": {},
            # "docstrings": {},
            # "api_documentation": None,
            "current_task": "readme",
            "completed_tasks": [],
            "error": None,
            "messages": []
        }
        
        # ds_state = {
        #     "code_analysis": code_analysis,
        #     "repository_structure": {
        #         "name": "",
        #         "description": "",
        #         "url": ""
        #     },
        #     "readme_content": None,
        #     "existing_readme": None,
        #     "existing_readme_files": readme,
        #     "code_comments": {},
        #     "docstrings": {},
        #     "api_documentation": None,
        #     "current_task": "readme",
        #     "completed_tasks": [],
        #     "error": None,
        #     "messages": []
        # }

        result = doc_synthesizer_graph.invoke(ds_state)
        
        return {
            **state,
            "doc_synthesizer_state": result,
            "completed_agents": state.get("completed_agents", []) + ["doc_synthesizer"],
            "final_output": {
                "code_analysis": state.get("code_interpreter_state"),
                "documentation": result
            }
        }
    
    # Add nodes
    workflow.add_node("code_interpreter", run_code_interpreter)
    workflow.add_node("doc_synthesizer", run_doc_synthesizer)
    
    # Add edges
    workflow.add_edge("code_interpreter", "doc_synthesizer")
    workflow.add_edge("doc_synthesizer", END)
    
    workflow.set_entry_point("code_interpreter")
    
    return workflow.compile()
