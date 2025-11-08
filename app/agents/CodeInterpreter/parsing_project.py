from app.agents.CodeInterpreter.state import CodeInterpreterState
import ast
from collections import defaultdict

def parsing_project(state: CodeInterpreterState):
    files = state["files"]
    for file in files:
        file["id"] = file["id"].replace(".py", "")
    definitions, chunks = get_definitions(files)
    relations = get_relations(files, definitions, chunks)
    
    return relations, chunks


def get_definitions(files): 
    try:
        definitions = {}
        nodes = []
        for file in files:
            tree = ast.parse(file["text"])
            functions = set()
            classes = set()
            nodes.append({
                "id": file["id"] + ".file",
                "type": "FILE"
            })

            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    functions.add(node.name)
                    nodes.append({
                        "id": f"{file['id']}.{node.name}.function",
                        "content": ast.get_source_segment(file["text"], node),
                        "type": "FUNCTION"
                    })

                elif isinstance(node, ast.ClassDef):
                    classes.add(node.name)
                    nodes.append({
                        "id": f"{file['id']}.{node.name}.class",
                        "content": ast.get_source_segment(file["text"], node),
                        "type": "CLASS"
                    })
            definitions[file["id"]] = {
                "functions": functions,
                "classes": classes
            }
        return definitions, nodes
    except Exception as e:
        print("Error in get_definitions:", str(e))


def get_relations(files, definitions, nodes): 
    
    def searchNodeById(node_id):
        for node in nodes:
            if node_id in node["id"]:
                return node["id"]
        return None

    try:
        relations = []
        for file in files:
            module_name = file["id"]
            tree = ast.parse(file["text"])

            for parent in ast.walk(tree):
                for child in ast.iter_child_nodes(parent):
                    child.parent = parent

            imported_modules = defaultdict(list)
            local_functions = set()
            local_classes = set()
            aliases = {}

            for node in tree.body:
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        mod = alias.name.split(".")[0]
                        if mod in definitions:
                            relations.append({
                                "type": "file_import",
                                "from": module_name + ".file",
                                "fromType": "file",
                                "to": mod + ".file",
                                "toType": "file",
                                "detail": f"imports {mod}"
                            })
                            # imported_modules[mod].append(mod)

                elif isinstance(node, ast.ImportFrom):
                    if node.module:
                        mod = node.module.split(".")[0]
                        if mod in definitions:
                            for alias in node.names:
                                alias_name = alias.asname if alias.asname else alias.name
                                if alias.asname:
                                    aliases[alias_name] = (alias.name, mod)
                                relations.append({
                                    "type": "file_import",
                                    "from": module_name + ".file",
                                    "fromType": "file",
                                    "to": searchNodeById(mod + "." + alias.name),

                                    "detail": f"from {mod} import {alias.name}"
                                })
                            imported_modules[mod].append(alias_name)


            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef):
                    local_functions.add(node.name)
                elif isinstance(node, ast.ClassDef):
                    local_classes.add(node.name)

            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    func_name = node.func.id
                    
                    # if func_name in {"print", "len", "range", "int", "str"}:
                    #     continue

                    inside_func = False
                    parentFunction = ""
                    parent = getattr(node, "parent", None)
                    while parent is not None:
                        if isinstance(parent, ast.FunctionDef):
                            inside_func = True
                            parentFunction = parent.name
                            break
                        parent = getattr(parent, "parent", None)

                    relation_type = (
                        "in_function_function_call" if inside_func
                        else "top_function_call"
                    )

                    if func_name in aliases:
                        original_name, mod = aliases[func_name]
                        relations.append({
                            "type": relation_type,
                            "from": module_name + (f".{parentFunction}.function" if inside_func else ".file"),
                            "to": mod + "." + original_name + ".function",
                            "detail": f"calls function {original_name}() from {mod}"
                        })
                    else:
                        for mod in imported_modules:
                            if func_name in imported_modules[mod] and func_name in definitions[mod]["functions"]:
                                relations.append({
                                    "type": relation_type,
                                    "from": module_name + (f".{parentFunction}.function" if inside_func else ".file"),
                                    "to": mod + "." + func_name + ".function",
                                    "detail": f"calls function {func_name}() from {mod}"
                                })
                                break

            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    for base in node.bases:
                        if isinstance(base, ast.Name):
                            base_name = base.id
                            for mod in imported_modules:
                                if base_name in imported_modules[mod] and base_name in definitions[mod]["classes"]:
                                    relations.append({
                                        "type": "class_inheritance",
                                        "from": module_name + "." + node.name + ".class",
                                        "to": mod + "." + base_name + ".class",
                                        "detail": f"class {node.name} inherits from {base_name}"
                                    })

            for node in ast.walk(tree):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    class_name = node.func.id
                    for mod in imported_modules:
                        if class_name in imported_modules[mod] and class_name in definitions[mod]["classes"]:
                            relations.append({
                                "type": "using_class",
                                "from": module_name + ".file",
                                "to": mod + "." + class_name + ".class",
                                "detail": f"creates object of {class_name} from {mod}"
                            })
                            break
        return relations
    except Exception as e:
        print("Error in get_relations:", str(e))
        return []