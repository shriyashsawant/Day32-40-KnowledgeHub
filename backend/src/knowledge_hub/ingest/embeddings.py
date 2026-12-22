from langchain_google_genai import GoogleGenerativeAIEmbeddings

from knowledge_hub.config.settings import EMBEDDING_MODEL


def make_embeddings() -> GoogleGenerativeAIEmbeddings:
    """Create the Gemini embeddings client shared by indexing and search."""
    return GoogleGenerativeAIEmbeddings(model=EMBEDDING_MODEL)
