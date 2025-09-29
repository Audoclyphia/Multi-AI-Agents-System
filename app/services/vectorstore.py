import chromadb
from typing import List, Any, Dict
from app.llm.models import LLMModel

class VectorDB:
    def __init__(self, path: str):
        self.path = path or "chroma_persistent_storage"
        self.chroma_client = chromadb.PersistentClient(path=self.path)
        self.llm_model = LLMModel()

        self.collection_name = "document_qa_collection"
        self.embedding_function = self.llm_model.get_embeddings()

        self.collection = self.chroma_client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_function
        )

    def generate_embeddings(self, docs: List[Dict[str, Any]]):
        """
        docs: list of {"id": id, "text": text, "metadata": {...}}
        """
        ids = [d["id"] for d in docs]
        documents = [d["text"] for d in docs]
        metadatas = [d.get("metadata", {}) for d in docs]

        # Use add/upsert depending on what you want (duplicates cause error on add)
        # Upsert will insert or update existing ids.
        self.collection.upsert(ids=ids, documents=documents, metadatas=metadatas)

    def get_relevant(self, query: str, n_results: int = 10) -> List[str]:
        results = self.collection.query(query_texts=[query], n_results=n_results)

        # results structure commonly includes 'documents' as list[list[str]]
        documents = results.get("documents", [[]])[0]
        return documents