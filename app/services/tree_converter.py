from app.model.tree import TreeNode, Tree
from app.model.database import Node as DBNode, Chunk as DBChunk

class TreeConverter:
    
    def db_to_tree(db_node: DBNode) -> TreeNode:
        metadata = {
            'type': db_node.type,
            'analysis': db_node.analysis or '',
            'content': db_node.content or ''
        }
        
        tree_node = TreeNode(
            value=db_node.value,
            metadata=metadata
        )
        
        tree_node.chunks = [
            {
                'name': chunk.name,
                'type': chunk.type,
                'description': chunk.description
            }
            for chunk in db_node.chunks
        ]
        
        for child_db in db_node.children:
            child_tree_node = TreeConverter.db_to_tree(child_db)
            tree_node.add_child(child_tree_node)
        
        return tree_node
    
    def tree_to_db(tree_node: TreeNode, project_id: int, parent_id: int = None, session=None) -> DBNode:
        db_node = DBNode(
            project_id=project_id,
            parent_id=parent_id,
            value=tree_node.value,
            type=tree_node.metadata.get('type', ''),
            analysis=tree_node.metadata.get('analysis', ''),
            content=tree_node.metadata.get('content', '')
        )
        
        session.add(db_node)
        session.flush()  # Get the ID
        
        # Save chunks
        for chunk_data in tree_node.chunks:
            if chunk_data:  # Skip empty dicts
                chunk = DBChunk(
                    node_id=db_node.id,
                    name=chunk_data.get('name'),
                    type=chunk_data.get('type'),
                    description=chunk_data.get('description')
                )
                session.add(chunk)
        
        # Recursively save children
        for child in tree_node.children:
            TreeConverter.tree_to_db(child, project_id, db_node.id, session)
        
        return db_node