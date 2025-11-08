from sqlalchemy.orm import Session
from app.model.database import Project, Node as DBNode, Chunk
from app.model.tree import Tree, TreeNode
from app.services.tree_converter import TreeConverter
from app.services.tree_cache import tree_cache

class TreeDBService:
    def __init__(self, session: Session):
        self.session = session
    
    def get_or_create_project(self, project_name: str) -> Project:
        project = self.session.query(Project).filter_by(name=project_name).first()
        if not project:
            project = Project(name=project_name)
            self.session.add(project)
            self.session.commit()
        return project
    
    def load_tree(self, project_id: int) -> Tree:
        """Load tree from cache or DB"""
        # Try cache first
        cached_tree = tree_cache.get(project_id)
        if cached_tree:
            return cached_tree
        
        # Load from DB
        project = self.session.query(Project).get(project_id)
        if not project:
            return None
        
        # Get root node (no parent)
        root_db = self.session.query(DBNode).filter_by(
            project_id=project_id,
            parent_id=None
        ).first()
        
        if not root_db:
            return None
        
        # Convert to Tree
        root_tree_node = TreeConverter.db_to_tree(root_db)
        tree = Tree(root_tree_node)
        
        # Cache it
        tree_cache.set(project_id, tree)
        
        return tree
    
    def save_tree(self, tree: Tree, project_name: str) -> int:
        """Save entire tree to DB (replaces existing)"""
        project = self.get_or_create_project(project_name)
        
        # Delete existing nodes for this project
        self.session.query(DBNode).filter_by(project_id=project.id).delete()
        
        # Save new tree
        TreeConverter.tree_to_db(tree.root, project.id, None, self.session)
        self.session.commit()
        
        # Invalidate cache
        # tree_cache.invalidate(project.id)
        
        return project.id
    
    def add_node(self, project_id: int, parent_value: str, new_node: TreeNode):
        """Add a node to existing tree"""
        tree = self.load_tree(project_id)
        if not tree:
            raise ValueError(f"Project {project_id} not found")
        
        # Find parent in tree
        parent = tree.find_node(parent_value)
        if not parent:
            raise ValueError(f"Parent node '{parent_value}' not found")
        
        # Add to tree
        parent.add_child(new_node)
        
        # Save back to DB
        project = self.session.query(Project).get(project_id)
        self.save_tree(tree, project.name)
    
    def update_node(self, project_id: int, node_value: str, new_content: str):
        """Update a node's content"""
        tree = self.load_tree(project_id)
        if not tree:
            raise ValueError(f"Project {project_id} not found")
        
        # Update in tree
        tree.update_node(node_value, new_content)
        
        # Save back to DB
        project = self.session.query(Project).get(project_id)
        self.save_tree(tree, project.name)
    
    def delete_node(self, project_id: int, node_value: str):
        """Delete a node and its children"""
        tree = self.load_tree(project_id)
        if not tree:
            raise ValueError(f"Project {project_id} not found")
        
        # Find parent of node to delete
        node_to_delete = tree.find_node(node_value)
        if node_to_delete == tree.root:
            raise ValueError("Cannot delete root node")
        
        # Find and remove from parent
        def remove_from_parent(node, target_value):
            for child in node.children:
                if child.value == target_value:
                    node.remove_child(child)
                    return True
                if remove_from_parent(child, target_value):
                    return True
            return False
        
        remove_from_parent(tree.root, node_value)
        
        # Save back to DB
        project = self.session.query(Project).get(project_id)
        self.save_tree(tree, project.name)