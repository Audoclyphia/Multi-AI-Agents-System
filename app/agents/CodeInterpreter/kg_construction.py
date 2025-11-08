from app.agents.CodeInterpreter.state import CodeInterpreterState
from app.services.kg_service import KG_Service
from app.llm.models import LLMModel

def kg_construction(state: CodeInterpreterState) :
    tree = state['project_tree']
    nodes = state['chunks']
    files = []
    relations = state['relations']
    kg_service = KG_Service()
    llm = LLMModel()

    def get_files(root):

        for child in root.get_children():
            if child.metadata['type'] == 'directory':
                get_files(child)
            else:
                files.append(child)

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
            kg_service.add_node(node)

    for file in files:
        node = {'id': file.value.replace(".py", ".file"), 'type': 'FILE', 'content': file.metadata['content'], 'description': file.metadata['analysis']}
        kg_service.add_node(node)

    for relation in relations:
        kg_service.add_relation(relation)