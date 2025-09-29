import chromadb

from app.llm.models import LLMModel

class VectorDB:
    def __init__(self, path):
        self.path = path
        self.chroma_client = chromadb.PersistentClient(path="chroma_persistent_storage")
        self.llm_model = LLMModel()

        self.collection_name = "document_qa_collection"

        self.embedding_function = self.llm_model.get_embeddings()

        self.collection = self.chroma_client.get_or_create_collection(
            name=self.collection_name,
            embedding_function=self.embedding_function
        )

    def generate_embeddings(self, chunks):
        ids = [doc['id'] for doc in chunks]
        docs_to_insert = [doc['text'] for doc in chunks]
        self.collection.add(ids=ids, documents=docs_to_insert)

    def get_relevant(self, query): 
        results = self.collection.query(query_texts=[query], n_results=10)
    
        relevant_chunks = results.get("documents", [[]])[0]
        return relevant_chunks