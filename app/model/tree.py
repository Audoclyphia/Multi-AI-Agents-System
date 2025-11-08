class TreeNode:
    def __init__(self, value, metadata, children=None):
        self.value = value
        self.metadata = metadata
        self.children = children if children is not None else []
        self.chunks = [] # name, type, description

    def add_child(self, child_node):
        self.children.append(child_node)

    def remove_child(self, child_node):
        self.children = [child for child in self.children if child != child_node]

    def update_node(self, newContent=None, newChunks=None):
        if newContent is not None:
            self.metadata["content"] = newContent

        if newChunks is not None:
            self.chunks = newChunks

    def get_children(self):
        return self.children
    
    def remove_child(self, value):
        self.children = [child for child in self.children if child.value != value]
    

class Tree:
    def __init__(self, root):
        self.root = root

    def traverse_preorder(self, node=None, tab_level=0):
        if node is None:
            node = self.root
        for child in node.children:
            print("\t" * tab_level + "- ", end="")
            print(child.value)
            print("\t" * tab_level + "- ", end="")
            print(child.metadata["analysis"])
            # print("\t" * tab_level + "- ", end="")
            # print(child.metadata["content"][:30] + "..." if len(child.metadata["content"]) > 30 else child.metadata["content"])
            self.traverse_preorder(child, tab_level + 1)

    def find_node(self, value, node=None):
        if node is None:
            node = self.root
        if node.value == value:
            return node
        for child in node.children:
            result = self.find_node(value, child)
            if result is not None:
                return result
        return None
    
    def update_node(self, value, newContent=None):
        node = self.find_node(value)
        if node is not None:
            node.update_node(newContent)
