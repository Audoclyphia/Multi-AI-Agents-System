from typing import Dict, Any
from langchain_core.messages import AIMessage
from core.state import CodeInterpreterState
import os
import ast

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
            
            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    func_code = ast.get_source_segment(file["text"], node)
                    if func_code:
                        chunks.append({
                            "id": f"{file['id']}::func::{node.name}",
                            "text": func_code
                        })
                elif isinstance(node, ast.ClassDef):
                    class_code = ast.get_source_segment(file["text"], node)
                    if class_code:
                        chunks.append({
                            "id": f"{file['id']}::class::{node.name}",
                            "text": class_code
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
        
        # Get relevant context
        context = db.get_relevant(query)
        
        # Generate response
        prompt = (
            "You are an assistant for question-answering tasks. Use the following pieces of "
            "retrieved context to answer the question."
            f"\n\nContext:\n{context}\n\nQuestion:\n{query}"
        )
        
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