from app.agents.CodeInterpreter.state import CodeInterpreterState
from app.services.kg_service import KG_Service
from app.llm.models import LLMModel
from sentence_transformers import SentenceTransformer

def kg_construction(state: CodeInterpreterState) :
    tree = state['project_tree']
    nodes = state['chunks']
    files = []
    relations = state['relations']
    kg_service = KG_Service()
    llm = LLMModel()
    embedding_model = SentenceTransformer('all-MiniLM-L6-v2')

    def get_files(root):

        for child in root.get_children():
            relations.append({
                "type": "contains",
                "from": root.value,
                "to": (child.value.replace(".py", "") + ".file") if child.metadata['type'] == 'file' else child.value,
                "detail": f"contains {child.value}"
            })
            if child.metadata['type'] == 'directory':
                files.append(child)
                get_files(child)
            else:
                files.append(child)
    files.append(tree.root)
    get_files(tree.root)
    
    for node in nodes:
        if(node['type'] != 'FILE'):
            descriptionPrompt = f"""Analyze this {node['type'].lower()} and provide a concise but comprehensive description in the following format:

Purpose:
- Core functionality in 1-2 sentences
- Key responsibilities

Technical Details:
- Input/Output behavior
- Important dependencies or assumptions
- Key algorithms or patterns used (if any)

Code Quality:
- Notable design patterns or principles followed
- Potential improvements or considerations

Code to Analyze:
{node['content']}

Focus on:
1. Technical accuracy
2. Clear, concise language
3. Practical implementation details
4. Architectural context
5. Key dependencies and interactions

Avoid:
1. Generic descriptions
2. Implementation-obvious details
3. Redundant information
4. Overly verbose explanations"""
            description = llm.chat(descriptionPrompt)
            node['description'] = description
            embedding_text = f"Type: {node['type']}\nDescription: {node['description']}\nCode:\n{node['content']}"

            embedding = embedding_model.encode(embedding_text).tolist()
            node['embedding'] = embedding

            kg_service.add_node(node)

    for file in files:
        node = {'id': file.value.replace(".py", ".file"), 'type': file.metadata['type'], 'content': file.metadata['content'], 'description': file.metadata['analysis']}
        embedding_text = f"Type: {file.metadata['type']}\nPath: {file.value}\nAnalysis: {node['description']}"
        embedding = embedding_model.encode(embedding_text).tolist()
        node['embedding'] = embedding
        kg_service.add_node(node)

    for relation in relations:
        kg_service.add_relation(relation)