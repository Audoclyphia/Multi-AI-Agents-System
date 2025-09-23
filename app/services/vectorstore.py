from langchain.vectorstores import Chroma
from langchain.embeddings import OpenAIEmbeddings
import os

CHROMA_DIR = "./data/chroma_db"

def get_vectorstore():
    # create embeddings object
    emb = OpenAIEmbeddings(openai_api_key=os.getenv("OPENAI_API_KEY"))
    # create or load Chroma vectorstore
    vect = Chroma(persist_directory=CHROMA_DIR, embedding_function=emb)
    return vect

def get_retriever(k=4):
    vs = get_vectorstore()
    return vs.as_retriever(search_kwargs={"k": k})
