from chromadb.utils import embedding_functions

from langchain_huggingface import HuggingFaceEndpoint, ChatHuggingFace

class LLMModel:
    def __init__(self):
        endpoint = HuggingFaceEndpoint(
            repo_id="deepseek-ai/DeepSeek-V3.1-Terminus",
            task="text-generation",
            huggingfacehub_api_token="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"
        )

        self.llm = ChatHuggingFace(llm=endpoint)

        
        self.embeddings = embedding_functions.SentenceTransformerEmbeddingFunction(
            model_name="sentence-transformers/all-MiniLM-L6-v2"
        )
    
    def chat(self, prompt: str):
        response = self.llm.invoke(prompt)
        return response.content

    
    def get_embeddings(self):
        return self.embeddings
    
    def get_llm(self):
        return self.llm
