from abc import ABC, abstractmethod
from typing import List, Dict, Any
from app.domain.enums.KG_Schema.node import Node, NodeKind
from app.domain.enums.KG_Schema.relation import Relation

class KnowledgeGraphProvider(ABC):
    def __init__(self):
        pass
        
    @abstractmethod
    def get_all_nodes(self, node_type: NodeKind, limit: int = None) -> List[Node]:
        pass

    @abstractmethod
    def get_all_node_names(self) -> List[str]:
        pass
    
    @abstractmethod
    def query(self, cypher: str, params: Dict[str, Any] = None):
        pass

    @abstractmethod
    def get_modified_files(self, file_path) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    def get_file_content(self, file_path: str) -> str:
        pass

    
    async def execute_query(self, cypher: str, parameters: Dict[str, Any] = None):
        """Async-friendly query entrypoint used by LangGraph tools."""
        pass

    @abstractmethod
    def get_related_nodes(self, node_uri: str) -> List[Node]:
        pass

    @abstractmethod
    def kg_vector_search(self, query_text: str, top_k: int = 5) -> List[Any]:
        ...

    @abstractmethod
    def get_peripheral_nodes(
        self, used_uris: List[str], hop: int = 2, limit: int = 20
    ) -> List[Any]:
        ...

    @abstractmethod
    def get_api_context(self, node_uri: str) -> List[Node]:
        pass
    
    @abstractmethod
    def get_nodes_details(self, nodes_uri: List[str], repo_id: str) -> Dict[str, Node]:
        pass