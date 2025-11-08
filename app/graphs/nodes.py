from typing import Dict, Any
from langchain_core.messages import AIMessage
from app.agents.CodeInterpreter.state import CodeInterpreterState 
from app.agents.core.state import DocSynthesizerState
import os
import ast
from app.llm.models import LLMModel
    
def split_files_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        print(":::In split node:::")
        chunks = []
        files = state["files"]
        
        for file in files:
            tree = ast.parse(file['text'])

            for parent in ast.walk(tree):
                for child in ast.iter_child_nodes(parent):
                    child.parent = parent
            
            for idx, node in enumerate(ast.walk(tree)):
                if isinstance(node, ast.FunctionDef) and not isinstance(getattr(node, "parent", None), ast.ClassDef):
                    func_code = ast.get_source_segment(file["text"], node)
                    if func_code:
                        parameters = [arg.arg for arg in node.args.args]
                        chunks.append({
                            "id": f"{file['id']}::func::{node.name}::{idx}",
                            "text": func_code,
                            "metadata": {
                                "path": file['id'],
                                "type": "function",
                                "function_name": node.name,
                                "parameters": parameters
                            }
                        })
                elif isinstance(node, ast.ClassDef):
                    class_code = ast.get_source_segment(file["text"], node)
                    if class_code:
                        attributes = [
                            n.targets[0].id for n in node.body
                            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                        ]
                        methods = [n.name for n in node.body if isinstance(n, ast.FunctionDef)]
                        attributes = [
                            n.targets[0].id for n in node.body
                            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                        ]

                        chunks.append({
                            "id": f"{file['id']}::class::{node.name}::{idx}",
                            "text": class_code,
                            "metadata": {
                                "path": file['id'],
                                "type": "class",
                                "class_name": node.name,
                                "methods": methods,
                                "attributes": attributes
                            }
                        })
               
            for idx, node in enumerate(tree.body):
                if not isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    general_code = ast.get_source_segment(file["text"], node)
                    if general_code:
                        chunks.append({
                            "id": f"{file['id']}::top::{node.lineno}::{idx}",
                            "text": general_code,
                            "metadata": {
                                "path": file['id'],
                                "type": "top-level-code"
                            }
                        })
        print(":::Returning from split files:::")        
        return {
            **state,
            "chunks": chunks,
            "messages": [AIMessage(content=f"Split into {len(chunks)} code chunks")]
        }
    except Exception as e:
        print("ERROR IN SPLIT FILES: ", e)
        return {
            "error": str(e),
            "chunks": []
        }
    
def summary_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        print(":::IN SUMMARY NODE:::")
        summary: Dict[str, Any] = {}
        llm = LLMModel()
        files = state["files"]
        for file in files:
            top_level_context = ""
            classes_context = ""
            functions_context = ""
            for chunk in state["chunks"]:
                if chunk["id"].__contains__(file["id"]):
                    if chunk["metadata"]["type"] == "top-level-code":
                        top_level_context += chunk["text"] + "\n\n"
                    elif chunk["metadata"]["type"] == "class":
                        classes_context += chunk["text"] + "\n\n"
                    elif chunk["metadata"]["type"] == "function":
                        functions_context += chunk["text"] + "\n\n"
            prompt = f"""You are a code analysis assistant. Use the following code chunks to generate a summary. WITHOUT SUGGESTING ANY CHANGES.
        Provide some code snippets that would ONLY be used in a README docs.

Top Level Context:
{top_level_context}

Classes Context:
{classes_context}

Function Context:
{functions_context}

Provide a clear summary based on the code provided. The summary will be used to generate a full repo documentation"""
            result = llm.chat(prompt)
            summary[file["id"]] = result


        print(":::RETURNING FROM SUMMARY NODE:::")
        return {
            **state,
            "summary": summary,
            "messages": [AIMessage(content=result)]
        }
        
    except Exception as e:
        print("ERROR IN SUMMARY: ", e)
        return {
            "error": str(e),
            "summary": None
        }


# DocSynsethizer Nodes
def analyze_existing_docs_node(state: DocSynthesizerState) -> DocSynthesizerState:
    """Analyze existing documentation in the repository"""
    try:
        print(":::IN ANALYZE EXISITING DOCS:::")
        existing_readme_files = state.get("existing_readme_files", {})
        code_analysis = state.get("code_analysis", {})
        summary = code_analysis.get("summary", "")

        # Find main README (prioritize README.md, then README.txt, etc.)
        main_readme = "NONE"
        # for file in existing_readme_files:
        #     if file["id"].lower() in ["readme.md", "readme.txt", "readme.rst", "readme"]:
        #         main_readme = file["text"]
        #         break
        for file_name, content in existing_readme_files.items():
            if file_name.lower() in ["readme.md", "readme.txt", "readme.rst", "readme"]:
                main_readme = content
                break

        context = ""
        print("THE SUMMARY= ", summary)
        for file_id, file_context in summary.items():
            context += f"File: {file_id}\nSummary: {file_context}\n\n"
        
        print(f"Main README found: {main_readme}")
        

        # Use LLM to analyze existing README vs code
        llm = LLMModel()
        prompt = f"""You are a documentation analysis assistant. Analyze if the existing README needs updates based on the code summary.

        Existing README:
        {main_readme}

        Code Summary:
        {context}

        Respond with JSON:
        {{
          "decision": "UPDATE" or "END",
          "insights": "specific things that need updating or why no update needed"
        }}

        """

        response = llm.chat(prompt)

        print("LLM Response: ", response)
        
        # Parse LLM response (simplified - you might want better JSON parsing)
        if "UPDATE" in response:
            decision = "UPDATE"
            insights = "README needs updates based on code changes"
        else:
            decision = "END"
            insights = "README is up to date"
        
        print(":::RETURNING FROM ANALYZE EX.DOCS:::")
        return {
            **state,
            "existing_readme": main_readme,
            "readme_decision": decision,
            "readme_insights": insights,
            "messages": state["messages"] + [AIMessage(content=f"Analyzed README - Decision: {decision}")]
        }
    except Exception as e:
        print("ERROR IN ANALYZE NODE:", e)
        return {**state, "error": str(e)}

def generate_readme_node(state: DocSynthesizerState) -> DocSynthesizerState:
    """Generate or update README based on code analysis"""
    try:
        print(":::IN GENERATE README NODE:::")
        code_analysis = state.get("code_analysis", {})
        existing_readme = state.get("existing_readme", "")
        insights = state.get("readme_insights", "")
        # repo_structure = state.get("repository_structure", {})
        summary = code_analysis.get("summary", "")

        context = ""
        for file_id, file_context in summary.items():
            context += f"File: {file_id}\nSummary: {file_context}\n\n"

        print("::THE CONTEXT FOR README:::", context)
        llm = LLMModel()
        
        # Update existing README
        prompt = f"""You are a doc Expert in README, Update the existing README based on code analysis and insights.
        Make sure you follow best practices in writing comprehensive docs, but don't be too verbose and DON'T assume things that don't exist.
        IF you don't know what to add or don't have enough context please leave the readme as it is (if NONE make it empty)!

        Existing README:
        {existing_readme}

        Code Analysis Summary:
        {context}

        Update Insights:
        {insights}

        Generate an improved README that incorporates the new information while preserving good existing content."""
        
        print("Prompt: ", prompt)
        readme_content = llm.chat(prompt)
        print("Generated README: ", readme_content)

        # to be removed !!!!!!!!!!!
        # from pathlib import Path

        # current_dir = Path(__file__).parent
        # app_dir = current_dir.parent
        # file_path = app_dir / "readme/readme.md"

        # file_path.write_text(readme_content, encoding="utf-8")

        print(":::RETURNING FROM GENERATE README:::")
        return {
            **state,
            "readme_content": readme_content,
            "messages": state["messages"] + [AIMessage(content="Generated README")]
        }
    except Exception as e:
        print("ERROR IN GENERATE README: ", e)
        return {**state, "error": str(e)}

# def update_code_comments_node(state: DocSynthesizerState) -> DocSynthesizerState:
#     """Update code comments and docstrings"""
#     try:
#         code_analysis = state.get("code_analysis", {})
        
#         # Process each file for comments/docstrings
#         updated_comments = {}
#         for file_path, analysis in code_analysis.items():
#             updated_comments[file_path] = f"# Updated comments for {file_path}"
        
#         return {
#             **state,
#             "code_comments": updated_comments,
#             "completed_tasks": state.get("completed_tasks", []) + ["comments"],
#             "current_task": "docstrings",
#             "messages": state["messages"] + [AIMessage(content="Updated code comments")]
#         }
#     except Exception as e:
#         return {**state, "error": str(e)}

# def generate_docstrings_node(state: DocSynthesizerState) -> DocSynthesizerState:
#     """Generate/update docstrings for functions and classes"""
#     try:
#         code_analysis = state.get("code_analysis", {})
        
#         updated_docstrings = {}
#         for file_path, analysis in code_analysis.items():
#             updated_docstrings[file_path] = f'"""Updated docstrings for {file_path}"""'
        
#         return {
#             **state,
#             "docstrings": updated_docstrings,
#             "completed_tasks": state.get("completed_tasks", []) + ["docstrings"],
#             "current_task": "api_docs",
#             "messages": state["messages"] + [AIMessage(content="Generated docstrings")]
#         }
#     except Exception as e:
#         return {**state, "error": str(e)}

# def generate_api_docs_node(state: DocSynthesizerState) -> DocSynthesizerState:
#     """Generate API documentation"""
#     try:
#         code_analysis = state.get("code_analysis", {})
        
#         api_docs = f"# API Documentation\n\nGenerated from: {list(code_analysis.keys())}"
        
#         return {
#             **state,
#             "api_documentation": api_docs,
#             "completed_tasks": state.get("completed_tasks", []) + ["api_docs"],
#             "current_task": "complete",
#             "messages": state["messages"] + [AIMessage(content="Generated API documentation")]
#         }
#     except Exception as e:
#         return {**state, "error": str(e)}
