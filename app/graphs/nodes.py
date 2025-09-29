from typing import Dict, Any, List
from langchain_core.messages import AIMessage
from app.core.state import CodeInterpreterState, DocSynthesizerState
from app.services.vectorstore import VectorDB
import os
import ast
from app.llm.models import LLMModel
import hashlib

def start_node(state: CodeInterpreterState):
    print("we are in start node...")
    if state["embeddings_generated"]:
        return {
            **state,
            "messages": [AIMessage(content="Embeddings already generated")]
        }
    return state

def load_files_node(state: CodeInterpreterState) -> Dict[str, Any]:
    """
    Accept either:
      - state['files'] already provided (list of {"id": filename, "text": content})
      - OR state['directory_path'] pointing to a local directory to read .py files from.
    Returns state with 'files' populated and preserves existing keys.
    """
    try:
        documents: List[Dict[str, str]] = state.get("files", []) or []
        directory_path = state.get("directory_path", "")

        # If files were already provided by the webhook, keep them
        if documents:
            return {
                **state,
                "files": documents,
                "messages": state.get("messages", []) + [AIMessage(content=f"Using {len(documents)} provided files")]
            }

        # Otherwise try to load from a directory path (if valid)
        if directory_path and os.path.isdir(str(directory_path)):
            for filename in os.listdir(str(directory_path)):
                if filename.endswith(".py"):
                    with open(os.path.join(str(directory_path), filename), "r", encoding="utf-8") as file:
                        documents.append({"id": filename, "text": file.read()})

            return {
                **state,
                "files": documents,
                "messages": state.get("messages", []) + [AIMessage(content=f"Loaded {len(documents)} Python files from directory")]
            }

        # No files and no valid directory
        return {
            **state,
            "files": documents,
            "messages": state.get("messages", []) + [AIMessage(content="No files found (neither payload nor directory)")]
        }

    except Exception as e:
        return {
            **state,
            "error": str(e),
            "files": state.get("files", []) or []
        }


def split_files_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        chunks = []
        files = state["files"]
        print("Splitting the files...")
        print(f"Number of files to process: {len(files)}")
        
        for file in files:
            print(f"Processing file: {file['id']}")
            try:
                tree = ast.parse(file['text'])
                
                # Process classes and functions from tree.body (top-level only)
                for idx, node in enumerate(tree.body):
                    if isinstance(node, ast.FunctionDef):
                        func_code = ast.get_source_segment(file["text"], node)
                        if func_code:
                            parameters = [arg.arg for arg in node.args.args]
                            chunk = {
                                "id": f"{file['id']}::func::{node.name}::{idx}",
                                "text": func_code,
                                "metadata": {
                                    "path": file['id'],
                                    "type": "function",
                                    "function_name": node.name,
                                    "parameters": parameters
                                }
                            }
                            chunks.append(chunk)
                            print(f"Added function chunk: {node.name}")
                            
                    elif isinstance(node, ast.ClassDef):
                        class_code = ast.get_source_segment(file["text"], node)
                        if class_code:
                            methods = [n.name for n in node.body if isinstance(n, ast.FunctionDef)]
                            attributes = [
                                n.targets[0].id for n in node.body
                                if isinstance(n, ast.Assign) and hasattr(n.targets[0], 'id')
                            ]
                            
                            chunk = {
                                "id": f"{file['id']}::class::{node.name}::{idx}",
                                "text": class_code,
                                "metadata": {
                                    "path": file['id'],
                                    "type": "class",
                                    "class_name": node.name,
                                    "methods": methods,
                                    "attributes": attributes
                                }
                            }
                            chunks.append(chunk)
                            print(f"Added class chunk: {node.name}")
                            
                    else:
                        # Handle imports, assignments, etc.
                        general_code = ast.get_source_segment(file["text"], node)
                        if general_code and general_code.strip():
                            chunk = {
                                "id": f"{file['id']}::top::{node.lineno}::{idx}",
                                "text": general_code,
                                "metadata": {
                                    "path": file['id'],
                                    "type": "top-level-code"
                                }
                            }
                            chunks.append(chunk)
                            print(f"Added top-level chunk at line {node.lineno}")
                            
            except Exception as parse_error:
                print(f"Error parsing file {file['id']}: {parse_error}")
                # Add the whole file as a single chunk if parsing fails
                chunks.append({
                    "id": f"{file['id']}::full",
                    "text": file['text'],
                    "metadata": {
                        "path": file['id'],
                        "type": "full-file"
                    }
                })
                
        print(f"Total chunks created: {len(chunks)}")
        for i, chunk in enumerate(chunks[:3]):  # Show first 3 chunks
            print(f"Chunk {i}: {chunk['id']} - {len(chunk['text'])} chars")
            
        return {
            **state,
            "chunks": chunks,
            "messages": [AIMessage(content=f"Split into {len(chunks)} code chunks")]
        }
    except Exception as e:
        print("There is an error in splitting: ", e)
        return {
            **state,
            "error": str(e),
            "chunks": []
        }

def generate_embeddings_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        print("Generating EMBEDDINGS...")

        chunks = state.get("chunks", [])
        print(f"Number of chunks in generate_embeddings: {len(chunks)}")

        if not chunks:
            print("NO CHUNKS WERE FOUND :(")
            return {
                **state,
                "embeddings_generated": False,
                "error": "No chunks to embed",
                "messages": state.get("messages", []) + [AIMessage(content="No chunks available for embedding")]
            }

        # VectorDB expected at app/services/vectorstore.py
        directory_path = state.get("directory_path", "")
        db = VectorDB(str(directory_path) or "inmemory")  # default fallback
        
        # Convert any lists in metadata to strings before passing to ChromaDB
        docs_with_meta = []
        for c in chunks:
            # Deep copy the metadata and convert any lists to strings
            metadata = {}
            for key, value in c.get("metadata", {}).items():
                # Convert lists to string representation
                if isinstance(value, list):
                    metadata[key] = ", ".join(str(item) for item in value)
                else:
                    metadata[key] = value
            
            docs_with_meta.append({
                "id": c["id"],
                "text": c["text"],
                "metadata": metadata  # Use the converted metadata
            })

        db.generate_embeddings(docs_with_meta)
        print("AFTER EMBEDDING EVERY CHUNK!!!")
        
        return {
            **state,
            "embeddings_generated": True,
            "messages": state.get("messages", []) + [AIMessage(content="Embeddings generated successfully")]
        }
    except Exception as e:
        import traceback
        print(f"EMBEDDING ERROR: {e}")
        print(traceback.format_exc())
        return {
            **state,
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
            **state,
            "error": str(e),
            "query_results": None
        }
    
def summary_node(state: CodeInterpreterState) -> Dict[str, Any]:
    try:
        from services.vectorstore import VectorDB
        directory_path = state["directory_path"]
        db = VectorDB(directory_path)
        llm = LLMModel()
        updated_chunks = []
        chunk_summaries = []
        context = ""
        for chunk in state["chunks"]:
            chunk_id = chunk["id"]
            chunk_text = chunk["text"]
            chunk_hash = hashlib.sha256(chunk_text.encode("utf-8")).hexdigest()
            existing = db.get_by_id(chunk_id)
            if not existing or existing["metadata"]["hash"] != chunk_hash:
                prompt = f"""You are a code analysis assistant. 
                Generate a concise summary of the following code chunk. 
                Do not suggest changes, just explain what it does and provide perfect semantics.

                Code:
                {chunk_text}
                """
                print("before result")
                result = llm.chat(prompt)
                print("result: ", result)
                print("before embedding: ", chunk_id)
                db.update_embedding(chunk_id, chunk_text, chunk_hash, result)
                print("after embedding")
                chunk_summaries.append({"id": chunk_id, "summary": result})
                updated_chunks.append(chunk_id)
            else:
                chunk_summaries.append({"id": chunk_id, "summary": existing["metadata"].get("summary", "")})

#             context += chunk["text"] + "\n\n"
#         prompt = f"""You are a code analysis assistant. Use the following code chunks to generate a summary. WITHOUT SUGGESTING ANY CHANGES.

# Context:
# {context}

# Provide a clear summary based on the code provided. The summary will be used to generate a full repo documentation"""

#         llm = LLMModel()
# 
        # result = llm.chat(prompt)
        print(chunk_summaries)
        return {
            "summary": chunk_summaries,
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
        print("The analyze existing docs prompt: ", prompt)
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
        
        files = code_analysis.get("files", {})
        folder_structure = "The current repo files: "
        for file in files:
            folder_structure += file.get("id", "")+", "

        print(f"Code analysis summary length: {len(code_analysis.get('summary', ''))}")
        print(f"Code analysis keys: {list(code_analysis.keys())}")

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

            folder structure:
            {folder_structure}

            Generate an improved README that incorporates the new information while preserving good existing content. RETURN ONLY THE MARKDOWN CONTENT!"""
        else:
            # Create new README
            summary = code_analysis.get('summary', '')
            print("SUMMARY = ", summary)
            if not summary:
                summary = "No code analysis summary available. Please provide project details manually."
                
            prompt = f"""You are a doc Expert in README, Create a comprehensive README.md for this project based on the code analysis and context.
            Make sure you follow best practices in writing comprehensive docs, but don't be too verbose and DON'T assume things that don't exist.
            Your priority is the code analysis summary not the repo info as your reliable information source.
            ONLY RESPOND WITH THE MARKDOWN CONTENT without the ```markdown ``` at the beginning and end of response!

            Code Analysis Summary:
            {summary}

            folder structure:
            {folder_structure}

            Repository Info: 
               Name: {repo_structure.get('name')}
               Description: {repo_structure.get('description')}
               url: {repo_structure.get('url')}

            Include: project description, installation, usage, features, and any relevant technical details."""
        
        print("README GENERATION PROMPT: ", prompt[:500] + "...")
        readme_content = llm.chat(prompt)
        
        if readme_content.startswith("```markdown"):
            readme_content = readme_content[len("```markdown"):].strip()
        if readme_content.endswith("```"):
            readme_content = readme_content[:-3].strip()

        return {
            **state,
            "readme_content": readme_content,
            "messages": state["messages"] + [AIMessage(content="Generated README")]
        }
    except Exception as e:
        print(f"Error in generate_readme_node: {e}")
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
