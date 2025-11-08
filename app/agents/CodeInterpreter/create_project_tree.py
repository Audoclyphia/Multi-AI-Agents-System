from app.agents.CodeInterpreter.state import CodeInterpreterState
from app.model.tree import Tree, TreeNode
from typing import List, Dict, Any
import os
from langchain_core.messages import AIMessage


def create_project_tree(state: CodeInterpreterState):
    files = state['files']
    root = build_tree(files)
    tree = Tree(root)
    return {
        **state,
        "project_tree": tree,
        "messages": [AIMessage(content=f"Created the Project Tree.")]
    }


def build_tree(files: List[Dict[str, str]], project_root_name: str = ".") -> TreeNode:

    root_metadata = {"type": "directory", "content": "", "analysis": ""}
    root = TreeNode(project_root_name, root_metadata)

    nodes_map = {".": root}

    for file_data in files:
        file_path = file_data["id"]
        file_content = file_data["text"]
        
        parts = file_path.split('/')

        current_parent_node = root
        current_path = "."

        for i, part in enumerate(parts):
            
            if current_path == ".":
                path_key = part
            else:
                path_key = current_path + "/" + part

            existing_node = nodes_map.get(path_key)

            if existing_node:
                current_parent_node = existing_node
                current_path = path_key
            
            else:
                is_file = (i == len(parts) - 1)
                
                if is_file:
                    node_type = "file"
                    content = file_content
                else:
                    node_type = "directory"
                    content = ""
                
                metadata = {"type": node_type, "content": content, "analysis": ""}
                new_node = TreeNode(value=path_key, metadata=metadata)
                
                nodes_map[path_key] = new_node
                current_parent_node.add_child(new_node)
                
                if not is_file:
                    current_parent_node = new_node
                    current_path = path_key

    return root

