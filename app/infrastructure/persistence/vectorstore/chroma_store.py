from typing import List, Dict, Any, Optional
import logging
from functools import lru_cache

import chromadb
from chromadb.config import Settings as ChromaSettings

from .base import BaseVectorStore
from ....config.settings import get_settings


logger = logging.getLogger(__name__)


class ChromaVectorStore(BaseVectorStore):
    """ChromaDB implementation of vector store."""
    
    def __init__(
        self, 
        collection_name: str = "documentation",
        embedding_function: Optional[Any] = None
    ):
        self.settings = get_settings()
        self.collection_name = collection_name
        
        # Initialize ChromaDB client
        self._client = chromadb.Client(ChromaSettings(
            anonymized_telemetry=False,
            allow_reset=True
        ))
        
        # Set up embedding function
        if embedding_function is None:
            from chromadb.utils import embedding_functions
            embedding_function = embedding_functions.SentenceTransformerEmbeddingFunction(
                model_name="sentence-transformers/all-MiniLM-L6-v2"
            )
        
        self._embedding_function = embedding_function
        
        # Get or create collection
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            embedding_function=embedding_function,
            metadata={"description": "AutoDoc-AI documentation store"}
        )
        
        logger.info(f"Initialized ChromaDB collection: {collection_name}")
    
    async def add_documents(
        self, 
        documents: List[Dict[str, Any]], 
        embeddings: Optional[List[List[float]]] = None
    ) -> List[str]:
        """Add documents to the vector store."""
        if not documents:
            return []
        
        ids = [doc.get('id', f"doc_{i}") for i, doc in enumerate(documents)]
        contents = [doc.get('content', '') for doc in documents]
        metadatas = [
            {k: v for k, v in doc.items() if k not in ('id', 'content', 'embedding')}
            for doc in documents
        ]
        
        try:
            self._collection.add(
                ids=ids,
                documents=contents,
                metadatas=metadatas,
                embeddings=embeddings
            )
            logger.debug(f"Added {len(documents)} documents to vector store")
            return ids
        except Exception as e:
            logger.error(f"Failed to add documents: {e}")
            raise
    
    async def similarity_search(
        self, 
        query: str, 
        k: int = 5, 
        filters: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, Any]]:
        """Search for similar documents."""
        try:
            results = self._collection.query(
                query_texts=[query],
                n_results=k,
                where=filters if filters else None,
                include=["documents", "metadatas", "distances"]
            )
            
            # Format results
            formatted_results = []
            if results and results['ids'] and results['ids'][0]:
                for i, doc_id in enumerate(results['ids'][0]):
                    formatted_results.append({
                        'id': doc_id,
                        'content': results['documents'][0][i] if results['documents'] else '',
                        'metadata': results['metadatas'][0][i] if results['metadatas'] else {},
                        'distance': results['distances'][0][i] if results['distances'] else 0.0,
                        'relevance_score': 1.0 - (results['distances'][0][i] if results['distances'] else 0.0)
                    })
            
            return formatted_results
            
        except Exception as e:
            logger.error(f"Similarity search failed: {e}")
            return []
    
    async def delete_documents(self, ids: List[str]) -> bool:
        """Delete documents by IDs."""
        try:
            self._collection.delete(ids=ids)
            logger.debug(f"Deleted {len(ids)} documents")
            return True
        except Exception as e:
            logger.error(f"Failed to delete documents: {e}")
            return False
    
    async def get_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        """Get a document by ID."""
        try:
            result = self._collection.get(
                ids=[doc_id],
                include=["documents", "metadatas"]
            )
            if result and result['ids']:
                return {
                    'id': result['ids'][0],
                    'content': result['documents'][0] if result['documents'] else '',
                    'metadata': result['metadatas'][0] if result['metadatas'] else {}
                }
            return None
        except Exception as e:
            logger.error(f"Failed to get document {doc_id}: {e}")
            return None
    
    async def get_collection_stats(self) -> Dict[str, Any]:
        """Get collection statistics."""
        return {
            "name": self.collection_name,
            "count": self._collection.count(),
        }


@lru_cache()
def get_vector_store(collection_name: str = "documentation") -> ChromaVectorStore:
    """Get or create a vector store instance."""
    return ChromaVectorStore(collection_name=collection_name)