from typing import Dict, Any
from langchain_core.messages import AIMessage
from app.core.state import CodeInterpreterState, DocSynthesizerState
import os
import ast
from app.llm.models import LLMModel

def start_node(state: CodeInterpreterState):
    if state["embeddings_generated"]:
        return {
            "messages": [AIMessage(content="Embeddings already generated")]
        }
    return state

def load_files_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        directory_path = state["directory_path"]
        documents = []
        
        if not os.path.isdir(directory_path):
            return {
                "error": f"Directory '{directory_path}' not found",
                "files": []
            }
        
        for filename in os.listdir(directory_path):
            if filename.endswith(".py"):
                with open(os.path.join(directory_path, filename), "r", encoding="utf-8") as file:
                    documents.append({"id": filename, "text": file.read()})
        
        return {
            "files": documents,
            "messages": [AIMessage(content=f"Loaded {len(documents)} Python files")]
        }
    except Exception as e:
        return {
            "error": str(e),
            "files": []
        }
    
def split_files_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        chunks = []
        files = state["files"]
        
        for file in files:
            tree = ast.parse(file['text'])
            
            for idx, node in enumerate(ast.walk(tree)):
                if isinstance(node, ast.FunctionDef):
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
                
        return {
            "chunks": chunks,
            "messages": [AIMessage(content=f"Split into {len(chunks)} code chunks")]
        }
    except Exception as e:
        return {
            "error": str(e),
            "chunks": []
        }

def generate_embeddings_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        from services.vectorstore import VectorDB
        
        directory_path = state["directory_path"]
        chunks = state["chunks"]
        
        db = VectorDB(directory_path)
        db.generate_embeddings(chunks)
        return {
            "embeddings_generated": True,
            "messages": [AIMessage(content="Embeddings generated successfully")]
        }
    except Exception as e:
        return {
            "error": str(e),
            "embeddings_generated": False
        }

def query_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        from services.vectorstore import VectorDB
        from llm.models import LLMModel
        
        query = state.get("query")
        if not query:
            return {"error": "No query provided"}
        
        directory_path = state["directory_path"]
        db = VectorDB(directory_path)
        llm = LLMModel()
        context = db.get_relevant(query)
        
        # Generate response
        prompt = f"""You are a code analysis assistant. Use the following code chunks and their summaries to answer the question.

Context:
{context}

Question: {query}

Provide a clear, concise answer based on the code provided."""


        response = llm.chat(prompt)
        
        return {
            "query_results": response,
            "messages": [AIMessage(content=response)]
        }
    except Exception as e:
        return {
            "error": str(e),
            "query_results": None
        }
    
def summary_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        context = ""
        for chunk in state["chunks"]:
            context += chunk["text"] + "\n\n"
        prompt = f"""You are a code analysis assistant. Use the following code chunks to generate a summary. WITHOUT SUGGESTING ANY CHANGES.

Context:
{context}

Provide a clear summary based on the code provided, also add the project folder structure for the given context. The summary will be used to generate a full repo documentation"""

        llm = LLMModel()

        result = llm.chat(prompt)
        return {
            "summary": result,
            "messages": [AIMessage(content=result)]
        }
        
    except Exception as e:
        return {
            "error": str(e),
            "summary": None
        }


# DocSynsethizer Nodes
def analyze_existing_docs_node(state: DocSynthesizerState) -> DocSynthesizerState:
    """Analyze existing documentation in the repository"""
    try:
        existing_readme_files = state.get("existing_readme_files", {})
        code_analysis = state.get("code_analysis", {})
        summary = code_analysis.get("summary", "")

        # Find main README (prioritize README.md, then README.txt, etc.)
        main_readme = None
        for filename, content in existing_readme_files.items():
            if filename.lower() in ["readme.md", "readme.txt", "readme.rst", "readme"]:
                main_readme = content
                break
        
        # If no README exists, create new one
        if main_readme is None:
            return {
                **state,
                "existing_readme": None,
                "readme_decision": "CREATE",
                "readme_insights": "No existing README found. Will create new comprehensive documentation.",
                "messages": state["messages"] + [AIMessage(content="No existing README found - will create new")]
            }

        # Use LLM to analyze existing README vs code
        llm = LLMModel()
        prompt = f"""You are a documentation analysis assistant. Analyze if the existing README needs updates based on the code summary.

        Existing README:
        {main_readme}

        Code Summary:
        {summary}

        Respond with JSON:
        {{
          "decision": "UPDATE" or "END",
          "insights": "specific things that need updating or why no update needed"
        }}

        """

        response = llm.chat(prompt)
        
        # Parse LLM response (simplified - you might want better JSON parsing)
        if "UPDATE" in response:
            decision = "UPDATE"
            insights = "README needs updates based on code changes"
        else:
            decision = "END"
            insights = "README is up to date"
        
        return {
            **state,
            "existing_readme": main_readme,
            "readme_decision": decision,
            "readme_insights": insights,
            "messages": state["messages"] + [AIMessage(content=f"Analyzed README - Decision: {decision}")]
        }
    except Exception as e:
        return {**state, "error": str(e)}

def generate_readme_node(state: DocSynthesizerState) -> DocSynthesizerState:
    """Generate or update README based on code analysis"""
    try:
        code_analysis = state.get("code_analysis", {})
        existing_readme = state.get("existing_readme", "")
        insights = state.get("readme_insights", "")
        repo_structure = state.get("repository_structure", {})

        llm = LLMModel()
        
        if existing_readme:
            # Update existing README
            prompt = f"""You are a doc Expert in README, Update the existing README based on code analysis and insights.
            Make sure you follow best practices in writing comprehensive docs, but don't be too verbose and DON'T assume things that don't exist.

            Existing README:
            {existing_readme}

            Code Analysis Summary:
            {code_analysis.get('summary', '')}

            Update Insights:
            {insights}

            Generate an improved README that incorporates the new information while preserving good existing content."""
        else:
            # Create new README
            prompt = f"""You are a doc Expert in README, Create a comprehensive README.md for this project based on the code analysis and context.
            Make sure you follow best practices in writing comprehensive docs, but don't be too verbose and DON'T assume things that don't exist.
            Your priority is the code analysis summary not the repo info as your reliable information source.
            ONLY RESPOND WITH THE README CONTENT!

            Code Analysis Summary:
            {code_analysis.get('summary', '')}

            Repository Info: 
               Name: {repo_structure.get('name')}
               Description: {repo_structure.get('description')}
               url: {repo_structure.get('url')}

            Include: project description, installation, usage, features, and any relevant technical details."""
        
        print("README GENERATION PROMPT: ", prompt)
        readme_content = llm.chat(prompt)
        
        return {
            **state,
            "readme_content": readme_content,
            "messages": state["messages"] + [AIMessage(content="Generated README")]
        }
    except Exception as e:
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
