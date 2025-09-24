from typing import Dict, Any
from langchain_core.messages import AIMessage
from core.state import CodeInterpreterState
import os
import ast
from llm.models import LLMModel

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
                        chunks.append({
                            "id": f"{file['id']}::func::{node.name}::{idx}",
                            "text": func_code
                        })
                elif isinstance(node, ast.ClassDef):
                    class_code = ast.get_source_segment(file["text"], node)
                    if class_code:
                        chunks.append({
                            "id": f"{file['id']}::class::{node.name}::{idx}",
                            "text": class_code
                        })
               
            for idx, node in enumerate(tree.body):
                if not isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                    general_code = ast.get_source_segment(file["text"], node)
                    if general_code:
                        chunks.append({
                            "id": f"{file['id']}::top::{node.lineno}::{idx}",
                            "text": general_code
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

Provide a clear summary based on the code provided. The summary will be used to generate a full repo documentation"""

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