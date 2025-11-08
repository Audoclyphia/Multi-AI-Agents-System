from app.agents.CodeInterpreter.state import CodeInterpreterState
from app.model.tree import TreeNode
from app.llm.models import LLMModel
from langchain_core.messages import AIMessage

client = LLMModel()

def semantic_analysis(state: CodeInterpreterState): 

    def update_semantic(node: TreeNode, path=""):
        try:
            arr = []
            removedSemantics = []
            if node.metadata["analysis"] != "":
                arr.append(node.metadata["analysis"])
            added = get_added_files(node, path)
            path += '/' if path != "" else ""
            for f, content in added:
                child = TreeNode(f, {"type": "file", "content": content, "analysis": ""})
                generate_Analysis(child)
                arr.append(child.metadata["analysis"])
                node.add_child(child)
            for child in list(node.get_children()):
                if (child.metadata["type"] == "directory"):
                    update_semantic(child, child.value)
                    arr.append(child.metadata["analysis"])
                else:
                    tmp = child.value
                    if tmp in changedFiles.keys():
                        child.update_node(newContent=changedFiles[tmp])
                        generate_Analysis(child)
                        arr.append(child.metadata["analysis"])
                    elif tmp in deletedFiles:
                        removedSemantics.append(child.metadata["analysis"])
                        node.remove_child(tmp)

            if len(arr) > 1 or len(removedSemantics) > 0:
                content = ""
                deletedContent = ""
                for i, semantic in enumerate(removedSemantics):
                    deletedContent += f"--- Analysis of Component {i+1} ---\n{semantic}\n\n"
                for i, element in enumerate(arr):
                    content += f"--- Analysis of Component {i+1} ---\n{element}\n\n"

                merge_prompt = f"""You are an AI technical writer responsible for maintaining a "living" semantic analysis of a project directory. The directory's contents have just been updated.

        Your task is to synthesize a new, cohesive, high-level summary based on the directory's new state.

        I am providing you with two sets of information:
        Current & New Analyses: The semantic analyses of all components that are currently in the directory (including newly added or modified ones).
        Deleted Analyses: The semantic analyses of components that were just removed.

        Your new summary MUST:
        Read as a single, flowing analysis describing the directory's current combined purpose.
        Be based primarily on the "Current & New Analyses".
        No longer include functionalities that were only present in the "Deleted Analyses".
        Focus on the high-level business logic and architecture, not on the fact that files were added or removed.
        NOT simply list the inputs or refer to "Component 1", "Deleted Component", etc.

        --- CURRENT & NEW ANALYSES ---
        {content}

        --- DELETED ANALYSES ---
        {deletedContent}

        Based only on these rules, generate the single, updated high-level summary for the directory.
        """

                node.metadata["analysis"] = client.chat(merge_prompt)
                
            else:
                node.metadata["analysis"] = arr[0]
        except Exception as e:
            print("Error in update_semantic:", str(e))

    def get_added_files(node, path=""):
        try:
            arr = []
            for file in list(addedFiles):
                if file.startswith(path):
                    sz = len(path) if path == "" else len(path) + 1
                    newPath = file[sz:]
                    folders = newPath.split("/")
                    found = False
                    pref = path + ('/' if path != "" else "") + folders[0]
                    for child in node.get_children():
                        if child.value == pref:
                            found = True
                            break
                    if not found:
                        for i in range(0, len(folders) - 1):
                            child = TreeNode(path + '/'.join(folders[:i + 1]), {"type": "directory", "content": "", "analysis": ""})
                            node.add_child(child)
                            node = child   
                        if len(folders) == 1:
                            arr.append((file, changedFiles[file]))
                            addedFiles.remove(file)
                    
            return arr
        except Exception as e:
            print("Error in get_added_files:", str(e))
    

    try:
        files = state["files"]

        changedFiles = {file['id']: file['text'] for file in files}
        deletedFiles = state["deleted_files"]
        addedFiles = state["added_files"]

        root: TreeNode = state["project_tree"].root

        update_semantic(root)

        # print(root.metadata["analysis"])

        # print("In Semantic Analysis!!")

        chunks = extract_code_chunks(state)

        # print("Files Chunks: ", chunks)
        
        return {
            **state,
            "chunks": chunks,
            "messages": [AIMessage(content=f"Created the Semantic Analysis of the Modified Components.")]
        }
    except Exception as e:
        print("Error in Semantic Analysis: ", str(e))
        return {
            **state,
            "error": str(e),
            "messages": [AIMessage(content=f"Error in Semantic Analysis: {str(e)}")]
        }


def generate_Analysis(node: TreeNode):
    
    try:
        prompt_content = f"""You are an AI technical writer. Your task is to provide a high-level semantic analysis of the following code snippet. This analysis will be used as context to help write project documentation.

    Your analysis MUST:
    1.  Describe the code's purpose, functionality, and business logic in clear, plain English.
    2.  Focus only on what the code is intended to *do* and its role within a system.

    Your analysis MUST NOT:
    1.  Identify, mention, or allude to any potential code errors, bugs, or syntax issues.
    2.  Provide any suggestions, optimizations, refactoring ideas, or critiques of code style or quality.
    3.  Include any code snippets in your analysis.

    Based *only* on these rules, analyze the following code:

    ```
    {node.metadata['content']}
    ```
    """
        
        node.metadata["analysis"] = client.chat(prompt_content)
    except Exception as e:
        print("Error in generate_Analysis:", str(e))


def extract_code_chunks(state: CodeInterpreterState):
    def extract_chunks(node: TreeNode):
        # print("In Extract Code Chunks!")
        try:
            for child in node.get_children():
                if (child.metadata["type"] == "directory"):
                    extract_chunks(child)
                else:
                    tmp = child.value
                    for file in files:
                        if file["id"] == tmp:
                            file_chunks = extract_important_objects(file["text"])

                            child.update_node(newChunks=file_chunks)

                            chunks[tmp] = file_chunks
                            break
        except Exception as e:
            print("Error in extract_chunks:", str(e))
        

    try:
        tree = state["project_tree"]
        root: TreeNode = tree.root
        files = state["files"]

        chunks = {}
       
        extract_chunks(root)

        return chunks
    except Exception as e:
        print("Error in extract_code_chunks:", str(e))

def extract_important_objects(file):
    if file == "":
        return []
    try:
        prompt = """You are an expert code analyst and technical writer. Your task is to analyze a source code file and extract all important, non-trivial entities that are necessary for creating high-level documentation.

File to Analyze:
""" + file + """

Your Instructions:

Identify Important Entities: An entity is important if it's a core part of the file's public API.

Follow Exclusion Rules:
- Exclude Private: Ignore all items starting with a single underscore
- Exclude Magic Methods: Ignore all dunder/magic methods
- Exclude Trivial Code: Ignore simple, one-line getters, setters, or helper functions

Generate Descriptions: For each important entity, write a concise, one-sentence summary of its purpose.

Format Output: You MUST return your analysis as a single JSON array. Do not include any other text, explanation, or surrounding keys.

JSON Output Schema:
[
  {
    "name": "entity_name",
    "type": "CLASS or FUNCTION or METHOD",
    "description": "A one-sentence summary of its specific purpose."
  }
]

If the file contains no important public entities that meet these criteria, return an empty JSON array []."""

        result = client.chat(prompt)
        
        import json
        try:
            return json.loads(result)
        except json.JSONDecodeError:
            print("Failed to parse JSON, returning empty array")
            return []
    except Exception as e:
        print("Error in extract_important_objects:", str(e))
    
