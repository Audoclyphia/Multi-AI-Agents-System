from langchain_community.graphs import Neo4jGraph
import neo4j
from app.agents.core.config import Settings
import json

class KG_Service:
    def __init__(self):
        settings = Settings()
        NEO4J_URI = settings.NEO4J_URI
        NEO4J_USERNAME = settings.NEO4J_USERNAME
        NEO4J_PASSWORD = settings.NEO4J_PASSWORD
        NEO4J_DATABASE = settings.NEO4J_DATABASE
        self.kg = Neo4jGraph(
            url=NEO4J_URI, username=NEO4J_USERNAME, password=NEO4J_PASSWORD, database=NEO4J_DATABASE
        )

    def add_node(self, node):
        # Validate required node properties
        required_props = ['id', 'type', 'content']
        if not all(prop in node for prop in required_props):
            raise ValueError(f"Node must contain all required properties: {required_props}")
        
        # Ensure node is JSON serializable
        node_json = json.dumps(node)
        
        merge_chunk_node_query = """
        CREATE (n:Node)
        SET n.id = $node.id
        SET n.type = $node.type
        SET n.content = $node.content
        SET n.description = $node.description
        SET n.embedding = $node.embedding
        WITH n
        MERGE (existing:Node {id: $node.id})
        ON CREATE SET 
            existing = properties(n)
        RETURN existing
        """
        self.kg.query(merge_chunk_node_query, 
            params={
                'node': node
            })
        
    def add_relation(self, relation):
        merge_relation_query = """
        MATCH (fromNode:Node {id: $relationParam.from})
        MATCH (toNode:Node {id: $relationParam.to})
        MERGE (fromNode)-[r:%s]->(toNode)
        RETURN r
        """
        query = merge_relation_query % relation["type"]  
        self.kg.query(query, params={"relationParam": relation})