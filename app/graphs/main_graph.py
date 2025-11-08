from langgraph.graph import StateGraph, END
from app.agents.core.state import MainWorkflowState
from app.agents.CodeInterpreter.workflow import create_code_interpreter_workflow

from app.model.db_config import get_tree_service
from app.services.tree_cache import tree_cache

def create_main_workflow():
    def run_code_interpreter(state: MainWorkflowState):
        try:
            # Extract/prepare code interpreter state

            ci_state = state.get("code_interpreter_state", {})

            dbService = get_tree_service()

            project = dbService.get_or_create_project(state["repository_id"])

            tree = dbService.load_tree(project.id)

            ci_state['project_tree'] = tree
            
            result = code_interpreter_graph.invoke(ci_state)

            if not result:
                raise ValueError("Code interpreter workflow failed to return results")
            
            tree = result.get('project_tree')
            if tree:
                dbService.save_tree(tree, state["repository_id"])
            

            return {
                **state,
                "code_interpreter_state": result,
                "current_agent": "doc_synthesizer",
                "completed_agents": state.get("completed_agents", []) + ["code_interpreter"]
            }
        except Exception as e:
            print("Error in run_code_interpreter: ", str(e))
            raise e
    try:
        workflow = StateGraph(MainWorkflowState)
        
        # Create subgraphs
        print("Started creating ci graph")
        code_interpreter_graph = create_code_interpreter_workflow()
        # print("Started creating ds graph")
        # doc_synthesizer_graph = create_doc_synthesizer_workflow()
        
        # Add nodes
        workflow.add_node("code_interpreter", run_code_interpreter)
        
        # Add edges
        workflow.add_edge("code_interpreter", END)
        
        workflow.set_entry_point("code_interpreter")
        
        return workflow.compile()
    
    except Exception as e:
        print("Error in create_main_workflow: ", str(e))
        raise e

def initialize_project():
    workflow = StateGraph(MainWorkflowState)
    
    # Create subgraphs
    print("Started creating ci graph")
    code_interpreter_graph = create_code_interpreter_workflow()
    

    def run_code_interpreter(state: MainWorkflowState):
        # Extract/prepare code interpreter state

        dbService = get_tree_service()

        project = dbService.get_or_create_project(state["repository_id"])

        ci_state = state.get("code_interpreter_state", {})

        result = code_interpreter_graph.invoke(ci_state)

        

        if not result:
            raise ValueError("Code interpreter workflow failed to return results")

        tree = result.get('project_tree')
        if tree:
            dbService.save_tree(tree, state["repository_id"])


        print("Completed all workflows...")
        return {
            **state,
            "code_interpreter_state": result,
            "current_agent": "doc_synthesizer",
            "completed_agents": state.get("completed_agents", []) + ["code_interpreter"]
        }


    # Add nodes
    workflow.add_node("code_interpreter", run_code_interpreter)

    # Add edges
    workflow.add_edge("code_interpreter", END)

    workflow.set_entry_point("code_interpreter")

    return workflow.compile()